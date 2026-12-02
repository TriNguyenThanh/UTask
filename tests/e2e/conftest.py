"""Pytest + Playwright fixtures managing isolated Vite dev server and Docker data."""

from __future__ import annotations

import base64
import json
import os
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from playwright.sync_api import (
    Browser,
    BrowserContext,
    Page,
    sync_playwright,
)
from playwright.sync_api import (
    Error as PlaywrightError,
)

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


@pytest.fixture(scope="session")
def vite_base_url() -> str:
    """Start local Vite frontend wired to real Docker Nginx Gateway on port 5174."""
    port = os.environ.get("E2E_VITE_PORT", "5174")
    base_url = f"http://127.0.0.1:{port}"
    vite_bin = WEB_DIR / "node_modules" / "vite" / "bin" / "vite.js"
    if not vite_bin.is_file():
        raise FileNotFoundError(f"Vite binary not found at {vite_bin}")

    env = os.environ.copy()
    env.update(
        {
            "VITE_ENABLE_MOCKS": "false",
            "VITE_REAL_SERVICES": "auth,classroom,work,ai",
            "VITE_API_PROXY_TARGET": "http://localhost:8080",
            "VITE_API_BASE_URL": "",
        }
    )
    proc = subprocess.Popen(
        ["node", str(vite_bin), "--host", "127.0.0.1", "--port", port, "--strictPort"],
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
def browser(request: pytest.FixtureRequest) -> Browser:
    """Launch shared Chromium instance for UI E2E tests."""
    headed = bool(request.config.getoption("--headed")) or os.environ.get("E2E_HEADED") == "1"
    with sync_playwright() as pw:
        launched = pw.chromium.launch(headless=not headed, slow_mo=120 if headed else 0)
        yield launched
        launched.close()


@pytest.fixture()
def page(browser: Browser) -> Page:
    """Provide a fresh isolated browser context and page per test."""
    context: BrowserContext = browser.new_context(viewport={"width": 1440, "height": 900})
    tab = context.new_page()
    tab.set_default_timeout(15_000)
    yield tab
    context.close()


@pytest.fixture(scope="session")
def screenshot_dir() -> Path:
    """Directory storing E2E proof and failure screenshots."""
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    return SCREENSHOT_DIR


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo[None]):
    """Automatically capture screenshot when an E2E test fails or triggers xfail."""
    del call
    outcome = yield
    report = outcome.get_result()
    if report.when == "call" and (report.failed or getattr(report, "wasxfail", False)):
        tab = item.funcargs.get("page")
        if tab is not None:
            SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
            prefix = "xfail" if getattr(report, "wasxfail", False) else "failure"
            target = SCREENSHOT_DIR / f"{prefix}_{item.name}.png"
            try:
                tab.screenshot(path=str(target), full_page=True)
            except PlaywrightError as exc:
                print(f"Could not save screenshot {target}: {exc}")
