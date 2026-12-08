"""T5 — Interaction quality: cancelling, double submits, browser history, deep links and in-app cache freshness."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from pages import IssuePanelPage, ProjectBoardPage, ProjectInfoPage
from playwright.sync_api import Page, expect
from work_api_support import WorkProject, WorkWorld, ok, today_vn

expect.set_options(timeout=15_000)

MEMBER_NAME = "Trần Thành Viên Được Giao"


@pytest.mark.case_id("T5_QUALITY_UX_CANCEL")
def test_cancelling_the_archive_confirmation_keeps_the_project_active(
    page: Page, vite_base_url: str, screenshot_dir: Path, sign_in, project: WorkProject
) -> None:
    sign_in("leader")
    info = ProjectInfoPage(page, vite_base_url, screenshot_dir)
    info.open(project.id)
    page.get_by_role("button", name="Lưu trữ dự án").click()
    dialog = page.get_by_role("dialog")
    expect(dialog).to_be_visible()
    dialog.get_by_role("button", name=re.compile(r"^(Hủy|Huỷ|Đóng)")).first.click()
    expect(dialog).to_be_hidden()
    expect(page.get_by_role("button", name="Lưu trữ dự án")).to_be_visible()
    assert project.reload()["archived_at"] is None


@pytest.mark.case_id("T5_QUALITY_UX_DOUBLE_SUBMIT")
def test_double_clicking_create_issue_creates_exactly_one_issue(
    page: Page,
    vite_base_url: str,
    screenshot_dir: Path,
    sign_in,
    work_world: WorkWorld,
    project: WorkProject,
) -> None:
    seed_task = project.task()
    project.active_sprint(task_ids=[seed_task["id"]])
    sign_in("leader")
    board = ProjectBoardPage(page, vite_base_url, screenshot_dir)
    board.open(project.id)
    title = "Issue bấm đúp nút tạo"
    page.get_by_role("button", name="Tạo Issue").click()
    dialog = page.get_by_role("dialog")
    expect(dialog).to_be_visible()
    dialog.locator("#ci-title").fill(title)
    dialog.locator("#ci-description").fill("Kiểm tra gửi trùng")
    dialog.locator("#ci-points").fill("1")
    dialog.locator("#ci-due").fill(today_vn().isoformat())
    dialog.get_by_label(MEMBER_NAME).check()
    reason = dialog.locator("#ci-sprint-reason")
    if reason.is_visible():
        reason.fill("Bổ sung")
    dialog.get_by_role("button", name="Tạo Issue").dblclick()
    expect(dialog).to_be_hidden()
    expect(board.card_by_title(title)).to_have_count(1)
    stored = [
        t
        for t in ok(work_world.actor("leader").get(f"/api/work/projects/{project.id}/tasks/"))
        if t["title"] == title
    ]
    assert len(stored) == 1, f"bấm đúp tạo {len(stored)} issue"


@pytest.mark.case_id("T5_QUALITY_UX_HISTORY")
def test_browser_back_and_forward_move_between_project_tabs(
    page: Page, vite_base_url: str, screenshot_dir: Path, sign_in, project: WorkProject
) -> None:
    sign_in("leader")
    ProjectBoardPage(page, vite_base_url, screenshot_dir).open(project.id)
    page.get_by_role("link", name="Backlog", exact=True).click()
    expect(page).to_have_url(re.compile(r"/backlog$"))
    page.get_by_role("link", name="Thông tin", exact=True).click()
    expect(page).to_have_url(re.compile(r"/info$"))

    page.go_back()
    expect(page).to_have_url(re.compile(r"/backlog$"))
    expect(page.get_by_label("Tìm kiếm issue")).to_be_visible()
    page.go_back()
    expect(page).to_have_url(re.compile(r"/board$"))
    page.go_forward()
    expect(page).to_have_url(re.compile(r"/backlog$"))


@pytest.mark.case_id("T5_QUALITY_UX_DEEPLINK")
def test_open_issue_link_survives_a_page_reload_and_closing_clears_the_link(
    page: Page, vite_base_url: str, screenshot_dir: Path, sign_in, project: WorkProject
) -> None:
    task = project.task(assignees=["member"], title="Việc mở bằng liên kết")
    project.active_sprint(task_ids=[task["id"]])
    sign_in("member")
    board = ProjectBoardPage(page, vite_base_url, screenshot_dir)
    board.open(project.id)
    board.open_issue_panel(task["code"])
    panel = IssuePanelPage(page, vite_base_url, screenshot_dir)
    panel.expect_open(task["code"])
    expect(page).to_have_url(re.compile(rf"issue={task['code']}"))

    page.reload()
    panel.expect_open(task["code"])
    panel.close(task["code"])
    expect(page).not_to_have_url(re.compile(r"issue="))


@pytest.mark.case_id("T5_QUALITY_UX_CACHE")
def test_issue_created_on_the_board_shows_in_the_backlog_without_a_reload(
    page: Page, vite_base_url: str, screenshot_dir: Path, sign_in, project: WorkProject
) -> None:
    seed_task = project.task(title="Issue đã có trong sprint")
    project.active_sprint(task_ids=[seed_task["id"]])
    sign_in("leader")
    board = ProjectBoardPage(page, vite_base_url, screenshot_dir)
    board.open(project.id)
    page.get_by_role("link", name="Backlog", exact=True).click()
    expect(page.get_by_text(seed_task["title"], exact=True)).to_be_visible()
    page.get_by_role("link", name="Bảng công việc", exact=True).click()
    expect(board.card(seed_task["code"])).to_be_visible()
    title = "Issue xem lại ở Backlog"
    board.create_issue_in_sprint(
        title=title,
        description="Kiểm tra bộ nhớ đệm",
        points="2",
        assignee_name=MEMBER_NAME,
        sprint_reason="Bổ sung",
    )
    expect(board.card_by_title(title)).to_be_visible()
    page.get_by_role("link", name="Backlog", exact=True).click()
    expect(page.get_by_text(title, exact=True)).to_be_visible()
