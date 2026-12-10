"""Playwright + Page Object Model E2E suite for US2-01..US2-04 and US1-03."""

from __future__ import annotations

from pathlib import Path

import pytest
from pages import (
    CoursesPage,
    IssuePanelPage,
    LoginPage,
    MyWorkPage,
    ProjectBoardPage,
    ProjectInfoPage,
    TeacherCoursesPage,
)
from playwright.sync_api import Page, expect


@pytest.mark.case_id("US2-01", "TC_US2_01_014")
def test_us2_02_authentication_roles_and_logout(
    page: Page,
    vite_base_url: str,
    screenshot_dir: Path,
    fixtures: dict,
) -> None:
    """Verify validation on empty/invalid login, role redirects, /teacher guard, and logout."""
    login_page = LoginPage(page, vite_base_url, screenshot_dir)
    teacher_page = TeacherCoursesPage(page, vite_base_url, screenshot_dir)

    login_page.open()
    login_page.submit_empty()
    login_page.expect_field_validation_errors(
        "Nhập địa chỉ email hợp lệ.",
        "Nhập mật khẩu.",
    )

    login_page.login(fixtures["member1_email"], "WrongPassword123!")
    login_page.expect_error_visible()

    login_page.login(fixtures["teacher1_email"], fixtures["password"])
    login_page.expect_logged_in_teacher()
    login_page.logout(fixtures["teacher1_name"])

    login_page.login(fixtures["member1_email"], fixtures["password"])
    login_page.expect_logged_in()

    page.goto(f"{vite_base_url}/teacher", wait_until="domcontentloaded")
    teacher_page.expect_forbidden()
    login_page.save_screenshot("us2_02_student_forbidden_teacher_space.png")


@pytest.mark.case_id("US2-02", "TC_US2_02_015")
def test_us2_03_teacher_creates_class_and_issues_join_code(
    page: Page,
    vite_base_url: str,
    screenshot_dir: Path,
    fixtures: dict,
) -> None:
    """Verify teacher class creation validation, join code issuance, and teacher isolation."""
    login_page = LoginPage(page, vite_base_url, screenshot_dir)
    teacher_page = TeacherCoursesPage(page, vite_base_url, screenshot_dir)
    tag = fixtures["tag"].upper()
    new_class_name = f"Lớp E2E Mới US2-02 ({tag})"

    login_page.open()
    login_page.login(fixtures["teacher1_email"], fixtures["password"])
    login_page.expect_logged_in_teacher()

    teacher_page.open()
    teacher_page.open_create_dialog()
    teacher_page.submit_create_form()
    teacher_page.expect_validation_message("Nhập mã lớp.")
    teacher_page.expect_validation_message("Tên lớp cần ít nhất 3 ký tự.")
    page.keyboard.press("Escape")

    new_class_id = teacher_page.create_class(
        course_id=fixtures["course_id"],
        class_code=f"US2NEW_{tag}",
        term="HK2 2026-2027",
        name=new_class_name,
        starts_on=fixtures["today"],
        ends_on=fixtures["future_due_date"],
    )

    teacher_page.open_course_settings(new_class_id)
    teacher_page.expect_instructor_listed(fixtures["teacher1_name"])
    issued_code = teacher_page.issue_join_code()
    assert len(issued_code) >= 6
    teacher_page.save_screenshot("us2_03_teacher_class_settings_join_code.png")

    teacher_page.open()
    teacher_page.expect_class_visible_in_list(new_class_name)

    login_page.logout(fixtures["teacher1_name"])
    login_page.login(fixtures["teacher2_email"], fixtures["password"])
    login_page.expect_logged_in_teacher()
    teacher_page.expect_course_unavailable(new_class_id)


