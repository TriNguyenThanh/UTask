"""Unit security tests for attachment upload validation (SEC-03)."""

from __future__ import annotations

import pytest

from apps.collaboration.serializers import PresignInputSerializer

pytestmark = pytest.mark.unit


@pytest.mark.case_id("TC_SEC03_004")
@pytest.mark.parametrize(
    "content_type",
    [
        "image/jpeg",
        "image/png",
        "image/webp",
        "application/pdf",
        "application/zip",
        "text/plain",
        "application/json",
    ],
)
def test_presign_accepts_only_whitelisted_mime_types(content_type: str):
    serializer = PresignInputSerializer(
        data={
            "file_name": "evidence.dat",
            "file_size": 1024,
            "content_type": content_type,
        }
    )
    assert serializer.is_valid(), serializer.errors
    assert serializer.validated_data["content_type"] == content_type


@pytest.mark.case_id("TC_SEC03_005")
@pytest.mark.parametrize(
    "dangerous_mime",
    [
        "text/html",
        "image/svg+xml",
        "application/javascript",
        "application/x-msdownload",
        "application/x-sh",
    ],
)
def test_presign_rejects_dangerous_mime_types(dangerous_mime: str):
    serializer = PresignInputSerializer(
        data={
            "file_name": "payload.bin",
            "file_size": 1024,
            "content_type": dangerous_mime,
        }
    )
    assert not serializer.is_valid()
    assert "content_type" in serializer.errors


@pytest.mark.case_id("TC_SEC03_006")
@pytest.mark.parametrize("valid_size", [1, 26_214_400])
def test_presign_accepts_valid_file_size_boundaries(valid_size: int):
    serializer = PresignInputSerializer(
        data={
            "file_name": "boundary.pdf",
            "file_size": valid_size,
            "content_type": "application/pdf",
        }
    )
    assert serializer.is_valid(), serializer.errors
    assert serializer.validated_data["file_size"] == valid_size


@pytest.mark.case_id("TC_SEC03_007")
@pytest.mark.parametrize("invalid_size", [0, -1, 26_214_401])
def test_presign_rejects_out_of_range_file_sizes(invalid_size: int):
    serializer = PresignInputSerializer(
        data={
            "file_name": "oversized.pdf",
            "file_size": invalid_size,
            "content_type": "application/pdf",
        }
    )
    assert not serializer.is_valid()
    assert "file_size" in serializer.errors


@pytest.mark.case_id("TC_SEC03_008")
@pytest.mark.parametrize(
    ("raw_name", "expected_basename"),
    [
        ("../../etc/passwd", "passwd"),
        (r"..\..\sub\doc.pdf", "doc.pdf"),
    ],
)
def test_presign_sanitizes_path_traversal_prefixes_to_basename(
    raw_name: str, expected_basename: str
):
    serializer = PresignInputSerializer(
        data={
            "file_name": raw_name,
            "file_size": 256,
            "content_type": "application/pdf",
        }
    )
    assert serializer.is_valid(), serializer.errors
    cleaned = serializer.validated_data["file_name"]
    assert cleaned == expected_basename
    assert "/" not in cleaned
    assert "\\" not in cleaned


@pytest.mark.case_id("TC_SEC03_008")
@pytest.mark.parametrize(
    "bad_name",
    [".", "..", "", "../../..", "a\x00b.txt", "a\nb.txt", "a\rb.txt"],
)
def test_presign_rejects_dot_empty_and_control_character_filenames(bad_name: str):
    serializer = PresignInputSerializer(
        data={
            "file_name": bad_name,
            "file_size": 256,
            "content_type": "text/plain",
        }
    )
    assert not serializer.is_valid()
    assert "file_name" in serializer.errors
