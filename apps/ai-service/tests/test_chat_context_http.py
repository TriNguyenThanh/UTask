"""HTTP transport evidence with deterministic Work responses, without live services."""

import asyncio
import json
from datetime import UTC, datetime, timedelta
from uuid import UUID

import httpx
import pytest
from pydantic import ValidationError

from config import Settings
from context.chat_tools import ChatContextToolPool
from errors import ServiceError
from infrastructure.chat_context_fixtures import CHAT_FIXTURE_PATH, MockChatContextAdapter
from infrastructure.chat_context_http import HttpChatContextAdapter
from models.security import Principal

PROJECT = UUID("11111111-1111-4111-8111-111111111111")
TASK = "22222222-2222-4222-8222-222222222222"
SPRINT = "33333333-3333-4333-8333-333333333333"
ACTOR = "00000000-0000-4000-8000-000000000001"
KEY = "k" * 40
PRINCIPAL = Principal(ACTOR, "private-actor-bearer")


def settings(**kwargs):
    return Settings(_env_file=None, environment="test", work_service_key=KEY, **kwargs)


async def document(domain="task", **parameters):
    mock = MockChatContextAdapter(settings(mock_test=True), fixture_path=CHAT_FIXTURE_PATH)
    result = (await mock.fetch(domain, PRINCIPAL, PROJECT, **parameters)).model_dump(mode="json")
    if domain in {"task", "tasks"}:
        rows = [result["data"]] if domain == "task" else result["data"]["items"]
        for row in rows:
            row["deadline"] = row.pop("due_date")
            row["estimate_points"] = row.pop("story_points")
    return result


def decision():
    return {
        "success": True,
        "data": {
            "target_type": "project",
            "target_id": str(PROJECT),
            "action": "ai.analyze",
            "allowed": True,
        },
    }


@pytest.mark.parametrize(
    "domain,parameters",
    [
        ("project", {}),
        ("task", {"task_id": TASK}),
        ("tasks", {"page_size": 2}),
        ("team", {}),
        ("progress", {}),
        ("sprints", {}),
        ("sprint", {"sprint_id": SPRINT}),
        ("comments", {"task_id": TASK}),
        ("permissions", {}),
    ],
)
async def test_http_chat_reads_validate_scope_headers_and_domain(domain, parameters):
    payload = await document(domain, **parameters)
    calls = []

    def handler(request):
        calls.append(request)
        assert request.headers["Authorization"] == "Bearer private-actor-bearer"
        assert request.headers["X-Service-Key"] == KEY
        assert request.url.path.startswith(f"/api/v1/internal/ai/targets/project/{PROJECT}/")
        if request.method == "POST":
            assert json.loads(request.content) == {"action": "ai.analyze", "intent": "chat_context"}
            return httpx.Response(200, json=decision())
        return httpx.Response(200, json=payload)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        adapter = HttpChatContextAdapter(settings(), client)
        result = await adapter.fetch(domain, PRINCIPAL, PROJECT, **parameters)
    assert result.data["project_id"] == str(PROJECT)
    assert len(calls) == 2
    if domain == "task":
        assert result.data["due_date"] == payload["data"]["deadline"]
        assert result.data["story_points"] == payload["data"]["estimate_points"]
        assert "description_html" not in result.data


@pytest.mark.parametrize(
    "status,code,retryable",
    [
        (401, "AUTHENTICATION_REQUIRED", False),
        (403, "CONTEXT_UNAVAILABLE", False),
        (404, "TARGET_ACCESS_DENIED", False),
        (429, "CONTEXT_UNAVAILABLE", True),
        (503, "CONTEXT_UNAVAILABLE", True),
        (500, "CONTEXT_UNAVAILABLE", False),
        (502, "CONTEXT_UNAVAILABLE", False),
        (422, "CONTEXT_UNAVAILABLE", False),
        (302, "CONTEXT_UNAVAILABLE", False),
    ],
)
async def test_http_failure_fails_closed_without_fixture(status, code, retryable):
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _: httpx.Response(status))
    ) as client:
        adapter = HttpChatContextAdapter(settings(), client)
        with pytest.raises(ServiceError) as error:
            await adapter.fetch("project", PRINCIPAL, PROJECT)
    assert error.value.code == code
    assert error.value.retryable is retryable


