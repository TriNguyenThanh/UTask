"""Unit tests for infrastructure.ai RemoteChatPlans verification boundary."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest
import requests
from django.test import override_settings

from common.errors import CoreAPIError
from infrastructure.ai import RemoteChatPlans, UnavailableChatPlans, ai_chat_client

VALID_KEY = "test-ai-work-service-key-32-characters-minimum"
DIGEST = "b" * 64


class FakeReply:
    def __init__(self, status_code: int, body: dict | bytes):
        self.status_code = status_code
        self._raw = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def iter_content(self, chunk_size: int = 4096):
        for offset in range(0, len(self._raw), chunk_size):
            yield self._raw[offset : offset + chunk_size]


def _valid_plan_payload(project_id, plan_id, *, version=1, digest=DIGEST, expires_delta=30):
    now = datetime.now(UTC)
    return {
        "plan_id": str(plan_id),
        "project_id": str(project_id),
        "version": version,
        "digest": digest,
        "actions": [
            {
                "action_id": "t1",
                "type": "create_task",
                "fields": {"title": "Việc mới"},
            }
        ],
        "snapshots": [],
        "source_versions": [{"domain": "project", "id": str(project_id), "version": 1}],
        "parent_plan_id": None,
        "created_at": now.isoformat(),
        "expires_at": (now + timedelta(minutes=expires_delta)).isoformat(),
    }


def test_unavailable_adapter_fails_closed():
    with override_settings(AI_CHAT_PLAN_ADAPTER="infrastructure.ai.UnavailableChatPlans"):
        adapter = ai_chat_client()
        assert isinstance(adapter, UnavailableChatPlans)
        with pytest.raises(CoreAPIError) as exc:
            adapter.verify(project_id=uuid4(), plan_id=uuid4(), version=1, digest=DIGEST)
        assert exc.value.status_code == 503
        assert exc.value.code == "AI_DEPENDENCY_UNAVAILABLE"


@override_settings(
    AI_INTERNAL_BASE_URL="http://ai-service:8000",
    AI_WORK_SERVICE_KEY=VALID_KEY,
    BACKEND_HTTP_TIMEOUT=(1, 2),
)
def test_remote_chat_plans_sends_service_key_and_bearer_and_validates_response():
    project_id, plan_id = uuid4(), uuid4()
    payload = _valid_plan_payload(project_id, plan_id)
    captured = {}

    def fake_request(method, url, **kwargs):
        captured["method"] = method
        captured["url"] = url
        captured.update(kwargs)
        return FakeReply(200, payload)

    with patch("infrastructure.ai.requests.request", side_effect=fake_request):
        proof = RemoteChatPlans().verify(
            project_id=project_id,
            plan_id=plan_id,
            version=1,
            digest=DIGEST,
            bearer="Bearer actor.jwt.token",
            trace_id="trace-123",
        )

    assert captured["method"] == "POST"
    assert (
        captured["url"] == f"http://ai-service:8000/api/ai/v1/internal/chat/plans/{plan_id}/verify"
    )
    assert captured["headers"]["X-Service-Key"] == VALID_KEY
    assert captured["headers"]["Authorization"] == "Bearer actor.jwt.token"
    assert captured["headers"]["X-Trace-Id"] == "trace-123"
    assert captured["json"] == {"version": 1, "digest": DIGEST}
    assert captured["allow_redirects"] is False
    assert proof.plan_id == plan_id
    assert proof.project_id == project_id
    assert len(proof.actions) == 1


@pytest.mark.parametrize(
    ("status", "body", "expected_status", "expected_code"),
    [
        (401, {"error": {"code": "AUTHENTICATION_REQUIRED"}}, 401, "AUTHENTICATION_REQUIRED"),
        (403, {"error": {"code": "TARGET_ACCESS_DENIED"}}, 403, "INSUFFICIENT_PERMISSION"),
        (404, {"error": {"code": "PLAN_NOT_FOUND"}}, 404, "PLAN_NOT_FOUND"),
        (409, {"error": {"code": "PLAN_EXPIRED"}}, 409, "PLAN_EXPIRED"),
        (410, {"error": {"code": "PLAN_EXPIRED"}}, 409, "PLAN_EXPIRED"),
        (409, {"error": {"code": "PLAN_MISMATCH"}}, 409, "PLAN_MISMATCH"),
        (409, {"error": {"code": "VERSION_CONFLICT"}}, 409, "VERSION_CONFLICT"),
        (409, {"error": {"code": "CONTEXT_STALE"}}, 409, "VERSION_CONFLICT"),
        (
            422,
            {"error": {"code": "BUDGET_EXCEEDED", "message": "private upstream diagnostics"}},
            422,
            "BUDGET_EXCEEDED",
        ),
        (429, {"error": {"code": "BUDGET_EXCEEDED"}}, 422, "BUDGET_EXCEEDED"),
        (
            429,
            {"error": {"code": "RATE_LIMITED", "details": {"reason": "BUDGET_EXCEEDED"}}},
            422,
            "BUDGET_EXCEEDED",
        ),
        (
            502,
            {"error": {"code": "PROVIDER_UNAVAILABLE", "details": {"reason": "CONTEXT_STALE"}}},
            409,
            "VERSION_CONFLICT",
        ),
        (503, {"error": {"code": "PROVIDER_UNAVAILABLE"}}, 503, "AI_DEPENDENCY_UNAVAILABLE"),
    ],
)
@override_settings(AI_INTERNAL_BASE_URL="http://ai-service:8000", AI_WORK_SERVICE_KEY=VALID_KEY)
def test_remote_chat_plans_maps_http_errors_without_leaking_raw_upstream(
    status, body, expected_status, expected_code
):
    with patch("infrastructure.ai.requests.request", return_value=FakeReply(status, body)):
        with pytest.raises(CoreAPIError) as exc:
            RemoteChatPlans().verify(
                project_id=uuid4(),
                plan_id=uuid4(),
                version=1,
                digest=DIGEST,
                bearer="Bearer tok",
            )
    assert exc.value.status_code == expected_status
    assert exc.value.code == expected_code
    if expected_code == "BUDGET_EXCEEDED":
        assert exc.value.public_message == (
            "Kế hoạch vượt giới hạn kiểm tra. Vui lòng chia thành kế hoạch nhỏ hơn."
        )


@override_settings(AI_INTERNAL_BASE_URL="http://ai-service:8000", AI_WORK_SERVICE_KEY="")
def test_remote_chat_plans_requires_valid_service_key_and_rejects_atomic_block():
    with pytest.raises(CoreAPIError) as exc:
        RemoteChatPlans().verify(
            project_id=uuid4(),
            plan_id=uuid4(),
            version=1,
            digest=DIGEST,
            bearer="Bearer tok",
        )
    assert exc.value.status_code == 503

    with override_settings(AI_WORK_SERVICE_KEY=VALID_KEY):
        with patch("infrastructure.ai.connection", SimpleNamespace(in_atomic_block=True)):
            with pytest.raises(CoreAPIError) as in_tx:
                RemoteChatPlans().verify(
                    project_id=uuid4(),
                    plan_id=uuid4(),
                    version=1,
                    digest=DIGEST,
                    bearer="Bearer tok",
                )
            assert in_tx.value.status_code == 503


@override_settings(AI_INTERNAL_BASE_URL="http://ai-service:8000", AI_WORK_SERVICE_KEY=VALID_KEY)
def test_remote_chat_plans_rejects_mismatched_binding_and_timeouts():
    project_id, plan_id = uuid4(), uuid4()
    other_project_payload = _valid_plan_payload(uuid4(), plan_id)
    with patch(
        "infrastructure.ai.requests.request", return_value=FakeReply(200, other_project_payload)
    ):
        with pytest.raises(CoreAPIError) as exc:
            RemoteChatPlans().verify(
                project_id=project_id,
                plan_id=plan_id,
                version=1,
                digest=DIGEST,
                bearer="Bearer tok",
            )
        assert exc.value.status_code == 503

    with patch("infrastructure.ai.requests.request", side_effect=requests.Timeout("timed out")):
        with pytest.raises(CoreAPIError) as timeout_exc:
            RemoteChatPlans().verify(
                project_id=project_id,
                plan_id=plan_id,
                version=1,
                digest=DIGEST,
                bearer="Bearer tok",
            )
        assert timeout_exc.value.status_code == 503
