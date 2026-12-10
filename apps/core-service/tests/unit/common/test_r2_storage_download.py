"""Unit tests for R2Storage.download Content-Disposition formatting and offline SigV4 URLs."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs, quote, urlparse

import pytest

from infrastructure.storage import R2Storage, _build_content_disposition

pytestmark = pytest.mark.unit

_ATTACHMENT_PREFIX = 'attachment; filename="'
_UTF8_FILENAME_PREFIX = "filename*=UTF-8''"
_OCTET_STREAM = "application/octet-stream"
_SAMPLE_UNICODE_NAME = "Báo cáo đồ án (1).pdf"
_FAKE_R2_CONFIG = ("https://account.r2.cloudflarestorage.com", "test-ak", "test-sk", "utask")


def test_build_content_disposition_preserves_ascii_filename():
    name = "buoi2 (1).pdf"
    assert (
        _build_content_disposition(name)
        == f'{_ATTACHMENT_PREFIX}{name}"; {_UTF8_FILENAME_PREFIX}{quote(name, safe="")}'
    )


def test_build_content_disposition_transliterates_vietnamese_unicode():
    expected_ascii = "Bao cao do an (1).pdf"
    encoded = quote(_SAMPLE_UNICODE_NAME, safe="")
    assert (
        _build_content_disposition(_SAMPLE_UNICODE_NAME)
        == f'{_ATTACHMENT_PREFIX}{expected_ascii}"; {_UTF8_FILENAME_PREFIX}{encoded}'
    )


def test_build_content_disposition_handles_non_latin_stem_with_extension():
    name = "文档.pdf"
    assert (
        _build_content_disposition(name)
        == f'{_ATTACHMENT_PREFIX}download.pdf"; {_UTF8_FILENAME_PREFIX}{quote(name, safe="")}'
    )


def test_build_content_disposition_handles_non_latin_stem_with_dots_only():
    name = "文档..."
    assert (
        _build_content_disposition(name)
        == f'{_ATTACHMENT_PREFIX}download"; {_UTF8_FILENAME_PREFIX}{quote(name, safe="")}'
    )


def test_build_content_disposition_strips_path_segments():
    name = "report.zip"
    assert (
        _build_content_disposition(f"../nested\\{name}")
        == f'{_ATTACHMENT_PREFIX}{name}"; {_UTF8_FILENAME_PREFIX}{quote(name, safe="")}'
    )


def test_build_content_disposition_neutralizes_header_injection():
    payload = 'evil"; filename="x.exe\r\nX-Injected: 1.txt'
    result = _build_content_disposition(payload)

    assert "\r" not in result
    assert "\n" not in result
    assert result.startswith(_ATTACHMENT_PREFIX)
    quoted_section, utf8_section = result.removeprefix(_ATTACHMENT_PREFIX).split('"; ', 1)
    assert utf8_section.startswith(_UTF8_FILENAME_PREFIX)
    for forbidden in ('"', "\\", ";", "/"):
        assert forbidden not in quoted_section


@pytest.mark.parametrize("raw_name", [None, "", "   ", ".", "..", "\x00\r\n\t"])
def test_build_content_disposition_falls_back_to_bare_attachment(raw_name):
    assert _build_content_disposition(raw_name) == "attachment"


def test_r2_storage_download_signs_disposition_and_octet_stream_offline():
    storage = R2Storage()
    attachment = SimpleNamespace(
        storage_key="work/11111111-1111-4111-8111-111111111111/abc123",
        file_name="Báo cáo (1).pdf",
    )
    with patch.object(storage, "_resolve_config", return_value=_FAKE_R2_CONFIG):
        signed_url = storage.download(attachment)

    parsed = urlparse(signed_url)
    query = parse_qs(parsed.query)

    assert parsed.scheme == "https"
    assert parsed.netloc == "account.r2.cloudflarestorage.com"
    assert query["response-content-type"] == [_OCTET_STREAM]
    assert query["response-content-disposition"] == [
        _build_content_disposition(attachment.file_name)
    ]
    assert query["X-Amz-Expires"] == ["300"]
    assert "X-Amz-Algorithm" in query
    assert "X-Amz-Signature" in query


def test_r2_storage_download_without_file_name_signs_bare_attachment():
    storage = R2Storage()
    attachment = SimpleNamespace(storage_key="work/proj/abc")
    with patch.object(storage, "_resolve_config", return_value=_FAKE_R2_CONFIG):
        signed_url = storage.download(attachment)

    query = parse_qs(urlparse(signed_url).query)
    assert query["response-content-type"] == [_OCTET_STREAM]
    assert query["response-content-disposition"] == ["attachment"]
