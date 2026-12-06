"""Unit evidence for bounded chat reads, without real owner API or LLM calls."""

import asyncio
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from config import Settings
from context.chat_tools import ChatContextToolPool
from errors import ServiceError
from infrastructure.chat_context_fixtures import CHAT_FIXTURE_PATH, MockChatContextAdapter
from models.chat_context import ChatContextDocument
from models.security import Principal

PROJECT = UUID("11111111-1111-4111-8111-111111111111")
TASK = "22222222-2222-4222-8222-222222222222"
SPRINT = "33333333-3333-4333-8333-333333333333"
ACTOR = "00000000-0000-4000-8000-000000000001"


@pytest.fixture
def chat_adapter():
    return MockChatContextAdapter(
        Settings(mock_test=True, environment="test"), fixture_path=CHAT_FIXTURE_PATH
    )


@pytest.fixture
def chat_principal():
    return Principal(ACTOR, "credential-never-exported")


@pytest.fixture
def chat_pool(chat_adapter, chat_principal):
    return ChatContextToolPool(chat_adapter, chat_principal, PROJECT, max_calls=30)


async def test_domain_reads_return_coherent_source_evidence(chat_pool):
    project = await chat_pool.get_project_context()
    task = await chat_pool.get_task_context(TASK)
    team = await chat_pool.get_team_context()
    sprint = await chat_pool.get_sprint_context(SPRINT)
    progress = await chat_pool.get_progress_context()
    comments = await chat_pool.get_comments_context(TASK)
    permissions = await chat_pool.get_action_permissions()
    tasks = await chat_pool.search_tasks()
    sprints = await chat_pool.list_sprints()
    documents = [project, task, team, sprint, progress, comments, permissions, tasks, sprints]
    assert all(doc["data"]["project_id"] == str(PROJECT) for doc in documents)
    assert all(
        datetime.fromisoformat(doc["as_of"]) >= datetime.now(UTC) - timedelta(seconds=1)
        for doc in documents
    )
    assert all(doc["source_version"] == "mock.chat.v1" for doc in documents)
    assert task["data"]["version"] == 3
    states = {row["id"]: row for row in project["data"]["workflow_states"]}
    assert states[task["data"]["state_id"]]["group"] == task["data"]["status"] == "STARTED"
    assert task["data"]["id"] in sprint["data"]["task_ids"]
    assert set(task["data"]["assignee_ids"]) <= {m["user_id"] for m in team["data"]["members"]}
    assert team["data"]["capacity_unit"] == "hours/week"
    assert team["data"]["workload_unit"] == "points"
    assert progress["data"]["completed_tasks"] == 2
    assert progress["data"]["total_tasks"] == len(tasks["data"]["items"]) == 4
    assert permissions["data"]["actions"]["create_task"] is True
    assert "credential-never-exported" not in str(documents)


async def test_pagination_preserves_incomplete_scope_and_all_results(chat_pool):
    first = (await chat_pool.search_tasks(page_size=2))["data"]
    second = (await chat_pool.search_tasks(page=2, page_size=2))["data"]
    empty = (await chat_pool.search_tasks(page=3, page_size=2))["data"]
    assert first["total"] == second["total"] == 4
    assert first["has_more"]
    assert not first["complete"]
    assert not second["has_more"]
    assert not second["complete"]
    assert len({row["id"] for row in first["items"] + second["items"]}) == 4
    assert empty["items"] == []
    assert empty["complete"] is False
    assert (await chat_pool.get_comments_context(TASK, page_size=1))["data"]["has_more"]
    assert (await chat_pool.list_sprints())["data"]["complete"]


async def test_search_filters_and_sprint_progress_use_actual_work_fields(chat_pool):
    result = await chat_pool.search_tasks(
        search="UTASK-1",
        assignee_id="77777777-7777-4777-8777-777777777777",
        sprint_id=SPRINT,
        priority="HIGH",
        due_date_from="2026-12-09",
        due_date_to="2026-12-10",
        is_blocked=False,
    )
    assert [row["id"] for row in result["data"]["items"]] == [TASK]
    blocked = await chat_pool.search_tasks(is_blocked=True)
    assert blocked["data"]["items"][0]["is_blocked"] is True
    progress = await chat_pool.get_progress_context(SPRINT)
    assert progress["data"]["total_tasks"] == 3
    assert progress["data"]["completed_tasks"] == 1


