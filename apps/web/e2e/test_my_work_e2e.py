"""My Work (student home) browser journeys against the real Work backend (T3, browser layer)."""

from __future__ import annotations

import re
from datetime import timedelta
from pathlib import Path

import pytest
from pages import MyWorkPage, ProjectBoardPage
from playwright.sync_api import Page, expect
from work_api_support import WorkProject, WorkWorld, eventually, ok, today_vn

expect.set_options(timeout=15_000)


@pytest.mark.case_id("WORK_MY_WORK_BROWSER")
def test_my_work_tabs_group_assigned_tasks_by_due_date(
    page: Page,
    vite_base_url: str,
    screenshot_dir: Path,
    sign_in,
    work_world: WorkWorld,
    project: WorkProject,
) -> None:
    today = today_vn()
    leader = work_world.actor("leader")
    due_today = project.task(
        assignees=["member"], title="Việc đến hạn hôm nay", due_date=today.isoformat()
    )
    late_seed = project.task(
        assignees=["member"], title="Việc đã quá hạn", due_date=today.isoformat()
    )
    late = ok(
        leader.write(
            "PATCH",
            f"/api/work/tasks/{late_seed['id']}/",
            {
                "expected_version": late_seed["version"],
                "due_date": (today - timedelta(days=2)).isoformat(),
            },
        )
    )
    undated_seed = project.task(
        assignees=["member"], title="Việc chưa đặt hạn", due_date=today.isoformat()
    )
    undated = ok(
        leader.write(
            "PATCH",
            f"/api/work/tasks/{undated_seed['id']}/",
            {"expected_version": undated_seed["version"], "due_date": None},
        )
    )
    project.task(assignees=["member_b"], title="Việc của người khác", due_date=today.isoformat())

    sign_in("member")
    my_work = MyWorkPage(page, vite_base_url, screenshot_dir)
    my_work.open()
    for tab, shown, hidden in [
        ("Hôm nay", due_today, [late, undated]),
        ("Quá hạn", late, [due_today, undated]),
        ("Chưa đặt hạn", undated, [due_today, late]),
    ]:
        my_work.select_tab(tab)
        expect(my_work.tasks.get_by_text(shown["title"])).to_be_visible()
        for other in hidden:
            expect(my_work.tasks.get_by_text(other["title"])).to_have_count(0)
    expect(my_work.tasks.get_by_text("Việc của người khác")).to_have_count(0)


@pytest.mark.case_id("WORK_MY_WORK_BROWSER")
def test_my_work_sprint_card_shows_progress_and_opens_the_board(
    page: Page, vite_base_url: str, screenshot_dir: Path, sign_in, project: WorkProject
) -> None:
    sized, other = project.task(assignees=["member"], story_points=3), project.task(story_points=5)
    project.active_sprint(task_ids=[sized["id"], other["id"]])
    identifier = project.data["identifier"]

    sign_in("member")
    my_work = MyWorkPage(page, vite_base_url, screenshot_dir)
    my_work.open()
    card = (
        my_work.sprint_cards()
        .get_by_role("listitem")
        .filter(has=page.get_by_role("progressbar", name=re.compile(identifier)))
    )
    expect(card).to_contain_text("0/8 SP")
    card.get_by_role("link", name="Vào Board").click()
    expect(page).to_have_url(re.compile(rf"/projects/{project.id}/board$"))
    ProjectBoardPage(page, vite_base_url, screenshot_dir).expect_create_issue_visible(False)


@pytest.mark.case_id("WORK_CACHE_BROWSER")
def test_finishing_a_task_on_the_board_updates_my_work_without_a_reload(
    page: Page,
    vite_base_url: str,
    screenshot_dir: Path,
    sign_in,
    work_world: WorkWorld,
    project: WorkProject,
) -> None:
    """In-app return trip: Trang chủ -> board -> finish own issue -> Trang chủ (client cache kept)."""
    title = "Việc sẽ hoàn thành trên bảng"
    task = project.task(assignees=["member"], title=title, due_date=today_vn().isoformat())
    project.active_sprint(task_ids=[task["id"]])

    sign_in("member")
    my_work = MyWorkPage(page, vite_base_url, screenshot_dir)
    my_work.open()
    my_work.select_tab("Hôm nay")
    expect(my_work.tasks.get_by_text(title)).to_be_visible()

    identifier = project.data["identifier"]
    card = (
        my_work.sprint_cards()
        .get_by_role("listitem")
        .filter(has=page.get_by_role("progressbar", name=re.compile(identifier)))
    )
    card.get_by_role("link", name="Vào Board").click()
    board = ProjectBoardPage(page, vite_base_url, screenshot_dir)
    expect(board.card(task["code"])).to_be_visible()
    page.get_by_role("button", name=f"Thao tác cho {task['code']}").click()
    page.get_by_role("menuitem", name="Chuyển sang Done").click()
    expect(
        board.column("Done").locator(f'article[data-issue-key="{task["code"]}"]')
    ).to_be_visible()
    stored = eventually(
        lambda: ok(work_world.actor("leader").get(f"/api/work/tasks/{task['id']}/")),
        lambda t: t["completed_at"] is not None,
    )
    assert stored["completed_at"] is not None

    my_work.open_sidebar_home()
    my_work.select_tab("Hôm nay")
    expect(my_work.tasks.get_by_text(title)).to_have_count(0)
