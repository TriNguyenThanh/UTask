"""US3-02: cảnh báo trở ngại trên Board, XSS literal và bỏ đánh dấu nối Core DB thật."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from pages import ProjectWorkspacePage
from playwright.sync_api import Page, expect

XSS_REASON = "<script>alert(1)</script> Chờ phản hồi"
_PROJECT_ID_KEY = "project_id"
_PROJECT_NAME_KEY = "project_name"
_TASKS_API_PREFIX = "/api/work/tasks/"


@pytest.mark.case_id("TC_US3_02_015")
@pytest.mark.parametrize("role", ["member", "leader"])
def test_TC_US3_02_015_block_red_warning_and_literal_reason(
    page: Page,
    vite_base_url: str,
    us3_fixtures: dict,
    screenshot_dir: Path,
    recorder,
    role: str,
) -> None:
    """Member được giao và Leader đều đánh dấu bị chặn thật qua DB; script không thực thi."""
    task = us3_fixtures["tasks"][f"block_{role}"]
    email = us3_fixtures[f"{role}_email"]
    ui = ProjectWorkspacePage(
        page,
        vite_base_url,
        screenshot_dir,
        us3_fixtures[_PROJECT_ID_KEY],
        us3_fixtures[_PROJECT_NAME_KEY],
    )
    ui.sign_in(email, us3_fixtures["password"])

    dialogs: list[str] = []
    page.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))

    card = ui.card(task["key"])
    expect(card.get_by_text("Bị chặn", exact=True)).to_be_hidden()

    dialog = ui.block(task["key"], XSS_REASON)
    expect(dialog).to_be_hidden(timeout=15_000)

    badge = card.get_by_text("Bị chặn", exact=True)
    expect(badge).to_be_visible(timeout=15_000)
    expect(card).to_have_class(re.compile(r"\bborder-rose-300\b"))
    expect(badge).to_have_class(re.compile(r"\btext-rose-700\b"))
    expect(badge).to_have_attribute("title", XSS_REASON)

    patch_calls = recorder.by_method("PATCH", f"{_TASKS_API_PREFIX}{task['id']}/block/")
    assert len(patch_calls) == 1
    assert patch_calls[0]["body"]["blocked_reason"] == XSS_REASON

    panel = ui.open_issue(task["key"])
    reason = panel.get_by_text(XSS_REASON, exact=True)
    expect(reason).to_be_visible(timeout=15_000)
    expect(reason.locator("script")).to_have_count(0)
    assert dialogs == [], "Lý do không được thực thi JavaScript"
    expect(panel.locator("#issue-status-select")).to_have_value(us3_fixtures["todo_state_id"])


@pytest.mark.case_id("TC_US3_02_016")
def test_TC_US3_02_016_unblock_removes_warning_after_reload(
    page: Page,
    vite_base_url: str,
    us3_fixtures: dict,
    screenshot_dir: Path,
    recorder,
) -> None:
    """Đánh dấu rồi bỏ đánh dấu trên stack thật; reload vẫn xác nhận không còn cảnh báo."""
    task = us3_fixtures["tasks"]["unblock"]
    ui = ProjectWorkspacePage(
        page,
        vite_base_url,
        screenshot_dir,
        us3_fixtures[_PROJECT_ID_KEY],
        us3_fixtures[_PROJECT_NAME_KEY],
    )
    ui.sign_in(us3_fixtures["member_email"], us3_fixtures["password"])

    expect(ui.block(task["key"], XSS_REASON)).to_be_hidden(timeout=15_000)
    card = ui.card(task["key"])
    expect(card.get_by_text("Bị chặn", exact=True)).to_be_visible(timeout=15_000)

    ui.action(task["key"], "Bỏ đánh dấu bị chặn")
    expect(card.get_by_text("Bị chặn", exact=True)).to_be_hidden(timeout=15_000)

    page.reload(wait_until="domcontentloaded")
    expect(card).to_be_visible(timeout=15_000)
    expect(card.get_by_text("Bị chặn", exact=True)).to_be_hidden()
    expect(card).not_to_have_class(re.compile(r"\bborder-rose-300\b"))

    panel = ui.open_issue(task["key"])
    expect(panel.get_by_text(XSS_REASON, exact=True)).to_be_hidden()

    patch_calls = recorder.by_method("PATCH", f"{_TASKS_API_PREFIX}{task['id']}/")
    assert [call["path"] for call in patch_calls] == [
        f"{_TASKS_API_PREFIX}{task['id']}/block/",
        f"{_TASKS_API_PREFIX}{task['id']}/unblock/",
    ]


@pytest.mark.case_id("TC_US3_02_005")
@pytest.mark.parametrize("reason", ["", "   ", "\t"], ids=["empty", "spaces", "tab"])
def test_TC_US3_02_005_blank_reason_keeps_dialog_and_sends_no_write(
    page: Page,
    vite_base_url: str,
    us3_fixtures: dict,
    screenshot_dir: Path,
    recorder,
    reason: str,
) -> None:
    """Lý do rỗng/khoảng trắng hiển thị lỗi tại chỗ và không gửi request PATCH lên Gateway."""
    task = us3_fixtures["tasks"]["blank_reason"]
    ui = ProjectWorkspacePage(
        page,
        vite_base_url,
        screenshot_dir,
        us3_fixtures[_PROJECT_ID_KEY],
        us3_fixtures[_PROJECT_NAME_KEY],
    )
    ui.sign_in(us3_fixtures["member_email"], us3_fixtures["password"])

    dialog = ui.block(task["key"], reason)
    expect(dialog.get_by_role("alert")).to_have_text("Vui lòng nêu lý do (ít nhất 3 ký tự).")
    expect(dialog).to_be_visible()
    expect(ui.card(task["key"]).get_by_text("Bị chặn", exact=True)).to_be_hidden()
    assert recorder.by_method("PATCH", "/block/") == []
