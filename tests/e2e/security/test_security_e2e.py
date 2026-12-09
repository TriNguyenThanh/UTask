"""Playwright security E2E tests covering browser isolation, RBAC, IDOR, and stored XSS."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from pages import IssuePanelPage, LoginPage, ProjectBoardPage
from playwright.sync_api import Page, expect


@pytest.mark.case_id("TC_SEC01_014")
def test_sec01_014_browser_session_isolation_across_account_switch(
    page: Page,
    vite_base_url: str,
    screenshot_dir: Path,
    fixtures: dict,
) -> None:
    """Verify logout clears storage and the next account cannot read prior project data."""
    login_page = LoginPage(page, vite_base_url, screenshot_dir)
    board_page = ProjectBoardPage(page, vite_base_url, screenshot_dir)
    project_a_id = fixtures["project_a_id"]
    project_a_name = fixtures["project_a_name"]

    login_page.open()
    login_page.login(fixtures["leader_email"], fixtures["password"])
    login_page.expect_logged_in()

    board_page.open(project_a_id)
    expect(page.get_by_role("heading", name=project_a_name)).to_be_visible(timeout=15_000)

    login_page.logout(fixtures["leader_name"])
    storage_dump = page.evaluate(
        "() => JSON.stringify({local: {...localStorage}, session: {...sessionStorage}})"
    )
    for sensitive in (fixtures["leader_email"], project_a_id, project_a_name):
        assert sensitive not in storage_dump, f"Storage leaked {sensitive!r} after logout"

    login_page.login(fixtures["outsider_email"], fixtures["password"])
    login_page.expect_logged_in()

    page.goto(f"{vite_base_url}/projects", wait_until="domcontentloaded")
    expect(page.get_by_role("main").first).to_be_visible(timeout=15_000)
    assert project_a_name not in page.locator("body").inner_text()

    page.goto(f"{vite_base_url}/projects/{project_a_id}/board", wait_until="domcontentloaded")
    board_page.expect_project_not_found()
    assert project_a_name not in page.locator("body").inner_text()
    board_page.save_screenshot("sec01_014_session_isolation.png")


@pytest.mark.case_id("TC_SEC02_002")
def test_sec02_002_unauthenticated_guest_redirects_to_login(
    page: Page,
    vite_base_url: str,
    screenshot_dir: Path,
    fixtures: dict,
) -> None:
    """Verify unauthenticated visits to protected routes redirect to /login without leaks."""
    login_page = LoginPage(page, vite_base_url, screenshot_dir)
    project_a_id = fixtures["project_a_id"]
    section_id = fixtures["section_id"]
    protected_paths = [
        f"/projects/{project_a_id}/board",
        f"/projects/{project_a_id}/settings",
        f"/teacher/courses/{section_id}",
        "/admin/users",
        f"/courses/{section_id}/team",
    ]
    for route_path in protected_paths:
        page.goto(f"{vite_base_url}{route_path}", wait_until="domcontentloaded")
        expect(page).to_have_url(re.compile(r"/login(?:\?|$)"), timeout=15_000)
        body_text = page.locator("body").inner_text()
        assert fixtures["project_a_name"] not in body_text
        assert fixtures["section_name"] not in body_text
    login_page.save_screenshot("sec02_002_guest_redirect.png")


@pytest.mark.case_id("TC_SEC02_005")
def test_sec02_005_outsider_direct_project_url_idor_no_leak(
    page: Page,
    vite_base_url: str,
    screenshot_dir: Path,
    fixtures: dict,
) -> None:
    """Verify an outsider navigating directly to another project sees not-found and no name leak."""
    login_page = LoginPage(page, vite_base_url, screenshot_dir)
    board_page = ProjectBoardPage(page, vite_base_url, screenshot_dir)
    project_a_id = fixtures["project_a_id"]
    project_a_name = fixtures["project_a_name"]

    login_page.open()
    login_page.login(fixtures["outsider_email"], fixtures["password"])
    login_page.expect_logged_in()

    for suffix in ("board", "settings"):
        page.goto(
            f"{vite_base_url}/projects/{project_a_id}/{suffix}",
            wait_until="domcontentloaded",
        )
        board_page.expect_project_not_found()
        expect(page.get_by_text("Không tìm thấy trang", exact=True)).to_be_hidden()
        assert project_a_name not in page.locator("body").inner_text()
    board_page.save_screenshot("sec02_005_idor_no_leak.png")


@pytest.mark.case_id("TC_SEC02_008")
def test_sec02_008_member_hides_settings_tab_and_blocks_settings_route(
    page: Page,
    vite_base_url: str,
    screenshot_dir: Path,
    fixtures: dict,
) -> None:
    """Verify regular project members cannot see Settings tab or open /settings directly."""
    login_page = LoginPage(page, vite_base_url, screenshot_dir)
    board_page = ProjectBoardPage(page, vite_base_url, screenshot_dir)
    project_a_id = fixtures["project_a_id"]

    login_page.open()
    login_page.login(fixtures["member_email"], fixtures["password"])
    login_page.expect_logged_in()

    board_page.open(project_a_id)
    project_nav = page.get_by_role("navigation", name="Project navigation")
    expect(project_nav).to_be_visible(timeout=15_000)
    assert project_nav.get_by_role("link", name="Cài đặt").count() == 0

    page.goto(f"{vite_base_url}/projects/{project_a_id}/settings", wait_until="domcontentloaded")
    expect(page.get_by_role("heading", name="Không đủ quyền truy cập")).to_be_visible(
        timeout=15_000
    )
    board_page.save_screenshot("sec02_008_member_settings_blocked.png")


@pytest.mark.case_id("TC_SEC04_005")
def test_sec04_005_stored_xss_in_task_and_comment_does_not_execute(
    page: Page,
    vite_base_url: str,
    screenshot_dir: Path,
    fixtures: dict,
) -> None:
    """Verify stored XSS payloads in task title/description and comments stay inert in DOM."""
    dialogs: list[str] = []

    def _on_dialog(dialog) -> None:
        dialogs.append(dialog.message)
        dialog.dismiss()

    page.on("dialog", _on_dialog)
    login_page = LoginPage(page, vite_base_url, screenshot_dir)
    board_page = ProjectBoardPage(page, vite_base_url, screenshot_dir)
    issue_panel = IssuePanelPage(page, vite_base_url, screenshot_dir)
    project_a_id = fixtures["project_a_id"]
    task_key = fixtures["xss_task_key"]

    login_page.open()
    login_page.login(fixtures["member_email"], fixtures["password"])
    login_page.expect_logged_in()

    board_page.open(project_a_id)
    board_page.open_issue_panel(task_key)
    dialog = issue_panel.expect_open(task_key)
    expect(dialog.get_by_text("Bình luận kiểm thử XSS")).to_be_visible(timeout=15_000)

    assert dialogs == []
    assert page.evaluate("() => window.__xss") is None
    assert page.locator("article script, [role='dialog'] script").count() == 0
    assert json.loads(page.evaluate("() => JSON.stringify(typeof window.__xss)")) == "undefined"
    issue_panel.save_screenshot("sec04_005_stored_xss_neutralized.png")
