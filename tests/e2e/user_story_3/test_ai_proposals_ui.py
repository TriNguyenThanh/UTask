"""US3-01/02: hội thoại, bản nháp và xác nhận qua UI với HTTP fixture."""

import pytest
from network_fixtures import AI_TITLE, PROJECT_ID, TASK_ID, TASK_TITLE
from page_objects import ProjectPage
from playwright.sync_api import expect


class LeaderOnlyControlVisible(AssertionError):
    """Chỉ lỗi guard đã biết được phép xfail, không nuốt lỗi mạng/selector."""


def apply_calls(workspace):
    return [call for call in workspace.calls if call["path"].endswith("/chat-plans/apply/")]


@pytest.mark.case_id("TC_US3_01_014")
def test_TC_US3_01_014_member_requests_decomposition_without_creating_tasks(
    page, vite_base_url, workspace
):
    """Member nhận phản hồi tham khảo; không giả định có quyền create_task bằng AI."""
    workspace.answer_only = True
    workspace.hold_events = True
    ui = ProjectPage(page, vite_base_url)
    ui.sign_in()
    before = len(workspace.tasks)
    with page.expect_request("**/api/ai/v1/chat/turns/*/events"):
        chat = ui.send("Phân rã task US3-1 thành các subtask nhỏ", target=TASK_ID)
    # Header và footer đều có role=status; chọn đúng badge xử lý thay vì locator trùng.
    expect(chat.locator("header").get_by_role("status")).to_have_text("Đang trả lời")
    # Chờ request stream thật, không dùng sleep hoặc thay state ứng dụng.
    expect(chat.get_by_role("button", name="Hủy lượt", exact=True)).to_be_visible()
    workspace.finish_turn()
    expect(chat.get_by_role("article", name="Trợ lý")).to_contain_text("Có thể chia nhỏ công việc")
    expect(chat.get_by_role("button", name="Áp dụng", exact=True)).to_be_hidden()
    request = next(call for call in workspace.calls if call["path"] == "/api/ai/v1/chat/turns")
    assert request["body"]["project_id"] == PROJECT_ID
    assert request["body"]["message"] == "Phân rã task US3-1 thành các subtask nhỏ"
    assert request["body"]["initial_target"] == {"type": "task", "id": TASK_ID}
    assert request["key"]
    assert apply_calls(workspace) == []
    chat.get_by_role("button", name="Ẩn UAssistant").click()
    ui.open_route("backlog")
    expect(page.get_by_text(TASK_TITLE, exact=True)).to_be_visible()
    expect(page.get_by_text(AI_TITLE, exact=True)).to_be_hidden()
    assert len(workspace.tasks) == before


@pytest.mark.case_id("TC_US3_02_016")
def test_TC_US3_02_016_leader_previews_draft_without_changing_backlog(
    page, vite_base_url, workspace
):
    """Đề xuất hiện trong chat nhưng chưa tồn tại trong danh sách công việc."""
    ui = ProjectPage(page, vite_base_url)
    ui.sign_in("leader")
    chat = ui.send("Đề xuất backlog cho dự án")
    plan = chat.get_by_role("region", name="Đề xuất thay đổi")
    expect(plan.get_by_text("Đề xuất · v1", exact=True)).to_be_visible()
    expect(plan.get_by_role("textbox").first).to_have_value(AI_TITLE)
    expect(plan.get_by_role("button", name="Áp dụng", exact=True)).to_be_enabled()
    assert apply_calls(workspace) == []
    chat.get_by_role("button", name="Ẩn UAssistant").click()
    ui.open_route("backlog")
    expect(page.get_by_text(TASK_TITLE, exact=True)).to_be_visible()
    expect(page.get_by_text(AI_TITLE, exact=True)).to_be_hidden()
    assert len(workspace.tasks) == 1


@pytest.mark.case_id("TC_US3_02_009")
def test_TC_US3_02_009_leader_confirms_and_sees_receipt_then_backlog(
    page, vite_base_url, workspace
):
    """Bổ sung tầng UI: chính nút Áp dụng gửi payload và hiển thị biên nhận."""
    ui = ProjectPage(page, vite_base_url)
    ui.sign_in("leader")
    chat = ui.send("Đề xuất backlog cho dự án")
    plan = chat.get_by_role("region", name="Đề xuất thay đổi")
    button = plan.get_by_role("button", name="Áp dụng", exact=True)
    expect(button).to_be_enabled()
    assert apply_calls(workspace) == []
    button.click()
    expect(plan.get_by_text("Đã áp dụng 1 thao tác vào dự án.", exact=True)).to_be_visible()
    expect(plan.get_by_role("button", name="Đã áp dụng", exact=True)).to_be_disabled()
    writes = apply_calls(workspace)
    assert len(writes) == 1
    assert writes[0]["key"]
    assert writes[0]["body"] == {
        "plan_id": workspace.plan["plan_id"],
        "version": 1,
        "digest": "a" * 64,
    }
    chat.get_by_role("button", name="Ẩn UAssistant").click()
    ui.open_route("backlog")
    expect(page.get_by_text(AI_TITLE, exact=True)).to_be_visible()


@pytest.mark.case_id("TC_US3_02_011", "TC_US3_01_007")
@pytest.mark.xfail(
    strict=True,
    raises=LeaderOnlyControlVisible,
    reason=(
        "Khoảng trống UI: AgentChatWorkspace.tsx:427-435 luôn truyền session.apply; "
        "ChatPlanCard.tsx:726-738 luôn render Áp dụng, không lọc Leader/Member. "
        "Đây là UI guard chưa triển khai, không khẳng định Backend cho phép Member."
    ),
)
@pytest.mark.usefixtures("workspace")
def test_TC_US3_02_011_TC_US3_01_007_member_has_no_leader_apply_action(page, vite_base_url):
    """Ép dữ liệu plan để kiểm tra UI phòng vệ, không giả mạo quyền Backend."""
    ui = ProjectPage(page, vite_base_url)
    ui.sign_in()
    chat = ui.send("Đề xuất backlog cho dự án")
    plan = chat.get_by_role("region", name="Đề xuất thay đổi")
    expect(plan.get_by_text("Đề xuất · v1", exact=True)).to_be_visible()
    # Dùng count ngay sau tín hiệu plan-ready, tránh xfail do timeout/mạng không liên quan.
    if plan.get_by_role("button", name="Áp dụng", exact=True).count():
        raise LeaderOnlyControlVisible("Member vẫn thấy nút Áp dụng cho kế hoạch create_task")
