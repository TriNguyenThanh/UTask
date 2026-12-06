"""External AI Service chat plan verification adapter (Work → AI)."""

import json
import logging
import re
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import quote, urlparse
from uuid import UUID

import requests
from django.conf import settings
from django.db import connection
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.utils.module_loading import import_string

from common.errors import CoreAPIError
from common.permissions import valid_service_keys

logger = logging.getLogger("core.ai")

MAX_VERIFY_RESPONSE_BYTES = 1_048_576
MAX_ERROR_RESPONSE_BYTES = 8_192
DIGEST_PATTERN = re.compile(r"^[0-9a-f]{64}$")
ACTION_ID_PATTERN = re.compile(r"^[a-zA-Z][a-zA-Z0-9_-]{0,63}$")
SUPPORTED_ACTION_TYPES = frozenset(
    {
        "create_task",
        "update_task",
        "create_sprint",
        "update_sprint",
        "start_sprint",
        "complete_sprint",
        "add_comment",
    }
)
PUBLIC_PLAN_FIELDS = frozenset(
    {
        "plan_id",
        "project_id",
        "version",
        "digest",
        "actions",
        "snapshots",
        "source_versions",
        "parent_plan_id",
        "created_at",
        "expires_at",
    }
)
REQUIRED_PLAN_FIELDS = frozenset(
    {"plan_id", "project_id", "version", "digest", "actions", "created_at", "expires_at"}
)


def _ai_unavailable(reason):
    logger.warning("AI chat plan verification unavailable: %s", reason)
    return CoreAPIError(
        "AI_DEPENDENCY_UNAVAILABLE",
        "Dịch vụ trí tuệ nhân tạo hiện không khả dụng.",
        status_code=503,
    )


def _parse_aware_datetime(value, field_name):
    parsed = parse_datetime(str(value))
    if parsed is None or not timezone.is_aware(parsed):
        raise ValueError(f"Invalid aware datetime for {field_name}")
    return parsed


def _validate_actions(raw_actions):
    if not isinstance(raw_actions, list) or not 1 <= len(raw_actions) <= 100:
        raise ValueError("Invalid actions collection")
    seen_ids = set()
    dependencies = {}
    cleaned = []
    for item in raw_actions:
        if not isinstance(item, dict):
            raise ValueError("Action entry must be an object")
        action_id = item.get("action_id")
        action_type = item.get("type")
        if (
            not isinstance(action_id, str)
            or not ACTION_ID_PATTERN.fullmatch(action_id)
            or action_id in seen_ids
            or action_type not in SUPPORTED_ACTION_TYPES
        ):
            raise ValueError("Invalid or duplicate action entry")
        seen_ids.add(action_id)
        deps = item.get("depends_on", [])
        if (
            not isinstance(deps, list)
            or len(deps) > 100
            or any(not isinstance(dep, str) or not ACTION_ID_PATTERN.fullmatch(dep) for dep in deps)
        ):
            raise ValueError("Invalid action depends_on list")
        dependencies[action_id] = list(deps)
        cleaned.append(item)

    visiting = set()
    visited = set()

    def visit(node):
        if node in visited:
            return
        if node in visiting:
            raise ValueError("Action dependency cycle detected")
        visiting.add(node)
        for dep in dependencies.get(node, ()):
            if dep not in dependencies:
                raise ValueError("Unknown action dependency")
            visit(dep)
        visiting.remove(node)
        visited.add(node)

    for action_id in dependencies:
        visit(action_id)
    return tuple(cleaned)


def _validate_source_versions(raw_sources):
    if raw_sources is None:
        return ()
    if not isinstance(raw_sources, list) or len(raw_sources) > 500:
        raise ValueError("Invalid source_versions collection")
    cleaned = []
    for entry in raw_sources:
        if not isinstance(entry, dict) or set(entry) != {"domain", "id", "version"}:
            raise ValueError("Invalid source_version item")
        domain = entry["domain"]
        version = entry["version"]
        if domain not in {"project", "task", "sprint"} or type(version) is not int or version < 1:
            raise ValueError("Invalid source_version domain or version")
        cleaned.append(
            {
                "domain": domain,
                "id": str(UUID(str(entry["id"]))),
                "version": version,
            }
        )
    return tuple(cleaned)


