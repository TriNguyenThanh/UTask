"""Pytest + Playwright fixtures managing isolated Vite dev server and Docker data."""

from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.request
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

E2E_DIR = Path(__file__).resolve().parent
REPO_ROOT = E2E_DIR.parents[1]
WEB_DIR = REPO_ROOT / "apps" / "web"
REPORT_DIR = REPO_ROOT / "tests" / "reports" / "e2e"
SCREENSHOT_DIR = REPORT_DIR / "screenshots"
ENV_START_MARKER = "__UTASK_E2E_ENV_START__"
ENV_END_MARKER = "__UTASK_E2E_ENV_END__"


def pytest_addoption(parser: pytest.Parser) -> None:
    """Allow passing `--headed` for visible browser demos."""
    parser.addoption(
        "--headed",
        action="store_true",
        default=False,
        help="Run Playwright Chromium with visible browser window.",
    )


def _seed_via_docker() -> dict[str, str]:
    """Run seed_e2e_fixtures.py inside running core-service container."""
    seed_b64 = base64.b64encode((E2E_DIR / "seed_e2e_fixtures.py").read_bytes()).decode("ascii")
    loader = f"import base64; exec(base64.b64decode({seed_b64!r}).decode('utf-8'))"
    proc = subprocess.run(
        [
            "docker",
            "exec",
            "-i",
            "utask-core-service-1",
            "/app/.venv/bin/python",
            "manage.py",
            "shell",
        ],
        input=loader,
        text=True,
        encoding="utf-8",
        capture_output=True,
        check=True,
    )
    raw = proc.stdout
    start = raw.index(ENV_START_MARKER) + len(ENV_START_MARKER)
    end = raw.index(ENV_END_MARKER)
    return json.loads(raw[start:end].strip())


@pytest.fixture(scope="session")
def e2e_fixtures() -> dict[str, str]:
    """Load seeded E2E fixtures from file or trigger additive seeding."""
    fixture_file = os.environ.get("E2E_FIXTURES_FILE")
    if fixture_file and Path(fixture_file).is_file():
        return json.loads(Path(fixture_file).read_text(encoding="utf-8"))
    return _seed_via_docker()


@pytest.fixture(scope="session")
def work_world() -> WorkWorld:
    """Seeded Classroom topology and lazily logged-in actors for the Project & Work tests."""
    return WorkWorld(seed_project_work_fixtures())


@pytest.fixture
def project(work_world: WorkWorld) -> WorkProject:
    """A fresh Project created by the group leader in the shared main group."""
    return work_world.project()


def _wait_http_ok(url: str, timeout_seconds: float = 30.0) -> None:
    """Poll a local HTTP URL until it responds without throwing."""
    deadline = time.monotonic() + timeout_seconds
    last_err: Exception | None = None
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2.0) as resp:
                if resp.status < 500:
                    return
        except (urllib.error.URLError, TimeoutError) as exc:
            last_err = exc
        time.sleep(0.4)
    raise RuntimeError(f"Vite dev server did not become ready at {url}: {last_err}")


def _stop_process_tree(proc: subprocess.Popen[str]) -> None:
    """Terminate Vite and its child processes cleanly on Windows/POSIX."""
    if proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
            capture_output=True,
            check=False,
        )
    else:
        proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()