@pytest.mark.parametrize(
    "parameters",
    [
        {"page_size": 51},
        {"page": 0},
        {"page": True},
        {"priority": "high"},
        {"search": "a" * 201},
        {"state_id": "not-a-uuid"},
        {"due_date_from": "yesterday"},
        {"due_date_from": "2026-12-10", "due_date_to": "2026-12-01"},
    ],
)
async def test_search_rejects_unbounded_or_invalid_filters(chat_pool, parameters):
    with pytest.raises(ServiceError) as raised:
        await chat_pool.search_tasks(**parameters)
    assert raised.value.code == "CONTEXT_INVALID"


@pytest.mark.parametrize(
    "domain,parameters",
    [
        ("task", {"task_id": str(uuid4())}),
        ("sprint", {"sprint_id": str(uuid4())}),
        ("comments", {"task_id": str(uuid4())}),
        ("progress", {"sprint_id": str(uuid4())}),
        ("tasks", {"assignee_id": str(uuid4())}),
        ("tasks", {"state_id": str(uuid4())}),
        ("tasks", {"sprint_id": str(uuid4())}),
    ],
)
async def test_foreign_entity_ids_cannot_cross_project(
    chat_adapter, chat_principal, domain, parameters
):
    with pytest.raises(ServiceError) as raised:
        await chat_adapter.fetch(domain, chat_principal, PROJECT, **parameters)
    assert raised.value.code == "TARGET_ACCESS_DENIED"


async def test_wrong_project_or_actor_is_denied(chat_adapter, chat_principal):
    for principal, project in [(chat_principal, uuid4()), (Principal(str(uuid4()), "x"), PROJECT)]:
        with pytest.raises(ServiceError) as raised:
            await chat_adapter.fetch("project", principal, project)
        assert raised.value.status_code == 403


async def test_each_fetch_reauthorizes_despite_cached_document(chat_pool, chat_adapter):
    chat_adapter.authorize = AsyncMock(wraps=chat_adapter.authorize)
    await chat_pool.get_project_context()
    chat_adapter.dataset["members"][0]["status"] = "REMOVED"
    with pytest.raises(ServiceError) as raised:
        await chat_pool.get_project_context()
    assert raised.value.code == "TARGET_ACCESS_DENIED"
    assert chat_adapter.authorize.await_count >= 3
    assert chat_pool.calls == 2


async def test_permissions_are_actor_specific_and_never_expand_writes(chat_adapter):
    member = Principal("77777777-7777-4777-8777-777777777777", "member")
    doc = await chat_adapter.fetch("permissions", member, PROJECT)
    assert doc.data["actions"]["create_task"] is False
    assert doc.data["allowed_actions"] == ["add_comment"]
    assert "delete_task" not in doc.data["actions"]


async def test_call_and_cumulative_byte_budgets_are_enforced(chat_adapter, chat_principal):
    pool = ChatContextToolPool(chat_adapter, chat_principal, PROJECT, max_calls=1)
    await pool.get_project_context()
    with pytest.raises(ServiceError) as raised:
        await pool.get_team_context()
    assert raised.value.code == "BUDGET_EXCEEDED"
    assert pool.calls == 1
    pool = ChatContextToolPool(chat_adapter, chat_principal, PROJECT, max_calls=3)
    project = await pool.get_project_context()
    chat_adapter.settings.max_context_bytes = len(str(project).encode()) + 20
    with pytest.raises(ServiceError) as raised:
        await pool.get_project_context()
    assert raised.value.code == "BUDGET_EXCEEDED"


async def test_stale_and_future_context_timestamps_are_rejected(chat_adapter, chat_pool):
    chat_adapter._now = lambda: datetime.now(UTC) - timedelta(seconds=301)
    with pytest.raises(ServiceError) as raised:
        await chat_pool.get_project_context()
    assert raised.value.code == "CONTEXT_STALE"
    chat_adapter._now = lambda: datetime.now(UTC) + timedelta(seconds=20)
    with pytest.raises(ServiceError) as raised:
        await chat_pool.get_project_context()
    assert raised.value.code == "CONTEXT_INVALID"


