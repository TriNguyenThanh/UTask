"""T5 — Browser stability: no uncaught script errors, no freeze under rapid navigation, load timings recorded."""

from __future__ import annotations

import time

import pytest
from playwright.sync_api import Page, expect
from ui_quality_support import record_findings, student_screens
from work_api_support import WorkProject, WorkWorld

expect.set_options(timeout=15_000)


@pytest.mark.case_id("T5_QUALITY_STABILITY_ERRORS")
def test_visiting_every_student_screen_raises_no_script_errors(
    page: Page, vite_base_url: str, sign_in, work_world: WorkWorld, project: WorkProject
) -> None:
    task = project.task(assignees=["member"], title="Việc kiểm tra ổn định")
    project.active_sprint(task_ids=[task["id"]])
    script_errors: list[str] = []
    react_warnings: list[dict[str, str]] = []
    failed_requests: list[dict[str, object]] = []
    current = {"route": "(đăng nhập)"}
    page.on("pageerror", lambda error: script_errors.append(str(error)[:200]))
    page.on(
        "console",
        lambda msg: (
            react_warnings.append({"route": current["route"], "text": msg.text[:160]})
            if msg.type == "error" and msg.text.startswith("Warning:")
            else None
        ),
    )
    page.on(
        "response",
        lambda resp: (
            failed_requests.append(
                {
                    "route": current["route"],
                    "status": resp.status,
                    "url": resp.url.split("?")[0][-90:],
                }
            )
            if resp.status >= 400 and "/api/" in resp.url
            else None
        ),
    )
    sign_in("leader")
    for screen in student_screens(
        project.id, work_world.fixtures["main"]["class_id"], task["code"]
    ):
        current["route"] = screen.key
        screen.open(page, vite_base_url)
        page.wait_for_timeout(800)
    # Failed API calls are evidence only: some 404/401 answers are expected "no data" semantics.
    record_findings(
        "browser-console-errors",
        {
            "pageerror": script_errors,
            "react_warnings": react_warnings,
            "failed_api_requests": failed_requests,
        },
    )
    assert not script_errors, script_errors
    assert not react_warnings, react_warnings


@pytest.mark.case_id("T5_QUALITY_STABILITY_NAV")
def test_rapid_sidebar_navigation_keeps_the_app_responsive(page: Page, sign_in) -> None:
    sign_in("member")
    script_errors: list[str] = []
    page.on("pageerror", lambda error: script_errors.append(str(error)[:200]))
    for _ in range(10):
        for label in ("Môn học", "Dự án", "Trang chủ"):
            page.get_by_label("Điều hướng chính").first.get_by_role(
                "link", name=label, exact=True
            ).click()
    expect(page.get_by_role("heading", name="Bàn làm việc của tôi", level=1)).to_be_visible()
    assert not script_errors, script_errors


@pytest.mark.case_id("T5_QUALITY_STABILITY_TIMING")
def test_screens_render_and_load_timings_are_recorded(
    page: Page, vite_base_url: str, sign_in, work_world: WorkWorld, project: WorkProject
) -> None:
    """Record the time to a screen-specific visible control, not a performance threshold."""
    task = project.task(assignees=["member"], title="Việc đo thời gian tải")
    project.active_sprint(task_ids=[task["id"]])
    sign_in("leader")
    timings: dict[str, int] = {}
    for screen in student_screens(
        project.id, work_world.fixtures["main"]["class_id"], task["code"]
    ):
        started = time.perf_counter()
        screen.open(page, vite_base_url)
        timings[screen.key] = round((time.perf_counter() - started) * 1000)
    record_findings("navigation-timings-ms", timings)
    assert len(timings) == 12