def _validate_snapshots(raw_snapshots):
    if raw_snapshots is None:
        return ()
    if not isinstance(raw_snapshots, list) or len(raw_snapshots) > 100:
        raise ValueError("Invalid snapshots collection")
    cleaned = []
    for item in raw_snapshots:
        if not isinstance(item, dict) or set(item) != {"action_id", "before", "after"}:
            raise ValueError("Invalid snapshot item")
        action_id = item["action_id"]
        if (
            not isinstance(action_id, str)
            or not ACTION_ID_PATTERN.fullmatch(action_id)
            or not isinstance(item["before"], dict)
            or not isinstance(item["after"], dict)
        ):
            raise ValueError("Invalid snapshot contents")
        cleaned.append(item)
    return tuple(cleaned)


@dataclass(frozen=True)
class VerifiedChatPlan:
    plan_id: UUID
    project_id: UUID
    version: int
    digest: str
    actions: tuple[dict, ...]
    snapshots: tuple[dict, ...]
    source_versions: tuple[dict, ...]
    parent_plan_id: UUID | None
    created_at: datetime
    expires_at: datetime

    def snapshot_after(self, action_id: str) -> dict | None:
        """Return changed-field `after` mapping from plan snapshots when available."""
        for item in self.snapshots:
            if item.get("action_id") == action_id:
                after = item.get("after")
                return after if isinstance(after, dict) else None
        return None


def verified_chat_plan_from_data(data):
    """Parse and structurally validate a PublicChatPlan payload from AI Service."""
    try:
        if (
            not isinstance(data, dict)
            or not REQUIRED_PLAN_FIELDS <= set(data) <= PUBLIC_PLAN_FIELDS
        ):
            raise ValueError("Unexpected verified chat plan keys")
        plan_id = UUID(str(data["plan_id"]))
        project_id = UUID(str(data["project_id"]))
        version = data["version"]
        digest = data["digest"]
        if (
            type(version) is not int
            or version < 1
            or not isinstance(digest, str)
            or not DIGEST_PATTERN.fullmatch(digest)
        ):
            raise ValueError("Invalid plan version or digest")
        raw_parent = data.get("parent_plan_id")
        parent_plan_id = UUID(str(raw_parent)) if raw_parent is not None else None
        created_at = _parse_aware_datetime(data["created_at"], "created_at")
        expires_at = _parse_aware_datetime(data["expires_at"], "expires_at")
        if expires_at <= created_at:
            raise ValueError("Plan expires_at must follow created_at")
        actions = _validate_actions(data["actions"])
        snapshots = _validate_snapshots(data.get("snapshots"))
        source_versions = _validate_source_versions(data.get("source_versions"))
        return VerifiedChatPlan(
            plan_id=plan_id,
            project_id=project_id,
            version=version,
            digest=digest,
            actions=actions,
            snapshots=snapshots,
            source_versions=source_versions,
            parent_plan_id=parent_plan_id,
            created_at=created_at,
            expires_at=expires_at,
        )
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        raise _ai_unavailable(type(exc).__name__) from None


class UnavailableChatPlans:
    """Fail-closed adapter used when AI verification is disabled."""

    def verify(self, *, project_id, plan_id, version, digest, bearer=None, trace_id=None):
        raise CoreAPIError(
            "AI_DEPENDENCY_UNAVAILABLE",
            "Dịch vụ trí tuệ nhân tạo hiện không khả dụng.",
            status_code=503,
        )


