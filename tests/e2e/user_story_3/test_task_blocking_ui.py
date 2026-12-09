"""US3-03: cảnh báo trên Board và lý do an toàn, không kiểm chứng DB thật."""

import re

import pytest
from network_fixtures import TASK_ID
from page_objects import ProjectPage
from playwright.sync_api import expect

XSS_REASON = "<script>alert(1)</script> Chờ phản hồi"


def block_calls(workspace):
    return [call for call in workspace.calls if call["method"] == "PATCH"]


@pytest.mark.case_id("TC_US3_03_014")
@pytest.mark.parametrize("role", ["member", "leader"])
def test_TC_US3_03_014_block_red_warning_and_literal_reason(page, vite_base_url, workspace, role):
    """Member được giao và Leader đều chặn được; văn bản script không trở thành DOM."""
    ui = ProjectPage(page, vite_base_url)
    ui.sign_in(role)
    dialogs = []

    def dismiss_dialog(dialog):
        dialogs.append(dialog.message)
        dialog.dismiss()

    page.on("dialog", dismiss_dialog)
    expect(ui.card.get_by_text("Bị chặn", exact=True)).to_be_hidden()
    dialog = ui.block(XSS_REASON)
    expect(dialog).to_be_hidden()
    badge = ui.card.get_by_text("Bị chặn", exact=True)
    expect(badge).to_be_visible()
    expect(ui.card).to_have_class(re.compile(r"\bborder-rose-300\b"))
    expect(badge).to_have_class(re.compile(r"\btext-rose-700\b"))
    expect(badge).to_have_attribute("title", XSS_REASON)
    assert block_calls(workspace)[0]["body"] == {
        "expected_version": 1,
        "blocked_reason": XSS_REASON,
    }
    ui.open_issue()
    reason = ui.panel.get_by_text(XSS_REASON, exact=True)
    expect(reason).to_be_visible()
    expect(reason.locator("script")).to_have_count(0)
    assert dialogs == [], "Lý do không được thực thi JavaScript"
    expect(ui.panel.locator("#issue-status-select")).to_have_value("state-todo")


@pytest.mark.case_id("TC_US3_03_015")
def test_TC_US3_03_015_unblock_removes_warning_after_reload(page, vite_base_url, workspace):
    """Tự tạo tiền điều kiện qua UI, không phụ thuộc thứ tự ca trước."""
    ui = ProjectPage(page, vite_base_url)
    ui.sign_in()
    expect(ui.block(XSS_REASON)).to_be_hidden()
    expect(ui.card.get_by_text("Bị chặn", exact=True)).to_be_visible()
    ui.action("Bỏ đánh dấu bị chặn")
    expect(ui.card.get_by_text("Bị chặn", exact=True)).to_be_hidden()
    page.reload()
    expect(ui.card).to_be_visible()
    expect(ui.card.get_by_text("Bị chặn", exact=True)).to_be_hidden()
    expect(ui.card).not_to_have_class(re.compile(r"\bborder-rose-300\b"))
    ui.open_issue()
    expect(ui.panel.get_by_text(XSS_REASON, exact=True)).to_be_hidden()
    writes = block_calls(workspace)
    assert [call["path"] for call in writes] == [
        f"/api/work/tasks/{TASK_ID}/block/",
        f"/api/work/tasks/{TASK_ID}/unblock/",
    ]
    assert writes[1]["body"] == {"expected_version": 2}


@pytest.mark.case_id("TC_US3_03_005")
@pytest.mark.parametrize("reason", ["", "   ", "\t"], ids=["empty", "spaces", "tab"])
def test_TC_US3_03_005_blank_reason_keeps_dialog_and_sends_no_write(
    page, vite_base_url, workspace, reason
):
    """Bổ sung tầng UI cho case validation: không gửi request khi chưa có lý do."""
    ui = ProjectPage(page, vite_base_url)
    ui.sign_in()
    dialog = ui.block(reason)
    expect(dialog.get_by_role("alert")).to_have_text("Vui lòng nêu lý do (ít nhất 3 ký tự).")
    expect(dialog).to_be_visible()
    expect(ui.card.get_by_text("Bị chặn", exact=True)).to_be_hidden()
    assert block_calls(workspace) == []
