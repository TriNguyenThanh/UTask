"""T5 — The same core student journey on every browser engine Playwright supports.

An engine that is not installed is reported as SKIPPED with the reason `ENVIRONMENT BLOCKED`; it is never
counted as a pass. Only engines that really launched produce a result.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from pages import IssuePanelPage, LoginPage, ProjectBoardPage
from playwright.sync_api import Page, expect
from work_api_support import WorkProject, WorkWorld

expect.set_options(timeout=15_000)

ENGINES = [pytest.param(name, id=name) for name in ("chromium", "firefox", "webkit")]


@pytest.mark.case_id("T5_QUALITY_CROSS_BROWSER")
@pytest.mark.parametrize("engine_page", ENGINES, indirect=True)
def test_member_signs_in_opens_the_board_and_reads_an_issue_on_each_engine(
    engine_page: Page,
    vite_base_url: str,
    screenshot_dir: Path,
    work_world: WorkWorld,
    project: WorkProject,
) -> None:
    task = project.task(assignees=["member"], title="Việc kiểm tra trình duyệt")
    project.active_sprint(task_ids=[task["id"]])

    login = LoginPage(engine_page, vite_base_url, screenshot_dir)
    login.open()
    login.login(work_world.email("member"), work_world.password)
    login.expect_logged_in()
    expect(engine_page.get_by_role("heading", name="Bàn làm việc của tôi", level=1)).to_be_visible()

    board = ProjectBoardPage(engine_page, vite_base_url, screenshot_dir)
    board.open(project.id)
    board.open_issue_panel(task["code"])
    IssuePanelPage(engine_page, vite_base_url, screenshot_dir).expect_open(task["code"])
    engine_page.keyboard.press("Escape")
    expect(engine_page.get_by_role("dialog")).to_be_hidden()
    expect(engine_page).to_have_url(re.compile(r"/board"))


@pytest.mark.case_id("T5_QUALITY_CROSS_BROWSER")
@pytest.mark.parametrize("engine_page", ENGINES, indirect=True)
def test_leader_creates_an_issue_on_each_engine(
    engine_page: Page,
    vite_base_url: str,
    screenshot_dir: Path,
    work_world: WorkWorld,
    project: WorkProject,
) -> None:
    seed_task = project.task()
    project.active_sprint(task_ids=[seed_task["id"]])
    login = LoginPage(engine_page, vite_base_url, screenshot_dir)
    login.open()
    login.login(work_world.email("leader"), work_world.password)
    login.expect_logged_in()
    board = ProjectBoardPage(engine_page, vite_base_url, screenshot_dir)
    board.open(project.id)
    title = f"Issue tạo trên {engine_page.context.browser.browser_type.name}"
    board.create_issue_in_sprint(
        title=title,
        description="Nhập bằng giao diện",
        points="2",
        assignee_name="Trần Thành Viên Được Giao",
        sprint_reason="Bổ sung",
    )
    expect(board.card_by_title(title)).to_be_visible()
