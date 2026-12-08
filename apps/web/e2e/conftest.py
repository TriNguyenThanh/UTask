"""Pytest + Playwright fixtures for Web product browser regression suites (`apps/web/e2e/`).

Reuses the Vite build/preview launcher and timezone/viewport constants from `tests.e2e.conftest`
while keeping product regression suites and reports isolated from root BTL `tests/e2e/`.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest
from backend_api_support import seed_project_work_fixtures
from pages import LoginPage
from playwright.sync_api import (
    Browser,
    BrowserContext,
    Page,
    Playwright,
    sync_playwright,
)
from playwright.sync_api import (
    Error as PlaywrightError,
)
from work_api_support import WorkProject, WorkWorld

from tests.e2e.conftest import BROWSER_TIMEZONE, DESKTOP_VIEWPORT, serve_vite

WEB_E2E_DIR = Path(__file__).resolve().parent
REPORT_DIR = WEB_E2E_DIR / "reports"
SCREENSHOT_DIR = REPORT_DIR / "screenshots"


def pytest_addoption(parser: pytest.Parser) -> None:
    """Allow passing `--headed` for visible browser debugging."""
    parser.addoption(
        "--headed",
        action="store_true",
        default=False,
        help="Run Playwright Chromium with visible browser window.",
    )


@pytest.fixture(scope="session")
def work_world() -> WorkWorld:
    """Seeded Classroom topology and lazily logged-in actors for Project & Work suites."""
    return WorkWorld(seed_project_work_fixtures())


@pytest.fixture
def project(work_world: WorkWorld) -> WorkProject:
    """A fresh Project created by the group leader in the shared main group."""
    return work_world.project()


@pytest.fixture(scope="session")
def vite_base_url() -> str:
    """Serve built frontend wired to real Docker Nginx Gateway on port 5174."""
    yield from serve_vite(
        "auth,classroom,work",
        os.environ.get("E2E_VITE_PORT", "5174"),
        report_dir=REPORT_DIR,
    )


@pytest.fixture(scope="session")
def vite_providers_url() -> str:
    """Second Vite instance with notifications and integrations wired to the real gateway (5175).

    Notification and Integration are not part of the default minimal CI Docker stack, so this
    verifies real-mode degraded UI responses when those upstream services are down.
    """
    yield from serve_vite(
        "auth,classroom,work,notifications,integrations",
        os.environ.get("E2E_VITE_PROVIDERS_PORT", "5175"),
        report_dir=REPORT_DIR,
    )


@pytest.fixture(scope="session")
def playwright_driver():
    """One Playwright driver for the whole session."""
    with sync_playwright() as pw:
        yield pw


@pytest.fixture(scope="session")
def browser(request: pytest.FixtureRequest, playwright_driver: Playwright) -> Browser:
    """Launch shared Chromium instance for Web regression E2E tests."""
    headed = bool(request.config.getoption("--headed")) or os.environ.get("E2E_HEADED") == "1"
    launched = playwright_driver.chromium.launch(headless=not headed, slow_mo=120 if headed else 0)
    yield launched
    launched.close()


@pytest.fixture
def page(browser: Browser, request: pytest.FixtureRequest) -> Page:
    """Fresh isolated browser context and page per test.

    `@pytest.mark.parametrize("page", [{"width": .., "height": ..}], indirect=True)` selects viewport.
    """
    viewport = getattr(request, "param", None) or DESKTOP_VIEWPORT
    context: BrowserContext = browser.new_context(viewport=viewport, timezone_id=BROWSER_TIMEZONE)
    tab = context.new_page()
    tab.set_default_timeout(15_000)
    yield tab
    context.close()


@pytest.fixture
def engine_page(request: pytest.FixtureRequest, playwright_driver: Playwright) -> Page:
    """Page on the engine named by the parameter (`chromium`, `firefox`, `webkit`).

    An engine whose binary is not installed is reported as environment-blocked, never as a pass.
    """
    engine = request.param
    browser_type = getattr(playwright_driver, engine)
    if not Path(browser_type.executable_path).is_file():
        pytest.skip(f"ENVIRONMENT BLOCKED: thiếu tệp chạy của {engine}")
    launched = browser_type.launch(headless=True)
    try:
        context = launched.new_context(viewport=DESKTOP_VIEWPORT, timezone_id=BROWSER_TIMEZONE)
        tab = context.new_page()
        tab.set_default_timeout(15_000)
        yield tab
    finally:
        launched.close()


@pytest.fixture(scope="session")
def screenshot_dir() -> Path:
    """Directory storing Web E2E failure and evidence screenshots."""
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    return SCREENSHOT_DIR


@pytest.fixture
def sign_in(page: Page, vite_base_url: str, screenshot_dir: Path, work_world: WorkWorld):
    """Return `sign_in(actor_key, base_url=None)` that logs the seeded actor in via `/login`."""

    def _sign_in(actor_key: str, base_url: str | None = None) -> None:
        login = LoginPage(page, base_url or vite_base_url, screenshot_dir)
        login.open()
        login.login(work_world.email(actor_key), work_world.password)
        login.expect_logged_in()

    return _sign_in


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Keep this suite browser-only: every test must drive a real browser."""
    without_browser = [
        item.nodeid
        for item in items
        if not {"page", "browser", "engine_page"} & set(getattr(item, "fixturenames", ()))
    ]
    if without_browser:
        raise pytest.UsageError(
            "apps/web/e2e chỉ chứa test Browser E2E; các test sau không dùng trình duyệt: "
            + ", ".join(without_browser[:5])
        )


@pytest.fixture(autouse=True)
def case_metadata(request: pytest.FixtureRequest, record_property) -> None:
    """Publish optional `case_id` marker into JUnit XML."""
    marker = request.node.get_closest_marker("case_id")
    if marker is not None and marker.args:
        record_property("case_id", str(marker.args[0]))


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo[None]):
    """Automatically capture screenshot when an E2E test fails or triggers xfail."""
    del call
    outcome = yield
    report = outcome.get_result()
    if report.when == "call" and (report.failed or getattr(report, "wasxfail", False)):
        tab = item.funcargs.get("page") or item.funcargs.get("engine_page")
        if tab is not None:
            SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
            prefix = "xfail" if getattr(report, "wasxfail", False) else "failure"
            safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", item.name)[:120]
            target = SCREENSHOT_DIR / f"{prefix}_{safe_name}.png"
            try:
                tab.screenshot(path=str(target), full_page=True)
            except PlaywrightError as exc:
                print(f"Could not save screenshot {target}: {exc}")
