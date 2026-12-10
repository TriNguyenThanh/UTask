"""Unified Cloudflare R2 (S3-compatible) storage adapter for Avatars, Attachments, and Materials."""

import codecs
import json
import logging
import unicodedata
from dataclasses import dataclass
from urllib.parse import quote

import boto3
import filetype
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from django.conf import settings
from django.utils.module_loading import import_string

from common.errors import CoreAPIError
from common.json_validation import has_excessive_json_nesting

logger = logging.getLogger("core.storage")

_TEXT_CHUNK_SIZE = 65536
_MAX_BINARY_SNIFF_BYTES = 65536
_MAX_AVATAR_SNIFF_BYTES = 8192
_MAX_JSON_INSPECT_BYTES = 5 * 1024 * 1024
_NOT_FOUND_S3_CODES = frozenset({"404", "NoSuchKey", "NotFound"})
_ATTACHMENT_NS = "attachment"
_AVATAR_NS = "avatar"
_STORAGE_UNAVAILABLE_CODE = "STORAGE_UNAVAILABLE"
_UPLOAD_NOT_FOUND_CODE = "UPLOAD_NOT_FOUND"
_UPLOAD_METADATA_MISMATCH_CODE = "UPLOAD_METADATA_MISMATCH"
_AVATAR_CHECK_ERROR_MSG = "Không thể kiểm tra ảnh đã tải lên."
_CONTENT_LENGTH_HEADER = "ContentLength"
_CONTENT_TYPE_HEADER = "ContentType"
_JSON_MIME = "application/json"
_ATTACHMENT_DISPOSITION = "attachment"
_FALLBACK_DOWNLOAD_NAME = "download"
_UNSAFE_QUOTED_CHARS = frozenset({'"', "\\", ";", "/"})


def _verify_text_stream(stream, expected_size: int) -> bool:
    decoder = codecs.getincrementaldecoder("utf-8")()
    total = 0
    while True:
        chunk = stream.read(_TEXT_CHUNK_SIZE)
        if not chunk:
            break
        total += len(chunk)
        if total > expected_size:
            return False
        decoder.decode(chunk, final=False)
    decoder.decode(b"", final=True)
    return total == expected_size


def _verify_json_stream(stream, expected_size: int) -> bool:
    if expected_size > _MAX_JSON_INSPECT_BYTES:
        return False
    body = stream.read(_MAX_JSON_INSPECT_BYTES + 1)
    if len(body) != expected_size:
        return False
    return not has_excessive_json_nesting(json.loads(body.decode("utf-8")))


def _ascii_fallback_filename(name: str) -> str:
    transliterated = name.replace("đ", "d").replace("Đ", "D")
    normalized = unicodedata.normalize("NFKD", transliterated)
    ascii_only = normalized.encode("ascii", "ignore").decode("ascii")
    sanitized = "".join(
        "_" if ch in _UNSAFE_QUOTED_CHARS else ch for ch in ascii_only if 32 <= ord(ch) < 127
    ).strip()
    if not sanitized.strip(". "):
        return _FALLBACK_DOWNLOAD_NAME
    if sanitized.startswith("."):
        return f"{_FALLBACK_DOWNLOAD_NAME}{sanitized}"
    return sanitized


def _build_content_disposition(file_name: str | None) -> str:
    raw = (file_name or "").replace("\\", "/").rsplit("/", 1)[-1]
    cleaned = "".join(ch for ch in raw if ord(ch) >= 32 and ord(ch) != 127).strip()
    if cleaned in {"", ".", ".."}:
        return _ATTACHMENT_DISPOSITION
    fallback = _ascii_fallback_filename(cleaned)
    encoded = quote(cleaned, safe="")
    prefix = f'{_ATTACHMENT_DISPOSITION}; filename="{fallback}"'
    return f"{prefix}; filename*=UTF-8''{encoded}"


@dataclass(frozen=True)
class ObjectFacts:
    size: int
    content_type: str
    valid_content: bool