class RemoteChatPlans:
    """HTTP boundary for verifying AI chat plans via AI Service internal contract."""

    accepts_bearer = True

    def verify(self, *, project_id, plan_id, version, digest, bearer=None, trace_id=None):
        project_uuid = UUID(str(project_id))
        plan_uuid = UUID(str(plan_id))
        if (
            type(version) is not int
            or version < 1
            or not isinstance(digest, str)
            or not DIGEST_PATTERN.fullmatch(digest)
        ):
            raise CoreAPIError(
                "VALIDATION_ERROR",
                "Thông tin xác minh kế hoạch không hợp lệ.",
                status_code=422,
            )

        base = getattr(settings, "AI_INTERNAL_BASE_URL", "")
        raw_key = getattr(settings, "AI_WORK_SERVICE_KEY", "")
        token = self._clean_bearer(bearer)

        try:
            url = urlparse(base)
            if (
                url.scheme not in {"http", "https"}
                or not url.hostname
                or url.path not in {"", "/"}
                or url.username
                or url.password
                or url.query
                or url.fragment
                or any(char.isspace() for char in base)
                or not valid_service_keys([raw_key])
                or connection.in_atomic_block
            ):
                raise ValueError("Invalid AI adapter configuration or transaction state")
            _ = url.port
            headers = {
                "X-Service-Key": raw_key,
                "Authorization": "Bearer " + token,
                "Accept": "application/json",
            }
            if isinstance(trace_id, str) and trace_id.strip():
                headers["X-Trace-Id"] = trace_id.strip()[:100]
            path = f"/api/ai/v1/internal/chat/plans/{quote(str(plan_uuid), safe='')}/verify"
            with requests.request(
                "POST",
                base.rstrip("/") + path,
                headers=headers,
                json={"version": version, "digest": digest},
                timeout=getattr(settings, "BACKEND_HTTP_TIMEOUT", (2, 5)),
                allow_redirects=False,
                stream=True,
            ) as reply:
                if reply.status_code != 200:
                    self._raise_http_error(reply)
                raw = bytearray()
                for chunk in reply.iter_content(4096):
                    raw.extend(chunk)
                    if len(raw) > MAX_VERIFY_RESPONSE_BYTES:
                        raise ValueError("Response exceeds maximum contract size")
                payload = json.loads(raw)
        except CoreAPIError:
            raise
        except (
            requests.RequestException,
            ValueError,
            TypeError,
            AttributeError,
            KeyError,
            RecursionError,
        ) as exc:
            raise _ai_unavailable(type(exc).__name__) from None

        proof = verified_chat_plan_from_data(payload)
        if (
            proof.plan_id != plan_uuid
            or proof.project_id != project_uuid
            or proof.version != version
            or proof.digest != digest
        ):
            raise _ai_unavailable("Verified chat plan binding mismatch")
        if proof.expires_at <= timezone.now():
            raise CoreAPIError(
                "PLAN_EXPIRED",
                "Kế hoạch đã hết hạn. Vui lòng tạo lại đề xuất mới.",
                status_code=409,
            )
        return proof

    @staticmethod
    def _clean_bearer(bearer):
        if not isinstance(bearer, str) or not bearer.strip():
            raise CoreAPIError(
                "AUTHENTICATION_REQUIRED",
                "Phiên đăng nhập không còn hợp lệ. Vui lòng đăng nhập lại.",
                status_code=401,
            )
        parts = bearer.strip().split()
        if len(parts) == 2 and parts[0].lower() == "bearer":
            token = parts[1]
        elif len(parts) == 1 and parts[0].lower() != "bearer":
            token = parts[0]
        else:
            raise _ai_unavailable("Invalid actor bearer")
        if (
            not token
            or not token.isascii()
            or len(token) > 8192
            or any(ord(char) < 33 or ord(char) > 126 for char in token)
        ):
            raise _ai_unavailable("Invalid actor bearer")
        return token

    @staticmethod
    def _read_remote_error_codes(reply):
        """Read bounded machine metadata; never expose upstream message/details."""
        try:
            raw = bytearray()
            for chunk in reply.iter_content(2048):
                raw.extend(chunk)
                if len(raw) > MAX_ERROR_RESPONSE_BYTES:
                    return None, {}
            body = json.loads(raw) if raw else {}
            error = body.get("error") if isinstance(body, dict) else None
            if not isinstance(error, dict):
                return None, {}
            code = error.get("code") if isinstance(error.get("code"), str) else None
            details = error.get("details")
            reason = error.get("reason")
            if reason is None and isinstance(details, dict):
                reason = details.get("reason")
            metadata = {}
            if isinstance(reason, str) and re.fullmatch(r"[A-Z][A-Z0-9_]{0,63}", reason):
                metadata["reason"] = reason
            if type(error.get("retryable")) is bool:
                metadata["retryable"] = error["retryable"]
            request_id = error.get("request_id")
            if isinstance(request_id, str) and re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", request_id):
                metadata["request_id"] = request_id
            retry_after = getattr(reply, "headers", {}).get("Retry-After")
            if (
                metadata.get("retryable") is True
                and isinstance(retry_after, str)
                and re.fullmatch(r"[0-9]{1,10}", retry_after)
                and 0 < int(retry_after) <= 2_147_483_647
            ):
                metadata["retry_after"] = int(retry_after)
            return code, metadata
        except (requests.RequestException, ValueError, TypeError, AttributeError, RecursionError):
            return None, {}

    @classmethod
    def _raise_http_error(cls, reply):
        status = reply.status_code
        remote_code, metadata = cls._read_remote_error_codes(reply)
        remote_reason = metadata.get("reason")
        if remote_code == "RATE_LIMITED" and remote_reason == "BUDGET_EXCEEDED":
            remote_code = "BUDGET_EXCEEDED"
        if remote_code == "CONTEXT_STALE" or (
            remote_reason == "CONTEXT_STALE"
            and remote_code in {None, "PROVIDER_UNAVAILABLE", "CONTEXT_UNAVAILABLE"}
        ):
            remote_code = "VERSION_CONFLICT"
        mapping = {
            "BUDGET_EXCEEDED": (
                422,
                "BUDGET_EXCEEDED",
                "Kế hoạch vượt giới hạn kiểm tra. Vui lòng chia thành kế hoạch nhỏ hơn.",
            ),
            "VERSION_CONFLICT": (
                409,
                "VERSION_CONFLICT",
                "Dữ liệu dự án đã thay đổi so với lúc lập kế hoạch. "
                "Vui lòng làm mới và tạo lại đề xuất.",
            ),
            "CONTEXT_TOO_LARGE": (
                422,
                "CONTEXT_TOO_LARGE",
                "Dữ liệu cần kiểm tra quá lớn. Vui lòng thu gọn phạm vi kế hoạch.",
            ),
            "CONTEXT_INVALID": (
                502,
                "CONTEXT_INVALID",
                "Chưa xác minh được dữ liệu dự án. Vui lòng tải lại dự án và kiểm tra kế hoạch.",
            ),
            "CONTEXT_UNAVAILABLE": (
                503,
                "CONTEXT_UNAVAILABLE",
                "Chưa lấy được dữ liệu dự án để kiểm tra kế hoạch. Vui lòng kiểm tra lại sau.",
            ),
            "AUTH_UNAVAILABLE": (
                503,
                "AUTH_UNAVAILABLE",
                "Chưa xác minh được phiên đăng nhập. Vui lòng kiểm tra lại sau.",
            ),
            "PLAN_INVALID": (
                422,
                "PLAN_INVALID",
                "Kế hoạch chưa hợp lệ. Vui lòng điều chỉnh hoặc tạo lại đề xuất.",
            ),
            "WORKFLOW_TIMEOUT": (
                504,
                "WORKFLOW_TIMEOUT",
                "Quá trình kiểm tra kế hoạch đã vượt thời gian cho phép. "
                "Vui lòng kiểm tra lại sau.",
            ),
            "SERVICE_AUTHENTICATION_FAILED": (
                503,
                "AI_DEPENDENCY_UNAVAILABLE",
                "Chưa thể kiểm tra kế hoạch lúc này. Vui lòng liên hệ hỗ trợ nếu lỗi tiếp diễn.",
            ),
            "PLAN_EXPIRED": (
                409,
                "PLAN_EXPIRED",
                "Kế hoạch đã hết hạn. Vui lòng tạo lại đề xuất mới.",
            ),
            "PLAN_MISMATCH": (
                409,
                "PLAN_MISMATCH",
                "Thông tin hoặc phiên bản kế hoạch không khớp với bản đã xác nhận.",
            ),
            "PLAN_NOT_FOUND": (404, "PLAN_NOT_FOUND", "Không tìm thấy kế hoạch được yêu cầu."),
        }
        if remote_code in {
            "SERVICE_AUTHENTICATION_FAILED",
            "BUDGET_EXCEEDED",
            "CONTEXT_TOO_LARGE",
        }:
            metadata["retryable"] = False
            metadata.pop("retry_after", None)
        if remote_code in mapping:
            public_status, code, message = mapping[remote_code]
        elif remote_code in {"INVALID_INPUT", "VALIDATION_ERROR"} and status == 422:
            public_status, code, message = (
                422,
                "VALIDATION_ERROR",
                ("Thông tin xác minh kế hoạch không hợp lệ. Vui lòng kiểm tra lại kế hoạch."),
            )
        elif status == 410:
            public_status, code, message = mapping["PLAN_EXPIRED"]
        elif status == 401:
            public_status, code, message = (
                401,
                "AUTHENTICATION_REQUIRED",
                ("Phiên đăng nhập không còn hợp lệ. Vui lòng đăng nhập lại."),
            )
        elif status == 403:
            public_status, code, message = (
                403,
                "INSUFFICIENT_PERMISSION",
                ("Bạn không có quyền xác minh hoặc áp dụng kế hoạch này."),
            )
        else:
            public_status, code, message = (
                503,
                "AI_DEPENDENCY_UNAVAILABLE",
                ("Chưa thể kiểm tra kế hoạch lúc này. Vui lòng kiểm tra lại sau."),
            )
        raise CoreAPIError(code, message, status_code=public_status, **metadata)


def ai_chat_client():
    return import_string(
        getattr(settings, "AI_CHAT_PLAN_ADAPTER", "infrastructure.ai.UnavailableChatPlans")
    )()
