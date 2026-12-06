"""Admission, hủy và thời hạn của chat không đi qua persistence v1."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from fixtures.chat import (
    ACTOR_ID,
    ChatExecutorDouble,
    chat_payload,
    chat_service,
    create_task_action,
    finish_chat,
)

from errors import ServiceError
from models.chat import ChatMessage, ChatPlanOutput
from models.security import Principal

ACTOR = Principal(ACTOR_ID, "chat-user")


async def test_chat_concurrent_replay_runs_once_and_never_keeps_input_in_metadata():
    executor = ChatExecutorDouble(wait=True)
    service = chat_service(executor)
    payload = chat_payload(history=[ChatMessage(role="user", content="Nội dung riêng tư")])
    responses = await asyncio.gather(
        *(service.create(payload, ACTOR, "same-key") for _ in range(5))
    )
    assert len({item.turn_id for item in responses}) == 1
    await executor.started.wait()
    assert executor.calls == 1
    assert "Nội dung riêng tư" not in repr(service.turns)
    assert payload.message not in repr(service.turns)
    conflicting_payload = payload.model_copy(update={"message": "Đổi nội dung"})
    with pytest.raises(ServiceError, match="nội dung khác"):
        await service.create(conflicting_payload, ACTOR, "same-key")
    with pytest.raises(ServiceError) as active:
        await service.create(payload, ACTOR, "another-key")
    assert active.value.code == "CHAT_TURN_ACTIVE"
    executor.release.set()
    await finish_chat(service, responses[0].turn_id)
    replay = await service.create(payload, ACTOR, "same-key")
    assert replay.status == "succeeded"
    assert executor.calls == 1
    await service.close()
    assert service.turns == service.tasks == {}


async def test_cancel_running_turn_prevents_plan_and_releases_session():
    executor = ChatExecutorDouble(
        ChatPlanOutput(
            kind="plan", message="Đề xuất công việc mới.", actions=[create_task_action()]
        ),
        wait=True,
    )
    service = chat_service(executor)
    payload = chat_payload()
    response = await service.create(payload, ACTOR, "cancel-me")
    await executor.started.wait()
    running_task = service.tasks[response.turn_id]
    cancelled = await service.cancel(response.turn_id, ACTOR)
    assert running_task.cancelled()
    assert cancelled.status == "cancelled"
    assert cancelled.result is None
    assert not service.plans.repository._plans
    executor.wait = False
    following = await service.create(payload, ACTOR, "next-turn")
    await finish_chat(service, following.turn_id)
    assert (await service.get(following.turn_id, ACTOR)).status == "succeeded"
    # Hủy sau khi đề xuất đã hoàn tất không được giả vờ đã hoàn tác.
    assert (await service.cancel(following.turn_id, ACTOR)).status == "succeeded"
    await service.close()


async def test_missing_input_after_restart_requires_resend_and_foreign_owner_cannot_read():
    service = chat_service()
    response = await service.create(chat_payload(), ACTOR, "one")
    await finish_chat(service, response.turn_id)
    for requester in (Principal("other", "chat-other"),):
        with pytest.raises(ServiceError) as denied:
            await service.get(response.turn_id, requester)
        assert denied.value.status_code == 404
    restarted = chat_service()
    with pytest.raises(ServiceError) as lost:
        await restarted.get(response.turn_id, ACTOR)
    assert lost.value.code == "CHAT_TURN_NOT_FOUND"
    await service.close()
    await restarted.close()


async def test_history_limit_timeout_and_ttl_cleanup_do_not_invent_completion():
    executor = ChatExecutorDouble(wait=True)
    service = chat_service(executor, max_history_characters=5, input_ttl_seconds=0.01)
    invalid_payload = chat_payload(history=[ChatMessage(role="user", content="Nội dung dài")])
    with pytest.raises(ServiceError) as invalid:
        await service.create(invalid_payload, ACTOR, "long")
    assert invalid.value.status_code == 422
    response = await service.create(chat_payload(), ACTOR, "timeout")
    await finish_chat(service, response.turn_id)
    expired = await service.get(response.turn_id, ACTOR)
    assert expired.status == "expired"
    assert expired.result is None
    assert expired.error["code"] == "CHAT_INPUT_EXPIRED"
    service.turns[response.turn_id].response.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    with pytest.raises(ServiceError):
        await service.get(response.turn_id, ACTOR)
    assert not service.turns
    await service.close()


async def test_error_has_no_raw_exception_and_user_admission_is_bounded():
    service = chat_service(
        ChatExecutorDouble(error=ValueError("secret transcript raw provider")),
        requests_per_minute=1,
    )
    first = await service.create(chat_payload(), ACTOR, "one")
    await finish_chat(service, first.turn_id)
    response = await service.get(first.turn_id, ACTOR)
    assert response.status == "failed"
    assert "secret" not in response.model_dump_json()
    with pytest.raises(ServiceError) as limited:
        await service.create(chat_payload(), ACTOR, "two")
    assert limited.value.status_code == 429
    await service.close()


async def test_revoked_project_access_prevents_completed_result_read():
    service = chat_service()
    response = await service.create(chat_payload(), ACTOR, "one")
    await finish_chat(service, response.turn_id)
    service.gateway.dataset["members"] = []
    with pytest.raises(ServiceError) as denied:
        await service.get(response.turn_id, ACTOR)
    assert denied.value.status_code == 403
    await service.close()


async def test_owner_can_cancel_after_project_access_is_revoked_without_receiving_context():
    executor = ChatExecutorDouble(wait=True)
    service = chat_service(executor)
    response = await service.create(chat_payload(), ACTOR, "revoke")
    await executor.started.wait()
    service.gateway.dataset["members"] = []
    cancelled = await service.cancel(response.turn_id, ACTOR)
    assert cancelled.status == "cancelled"
    assert cancelled.result is None
    assert not cancelled.sources
    assert not service.tasks
    await service.close()


async def test_shutdown_fences_admission_waiting_for_authorization():
    service = chat_service()
    authorized, resume = asyncio.Event(), asyncio.Event()

    async def delayed_authorize(*args):
        authorized.set()
        await resume.wait()

    service.gateway.authorize = delayed_authorize
    submission = asyncio.create_task(service.create(chat_payload(), ACTOR, "shutdown"))
    await authorized.wait()
    await service.close()
    resume.set()
    with pytest.raises(ServiceError) as closed:
        await submission
    assert closed.value.code == "CHAT_UNAVAILABLE"
    assert service.turns == service.tasks == {}
