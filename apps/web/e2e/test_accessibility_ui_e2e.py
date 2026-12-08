"""T5 — Accessibility checks that a browser can verify automatically.

Keyboard, focus, dialog, menu and ARIA behaviour are asserted directly. axe-core (the copy that ships with
`apps/web`) is used in two ways: a strict structural rule set that must stay clean, and a full WCAG 2.x A/AA
audit whose raw findings are saved to `apps/web/e2e/reports/axe-findings.json` as evidence. A clean automated
scan does not prove WCAG conformance; manual review is still required.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path

import pytest
from pages import LoginPage, MyWorkPage, ProjectBoardPage
from playwright.sync_api import Page, expect
from ui_quality_support import Screen, record_findings, run_axe, student_screens
from work_api_support import WorkProject, WorkWorld

expect.set_options(timeout=15_000)

# Rules about names, labels, roles and valid ARIA: these describe whether assistive technology can use a control at all.
STRUCTURAL_RULES = [
    "button-name",
    "link-name",
    "label",
    "select-name",
    "input-button-name",
    "image-alt",
    "aria-valid-attr",
    "aria-valid-attr-value",
    "aria-required-attr",
    "aria-allowed-attr",
    "aria-allowed-role",
    "aria-roles",
    "aria-required-children",
    "aria-required-parent",
    "aria-hidden-focus",
    "duplicate-id-aria",
    "document-title",
    "html-has-lang",
    "html-lang-valid",
    "form-field-multiple-labels",
    "aria-progressbar-name",
    "tabindex",
]

ACCESSIBLE_NAME_JS = """
(el) => {
  if (!el) return '';
  const label = el.getAttribute('aria-label');
  if (label) return label.trim();
  if (el.labels && el.labels.length) return el.labels[0].innerText.trim();
  return (el.innerText || el.value || el.tagName).trim();
}
"""

FOCUS_STYLE_JS = """
(el) => {
  const style = getComputedStyle(el);
  return [style.outlineStyle, style.outlineWidth, style.outlineColor, style.boxShadow];
}
"""

VISIBLE_FOCUS_JS = r"""
(baseline) => {
  const style = getComputedStyle(document.activeElement);
  const transparent = (color) => /transparent|(?:,|\/)\s*0(?:\.0+)?\s*\)/i.test(color);
  const outline = [style.outlineStyle, style.outlineWidth, style.outlineColor];
  const outlineChanged = outline.some((value, i) => value !== baseline[i]);
  const shadows = (value) => value.split(/,(?![^()]*\))/).map((shadow) => shadow.trim());
  const previous = shadows(baseline[3]);
  return (outlineChanged && outline[0] !== 'none' && parseFloat(outline[1]) > 0 && !transparent(outline[2]))
      || shadows(style.boxShadow).some((shadow) =>
          !previous.includes(shadow) && !transparent(shadow) && /[1-9][\d.]*px/.test(shadow));
}
"""


def _focused_name(page: Page) -> str:
    return page.evaluate(f"() => ({ACCESSIBLE_NAME_JS})(document.activeElement)")


@pytest.mark.case_id("T5_QUALITY_A11Y_KEYBOARD")
def test_login_form_follows_a_logical_tab_order_and_shows_a_focus_ring(
    page: Page, vite_base_url: str, screenshot_dir: Path
) -> None:
    LoginPage(page, vite_base_url, screenshot_dir).open()
    names = ("Email trường học", "Mật khẩu", "Đăng nhập")
    baseline = {
        names[0]: page.get_by_label(names[0], exact=True).evaluate(FOCUS_STYLE_JS),
        names[1]: page.get_by_label(names[1], exact=True).evaluate(FOCUS_STYLE_JS),
        names[2]: page.get_by_role("button", name=names[2], exact=True).evaluate(FOCUS_STYLE_JS),
    }
    order: list[str] = []
    for _ in range(10):
        page.keyboard.press("Tab")
        name = _focused_name(page)
        order.append(name)
        if name in baseline:
            page.wait_for_function(VISIBLE_FOCUS_JS, arg=baseline[name], timeout=1_500)
        if name == names[-1]:
            break
    assert [name for name in order if name in names] == list(names), order


@pytest.mark.case_id("T5_QUALITY_A11Y_KEYBOARD")
def test_skip_link_is_first_in_tab_order_and_targets_an_existing_main_content(
    page: Page, vite_base_url: str, sign_in, project: WorkProject
) -> None:
    task = project.task(assignees=["member"])
    project.active_sprint(task_ids=[task["id"]])
    sign_in("member")
    page.goto(
        f"{vite_base_url}/my-work"
    )  # a direct page load, as a keyboard user opening the app would get
    expect(page.get_by_role("heading", name="Bàn làm việc của tôi")).to_be_visible()
    page.keyboard.press("Tab")
    skip = page.get_by_role("link", name="Bỏ qua điều hướng")
    expect(skip).to_be_focused()
    page.keyboard.press("Enter")
    expect(page).to_have_url(re.compile(r"#main-content$"))
    expect(page.locator("main#main-content")).to_be_visible()


@pytest.mark.case_id("T5_QUALITY_A11Y_DIALOG")
def test_create_issue_dialog_traps_focus_and_returns_it_to_the_trigger_on_escape(
    page: Page, vite_base_url: str, screenshot_dir: Path, sign_in, project: WorkProject
) -> None:
    seed_task = project.task()
    project.active_sprint(task_ids=[seed_task["id"]])
    sign_in("leader")
    board = ProjectBoardPage(page, vite_base_url, screenshot_dir)
    board.open(project.id)
    trigger = page.get_by_role("button", name="Tạo Issue")
    trigger.focus()
    page.keyboard.press("Enter")
    dialog = page.get_by_role("dialog")
    expect(dialog).to_be_visible()
    assert page.evaluate("() => !!document.activeElement.closest('[role=dialog]')"), (
        "focus không vào hộp thoại"
    )
    for _ in range(30):
        page.keyboard.press("Tab")
        assert page.evaluate("() => !!document.activeElement.closest('[role=dialog]')"), (
            "focus thoát khỏi hộp thoại"
        )
    page.keyboard.press("Escape")
    expect(dialog).to_be_hidden()
    expect(trigger).to_be_focused()


@pytest.mark.case_id("T5_QUALITY_A11Y_DIALOG")
def test_notification_popover_opens_by_keyboard_and_escape_returns_focus_to_the_bell(
    page: Page, sign_in
) -> None:
    sign_in("member")
    bell = page.get_by_role("button", name=re.compile(r"^Thông báo"))
    bell.focus()
    page.keyboard.press("Enter")
    popover = page.locator("[data-radix-popper-content-wrapper]")
    expect(popover.get_by_text("Thông báo", exact=True)).to_be_visible()
    page.keyboard.press("Escape")
    expect(popover).to_have_count(0)
    expect(bell).to_be_focused()


@pytest.mark.case_id("T5_QUALITY_A11Y_ARIA")
def test_my_work_tabs_expose_selected_state_and_move_with_arrow_keys(
    page: Page, vite_base_url: str, screenshot_dir: Path, sign_in
) -> None:
    sign_in("member")
    MyWorkPage(page, vite_base_url, screenshot_dir).open()
    tabs = page.get_by_role("tablist", name="Phạm vi thời gian nhiệm vụ").get_by_role("tab")
    expect(tabs).to_have_count(4)
    first, second = tabs.nth(0), tabs.nth(1)
    expect(first).to_have_attribute("aria-selected", "true")
    first.focus()
    page.keyboard.press("ArrowRight")
    expect(second).to_be_focused()
    expect(second).to_have_attribute("aria-selected", "true")
    expect(first).to_have_attribute("aria-selected", "false")
    expect(page.get_by_role("tabpanel")).to_be_visible()


@pytest.mark.case_id("T5_QUALITY_A11Y_ARIA")
def test_card_action_menu_is_operable_by_keyboard_and_escape_returns_focus(
    page: Page, vite_base_url: str, screenshot_dir: Path, sign_in, project: WorkProject
) -> None:
    task = project.task(assignees=["member"], title="Việc thao tác bằng bàn phím")
    project.active_sprint(task_ids=[task["id"]])
    sign_in("leader")
    board = ProjectBoardPage(page, vite_base_url, screenshot_dir)
    board.open(project.id)
    trigger = board.card(task["code"]).get_by_role("button", name=f"Thao tác cho {task['code']}")
    trigger.focus()
    page.keyboard.press("Enter")
    menu = page.get_by_role("menu")
    expect(menu).to_be_visible()
    assert menu.get_by_role("menuitem").count() >= 1
    page.keyboard.press("ArrowDown")
    assert page.evaluate("() => document.activeElement?.getAttribute('role') === 'menuitem'")
    page.keyboard.press("Escape")
    expect(menu).to_be_hidden()
    expect(trigger).to_be_focused()


@pytest.mark.case_id("T5_QUALITY_A11Y_FORMS")
def test_invalid_email_is_announced_and_linked_to_its_field(page: Page, vite_base_url: str) -> None:
    page.goto(f"{vite_base_url}/forgot-password")
    field = page.get_by_label("Email trường học")
    field.fill("khong-phai-email")
    page.get_by_role("button", name="Gửi liên kết khôi phục").click()
    message = page.get_by_text("Nhập địa chỉ email trường học hợp lệ.")
    expect(message).to_be_visible()
    expect(field).to_have_attribute("aria-invalid", "true")
    described_by = field.get_attribute("aria-describedby") or ""
    message_id = message.get_attribute("id") or ""
    assert message_id and message_id in described_by.split(), (message_id, described_by)


@pytest.mark.case_id("T5_QUALITY_A11Y_FORMS")
def test_failed_login_is_announced_as_an_alert_and_keeps_labels(
    page: Page, vite_base_url: str, screenshot_dir: Path, work_world: WorkWorld
) -> None:
    login = LoginPage(page, vite_base_url, screenshot_dir)
    login.open()
    login.login(work_world.email("member"), "Sai-mat-khau-1!")
    assert login.expect_error_visible()
    expect(page.get_by_label("Email trường học", exact=True)).to_be_visible()
    expect(page.get_by_label("Mật khẩu", exact=True)).to_be_visible()


@pytest.mark.case_id("T5_QUALITY_A11Y_SEMANTICS")
def test_authenticated_screens_expose_one_main_landmark_and_a_banner(
    page: Page, vite_base_url: str, sign_in, project: WorkProject
) -> None:
    sign_in("leader")
    for route in (
        "/my-work",
        "/courses",
        "/projects",
        f"/projects/{project.id}/board",
        f"/projects/{project.id}/info",
    ):
        page.goto(f"{vite_base_url}{route}")
        expect(page.get_by_role("main").first).to_be_visible()
        assert page.get_by_role("main").count() == 1, route
        assert page.get_by_role("banner").count() == 1, route


def _open_audit_screens(
    page: Page, base_url: str, screenshot_dir: Path, work_world: WorkWorld, project: WorkProject
) -> Iterator[str]:
    task = project.task(assignees=["member"], title="Việc kiểm tra trợ năng")
    project.active_sprint(task_ids=[task["id"]])
    class_id = work_world.fixtures["main"]["class_id"]

    for screen in (
        Screen("login", "/login", "heading", "Đăng nhập vào UTask"),
        Screen("forgot-password", "/forgot-password", "heading", "Quên mật khẩu?"),
    ):
        screen.open(page, base_url)
        yield screen.key

    for actor, screens in (
        ("leader", student_screens(project.id, class_id, task["code"])),
        (
            "teacher",
            [
                Screen("teacher-home", "/teacher", "region", "Danh sách lớp"),
                Screen(
                    "teacher-oversight",
                    f"/teacher/courses/{class_id}/oversight",
                    "region",
                    "Tóm tắt giám sát",
                ),
            ],
        ),
    ):
        page.context.clear_cookies()
        login = LoginPage(page, base_url, screenshot_dir)
        login.open()
        login.login(work_world.email(actor), work_world.password)
        login.expect_logged_in()
        for screen in screens:
            screen.open(page, base_url)
            yield screen.key


@pytest.mark.case_id("T5_QUALITY_A11Y_AXE")
def test_axe_audit_runs_on_every_representative_screen_and_records_findings(
    page: Page,
    vite_base_url: str,
    screenshot_dir: Path,
    work_world: WorkWorld,
    project: WorkProject,
) -> None:
    findings = {
        screen_id: run_axe(page)
        for screen_id in _open_audit_screens(
            page, vite_base_url, screenshot_dir, work_world, project
        )
    }
    record_findings("axe-findings", findings)


@pytest.mark.case_id("T5_QUALITY_A11Y_AXE")
def test_structural_accessibility_rules_have_no_violations_on_any_representative_screen(
    page: Page,
    vite_base_url: str,
    screenshot_dir: Path,
    work_world: WorkWorld,
    project: WorkProject,
) -> None:
    violations = {}
    for screen_id in _open_audit_screens(page, vite_base_url, screenshot_dir, work_world, project):
        found = run_axe(page, STRUCTURAL_RULES)
        if found:
            violations[screen_id] = found
    assert not violations, violations
