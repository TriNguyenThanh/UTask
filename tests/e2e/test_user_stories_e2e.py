"""End-to-End Playwright UI test suite covering UTask US-01 through US-05 (POM)."""

from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4

import pytest
from pages import (
    CourseTeamPage,
    IssuePanelPage,
    LoginPage,
    ProjectBacklogPage,
    ProjectBoardPage,
)
from playwright.sync_api import Browser, Route


def _ai_stub_payload() -> dict:
    """Build deterministic AiResponseDto<AiBacklogResultDto> without hitting paid LLM."""
    return {
        "request_id": str(uuid4()),
        "intent": "backlog_generation",
        "output_schema_version": "backlog_generation.v1",
        "created_at": "2026-11-29T14:00:00Z",
        "status": "succeeded",
        "completed_at": "2026-11-29T14:00:01Z",
        "context": {
            "as_of": "2026-11-29T14:00:00Z",
            "sources": [{"domain": "project", "status": "available"}],
            "fingerprint": "e2e-deterministic-fp",
        },
        "result": {
            "items": [
                {
                    "type": "task",
                    "title": "Đề xuất AI gốc #1",
                    "description": "Thiết kế endpoint đăng nhập và kiểm tra phân quyền.",
                    "priority": "high",
                    "estimate_points": 5,
                    "dependencies": [],
                    "acceptance_criteria": ["Trả access token hợp lệ"],
                    "rationale": "Cần có xác thực người dùng trước.",
                },
                {
                    "type": "task",
                    "title": "Đề xuất AI bị bỏ chọn #2",
                    "description": "Hạng mục mẫu dùng để kiểm chứng bỏ chọn không tạo.",
                    "priority": "low",
                    "estimate_points": 2,
                    "dependencies": [],
                    "acceptance_criteria": ["Không tạo nếu bỏ tích"],
                    "rationale": "Kiểm thử chọn lọc trên UI.",
                },
            ],
            "warnings": [],
        },
    }


def test_login_invalid_then_valid_leader(
    page,
    vite_base_url: str,
    e2e_fixtures: dict[str, str],
    screenshot_dir: Path,
) -> None:
    """Smoke UI: Đăng nhập sai báo lỗi rõ ràng; đăng nhập Leader thành công."""
    login = LoginPage(page, vite_base_url, screenshot_dir)
    login.open()

    # Dynamic throwaway email prevents Axes lockout against valid test users.
    login.login(f"btl.invalid.{e2e_fixtures['tag']}@utask.local", "WrongPass!999")
    login.expect_error_visible()

    login.login(e2e_fixtures["leader_email"], e2e_fixtures["password"])
    login.expect_logged_in()


@pytest.mark.case_id("TC_US05_013")
def test_us05_student_joins_group_by_invite_code(
    page,
    vite_base_url: str,
    e2e_fixtures: dict[str, str],
    screenshot_dir: Path,
) -> None:
    """US-05 (AC-02..04): Sinh viên nhập mã sai báo lỗi, nhập mã đúng vào nhóm & thấy dự án."""
    login = LoginPage(page, vite_base_url, screenshot_dir)
    login.open()
    login.login(e2e_fixtures["joiner_email"], e2e_fixtures["password"])
    login.expect_logged_in()

    team_page = CourseTeamPage(page, vite_base_url, screenshot_dir)
    team_page.open(e2e_fixtures["class_id"])
    team_page.open_join_group_dialog()

    team_page.submit_invite_code("MA-SAI-KHONG-TON-TAI")
    team_page.expect_dialog_error()

    team_page.submit_invite_code(e2e_fixtures["invite_code"])
    team_page.expect_joined_team(e2e_fixtures["group_name"], e2e_fixtures["project_id"])
    team_page.save_screenshot("us05_joined_team.png")