@pytest.mark.case_id("US2-03", "TC_US2_03_014")
def test_us2_04_student_joins_class_by_code_and_isolation(
    page: Page,
    vite_base_url: str,
    screenshot_dir: Path,
    fixtures: dict,
) -> None:
    """Verify invalid join code error, valid join, idempotent re-join, and outsider block."""
    login_page = LoginPage(page, vite_base_url, screenshot_dir)
    courses_page = CoursesPage(page, vite_base_url, screenshot_dir)

    login_page.open()
    login_page.login(fixtures["joiner_email"], fixtures["password"])
    login_page.expect_logged_in()

    courses_page.open()
    courses_page.open_join_class_dialog()
    courses_page.submit_class_code("INVALID99")
    courses_page.expect_dialog_error()

    courses_page.submit_class_code(fixtures["join_code"])
    courses_page.expect_joined_class(
        fixtures["course_name"],
        fixtures["join_section_id"],
    )

    # Re-join with the same class code should keep a single class entry.
    courses_page.open()
    courses_page.open_join_class_dialog()
    courses_page.submit_class_code(fixtures["join_code"])
    courses_page.expect_joined_class(
        fixtures["course_name"],
        fixtures["join_section_id"],
    )
    courses_page.expect_single_class_entry(fixtures["join_section_id"])
    courses_page.save_screenshot("us2_04_student_joined_class.png")

    login_page.logout(fixtures["joiner_name"])
    login_page.login(fixtures["outsider_email"], fixtures["password"])
    login_page.expect_logged_in()
    courses_page.expect_class_team_unavailable(fixtures["join_section_id"])


@pytest.mark.case_id("US1-03", "TC_US1_03_014")
def test_us2_01_leader_creates_task_and_permission_boundaries(
    page: Page,
    vite_base_url: str,
    screenshot_dir: Path,
    fixtures: dict,
) -> None:
    """Verify leader task creation, blank-title guard, member restriction, and outsider block."""
    login_page = LoginPage(page, vite_base_url, screenshot_dir)
    board_page = ProjectBoardPage(page, vite_base_url, screenshot_dir)
    project_id = fixtures["create_project_id"]
    created_title = f"Xây dựng module thanh toán E2E ({fixtures['tag']})"

    # Regular member cannot see Create Issue button on board.
    login_page.open()
    login_page.login(fixtures["member1_email"], fixtures["password"])
    login_page.expect_logged_in()
    board_page.open(project_id)
    board_page.expect_create_issue_visible(False)

    # Outsider cannot view another group's project.
    login_page.logout(fixtures["member1_name"])
    login_page.login(fixtures["outsider_email"], fixtures["password"])
    login_page.expect_logged_in()
    board_page.goto(f"/projects/{project_id}/board")
    board_page.expect_project_not_found()

    # Leader opens dialog, verifies blank title keeps submit disabled, then creates task.
    login_page.logout(fixtures["outsider_name"])
    login_page.login(fixtures["leader_email"], fixtures["password"])
    login_page.expect_logged_in()
    board_page.open(project_id)
    board_page.expect_create_issue_visible(True)

    board_page.open_create_issue_dialog()
    board_page.expect_create_submit_disabled(True)
    page.keyboard.press("Escape")
    expect(page.get_by_role("dialog")).to_be_hidden(timeout=10_000)

    board_page.create_issue_in_sprint(
        title=created_title,
        description="Công việc kiểm thử E2E US1-03 có hạn chót hợp lệ.",
        points="3",
        assignee_name=fixtures["member1_name"],
        sprint_reason="Phân công trong Sprint US1-03",
        due_date=fixtures["future_due_date"],
    )
    board_page.expect_card_assigned(created_title, fixtures["member1_name"])
    board_page.save_screenshot("us2_01_leader_created_task.png")