def _serve_vite(real_services: str, port: str):
    """Phục vụ bản build của frontend (đã nối với Docker gateway) cho bộ E2E.

    Dùng bản build thay vì dev server: dev server biên dịch từng module khi trình duyệt
    yêu cầu, nên lần mở trang đầu tiên (và các chunk tải chậm như worker đọc Excel) có thể
    vượt quá thời gian chờ của Playwright trên máy CI.
    """
    base_url = f"http://127.0.0.1:{port}"
    vite_bin = WEB_DIR / "node_modules" / "vite" / "bin" / "vite.js"
    if not vite_bin.is_file():
        raise FileNotFoundError(f"Vite binary not found at {vite_bin}")
    out_dir = REPORT_DIR / f"web-build-{port}"

    env = os.environ.copy()
    env.update(
        {
            "VITE_ENABLE_MOCKS": "false",
            "VITE_REAL_SERVICES": real_services,
            "VITE_API_PROXY_TARGET": "http://localhost:8080",
            "VITE_API_BASE_URL": "",
        }
    )
    build = subprocess.run(
        ["node", str(vite_bin), "build", "--outDir", str(out_dir), "--emptyOutDir"],
        cwd=str(WEB_DIR),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if build.returncode != 0:
        raise RuntimeError(f"Không build được frontend cho E2E:\n{build.stdout}\n{build.stderr}")

    proc = subprocess.Popen(
        [
            "node",
            str(vite_bin),
            "preview",
            "--outDir",
            str(out_dir),
            "--host",
            "127.0.0.1",
            "--port",
            port,
            "--strictPort",
        ],
        cwd=str(WEB_DIR),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        text=True,
    )
    try:
        _wait_http_ok(f"{base_url}/login", timeout_seconds=30.0)
        yield base_url
    finally:
        _stop_process_tree(proc)


@pytest.fixture(scope="session")
def vite_base_url() -> str:
    """Start local Vite frontend wired to real Docker Nginx Gateway on port 5174."""
    yield from _serve_vite("auth,classroom,work", os.environ.get("E2E_VITE_PORT", "5174"))


@pytest.fixture(scope="session")
def vite_providers_url() -> str:
    """Second Vite instance with notifications and integrations also wired to the real gateway (port 5175).

    Notification and Integration are not part of the default Docker stack, so this is
    where their real-mode screens show the gateway's response when they are down.
    """
    yield from _serve_vite(
        "auth,classroom,work,notifications,integrations",
        os.environ.get("E2E_VITE_PROVIDERS_PORT", "5175"),
    )


@pytest.fixture(scope="session")
def playwright_driver():
    """One Playwright driver for the whole session (the sync API allows only one running at a time)."""
    with sync_playwright() as pw:
        yield pw


@pytest.fixture(scope="session")
def browser(request: pytest.FixtureRequest, playwright_driver) -> Browser:
    """Launch shared Chromium instance for UI E2E tests."""
    headed = bool(request.config.getoption("--headed")) or os.environ.get("E2E_HEADED") == "1"
    launched = playwright_driver.chromium.launch(headless=not headed, slow_mo=120 if headed else 0)
    yield launched
    launched.close()


DESKTOP_VIEWPORT = {"width": 1440, "height": 900}
# Sản phẩm tính "hôm nay" theo giờ trình duyệt; cố định múi giờ để kết quả không phụ thuộc máy chạy test.
BROWSER_TIMEZONE = "Asia/Ho_Chi_Minh"


@pytest.fixture
def page(browser: Browser, request: pytest.FixtureRequest) -> Page:
    """Fresh isolated browser context and page per test.

    `@pytest.mark.parametrize("page", [{"width": .., "height": ..}], indirect=True)` selects the viewport.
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
    """Directory storing E2E proof and failure screenshots."""
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    return SCREENSHOT_DIR


@pytest.fixture
def sign_in(page: Page, vite_base_url: str, screenshot_dir: Path, work_world: WorkWorld):
    """Return `sign_in(actor_key, base_url=None)` that logs the seeded actor in through the real login form."""

    def _sign_in(actor_key: str, base_url: str | None = None) -> None:
        login = LoginPage(page, base_url or vite_base_url, screenshot_dir)
        login.open()
        login.login(work_world.email(actor_key), work_world.password)
        login.expect_logged_in()

    return _sign_in


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Keep this suite browser-only: every test must drive a real browser (`page`, `engine_page` or `browser`)."""
    without_browser = [
        item.nodeid
        for item in items
        if not {"page", "browser", "engine_page"} & set(getattr(item, "fixturenames", ()))
    ]
    if without_browser:
        raise pytest.UsageError(
            "tests/e2e chỉ chứa test Browser E2E; các test sau không dùng trình duyệt: "
            + ", ".join(without_browser[:5])
        )


@pytest.fixture(autouse=True)
def case_metadata(request: pytest.FixtureRequest, record_property) -> None:
    """Publish the `case_id` marker into JUnit XML for the report."""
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