@pytest.mark.case_id("TC_US04_014")
def test_us04_leader_creates_and_assigns_issue_member_cannot(
    page,
    browser: Browser,
    vite_base_url: str,
    e2e_fixtures: dict[str, str],
    screenshot_dir: Path,
) -> None:
    """US-04 (AC-02,06,07): Leader tạo và gán issue trên Board; Member không có nút Tạo Issue."""
    login = LoginPage(page, vite_base_url, screenshot_dir)
    login.open()
    login.login(e2e_fixtures["leader_email"], e2e_fixtures["password"])
    login.expect_logged_in()

    board = ProjectBoardPage(page, vite_base_url, screenshot_dir)
    board.open(e2e_fixtures["project_id"])
    board.expect_create_issue_visible(True)

    created_title = f"Task tạo từ UI E2E ({e2e_fixtures['tag']})"
    board.create_issue_in_sprint(
        title=created_title,
        description="Mô tả kiểm thử E2E tạo công việc và phân công thành viên.",
        points="3",
        assignee_name=e2e_fixtures["member1_name"],
        sprint_reason="Bổ sung hạng mục kiểm thử UI E2E.",
    )
    board.expect_card_assigned(created_title, e2e_fixtures["member1_name"])
    board.save_screenshot("us04_created_issue_board.png")

    page.reload(wait_until="domcontentloaded")
    board.expect_card_assigned(created_title, e2e_fixtures["member1_name"])

    member_context = browser.new_context(viewport={"width": 1440, "height": 900})
    try:
        member_tab = member_context.new_page()
        member_tab.set_default_timeout(15_000)
        member_login = LoginPage(member_tab, vite_base_url, screenshot_dir)
        member_login.open()
        member_login.login(e2e_fixtures["member1_email"], e2e_fixtures["password"])
        member_login.expect_logged_in()

        member_board = ProjectBoardPage(member_tab, vite_base_url, screenshot_dir)
        member_board.open(e2e_fixtures["project_id"])
        member_board.expect_create_issue_visible(False)
    finally:
        member_context.close()


@pytest.mark.case_id("TC_US03_012")
def test_us03_block_validation_red_badge_xss_and_unblock(
    page,
    browser: Browser,
    vite_base_url: str,
    e2e_fixtures: dict[str, str],
    screenshot_dir: Path,
) -> None:
    """US-03 (AC-03,05,06,07): Chặn lý do khoảng trắng, hiện cảnh báo đỏ + chống XSS, xem & bỏ chặn."""
    task_key = e2e_fixtures["block_task_key"]
    xss_reason = "<script>window.__utaskXssExecuted = true;</script> Đang chờ API đối tác"

    login = LoginPage(page, vite_base_url, screenshot_dir)
    login.open()
    login.login(e2e_fixtures["member1_email"], e2e_fixtures["password"])
    login.expect_logged_in()

    member_board = ProjectBoardPage(page, vite_base_url, screenshot_dir)
    member_board.open(e2e_fixtures["project_id"])
    member_board.click_block_action(task_key)
    member_board.submit_block_reason("   ")
    member_board.expect_reason_error()

    member_board.submit_block_reason(xss_reason)
    member_board.expect_card_blocked(task_key, blocked=True)
    assert page.evaluate("() => window.__utaskXssExecuted === undefined")
    member_board.save_screenshot("us03_blocked_red_badge.png")

    leader_context = browser.new_context(viewport={"width": 1440, "height": 900})
    try:
        leader_tab = leader_context.new_page()
        leader_tab.set_default_timeout(15_000)
        leader_login = LoginPage(leader_tab, vite_base_url, screenshot_dir)
        leader_login.open()
        leader_login.login(e2e_fixtures["leader_email"], e2e_fixtures["password"])
        leader_login.expect_logged_in()

        leader_board = ProjectBoardPage(leader_tab, vite_base_url, screenshot_dir)
        leader_board.open(e2e_fixtures["project_id"])
        leader_board.expect_card_blocked(task_key, blocked=True)

        leader_board.open_issue_panel(task_key)
        panel = IssuePanelPage(leader_tab, vite_base_url, screenshot_dir)
        panel.expect_blocked_reason(task_key, xss_reason)
        assert leader_tab.evaluate("() => window.__utaskXssExecuted === undefined")
        panel.close(task_key)

        leader_board.unblock_card(task_key)
        leader_board.expect_card_blocked(task_key, blocked=False)
    finally:
        leader_context.close()


