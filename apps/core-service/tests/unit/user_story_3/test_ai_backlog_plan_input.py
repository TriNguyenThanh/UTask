"""Unit tests for US3-02: input contract when a leader confirms an AI backlog plan.

Nguồn yêu cầu: tests/user_story_3.md (US3-02) và tests/user_story_3_test_cases.xlsx.
Phạm vi: apps/projects/serializers/ai_plans.py::ApplyChatPlanInputSerializer.
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from apps.projects.serializers.ai_plans import ApplyChatPlanInputSerializer

pytestmark = pytest.mark.unit

VALID_DIGEST = "a" * 64


def _payload(**overrides):
    payload = {"plan_id": str(uuid4()), "version": 1, "digest": VALID_DIGEST}
    payload.update(overrides)
    return payload


@pytest.mark.case_id("TC_US3_02_010")
@pytest.mark.parametrize("version", [1, 2, 100000])
def test_apply_plan_input_accepts_version_boundaries(version):
    serializer = ApplyChatPlanInputSerializer(data=_payload(version=version))
    assert serializer.is_valid(), serializer.errors
    assert serializer.validated_data["version"] == version


@pytest.mark.case_id("TC_US3_02_010")
@pytest.mark.parametrize(
    "payload",
    [
        _payload(version=0),
        _payload(version=-1),
        _payload(version=100001),
        _payload(version="two"),
        _payload(digest="A" * 64),
        _payload(digest="a" * 63),
        _payload(digest="a" * 65),
        _payload(digest="g" * 64),
        _payload(plan_id="not-a-uuid"),
        {"version": 1, "digest": VALID_DIGEST},
        {"plan_id": str(uuid4()), "digest": VALID_DIGEST},
        {"plan_id": str(uuid4()), "version": 1},
    ],
)
def test_apply_plan_input_rejects_invalid_payloads(payload):
    assert not ApplyChatPlanInputSerializer(data=payload).is_valid(), payload


@pytest.mark.case_id("TC_US3_02_007")
@pytest.mark.parametrize("extra_field", ["selected_action_ids", "project_id", "actions"])
def test_apply_plan_input_rejects_unknown_fields(extra_field):
    """Xác nhận kế hoạch chỉ nhận plan_id/version/digest.

    Việc chọn lọc từng đề xuất phải thực hiện bằng một bản sửa kế hoạch trước khi xác nhận,
    hệ thống không nhận danh sách đề xuất được chọn ngay tại bước xác nhận.
    """
    serializer = ApplyChatPlanInputSerializer(data=_payload(**{extra_field: ["x"]}))
    assert not serializer.is_valid()
    assert extra_field in serializer.errors