async def test_timeout_never_falls_back_to_fixture(chat_adapter, chat_pool):
    async def slow(*args, **kwargs):
        await asyncio.sleep(0.1)

    chat_adapter.settings.http_timeout_seconds = 0.001
    chat_adapter.fetch = slow
    with pytest.raises(ServiceError) as raised:
        await chat_pool.get_project_context()
    assert raised.value.code == "CONTEXT_UNAVAILABLE"
    assert not chat_pool.documents


async def test_missing_context_is_rejected_without_recording_evidence(chat_adapter, chat_pool):
    document = await chat_adapter.fetch("project", chat_pool.principal, PROJECT)
    chat_adapter.fetch = AsyncMock(return_value=document.model_copy(update={"status": "missing"}))
    with pytest.raises(ServiceError) as raised:
        await chat_pool.get_project_context()
    assert raised.value.code == "CONTEXT_UNAVAILABLE"
    assert raised.value.retryable is False
    assert chat_pool.calls == 1
    assert chat_pool.documents == {}


async def test_disabled_github_is_not_exposed_or_fetched(chat_adapter, chat_principal, chat_pool):
    assert "get_development_context" not in {tool.__name__ for tool in chat_pool.tools()}
    with pytest.raises(ServiceError):
        await chat_pool.get_development_context()
    with pytest.raises(ServiceError):
        await chat_adapter.fetch("github_activity", chat_principal, PROJECT)
    chat_adapter.settings.github_context_enabled = True
    enabled = ChatContextToolPool(chat_adapter, chat_principal, PROJECT, 1, github_enabled=True)
    data = await enabled.get_development_context()
    assert data["data"]["mapping_status"] == "DISCONNECTED"
    assert data["data"]["commits"] == []


async def test_snapshot_is_detached_from_mutation(chat_pool):
    await chat_pool.get_task_context(TASK)
    snapshot = chat_pool.snapshot()
    snapshot[f"task:{TASK}"].data["version"] = 999
    assert chat_pool.documents[f"task:{TASK}"].data["version"] == 3


@pytest.mark.parametrize(
    "domain,parameters",
    [
        ("arbitrary_http", {"url": "http://foreign"}),
        ("project", {"project_id_override": str(uuid4())}),
        ("tasks", {"url": "http://foreign"}),
        ("task", {"task_id": TASK, "url": "http://foreign"}),
    ],
)
async def test_adapter_rejects_extra_parameters(chat_adapter, chat_principal, domain, parameters):
    with pytest.raises(ServiceError) as raised:
        await chat_adapter.fetch(domain, chat_principal, PROJECT, **parameters)
    assert raised.value.code == "CONTEXT_INVALID"


def test_fixture_requires_explicit_local_mock_mode():
    with pytest.raises(ValueError):
        MockChatContextAdapter(Settings(mock_test=False))
    with pytest.raises(ValidationError):
        Settings(environment="staging", mock_test=True)


def test_document_requires_aware_timestamp():
    with pytest.raises(ValidationError):
        ChatContextDocument(domain="project", as_of=datetime(2026, 12, 1), status="available")


def test_domain_tool_signatures_have_valid_adk_declarations(chat_pool):
    from google.adk.tools import FunctionTool

    names = {FunctionTool(tool)._get_declaration().name for tool in chat_pool.tools()}
    assert names == {
        "get_project_context",
        "search_tasks",
        "get_task_context",
        "get_team_context",
        "get_progress_context",
        "list_sprints",
        "get_sprint_context",
        "get_comments_context",
        "get_action_permissions",
    }


@pytest.mark.parametrize(
    "domain,updates",
    [
        ("project", {"domain": "team"}),
        ("project", {"data": {"project_id": str(uuid4())}}),
        ("task", {"data": {"project_id": str(PROJECT), "id": str(uuid4())}}),
        ("permissions", {"data": {"project_id": str(PROJECT), "actor_id": str(uuid4())}}),
        ("project", {"status": "unavailable"}),
        ("project", {"status": "stale"}),
    ],
)
async def test_pool_rejects_mismatched_or_unusable_adapter_evidence(
    chat_adapter,
    chat_principal,
    domain,
    updates,
):
    parameters = {"task_id": TASK} if domain == "task" else {}
    document = await chat_adapter.fetch(domain, chat_principal, PROJECT, **parameters)
    chat_adapter.fetch = AsyncMock(return_value=document.model_copy(update=updates))
    pool = ChatContextToolPool(chat_adapter, chat_principal, PROJECT, max_calls=1)
    with pytest.raises(ServiceError) as raised:
        await pool._fetch(domain, **parameters)
    assert raised.value.code in {"CONTEXT_INVALID", "CONTEXT_UNAVAILABLE", "CONTEXT_STALE"}
    assert pool.documents == {}