@pytest.mark.parametrize("failure_stage", ["authorize", "context"])
async def test_context_too_large_preserves_actionable_error_without_upstream_message(failure_stage):
    calls = []

    def handler(request):
        calls.append(request.method)
        if request.method == "POST" and failure_stage == "context":
            return httpx.Response(200, json=decision())
        return httpx.Response(
            422,
            json={
                "error": {"code": "CONTEXT_TOO_LARGE", "message": "private upstream diagnostics"}
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        adapter = HttpChatContextAdapter(settings(), client)
        with pytest.raises(ServiceError) as raised:
            await adapter.fetch("project", PRINCIPAL, PROJECT)
    assert raised.value.code == "CONTEXT_TOO_LARGE"
    assert raised.value.status_code == 422
    assert raised.value.retryable is False
    assert raised.value.message == (
        "Dữ liệu đọc quá lớn cho một lượt. Vui lòng thu gọn phạm vi hoặc giảm số mục mỗi trang."
    )
    assert calls == (["POST"] if failure_stage == "authorize" else ["POST", "GET"])


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"not json",
        b"\xff",
        b"[]",
        b"null",
        b'{"error": null}',
        b'{"error": []}',
        b'{"error": "CONTEXT_TOO_LARGE"}',
        b'{"error": {"code": "OTHER_ERROR"}}',
        b"[" * 2000,
        b'{"error":{"code":"CONTEXT_TOO_LARGE"},"padding":"' + b"x" * 16384 + b'"}',
    ],
)
async def test_unrecognized_422_body_remains_non_retryable_context_unavailable(content):
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _: httpx.Response(422, content=content))
    ) as client:
        adapter = HttpChatContextAdapter(settings(), client)
        with pytest.raises(ServiceError) as raised:
            await adapter.fetch("project", PRINCIPAL, PROJECT)
    assert raised.value.code == "CONTEXT_UNAVAILABLE"
    assert raised.value.retryable is False


@pytest.mark.parametrize("max_bytes", [1024, 65536])
async def test_422_stream_stops_at_context_or_error_body_limit(max_bytes):
    limit = min(max_bytes, 16384)
    consumed = []
    closed = []

    class ErrorStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            for chunk in (b" " * limit, b" ", b'{"error":{"code":"CONTEXT_TOO_LARGE"}}'):
                consumed.append(chunk)
                yield chunk

        async def aclose(self):
            closed.append(True)

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _: httpx.Response(422, stream=ErrorStream()))
    ) as client:
        adapter = HttpChatContextAdapter(settings(max_context_bytes=max_bytes), client)
        with pytest.raises(ServiceError) as raised:
            await adapter.fetch("project", PRINCIPAL, PROJECT)
    assert raised.value.code == "CONTEXT_UNAVAILABLE"
    assert raised.value.retryable is False
    assert len(consumed) == 2
    assert closed == [True]


async def test_422_body_read_failure_remains_non_retryable_context_unavailable():
    class ErrorStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b'{"error":'
            raise httpx.ReadError("private upstream diagnostics")

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _: httpx.Response(422, stream=ErrorStream()))
    ) as client:
        adapter = HttpChatContextAdapter(settings(), client)
        with pytest.raises(ServiceError) as raised:
            await adapter.fetch("project", PRINCIPAL, PROJECT)
    assert raised.value.code == "CONTEXT_UNAVAILABLE"
    assert raised.value.retryable is False


