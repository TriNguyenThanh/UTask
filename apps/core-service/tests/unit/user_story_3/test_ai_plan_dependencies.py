"""US3-02: ràng buộc phụ thuộc giữa các hành động trong kế hoạch AI.

Nguồn yêu cầu: tests/user_story_3.md (TC_US3_02_005).
Phạm vi: apps/projects/services/ai_plans.py::_ordered_actions — nơi Core quyết định
thứ tự thực thi và từ chối kế hoạch có tham chiếu sai trước khi ghi dữ liệu.
Các biên khác của kế hoạch (số lượng action, trường đề xuất) đã kiểm ở
apps/ai-service/tests/user_story_3/test_chat_plan_action_bounds.py, không lặp lại.
"""

import pytest

from apps.projects.services.ai_plans import _ordered_actions
from common.errors import CoreAPIError


def create_task(action_id, depends_on=None, **fields):
    payload = {"title": f"Công việc {action_id}"}
    payload.update(fields)
    return {
        "type": "create_task",
        "action_id": action_id,
        "depends_on": list(depends_on or []),
        "fields": payload,
    }


@pytest.mark.case_id("TC_US3_02_005")
def test_dependencies_decide_execution_order():
    """Hành động phụ thuộc chỉ chạy sau hành động nó tham chiếu."""
    actions = [
        create_task("tao-con", depends_on=["tao-cha"]),
        create_task("tao-cha"),
    ]
    ordered = [action["action_id"] for action in _ordered_actions(actions)]
    assert ordered == ["tao-cha", "tao-con"]


@pytest.mark.case_id("TC_US3_02_005")
def test_local_reference_in_fields_is_treated_as_dependency():
    """Tham chiếu cha theo action_id cũng là phụ thuộc thứ tự, không cần khai báo lại."""
    actions = [
        create_task("tao-con", type="SUBTASK", parent={"action_id": "tao-cha"}),
        create_task("tao-cha"),
    ]
    ordered = [action["action_id"] for action in _ordered_actions(actions)]
    assert ordered == ["tao-cha", "tao-con"]


@pytest.mark.case_id("TC_US3_02_005")
@pytest.mark.parametrize(
    "actions",
    [
        pytest.param([create_task("tao-con", depends_on=["khong-ton-tai"])], id="tham-chieu-la"),
        pytest.param(
            [create_task("tao-con", type="SUBTASK", parent={"action_id": "khong-ton-tai"})],
            id="cha-la",
        ),
    ],
)
def test_unknown_action_reference_is_rejected(actions):
    """TC_US3_02_005: tham chiếu tới action_id không có trong kế hoạch bị từ chối."""
    with pytest.raises(CoreAPIError) as error:
        _ordered_actions(actions)
    assert error.value.code == "VALIDATION_ERROR"
    assert error.value.status_code == 422


@pytest.mark.case_id("TC_US3_02_005")
@pytest.mark.parametrize(
    "actions",
    [
        pytest.param(
            [create_task("tu-tham-chieu", depends_on=["tu-tham-chieu"])], id="tu-tham-chieu"
        ),
        pytest.param(
            [
                create_task("a", depends_on=["b"]),
                create_task("b", depends_on=["a"]),
            ],
            id="vong-hai-buoc",
        ),
        pytest.param(
            [
                create_task("a", depends_on=["c"]),
                create_task("b", depends_on=["a"]),
                create_task("c", depends_on=["b"]),
            ],
            id="vong-ba-buoc",
        ),
    ],
)
def test_dependency_cycle_is_rejected(actions):
    """TC_US3_02_005: phụ thuộc vòng lặp không thể thực thi nên kế hoạch bị từ chối."""
    with pytest.raises(CoreAPIError) as error:
        _ordered_actions(actions)
    assert error.value.code == "VALIDATION_ERROR"
    assert error.value.status_code == 422