async def test_progress_units_and_team_workload_remain_consistent(chat_pool):
    tasks = (await chat_pool.search_tasks())["data"]["items"]
    assert all(
        row["description"] == "" and row["acceptance_criteria"] == "" and row["dependencies"] == []
        for row in tasks
    )
    detailed = (await chat_pool.search_tasks(include_details=True))["data"]["items"]
    assert any(row["description"] and row["acceptance_criteria"] for row in detailed)
    team = (await chat_pool.get_team_context())["data"]
    members = {row["user_id"]: row for row in team["members"]}
    assert members["77777777-7777-4777-8777-777777777777"]["assigned_task_count"] == 1
    assert members["77777777-7777-4777-8777-777777777777"]["in_progress_task_count"] == 1
    assert members["88888888-8888-4888-8888-888888888888"]["blocked_task_count"] == 1
    assert members["99999999-9999-4999-8999-999999999999"]["completed_task_count"] == 2
    progress = (await chat_pool.get_progress_context())["data"]
    remaining = sum(row["story_points"] for row in tasks if row["status"] != "COMPLETED")
    assert team["workload"] == sum(row["workload"] for row in team["members"]) == remaining == 11
    metric = next(row for row in progress["metrics"] if row["name"] == "remaining_points")
    assert metric["value"] == remaining
    assert metric["unit"] == "points"
    assert team["capacity"] == sum(row["capacity"] for row in team["members"]) == 45


async def test_root_mock_data_chat_covers_pagination_subtasks_sprints_and_github():
    from pathlib import Path

    from models.chat import ChatTurnInput

    root_mock = Path(__file__).resolve().parents[3] / "mock-data"
    if not root_mock.is_dir():
        pytest.skip("Thư mục mock-data ở root không có mặt trong ngữ cảnh đóng gói.")
    settings = Settings(
        _env_file=None,
        environment="test",
        mock_test=True,
        github_context_enabled=True,
    )
    assert settings.mock_data_dir == root_mock
    adapter = MockChatContextAdapter(settings)
    principal = Principal("00000000-0000-4000-8000-000000000001", "verified")
    pool = ChatContextToolPool(adapter, principal, PROJECT, max_calls=30, github_enabled=True)

    page1 = (await pool.search_tasks())["data"]
    page2 = (await pool.search_tasks(page=2))["data"]
    assert page1["total"] == 25
    assert page1["has_more"] is True
    assert not page1["complete"]
    assert len(page1["items"]) == 20
    assert len(page2["items"]) == 5
    assert page2["has_more"] is False

    comments1 = (await pool.get_comments_context(TASK))["data"]
    comments2 = (await pool.get_comments_context(TASK, page=2))["data"]
    assert comments1["total"] == 21
    assert comments1["has_more"] is True
    assert len(comments2["items"]) == 1

    sprints = (await pool.list_sprints())["data"]["items"]
    assert {row["status"] for row in sprints} == {"COMPLETED", "ACTIVE", "DRAFT"}

    all_tasks = page1["items"] + page2["items"]
    assert any(row["parent_id"] == TASK and row["type"] == "SUBTASK" for row in all_tasks)
    assert any(row["is_blocked"] for row in all_tasks)

    team = (await pool.get_team_context())["data"]
    assert len([m for m in team["members"] if m["display_name"] == "Nam"]) == 2
    assert any(m["status"] == "LEFT" for m in team["members"])

    dev = (await pool.get_development_context())["data"]
    assert dev["mapping_status"] == "CONNECTED"
    assert dev["pull_requests"]
    assert dev["commits"]

    for filename in (
        "chat-turn-github-risk.json",
        "chat-turn-disambiguation.json",
        "chat-turn-sprint-rollover.json",
    ):
        assert ChatTurnInput.model_validate_json(
            (root_mock / "requests" / filename).read_text(encoding="utf-8")
        )
