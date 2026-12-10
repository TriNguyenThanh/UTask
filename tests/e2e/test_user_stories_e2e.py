"""End-to-End Playwright UI test suite covering UTask US1-01 through US1-04 (POM)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from pages import (
    AgentChatPage,
    CourseTeamPage,
    IssuePanelPage,
    LoginPage,
    ProjectBoardPage,
)
from playwright.sync_api import Browser, Route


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


@pytest.mark.case_id("TC_US1_04_013")
def test_us05_student_joins_group_by_invite_code(
    page,
    vite_base_url: str,
    e2e_fixtures: dict[str, str],
    screenshot_dir: Path,
) -> None:
    """US1-04 (AC-02..04): Sinh viên nhập mã sai báo lỗi, nhập mã đúng vào nhóm & thấy dự án."""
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


@pytest.mark.case_id("TC_US1_03_014")
def test_us04_leader_creates_and_assigns_issue_member_cannot(
    page,
    browser: Browser,
    vite_base_url: str,
    e2e_fixtures: dict[str, str],
    screenshot_dir: Path,
) -> None:
    """US1-03 (AC-02,06,07): Leader tạo và gán issue trên Board; Member không có nút Tạo Issue."""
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

    member_context = browser.new_context(
        viewport={"width": 1440, "height": 900}, timezone_id="Asia/Ho_Chi_Minh"
    )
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


@pytest.mark.case_id("TC_US3_02_012")
def test_us03_block_validation_red_badge_xss_and_unblock(
    page,
    browser: Browser,
    vite_base_url: str,
    e2e_fixtures: dict[str, str],
    screenshot_dir: Path,
) -> None:
    """US3-02 (AC-03,05,06,07): Chặn lý do khoảng trắng, hiện cảnh báo đỏ + chống XSS, xem & bỏ chặn."""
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

    leader_context = browser.new_context(
        viewport={"width": 1440, "height": 900}, timezone_id="Asia/Ho_Chi_Minh"
    )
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


@pytest.mark.case_id("TC_US1_01_015")
def test_us01_issue_panel_displays_github_links_real_mode(
    page,
    vite_base_url: str,
    e2e_fixtures: dict[str, str],
    screenshot_dir: Path,
) -> None:
    """US1-01 (AC-04): Xác minh IssuePanel hiển thị liên kết Pull Request GitHub ở chế độ Work thật (tái kiểm BUG-01)."""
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


@pytest.mark.case_id("TC_US1_02_015")
def test_us02_agent_chat_draft_revise_cancel_and_apply_plan(
    page,
    vite_base_url: str,
    e2e_fixtures: dict[str, str],
    screenshot_dir: Path,
) -> None:
    """US1-02 (AC-02,04..07,10): UAssistant trả bản nháp kế hoạch, hủy/lưu sửa chọn lọc và áp dụng có biên nhận."""
    project_id = e2e_fixtures["project_id"]
    turn_id = str(uuid4())
    plan_id = str(uuid4())
    plan_id_v2 = str(uuid4())
    digest_v1 = "a" * 64
    digest_v2 = "b" * 64
    now = datetime.now(UTC)
    now_iso = now.isoformat()
    exp_iso = (now + timedelta(minutes=30)).isoformat()

    action_keep = {
        "action_id": "create_auth_api",
        "type": "create_task",
        "fields": {
            "title": "Xây dựng API xác thực người dùng",
            "type": "TASK",
            "priority": "HIGH",
            "story_points": 5,
        },
    }
    action_drop = {
        "action_id": "create_temp_doc",
        "type": "create_task",
        "fields": {
            "title": "Tài liệu nháp cần loại bỏ",
            "type": "TASK",
            "priority": "LOW",
            "story_points": 1,
        },
    }

    plan_v1 = {
        "plan_id": plan_id,
        "project_id": project_id,
        "version": 1,
        "digest": digest_v1,
        "actions": [action_keep, action_drop],
        "created_at": now_iso,
        "expires_at": exp_iso,
    }
    plan_v2 = {
        "plan_id": plan_id_v2,
        "parent_plan_id": plan_id,
        "project_id": project_id,
        "version": 2,
        "digest": digest_v2,
        "actions": [action_keep],
        "created_at": now_iso,
        "expires_at": exp_iso,
    }

    captured: dict[str, object] = {
        "turn_idem": None,
        "revised_actions": None,
        "apply_calls": [],
    }

    def handle_create_turn(route: Route) -> None:
        if route.request.method != "POST":
            route.continue_()
            return
        body = route.request.post_data_json or {}
        captured["turn_idem"] = route.request.headers.get("idempotency-key")
        session_id = body.get("session_id") or str(uuid4())
        captured["session_id"] = session_id
        route.fulfill(
            status=202,
            content_type="application/json",
            body=json.dumps(
                {
                    "turn_id": turn_id,
                    "session_id": session_id,
                    "project_id": project_id,
                    "status": "queued",
                    "created_at": now_iso,
                    "updated_at": now_iso,
                    "expires_at": exp_iso,
                    "result": None,
                }
            ),
        )

    def handle_turn_events(route: Route) -> None:
        session_id = str(captured.get("session_id") or uuid4())
        done_turn = {
            "turn_id": turn_id,
            "session_id": session_id,
            "project_id": project_id,
            "status": "succeeded",
            "created_at": now_iso,
            "updated_at": now_iso,
            "expires_at": exp_iso,
            "result": {
                "kind": "plan",
                "message": "Đã đề xuất 2 công việc nháp cho dự án.",
                "plan": plan_v1,
            },
        }
        sse_body = f"event: status\ndata: {json.dumps(done_turn, ensure_ascii=False)}\n\n"
        route.fulfill(status=200, content_type="text/event-stream; charset=utf-8", body=sse_body)

    def handle_revise_plan(route: Route) -> None:
        body = route.request.post_data_json or {}
        captured["revised_actions"] = body.get("actions", [])
        route.fulfill(status=200, content_type="application/json", body=json.dumps(plan_v2))

    def handle_apply_plan(route: Route) -> None:
        calls = captured["apply_calls"]
        assert isinstance(calls, list)
        calls.append(
            {
                "idem": route.request.headers.get("idempotency-key"),
                "body": route.request.post_data_json,
            }
        )
        envelope = {
            "success": True,
            "message": "Đã áp dụng kế hoạch AI vào dự án.",
            "data": {
                "plan_id": plan_id_v2,
                "project_id": project_id,
                "version": 2,
                "digest": digest_v2,
                "applied_at": now_iso,
                "board_revision": 2,
                "applied_count": 1,
                "results": [
                    {
                        "action_id": "create_auth_api",
                        "type": "create_task",
                        "resource_type": "task",
                        "resource_id": str(uuid4()),
                        "version": 1,
                        "task_code": "AI-101",
                        "title": "Xây dựng API xác thực người dùng",
                    }
                ],
            },
            "meta": None,
            "error": None,
        }
        route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps(envelope, ensure_ascii=False),
        )

    page.route("**/api/ai/v1/chat/turns", handle_create_turn)
    page.route(f"**/api/ai/v1/chat/turns/{turn_id}/events", handle_turn_events)
    page.route(f"**/api/ai/v1/chat/plans/{plan_id}/revisions", handle_revise_plan)
    page.route(f"**/api/work/projects/{project_id}/chat-plans/apply/", handle_apply_plan)

    login = LoginPage(page, vite_base_url, screenshot_dir)
    login.open()
    login.login(e2e_fixtures["leader_email"], e2e_fixtures["password"])
    login.expect_logged_in()

    board = ProjectBoardPage(page, vite_base_url, screenshot_dir)
    board.open(project_id)

    chat = AgentChatPage(page, vite_base_url, screenshot_dir)
    chat.open()
    chat.send_message("Đề xuất 2 công việc cho module xác thực.")
    chat.expect_plan_version(1)

    # AC-04 & AC-07: Draft proposal must not apply before explicit confirmation.
    assert captured["turn_idem"], "Expected Idempotency-Key header on chat turn creation"
    assert captured["apply_calls"] == []

    # AC-05 & AC-07: Removing an action marks draft dirty, blocks Apply; Cancel restores action 2.
    chat.remove_action(2)
    chat.expect_dirty_blocks_apply()
    chat.cancel_revision()
    chat.remove_action(2)
    chat.save_revision()
    chat.expect_plan_version(2)

    revised = captured["revised_actions"]
    assert isinstance(revised, list)
    assert len(revised) == 1
    assert revised[0]["action_id"] == "create_auth_api"

    # AC-06 & AC-10: Confirming sends Idempotency-Key + v2 digest and renders receipt.
    chat.apply_plan()
    chat.expect_applied_receipt(1, "AI-101")
    chat.save_screenshot("us02_agent_chat_applied_plan.png")

    apply_calls = captured["apply_calls"]
    assert isinstance(apply_calls, list)
    assert len(apply_calls) == 1
    assert apply_calls[0]["idem"], "Expected Idempotency-Key header on chat-plans/apply"
    assert apply_calls[0]["body"] == {
        "plan_id": plan_id_v2,
        "version": 2,
        "digest": digest_v2,
    }
    chat.close()