@pytest.mark.case_id("TC_US02_015")
def test_us02_ai_backlog_cancel_and_selective_confirm(
    page,
    browser: Browser,
    vite_base_url: str,
    e2e_fixtures: dict[str, str],
    screenshot_dir: Path,
) -> None:
    """US-02 (AC-02,05,07,08): Member không thấy nút AI; Leader hủy không tạo, chọn lọc tạo thật."""
    member_context = browser.new_context(viewport={"width": 1440, "height": 900})
    try:
        member_tab = member_context.new_page()
        member_tab.set_default_timeout(15_000)
        member_login = LoginPage(member_tab, vite_base_url, screenshot_dir)
        member_login.open()
        member_login.login(e2e_fixtures["member1_email"], e2e_fixtures["password"])
        member_login.expect_logged_in()

        member_backlog = ProjectBacklogPage(member_tab, vite_base_url, screenshot_dir)
        member_backlog.open(e2e_fixtures["project_id"])
        member_backlog.expect_ai_button_visible(False)
    finally:
        member_context.close()

    def _fulfill_ai(route: Route) -> None:
        if route.request.method == "POST":
            route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps(_ai_stub_payload(), ensure_ascii=False),
            )
            return
        route.continue_()

    page.route("**/api/ai/v1/requests*", _fulfill_ai)

    login = LoginPage(page, vite_base_url, screenshot_dir)
    login.open()
    login.login(e2e_fixtures["leader_email"], e2e_fixtures["password"])
    login.expect_logged_in()

    backlog = ProjectBacklogPage(page, vite_base_url, screenshot_dir)
    backlog.open(e2e_fixtures["project_id"])
    backlog.expect_ai_button_visible(True)

    # First run: generate then Cancel -> zero tasks created in official backlog.
    backlog.open_ai_backlog_dialog()
    backlog.generate_ai_proposals()
    backlog.cancel_ai_proposals()
    backlog.expect_issue_title_visible("Đề xuất AI gốc #1", visible=False)
    backlog.expect_issue_title_visible("Đề xuất AI bị bỏ chọn #2", visible=False)

    # Second run: uncheck item 2, edit item 1, confirm -> real POST creates only item 1.
    edited_title = f"Task AI đã duyệt ({e2e_fixtures['tag']})"
    backlog.open_ai_backlog_dialog()
    backlog.generate_ai_proposals()
    backlog.toggle_proposal(2)
    backlog.edit_proposal_title(1, edited_title)
    backlog.confirm_selected_proposals(expected_count=1)

    backlog.expect_issue_title_visible(edited_title, visible=True)
    backlog.expect_issue_title_visible("Đề xuất AI bị bỏ chọn #2", visible=False)
    backlog.save_screenshot("us02_ai_selective_backlog.png")

    page.reload(wait_until="domcontentloaded")
    backlog.expect_issue_title_visible(edited_title, visible=True)
    backlog.expect_issue_title_visible("Đề xuất AI bị bỏ chọn #2", visible=False)


@pytest.mark.case_id("TC_US01_015")
@pytest.mark.xfail(
    strict=True,
    reason=(
        "BUG-01: workspaceAdapters.ts hardcodes gitLinks=[] in real Work mode "
        "so confirmed GitHub PR #42 in DB does not appear inside IssuePanel."
    ),
)
def test_us01_issue_panel_displays_github_links_real_mode(
    page,
    vite_base_url: str,
    e2e_fixtures: dict[str, str],
    screenshot_dir: Path,
) -> None:
    """US-01 (AC-04): Kiểm chứng lỗi BUG-01 khi mở IssuePanel ở chế độ Work thật."""
    login = LoginPage(page, vite_base_url, screenshot_dir)
    login.open()
    login.login(e2e_fixtures["member1_email"], e2e_fixtures["password"])
    login.expect_logged_in()

    board = ProjectBoardPage(page, vite_base_url, screenshot_dir)
    board.open(e2e_fixtures["project_id"])
    board.open_issue_panel(e2e_fixtures["github_task_key"])

    panel = IssuePanelPage(page, vite_base_url, screenshot_dir)
    panel.expect_open(e2e_fixtures["github_task_key"])
    panel.save_screenshot("us01_bug_github_panel.png")
    panel.expect_github_link_text(e2e_fixtures["github_task_key"], "pull/42")