class R2Storage:
    """Single S3/R2 storage client shared across Identity avatars and Work attachments."""

    def _resolve_config(self, *, namespace: str = "core"):
        if namespace == "avatar":
            endpoint = getattr(settings, "IDENTITY_R2_ENDPOINT", "") or getattr(
                settings, "CORE_R2_ENDPOINT", ""
            )
            access_key = getattr(settings, "IDENTITY_R2_ACCESS_KEY", "") or getattr(
                settings, "CORE_R2_ACCESS_KEY", ""
            )
            secret_key = getattr(settings, "IDENTITY_R2_SECRET_KEY", "") or getattr(
                settings, "CORE_R2_SECRET_KEY", ""
            )
            bucket = getattr(settings, "IDENTITY_R2_BUCKET", "") or getattr(
                settings, "CORE_R2_BUCKET", ""
            )
        else:
            endpoint = getattr(settings, "WORK_R2_ENDPOINT", "") or getattr(
                settings, "CORE_R2_ENDPOINT", ""
            )
            access_key = getattr(settings, "WORK_R2_ACCESS_KEY", "") or getattr(
                settings, "CORE_R2_ACCESS_KEY", ""
            )
            secret_key = getattr(settings, "WORK_R2_SECRET_KEY", "") or getattr(
                settings, "CORE_R2_SECRET_KEY", ""
            )
            bucket = getattr(settings, "WORK_R2_BUCKET", "") or getattr(
                settings, "CORE_R2_BUCKET", ""
            )
        if not all((endpoint, access_key, secret_key, bucket)):
            raise CoreAPIError(
                "STORAGE_UNAVAILABLE", "Dịch vụ lưu trữ tệp tin hiện không khả dụng.", 503
            )
        return endpoint, access_key, secret_key, bucket

    def client(self, *, namespace: str = "core"):
        endpoint, access_key, secret_key, _bucket = self._resolve_config(namespace=namespace)
        return boto3.client(
            "s3",
            endpoint_url=endpoint,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name="auto",
            config=Config(
                signature_version="s3v4",
                connect_timeout=5,
                read_timeout=5,
                retries={"max_attempts": 1},
            ),
        )

    # --- Attachment operations (Work / Classroom Materials) ---

    def presign(self, attachment):
        _, _, _, bucket = self._resolve_config(namespace=_ATTACHMENT_NS)
        headers = {
            "Content-Type": attachment.content_type,
            "Content-Length": str(attachment.file_size),
            "If-None-Match": "*",
        }
        try:
            url = self.client(namespace=_ATTACHMENT_NS).generate_presigned_url(
                "put_object",
                Params={
                    "Bucket": bucket,
                    "Key": attachment.storage_key,
                    _CONTENT_TYPE_HEADER: attachment.content_type,
                    _CONTENT_LENGTH_HEADER: attachment.file_size,
                    "IfNoneMatch": "*",
                },
                ExpiresIn=900,
                HttpMethod="PUT",
            )
            return url, headers
        except (BotoCoreError, ClientError) as exc:
            raise CoreAPIError(
                _STORAGE_UNAVAILABLE_CODE, "Không thể tạo đường dẫn tải lên tệp tin.", 503
            ) from exc

    def inspect(self, attachment):
        _, _, _, bucket = self._resolve_config(namespace=_ATTACHMENT_NS)
        try:
            client = self.client(namespace=_ATTACHMENT_NS)
            head = client.head_object(Bucket=bucket, Key=attachment.storage_key)
            size, kind = head[_CONTENT_LENGTH_HEADER], head[_CONTENT_TYPE_HEADER]
            if size != attachment.file_size or kind != attachment.content_type or size <= 0:
                return ObjectFacts(size, kind, False)
            if kind == _JSON_MIME and size > _MAX_JSON_INSPECT_BYTES:
                return ObjectFacts(size, kind, False)
            get_kwargs = {"Bucket": bucket, "Key": attachment.storage_key, "IfMatch": head["ETag"]}
            binary = kind not in {"text/plain", _JSON_MIME}
            if binary:
                end_byte = min(size, _MAX_BINARY_SNIFF_BYTES) - 1
                get_kwargs["Range"] = f"bytes=0-{end_byte}"
            reply = client.get_object(**get_kwargs)
            stream = reply["Body"]
            try:
                if kind == "text/plain":
                    valid = _verify_text_stream(stream, size)
                elif kind == _JSON_MIME:
                    valid = _verify_json_stream(stream, size)
                else:
                    body = stream.read(_MAX_BINARY_SNIFF_BYTES + 1)
                    expected = min(size, _MAX_BINARY_SNIFF_BYTES)
                    valid = len(body) >= expected and filetype.guess_mime(body) == kind
            except (ValueError, UnicodeError, RecursionError):
                valid = False
            finally:
                stream.close()
            return ObjectFacts(size, kind, valid)
        except ClientError as exc:
            code = str(exc.response.get("Error", {}).get("Code"))
            is_missing = code in _NOT_FOUND_S3_CODES
            raise CoreAPIError(
                _UPLOAD_NOT_FOUND_CODE if is_missing else _STORAGE_UNAVAILABLE_CODE,
                "Không thể kiểm tra tệp tin đã tải lên.",
                404 if is_missing else 503,
            ) from exc
        except BotoCoreError as exc:
            raise CoreAPIError(
                _STORAGE_UNAVAILABLE_CODE, "Dịch vụ lưu trữ tệp tin hiện không khả dụng.", 503
            ) from exc

    def download(self, attachment):
        _, _, _, bucket = self._resolve_config(namespace=_ATTACHMENT_NS)
        disposition = _build_content_disposition(getattr(attachment, "file_name", ""))
        try:
            return self.client(namespace=_ATTACHMENT_NS).generate_presigned_url(
                "get_object",
                Params={
                    "Bucket": bucket,
                    "Key": attachment.storage_key,
                    "ResponseContentDisposition": disposition,
                    "ResponseContentType": "application/octet-stream",
                },
                ExpiresIn=300,
                HttpMethod="GET",
            )
        except (BotoCoreError, ClientError) as exc:
            raise CoreAPIError(
                _STORAGE_UNAVAILABLE_CODE, "Không thể tạo đường dẫn tải xuống tệp tin.", 503
            ) from exc

    def delete(self, key):
        _, _, _, bucket = self._resolve_config(namespace=_ATTACHMENT_NS)
        try:
            self.client(namespace=_ATTACHMENT_NS).delete_object(Bucket=bucket, Key=key)
        except (BotoCoreError, ClientError) as exc:
            raise CoreAPIError(
                _STORAGE_UNAVAILABLE_CODE, "Không thể xóa tệp tin khỏi hệ thống lưu trữ.", 503
            ) from exc

    # --- Avatar operations (Identity) ---

    def presign_avatar(self, key: str, mime: str, size: int) -> tuple[str, dict[str, str]]:
        _, _, _, bucket = self._resolve_config(namespace=_AVATAR_NS)
        headers = {
            "Content-Type": mime,
            "Content-Length": str(size),
            "If-None-Match": "*",
        }
        try:
            url = self.client(namespace=_AVATAR_NS).generate_presigned_url(
                "put_object",
                Params={
                    "Bucket": bucket,
                    "Key": key,
                    _CONTENT_TYPE_HEADER: mime,
                    _CONTENT_LENGTH_HEADER: size,
                    "IfNoneMatch": "*",
                },
                ExpiresIn=300,
                HttpMethod="PUT",
            )
            return url, headers
        except (BotoCoreError, ClientError) as exc:
            raise CoreAPIError(
                _STORAGE_UNAVAILABLE_CODE, "Không thể tạo URL tải ảnh.", status_code=503
            ) from exc

    def head_avatar(self, key: str):
        _, _, _, bucket = self._resolve_config(namespace=_AVATAR_NS)
        try:
            return self.client(namespace=_AVATAR_NS).head_object(Bucket=bucket, Key=key)
        except ClientError as exc:
            if str(exc.response.get("Error", {}).get("Code")) in _NOT_FOUND_S3_CODES:
                raise CoreAPIError(
                    _UPLOAD_NOT_FOUND_CODE, "Chưa tìm thấy ảnh tải lên.", status_code=404
                ) from exc
            raise CoreAPIError(
                _STORAGE_UNAVAILABLE_CODE, _AVATAR_CHECK_ERROR_MSG, status_code=503
            ) from exc
        except BotoCoreError as exc:
            raise CoreAPIError(
                _STORAGE_UNAVAILABLE_CODE, _AVATAR_CHECK_ERROR_MSG, status_code=503
            ) from exc

    def inspect_avatar(self, key: str, expected_size: int, expected_mime: str):
        _, _, _, bucket = self._resolve_config(namespace=_AVATAR_NS)
        client = self.client(namespace=_AVATAR_NS)
        head = self.head_avatar(key)
        if (
            head.get(_CONTENT_LENGTH_HEADER) != expected_size
            or head.get(_CONTENT_TYPE_HEADER) != expected_mime
        ):
            raise CoreAPIError(
                _UPLOAD_METADATA_MISMATCH_CODE,
                "Loại hoặc dung lượng ảnh đã tải lên không khớp với yêu cầu ban đầu.",
            )
        if expected_size <= 0:
            raise CoreAPIError(
                _UPLOAD_METADATA_MISMATCH_CODE,
                "Nội dung tệp ảnh không hợp lệ.",
            )
        try:
            end_byte = min(expected_size, _MAX_AVATAR_SNIFF_BYTES) - 1
            reply = client.get_object(
                Bucket=bucket,
                Key=key,
                IfMatch=head["ETag"],
                Range=f"bytes=0-{end_byte}",
            )
            stream = reply["Body"]
            try:
                chunk = stream.read(_MAX_AVATAR_SNIFF_BYTES + 1)
            finally:
                stream.close()
        except ClientError as exc:
            if str(exc.response.get("Error", {}).get("Code")) in _NOT_FOUND_S3_CODES:
                raise CoreAPIError(
                    _UPLOAD_NOT_FOUND_CODE, "Chưa tìm thấy ảnh tải lên.", status_code=404
                ) from exc
            raise CoreAPIError(
                _STORAGE_UNAVAILABLE_CODE, _AVATAR_CHECK_ERROR_MSG, status_code=503
            ) from exc
        except BotoCoreError as exc:
            raise CoreAPIError(
                _STORAGE_UNAVAILABLE_CODE, _AVATAR_CHECK_ERROR_MSG, status_code=503
            ) from exc
        if len(chunk) < min(expected_size, _MAX_AVATAR_SNIFF_BYTES) or (
            filetype.guess_mime(chunk) != expected_mime
        ):
            raise CoreAPIError(
                _UPLOAD_METADATA_MISMATCH_CODE,
                "Nội dung tệp ảnh không đúng định dạng JPEG, PNG hoặc WebP.",
            )
        return head

    def delete_avatar(self, key: str) -> bool:
        try:
            _, _, _, bucket = self._resolve_config(namespace=_AVATAR_NS)
            self.client(namespace=_AVATAR_NS).delete_object(Bucket=bucket, Key=key)
            return True
        except ClientError as exc:
            if str(exc.response.get("Error", {}).get("Code")) in _NOT_FOUND_S3_CODES:
                return False
            logger.warning("Avatar R2 object cleanup failed error=%s", type(exc).__name__)
            return False
        except (BotoCoreError, CoreAPIError) as exc:
            logger.warning("Avatar R2 object cleanup failed error=%s", type(exc).__name__)
            return False


def storage_client():
    return import_string(
        getattr(settings, "CORE_STORAGE_ADAPTER", "")
        or getattr(settings, "WORK_STORAGE_ADAPTER", "infrastructure.storage.R2Storage")
    )()