@pytest.mark.parametrize("cancel", [False, True])
async def test_422_body_timeout_is_not_retryable_and_external_cancellation_propagates(cancel):
    reading = asyncio.Event()

    class SlowErrorStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            reading.set()
            await asyncio.sleep(10)
            yield b'{"error":{"code":"CONTEXT_TOO_LARGE"}}'

    def handler(request):
        if request.method == "POST":
            return httpx.Response(200, json=decision())
        return httpx.Response(422, stream=SlowErrorStream())

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        adapter = HttpChatContextAdapter(
            settings(http_timeout_seconds=1 if cancel else 0.01), client
        )
        pool = ChatContextToolPool(adapter, PRINCIPAL, PROJECT, max_calls=1)
        task = asyncio.create_task(pool.get_project_context())
        await asyncio.wait_for(reading.wait(), timeout=1)
        if cancel:
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert task.cancelled()
        else:
            with pytest.raises(ServiceError) as raised:
                await task
            assert raised.value.code == "CONTEXT_UNAVAILABLE"
            assert raised.value.retryable is False
    assert pool.documents == {}


@pytest.mark.parametrize("fault", ["scope", "version", "secret", "oversize", "stale", "partial"])
async def test_malformed_or_unusable_context_is_rejected(fault):
    payload = await document("task", task_id=TASK)
    if fault == "scope":
        payload["data"]["project_id"] = TASK
    elif fault == "version":
        payload["data"]["version"] = True
    elif fault == "secret":
        payload["unexpected"] = "credential"
    elif fault == "oversize":
        payload["data"]["description"] = "x" * 70000
    elif fault == "stale":
        payload["as_of"] = (datetime.now(UTC) - timedelta(seconds=400)).isoformat()
    elif fault == "partial":
        payload.update(status="partial", warning=None)

    def handler(request):
        return httpx.Response(200, json=decision() if request.method == "POST" else payload)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        adapter = HttpChatContextAdapter(settings(), client)
        with pytest.raises(ServiceError) as error:
            await adapter.fetch("task", PRINCIPAL, PROJECT, task_id=TASK)
    assert error.value.code == {"stale": "CONTEXT_STALE", "oversize": "CONTEXT_TOO_LARGE"}.get(
        fault, "CONTEXT_INVALID"
    )


@pytest.mark.parametrize(
    "domain,query",
    [
        ("tasks", {"page_size": 51}),
        ("task", {"task_id": TASK, "url": "http://other"}),
        ("github_activity", {}),
    ],
)
async def test_invalid_tool_parameters_never_issue_http(domain, query):
    def handler(_):
        pytest.fail("Invalid parameters must be rejected before HTTP")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        adapter = HttpChatContextAdapter(settings(), client)
        with pytest.raises(ServiceError):
            await adapter.fetch(domain, PRINCIPAL, PROJECT, **query)


