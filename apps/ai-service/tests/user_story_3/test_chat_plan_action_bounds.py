"""Unit tests for US3-01/US3-02: bounds and subtask rules of the chat plan contract.

Nguồn yêu cầu: tests/user_story_3.md và tests/user_story_3_test_cases.xlsx.
Phạm vi: src/models/chat.py (ChatPlanOutput, TaskCreateFields.validate_parent).
Các biên đã có kiểm thử ở tests/test_chat_plans.py (tiêu đề trắng, độ dài message,
lịch sử hội thoại, tham chiếu phụ thuộc) không được lặp lại ở đây.
"""

from uuid import uuid4

import pytest
from pydantic import ValidationError

from models.chat import CHAT_OUTPUT_ADAPTER, ChatTurnInput


def task_action(action_id="create-1", **field_overrides):
    fields = {"title": "Viết hàm xác thực", "type": "TASK"}
    fields.update(field_overrides)
    return {"type": "create_task", "action_id": action_id, "fields": fields}


def plan_output(actions):
    return {"kind": "plan", "message": "Đề xuất công việc", "actions": actions}


@pytest.mark.case_id("TC_US3_02_004")
@pytest.mark.parametrize("count", [1, 100])
def test_plan_accepts_action_count_within_contract_bounds(count):
    """TC_US3_02_004: 1 và 100 action là biên hợp lệ của một kế hoạch."""
    actions = [task_action(f"create-{index}") for index in range(count)]
    output = CHAT_OUTPUT_ADAPTER.validate_python(plan_output(actions))
    assert len(output.actions) == count


@pytest.mark.case_id("TC_US3_02_004")
@pytest.mark.parametrize("count", [0, 101])
def test_plan_rejects_action_count_outside_contract_bounds(count):
    """TC_US3_02_004: kế hoạch rỗng hoặc vượt 100 action bị từ chối."""
    actions = [task_action(f"create-{index}") for index in range(count)]
    with pytest.raises(ValidationError):
        CHAT_OUTPUT_ADAPTER.validate_python(plan_output(actions))


@pytest.mark.case_id("TC_US3_01_005")
def test_subtask_proposal_carries_title_outcome_and_parent():
    """TC_US3_01_005: đề xuất công việc con giữ đủ tiêu đề, kết quả cần đạt và công việc cha."""
    parent_task_id = str(uuid4())
    output = CHAT_OUTPUT_ADAPTER.validate_python(
        plan_output(
            [
                task_action(
                    type="SUBTASK",
                    title="Viết kiểm thử cho hàm xác thực",
                    acceptance_criteria="Có kiểm thử cho token hợp lệ và token sai.",
                    parent={"task_id": parent_task_id, "version": 1},
                )
            ]
        )
    )

    created = output.actions[0].fields
    assert created.type == "SUBTASK"
    assert created.title == "Viết kiểm thử cho hàm xác thực"
    assert created.acceptance_criteria.startswith("Có kiểm thử")
    assert str(created.parent.task_id) == parent_task_id


@pytest.mark.case_id("TC_US3_01_006")
@pytest.mark.parametrize(
    "fields",
    [
        {"type": "SUBTASK"},
        {"type": "TASK", "parent": {"task_id": str(uuid4()), "version": 1}},
        {"type": "BUG", "parent": {"action_id": "create-0"}},
        {"type": "EPIC", "parent": {"task_id": str(uuid4()), "version": 1}},
    ],
)
def test_parent_reference_is_bound_to_subtask_type(fields):
    """TC_US3_01_006: chỉ công việc con mới có công việc cha, và bắt buộc phải có."""
    with pytest.raises(ValidationError):
        CHAT_OUTPUT_ADAPTER.validate_python(plan_output([task_action(**fields)]))


@pytest.mark.case_id("TC_US3_02_002")
@pytest.mark.parametrize("message", ["", "   ", "\t\n "])
def test_chat_turn_rejects_blank_message(message):
    """TC_US3_02_002: tin nhắn rỗng hoặc chỉ khoảng trắng không tạo được lượt chat."""
    with pytest.raises(ValidationError):
        ChatTurnInput(project_id=uuid4(), session_id=uuid4(), message=message)


@pytest.mark.case_id("TC_US3_02_002")
def test_chat_turn_accepts_single_character_message():
    """TC_US3_02_002: một ký tự có nghĩa là biên dưới hợp lệ của tin nhắn."""
    turn = ChatTurnInput(project_id=uuid4(), session_id=uuid4(), message="x")
    assert turn.message == "x"


@pytest.mark.case_id("TC_US3_02_003")
def test_task_proposal_defaults_match_planning_contract():
    """TC_US3_02_003: đề xuất tối thiểu vẫn có đủ loại, độ ưu tiên và các trường lập kế hoạch."""
    created = CHAT_OUTPUT_ADAPTER.validate_python(plan_output([task_action()])).actions[0].fields
    assert created.type == "TASK"
    assert created.priority == "MEDIUM"
    assert created.story_points is None
    assert created.due_date is None
    assert created.assignee_ids == []


@pytest.mark.case_id("TC_US3_02_003")
@pytest.mark.parametrize(
    "fields",
    [
        {"type": "EPIC"},
        {"priority": "CRITICAL"},
        {"priority": "medium"},
        {"story_points": -1},
        {"story_points": 1.5},
        {"story_points": True},
        {"title": "x" * 301},
        {"due_date": "31-12-2026"},
    ],
)
def test_task_proposal_rejects_values_outside_planning_contract(fields):
    """TC_US3_02_003: loại, độ ưu tiên, điểm ước lượng và hạn hoàn thành phải đúng hợp đồng."""
    with pytest.raises(ValidationError):
        CHAT_OUTPUT_ADAPTER.validate_python(plan_output([task_action(**fields)]))


@pytest.mark.case_id("TC_US3_02_003")
@pytest.mark.parametrize("length", [1, 300])
def test_task_proposal_accepts_title_length_boundaries(length):
    """TC_US3_02_003: tiêu đề 1 và 300 ký tự là hai biên hợp lệ."""
    output = CHAT_OUTPUT_ADAPTER.validate_python(plan_output([task_action(title="x" * length)]))
    assert len(output.actions[0].fields.title) == length