@pytest.mark.case_id("US1-03-AC2", "US1-03-AC6", "TC_US1_03_020")
def test_us2_01_past_due_date_rejected_in_ui(
    page: Page,
    vite_base_url: str,
    screenshot_dir: Path,
    fixtures: dict,
) -> None:
    """Verify UI rejects creating a task when due_date is missing or in the past."""
    login_page = LoginPage(page, vite_base_url, screenshot_dir)
    board_page = ProjectBoardPage(page, vite_base_url, screenshot_dir)

    login_page.open()
    login_page.login(fixtures["leader_email"], fixtures["password"])
    login_page.expect_logged_in()

    board_page.open(fixtures["create_project_id"])
    board_page.create_issue_in_sprint(
        title=f"Task thieu han chot ({fixtures['tag']})",
        description="Kiem chung bat buoc ngay het han US1-03.",
        points="2",
        assignee_name=fixtures["member1_name"],
        sprint_reason="Kiem thu AC2 thieu han chot",
        due_date="",
        expect_closed=False,
    )
    dialog = page.get_by_role("dialog")
    expect(dialog).to_be_visible()
    expect(dialog.get_by_role("alert")).to_contain_text("Thời hạn công việc là bắt buộc.")

    page.keyboard.press("Escape")
    expect(dialog).to_be_hidden(timeout=10_000)

    board_page.create_issue_in_sprint(
        title=f"Task han chot qua khu ({fixtures['tag']})",
        description="Kiem chung rang buoc ngay het han US1-03.",
        points="2",
        assignee_name=fixtures["member1_name"],
        sprint_reason="Kiem thu AC6 han chot qua khu",
        due_date=fixtures["past_due_date"],
        expect_closed=False,
    )
    expect(dialog).to_be_visible()
    expect(dialog.get_by_role("alert")).to_contain_text(
        "Thời hạn công việc không được nhỏ hơn hôm nay."
    )


@pytest.mark.case_id("US2-04", "TC_US2_04_014")
def test_us2_05_status_workflow_history_and_project_progress(
    page: Page,
    vite_base_url: str,
    screenshot_dir: Path,
    fixtures: dict,
) -> None:
    """Verify assignee workflow To Do -> Done, non-assignee lock, history, board, and progress."""
    login_page = LoginPage(page, vite_base_url, screenshot_dir)
    my_work_page = MyWorkPage(page, vite_base_url, screenshot_dir)
    board_page = ProjectBoardPage(page, vite_base_url, screenshot_dir)
    panel_page = IssuePanelPage(page, vite_base_url, screenshot_dir)
    info_page = ProjectInfoPage(page, vite_base_url, screenshot_dir)

    project_id = fixtures["workflow_project_id"]
    task_title = fixtures["workflow_task_title"]
    task_key = fixtures["workflow_task_key"]

    # Unassigned member2 cannot change status on member1's task.
    login_page.open()
    login_page.login(fixtures["member2_email"], fixtures["password"])
    login_page.expect_logged_in()
    board_page.open(project_id)
    board_page.open_issue_panel(task_key)
    panel_page.expect_status_editable(task_key, editable=False)
    panel_page.close(task_key)

    # Assignee member1 opens task from My Work, moves it to Done, checks board and progress.
    login_page.logout(fixtures["member2_name"])
    login_page.login(fixtures["member1_email"], fixtures["password"])
    login_page.expect_logged_in()

    my_work_page.open()
    my_work_page.expect_task_visible(task_title, visible=True)
    my_work_page.open_task(task_title)

    panel_page.expect_open(task_key)
    panel_page.expect_status_editable(task_key, editable=True)
    panel_page.expect_status_options(
        task_key,
        "Backlog",
        "To Do",
        "In Progress",
        "Code Review",
        "Done",
    )

    for next_status in ("In Progress", "Code Review", "Done"):
        panel_page.change_status(task_key, next_status)
        panel_page.expect_selected_status(task_key, next_status)

    panel_page.close(task_key)

    board_page.open(project_id)
    board_page.expect_card_in_column("Done", task_key)
    board_page.open_issue_panel(task_key)
    panel_page.expect_history_entry_with_timestamp(task_key, "Done")
    panel_page.save_screenshot("us2_05_issue_panel_done_history.png")
    panel_page.close(task_key)

    info_page.open(project_id)
    info_page.expect_progress(
        percent_text="50%",
        done_items_text="1/2",
        done_points_text="5/10",
    )
    info_page.save_screenshot("us2_05_project_progress_50_percent.png")