async def test_timeout_is_retryable_and_no_redirect_or_fallback():
    def handler(request):
        raise httpx.ReadTimeout("timeout", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        adapter = HttpChatContextAdapter(settings(), client)
        with pytest.raises(ServiceError) as error:
            await adapter.fetch("project", PRINCIPAL, PROJECT)
    assert error.value.code == "CONTEXT_UNAVAILABLE"
    assert error.value.retryable


def test_real_chat_configuration_requires_valid_service_auth():
    assert settings().work_service_key is not None
    with pytest.raises(ValidationError):
        Settings(_env_file=None, work_service_key=None)
    assert settings(github_context_enabled=True).github_context_enabled


@pytest.mark.parametrize("fault", ["has_more", "complete", "page", "nested_scope"])
async def test_inconsistent_page_metadata_or_nested_scope_is_rejected(fault):
    payload = await document("tasks", page_size=2)
    data = payload["data"]
    if fault == "nested_scope":
        data["items"][0]["project_id"] = TASK
    elif fault == "page":
        data["page"] = 2
    else:
        data[fault] = not data[fault]

    def handler(request):
        return httpx.Response(200, json=decision() if request.method == "POST" else payload)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        adapter = HttpChatContextAdapter(settings(), client)
        with pytest.raises(ServiceError) as error:
            await adapter.fetch("tasks", PRINCIPAL, PROJECT, page_size=2)
    assert error.value.code == "CONTEXT_INVALID"


async def test_closed_sprint_stale_snapshot_is_rejected_before_live_shape_validation():
    payload = {
        "domain": "progress",
        "as_of": datetime.now(UTC).isoformat(),
        "status": "stale",
        "source_version": "2:7",
        "data": {"project_id": str(PROJECT), "sprint_id": SPRINT, "totals": {}},
        "warning": "Dữ liệu lịch sử.",
    }

    def handler(request):
        return httpx.Response(200, json=decision() if request.method == "POST" else payload)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        adapter = HttpChatContextAdapter(settings(), client)
        with pytest.raises(ServiceError) as error:
            await adapter.fetch("progress", PRINCIPAL, PROJECT, sprint_id=SPRINT)
    assert error.value.code == "CONTEXT_STALE"


@pytest.mark.parametrize("mock", [False, True])
async def test_chat_bootstrap_uses_one_selected_gateway_for_execution_and_validation(mock):
    from infrastructure.chat_bootstrap import build_chat_application

    config = settings(mock_test=mock)
    async with httpx.AsyncClient() as client:
        application = build_chat_application(config, object(), client)
        expected = MockChatContextAdapter if mock else HttpChatContextAdapter
        assert isinstance(application.gateway, expected)
        assert application.plans.gateway is application.gateway
        await application.close()


@pytest.mark.parametrize("mock", [False, True])
async def test_chat_executor_only_exposes_github_tool_with_mock_context(mock):
    from infrastructure.chat_execution import ChatRequestExecutor
    from models.chat import ChatAnswer, ChatTurnInput
    from models.chat_context import ChatContextDocument

    observed = []
    prefetched_domains = []
    config = settings(mock_test=mock, github_context_enabled=True)

    class ProjectGateway:
        settings = config

        async def authorize(self, principal, project_id):
            return None

        async def fetch(self, domain, principal, project_id, **parameters):
            return ChatContextDocument(
                domain=domain,
                status="available",
                as_of=datetime.now(UTC),
                data={"id": str(project_id), "project_id": str(project_id)},
            )

    class Runtime:
        settings = config

        async def run(self, payload, pool):
            observed.extend(tool.__name__ for tool in pool.tools())
            prefetched_domains.extend(doc.domain for doc in pool.documents.values())
            return ChatAnswer(kind="answer", message="Đã đọc dữ liệu được phép.")

    payload = ChatTurnInput(project_id=PROJECT, session_id=PROJECT, message="Tóm tắt dự án")
    await ChatRequestExecutor(Runtime(), ProjectGateway()).execute(payload, PRINCIPAL)
    assert ("get_development_context" in observed) is mock
    assert prefetched_domains == ["project"]


async def test_http_tasks_compact_mode_and_team_task_counts():
    team_payload = await document("team")
    tasks_payload = await document("tasks", include_details=False)
    for row in tasks_payload["data"]["items"]:
        row.pop("description", None)
        row.pop("acceptance_criteria", None)
        row.pop("dependencies", None)

    def handler(request):
        if request.method == "POST":
            return httpx.Response(200, json=decision())
        if request.url.path.endswith("/contexts/team"):
            return httpx.Response(200, json=team_payload)
        assert request.url.params.get("include_details") == "false"
        return httpx.Response(200, json=tasks_payload)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        adapter = HttpChatContextAdapter(settings(), client)
        team_doc = await adapter.fetch("team", PRINCIPAL, PROJECT)
        tasks_doc = await adapter.fetch("tasks", PRINCIPAL, PROJECT, include_details=False)

    members = {row["user_id"]: row for row in team_doc.data["members"]}
    assert members["77777777-7777-4777-8777-777777777777"]["assigned_task_count"] == 1
    assert members["99999999-9999-4999-8999-999999999999"]["completed_task_count"] == 2
    assert tasks_doc.data["items"][0]["description"] == ""
    assert tasks_doc.data["items"][0]["dependencies"] == []
