"""Project workspace browser journeys against the real Work backend (T3, browser layer).

State is prepared through the real API (one fresh Project per test) and every outcome is confirmed
back from the backend, so a pass proves both the screen and the stored result.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from pages import IssuePanelPage, ProjectBoardPage, ProjectInfoPage
from playwright.sync_api import Page, expect
from work_api_support import WorkProject, WorkWorld, eventually, ok

MEMBER_NAME = "Trần Thành Viên Được Giao"
NOT_FOUND_TEXT = "Không tìm thấy"

expect.set_options(timeout=15_000)


def _move(world: WorkWorld, project: WorkProject, task: dict, group: str) -> dict:
    return ok(
        world.actor("leader").write(
            "PATCH",
            f"/api/work/tasks/{task['id']}/transition/",
            {"expected_version": task["version"], "target_state_id": project.state_id(group)},
        )
    )


def _fresh(world: WorkWorld, task: dict) -> dict:
    return ok(world.actor("leader").get(f"/api/work/tasks/{task['id']}/"))


@pytest.mark.case_id("WORK_BOARD_BROWSER")
def test_board_places_backend_tasks_in_their_state_columns(
    page: Page,
    vite_base_url: str,
    screenshot_dir: Path,
    sign_in,
    work_world: WorkWorld,
    project: WorkProject,
) -> None:
    waiting, working, finished = project.task(), project.task(), project.task()
    working = _move(work_world, project, working, "STARTED")
    finished = _move(work_world, project, finished, "COMPLETED")
    project.active_sprint(task_ids=[waiting["id"], working["id"], finished["id"]])

    sign_in("leader")
    board = ProjectBoardPage(page, vite_base_url, screenshot_dir)
    board.open(project.id)
    expect(
        board.column("Backlog").locator(f'article[data-issue-key="{waiting["code"]}"]')
    ).to_be_visible()
    expect(
        board.column("In Progress").locator(f'article[data-issue-key="{working["code"]}"]')
    ).to_be_visible()
    expect(
        board.column("Done").locator(f'article[data-issue-key="{finished["code"]}"]')
    ).to_be_visible()
    expect(board.column("Code Review").get_by_text("Không có issue")).to_be_visible()


@pytest.mark.case_id("WORK_BOARD_BROWSER")
@pytest.mark.parametrize(
    ("actor", "title"),
    [("leader", "Chưa có Sprint đang chạy"), ("member", "Chưa có Sprint đang chạy")],
    ids=["leader", "member"],
)
def test_board_without_an_active_sprint_explains_why(
    page: Page,
    vite_base_url: str,
    screenshot_dir: Path,
    sign_in,
    project: WorkProject,
    actor: str,
    title: str,
) -> None:
    sign_in(actor)
    board = ProjectBoardPage(page, vite_base_url, screenshot_dir)
    board.open(project.id)
    board.expect_empty_state(title)


@pytest.mark.case_id("WORK_BOARD_BROWSER")
def test_leader_creates_an_issue_in_the_active_sprint_and_the_backend_stores_it(
    page: Page,
    vite_base_url: str,
    screenshot_dir: Path,
    sign_in,
    work_world: WorkWorld,
    project: WorkProject,
) -> None:
    seed_task = project.task()
    sprint = project.active_sprint(task_ids=[seed_task["id"]])
    sign_in("leader")
    board = ProjectBoardPage(page, vite_base_url, screenshot_dir)
    board.open(project.id)

    title = f"Issue từ giao diện {sprint['id'][:6]}"
    board.create_issue_in_sprint(
        title=title,
        description="Mô tả nhập từ trình duyệt",
        points="5",
        assignee_name=MEMBER_NAME,
        sprint_reason="Bổ sung theo yêu cầu",
    )
    expect(board.card_by_title(title)).to_be_visible()

    stored = [
        t
        for t in ok(work_world.actor("leader").get(f"/api/work/projects/{project.id}/tasks/"))
        if t["title"] == title
    ]
    assert len(stored) == 1
    assert (stored[0]["story_points"], stored[0]["assignee_ids"]) == (5, [work_world.uid("member")])
    in_sprint = ok(
        work_world.actor("leader").get(
            f"/api/work/projects/{project.id}/tasks/?sprint_id={sprint['id']}"
        )
    )
    assert stored[0]["id"] in {t["id"] for t in in_sprint}


@pytest.mark.case_id("WORK_BOARD_BROWSER")
def test_member_cannot_create_issues_but_opens_the_issue_panel(
    page: Page, vite_base_url: str, screenshot_dir: Path, sign_in, project: WorkProject
) -> None:
    task = project.task(assignees=["member"])
    project.active_sprint(task_ids=[task["id"]])
    sign_in("member")
    board = ProjectBoardPage(page, vite_base_url, screenshot_dir)
    board.open(project.id)
    board.expect_create_issue_visible(False)
    page.get_by_role("button", name=re.compile(f"Mở chi tiết issue {task['code']}")).click()
    IssuePanelPage(page, vite_base_url, screenshot_dir).expect_open(task["code"])


@pytest.mark.case_id("WORK_BOARD_BROWSER")
def test_card_menu_moves_an_own_issue_and_the_backend_agrees(
    page: Page,
    vite_base_url: str,
    screenshot_dir: Path,
    sign_in,
    work_world: WorkWorld,
    project: WorkProject,
) -> None:
    task = project.task(assignees=["member"])
    project.active_sprint(task_ids=[task["id"]])
    sign_in("member")
    board = ProjectBoardPage(page, vite_base_url, screenshot_dir)
    board.open(project.id)
    page.get_by_role("button", name=f"Thao tác cho {task['code']}").click()
    page.get_by_role("menuitem", name="Chuyển sang Done").click()
    expect(
        board.column("Done").locator(f'article[data-issue-key="{task["code"]}"]')
    ).to_be_visible()
    moved = eventually(lambda: _fresh(work_world, task), lambda t: t["completed_at"] is not None)
    assert moved["state_id"] == project.state_id("COMPLETED")
    assert moved["completed_at"] is not None


@pytest.mark.case_id("WORK_BOARD_BROWSER")
def test_dragging_a_card_to_another_column_persists_on_the_backend(
    page: Page,
    vite_base_url: str,
    screenshot_dir: Path,
    sign_in,
    work_world: WorkWorld,
    project: WorkProject,
) -> None:
    task = project.task()
    project.active_sprint(task_ids=[task["id"]])
    sign_in("leader")
    board = ProjectBoardPage(page, vite_base_url, screenshot_dir)
    board.open(project.id)
    board.card(task["code"]).drag_to(board.column("In Progress"))
    expect(
        board.column("In Progress").locator(f'article[data-issue-key="{task["code"]}"]')
    ).to_be_visible()
    stored = eventually(
        lambda: _fresh(work_world, task), lambda t: t["state_id"] != task["state_id"]
    )
    assert stored["state_id"] == project.state_id("STARTED")


@pytest.mark.case_id("WORK_INFO_BROWSER")
def test_project_dashboard_matches_the_backend_totals(
    page: Page,
    vite_base_url: str,
    screenshot_dir: Path,
    sign_in,
    work_world: WorkWorld,
    project: WorkProject,
) -> None:
    done, _open_task, _other = (
        project.task(story_points=5),
        project.task(story_points=3),
        project.task(),
    )
    _move(work_world, project, done, "COMPLETED")
    totals = ok(work_world.actor("leader").get(f"/api/work/projects/{project.id}/dashboard/"))[
        "totals"
    ]

    sign_in("leader")
    info = ProjectInfoPage(page, vite_base_url, screenshot_dir)
    info.open(project.id)
    expect(info.metric("Việc xong")).to_have_text(
        f"{totals['completed_work_item_count']}/{totals['work_item_count']}"
    )
    expect(info.metric("Điểm xong")).to_have_text(
        f"{totals['completed_estimate_points']}/{totals['known_estimate_points']}"
    )
    expect(info.metric("Chưa ước lượng")).to_have_text(str(totals["unestimated_count"]))


@pytest.mark.case_id("WORK_INFO_BROWSER")
def test_leader_archives_and_restores_the_project_from_the_info_page(
    page: Page, vite_base_url: str, screenshot_dir: Path, sign_in, project: WorkProject
) -> None:
    task = project.task()
    project.active_sprint(task_ids=[task["id"]])
    sign_in("leader")
    info = ProjectInfoPage(page, vite_base_url, screenshot_dir)
    info.open(project.id)
    info.archive_or_restore(archive=True)
    expect(page.get_by_role("button", name="Mở lại dự án")).to_be_visible()
    assert project.reload()["archived_at"] is not None

    board = ProjectBoardPage(page, vite_base_url, screenshot_dir)
    board.open(project.id)
    board.expect_create_issue_visible(False)

    info.open(project.id)
    info.archive_or_restore(archive=False)
    expect(page.get_by_role("button", name="Lưu trữ dự án")).to_be_visible()
    assert project.reload()["archived_at"] is None


@pytest.mark.case_id("WORK_INFO_BROWSER")
def test_member_does_not_get_the_archive_control(
    page: Page, vite_base_url: str, screenshot_dir: Path, sign_in, project: WorkProject
) -> None:
    sign_in("member")
    info = ProjectInfoPage(page, vite_base_url, screenshot_dir)
    info.open(project.id)
    expect(page.get_by_role("button", name="Lưu trữ dự án")).to_be_hidden()
    expect(page.get_by_role("button", name="Sửa thông tin")).to_be_hidden()


@pytest.mark.case_id("WORK_ACCESS_BROWSER")
@pytest.mark.parametrize("actor", ["ex_member", "outsider"])
def test_direct_project_link_is_not_found_for_people_outside_the_project(
    page: Page, sign_in, vite_base_url: str, project: WorkProject, actor: str
) -> None:
    sign_in(actor)
    page.goto(f"{vite_base_url}/projects/{project.id}/board")
    expect(page.get_by_text(NOT_FOUND_TEXT).first).to_be_visible()
    expect(page.locator("article[data-issue-key]")).to_have_count(0)
