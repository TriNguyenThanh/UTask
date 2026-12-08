"""T5 — Responsive layout in a real browser at mobile, tablet and desktop widths.

Each test case runs once per viewport (the `page` fixture takes the viewport as an indirect parameter), so
the report counts test cases and executions separately. Desktop layout is not required to match mobile; a
case passes only when the core action is actually usable at that width.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from pages import IssuePanelPage, LoginPage, MyWorkPage, ProjectBoardPage
from playwright.sync_api import Page, expect
from ui_quality_support import DESKTOP, VIEWPORTS, Screen, layout_problems, student_screens
from work_api_support import WorkProject, WorkWorld, ok

expect.set_options(timeout=15_000)

RESPONSIVE = [pytest.param(viewport, id=viewport_id) for viewport, viewport_id in VIEWPORTS]
MEMBER_NAME = "Trần Thành Viên Được Giao"


def _wide(page: Page) -> bool:
    return (page.viewport_size or DESKTOP)[
        "width"
    ] >= 1024  # Tailwind `lg`: sidebar is docked from here up.


@pytest.mark.case_id("T5_QUALITY_RESPONSIVE_NAV")
@pytest.mark.parametrize("page", RESPONSIVE, indirect=True)
def test_primary_navigation_is_docked_on_desktop_and_a_drawer_on_smaller_screens(
    page: Page, sign_in
) -> None:
    sign_in("member")
    sidebar = page.get_by_label("Điều hướng chính").first
    menu = page.get_by_role("button", name="Mở điều hướng")
    if _wide(page):
        expect(sidebar).to_be_visible()
        expect(menu).to_be_hidden()
        return

    expect(sidebar).to_be_hidden()
    expect(menu).to_be_visible()
    menu.click()
    expect(page.get_by_label("Điều hướng chính").filter(visible=True).first).to_be_visible()
    page.get_by_role("link", name="Môn học", exact=True).first.click()
    expect(page).to_have_url(re.compile(r"/courses$"))
    expect(page.get_by_role("heading", name="Môn học", level=1)).to_be_visible()
    expect(page.get_by_label("Điều hướng chính").filter(visible=True)).to_have_count(
        0
    )  # the drawer closes


@pytest.mark.case_id("T5_QUALITY_RESPONSIVE_LAYOUT")
@pytest.mark.parametrize("page", RESPONSIVE, indirect=True)
def test_student_screens_do_not_scroll_sideways_or_cut_off_controls(
    page: Page, vite_base_url: str, sign_in, work_world: WorkWorld, project: WorkProject
) -> None:
    task = project.task(assignees=["member"], title="Việc kiểm tra bố cục")
    project.active_sprint(task_ids=[task["id"]])
    sign_in("leader")
    class_id = work_world.fixtures["main"]["class_id"]
    problems: dict[str, list[str]] = {}
    for screen in student_screens(project.id, class_id, task["code"]):
        screen.open(page, vite_base_url)
        page.wait_for_load_state("networkidle")
        found = layout_problems(page)
        if found:
            problems[screen.key] = found
    assert not problems, problems


@pytest.mark.case_id("T5_QUALITY_RESPONSIVE_LAYOUT")
@pytest.mark.parametrize("page", RESPONSIVE, indirect=True)
def test_teacher_screens_do_not_scroll_sideways_or_cut_off_controls(
    page: Page, vite_base_url: str, screenshot_dir: Path, work_world: WorkWorld
) -> None:
    login = LoginPage(page, vite_base_url, screenshot_dir)
    login.open()
    login.login(work_world.email("teacher"), work_world.password)
    login.expect_logged_in()
    class_id = work_world.fixtures["main"]["class_id"]
    course = f"/teacher/courses/{class_id}"
    problems: dict[str, list[str]] = {}
    for screen in (
        Screen("teacher-home", "/teacher", "region", "Danh sách lớp"),
        Screen("teacher-courses", "/teacher/courses", "searchbox", "Tìm lớp"),
        Screen("teacher-overview", course, "region", "Chỉ số của lớp"),
        Screen("teacher-students", f"{course}/students", "link", "Nhập danh sách"),
        Screen("teacher-teams", f"{course}/teams", "region", "Chỉ số nhóm"),
        Screen("teacher-oversight", f"{course}/oversight", "region", "Tóm tắt giám sát"),
    ):
        screen.open(page, vite_base_url)
        page.wait_for_load_state("networkidle")
        found = layout_problems(page)
        if found:
            problems[screen.route] = found
            page.screenshot(
                path=str(
                    screenshot_dir / f"T5_QUALITY_{screen.key}_{page.viewport_size['width']}.png"
                )
            )
    assert not problems, problems


@pytest.mark.case_id("T5_QUALITY_RESPONSIVE_LOGIN")
@pytest.mark.parametrize("page", RESPONSIVE, indirect=True)
def test_login_form_is_fully_reachable_and_submits_with_the_keyboard(
    page: Page, vite_base_url: str, screenshot_dir: Path, work_world: WorkWorld
) -> None:
    login = LoginPage(page, vite_base_url, screenshot_dir)
    login.open()
    email = page.get_by_label("Email trường học", exact=True)
    password = page.get_by_label("Mật khẩu", exact=True)
    submit = page.get_by_role("button", name="Đăng nhập", exact=True)
    for control in (email, password, submit):
        control.scroll_into_view_if_needed()
        box = control.bounding_box()
        assert (
            box is not None
            and box["x"] >= 0
            and box["x"] + box["width"] <= page.viewport_size["width"] + 1
        )
    assert not layout_problems(page)

    email.fill(work_world.email("member"))
    password.fill(work_world.password)
    password.press("Enter")
    login.expect_logged_in()


@pytest.mark.case_id("T5_QUALITY_RESPONSIVE_BOARD")
@pytest.mark.parametrize("page", RESPONSIVE, indirect=True)
def test_board_card_opens_a_dialog_that_fits_the_screen_and_closes_with_escape(
    page: Page, vite_base_url: str, screenshot_dir: Path, sign_in, project: WorkProject
) -> None:
    task = project.task(assignees=["member"], title="Việc mở chi tiết trên mọi màn hình")
    project.active_sprint(task_ids=[task["id"]])
    sign_in("member")
    board = ProjectBoardPage(page, vite_base_url, screenshot_dir)
    board.open(project.id)
    card = board.card(task["code"])
    card.scroll_into_view_if_needed()
    expect(card).to_be_visible()
    board.open_issue_panel(task["code"])

    dialog = IssuePanelPage(page, vite_base_url, screenshot_dir).expect_open(task["code"])
    viewport = page.viewport_size
    box = dialog.bounding_box()
    assert box is not None
    assert box["x"] >= -1 and box["x"] + box["width"] <= viewport["width"] + 1, box
    assert box["y"] >= -1 and box["y"] + box["height"] <= viewport["height"] + 1, box
    close = dialog.get_by_role("button", name="Đóng chi tiết issue")
    close_box = close.bounding_box()
    assert close_box is not None and 0 <= close_box["x"] <= viewport["width"]
    page.keyboard.press("Escape")
    expect(dialog).to_be_hidden()
    board.save_screenshot(f"T5_QUALITY_RESPONSIVE_BOARD_{viewport['width']}.png")


@pytest.mark.case_id("T5_QUALITY_RESPONSIVE_BOARD")
@pytest.mark.parametrize("page", RESPONSIVE, indirect=True)
def test_leader_creates_an_issue_from_the_board_and_the_backend_stores_it(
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
    width = page.viewport_size["width"]
    title = f"Issue tạo ở màn hình {width}px"
    board.create_issue_in_sprint(
        title=title,
        description="Nhập bằng giao diện",
        points="3",
        assignee_name=MEMBER_NAME,
        sprint_reason="Bổ sung đầu kỳ",
    )
    expect(board.card_by_title(title)).to_be_visible()
    stored = [
        t
        for t in ok(work_world.actor("leader").get(f"/api/work/projects/{project.id}/tasks/"))
        if t["title"] == title
    ]
    assert len(stored) == 1


@pytest.mark.case_id("T5_QUALITY_RESPONSIVE_MYWORK")
@pytest.mark.parametrize("page", RESPONSIVE, indirect=True)
def test_my_work_tabs_and_sprint_card_stay_operable(
    page: Page, vite_base_url: str, screenshot_dir: Path, sign_in, project: WorkProject
) -> None:
    sized = project.task(assignees=["member"], story_points=2, title="Việc có điểm")
    project.active_sprint(task_ids=[sized["id"]])
    sign_in("member")
    my_work = MyWorkPage(page, vite_base_url, screenshot_dir)
    my_work.open()
    for tab in ("Tuần này", "Quá hạn", "Chưa đặt hạn", "Hôm nay"):
        my_work.select_tab(tab)
    link = my_work.sprint_cards().get_by_role("link", name="Vào Board").first
    link.scroll_into_view_if_needed()
    expect(link).to_be_visible()
    link.click()
    expect(page).to_have_url(re.compile(r"/projects/.+/board$"))


@pytest.mark.case_id("T5_QUALITY_RESPONSIVE_DIALOG")
@pytest.mark.parametrize(
    "page",
    [pytest.param({"width": 844, "height": 390}, id="mobile-landscape-844x390")],
    indirect=True,
)
def test_create_issue_dialog_can_be_scrolled_to_its_submit_button_on_a_short_screen(
    page: Page, vite_base_url: str, screenshot_dir: Path, sign_in, project: WorkProject
) -> None:
    seed_task = project.task()
    project.active_sprint(task_ids=[seed_task["id"]])
    sign_in("leader")
    board = ProjectBoardPage(page, vite_base_url, screenshot_dir)
    board.open(project.id)
    page.get_by_role("button", name="Tạo Issue").click()
    dialog = page.get_by_role("dialog")
    expect(dialog).to_be_visible()
    submit = dialog.get_by_role("button", name="Tạo Issue")
    submit.scroll_into_view_if_needed()
    expect(submit).to_be_in_viewport()
    box = dialog.bounding_box()
    assert box is not None and box["y"] + box["height"] <= page.viewport_size["height"] + 1, box
