"""Pytest fixtures and local Vite launcher for Security E2E tests (SEC-01..SEC-05)."""

from __future__ import annotations

import contextlib
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

SECURITY_E2E_DIR = Path(__file__).resolve().parent
E2E_DIR = SECURITY_E2E_DIR.parent
if str(E2E_DIR) not in sys.path:
    sys.path.insert(0, str(E2E_DIR))

REPO_ROOT = E2E_DIR.parent.parent
WEB_DIR = REPO_ROOT / "apps" / "web"
VITE_BIN = WEB_DIR / "node_modules" / "vite" / "bin" / "vite.js"
SCREENSHOT_DIR = REPO_ROOT / "tests" / "reports" / "security" / "e2e" / "screenshots"
VITE_PORT = int(os.environ.get("E2E_SEC_VITE_PORT", "5176"))
VITE_BASE_URL = f"http://127.0.0.1:{VITE_PORT}"
GATEWAY_URL = os.environ.get("E2E_GATEWAY_URL", "http://localhost:8080")


def _is_port_open(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex((host, port)) == 0


def _wait_for_http(url: str, timeout_s: float = 45.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2.0) as resp:
                if resp.status < 500:
                    return
        except (urllib.error.URLError, TimeoutError, OSError):
            pass
        time.sleep(0.5)
    raise RuntimeError(f"Frontend E2E server did not respond in time: {url}")


@pytest.fixture(scope="session")
def fixtures() -> dict:
    """Load seeded Security E2E fixture identifiers and temporary credentials."""
    path_str = os.environ.get("E2E_FIXTURES_FILE", "").strip()
    if not path_str:
        raise RuntimeError(
            "Thieu bien moi truong E2E_FIXTURES_FILE. "
            "Hay chay qua tests/e2e/security/run_security_e2e_tests.sh."
        )
    fixture_path = Path(path_str)
    if not fixture_path.is_file():
        raise RuntimeError(f"Khong tim thay file fixture: {fixture_path}")
    return json.loads(fixture_path.read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def screenshot_dir() -> Path:
    """Ensure the Security E2E screenshot directory exists."""
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    return SCREENSHOT_DIR


@pytest.fixture(scope="session")
def vite_base_url() -> str:
    """Ensure local Vite runs on port 5176 with real gateway services enabled."""
    if _is_port_open("127.0.0.1", VITE_PORT):
        _wait_for_http(f"{VITE_BASE_URL}/login", timeout_s=10.0)
        yield VITE_BASE_URL
        return

    if not VITE_BIN.is_file():
        raise RuntimeError(
            f"Khong tim thay Vite tai {VITE_BIN}. Hay cai dat dependencies trong apps/web."
        )

    env = os.environ.copy()
    env.update(
        {
            "VITE_ENABLE_MOCKS": "false",
            "VITE_REAL_SERVICES": "auth,classroom,work",
            "VITE_API_PROXY_TARGET": GATEWAY_URL,
            "BROWSER": "none",
        }
    )
    proc = subprocess.Popen(
        [
            "node",
            str(VITE_BIN),
            "--host",
            "127.0.0.1",
            "--port",
            str(VITE_PORT),
            "--strictPort",
        ],
        cwd=str(WEB_DIR),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        _wait_for_http(f"{VITE_BASE_URL}/login", timeout_s=45.0)
        yield VITE_BASE_URL
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)


@pytest.fixture(scope="session")
def browser_instance():
    """Launch a Chromium browser session shared cleanly across isolated contexts."""
    headed = os.environ.get("E2E_HEADED", "").strip() == "1"
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not headed)
        try:
            yield browser
        finally:
            browser.close()


@pytest.fixture
def page(browser_instance):
    """Provide a fresh isolated browser context and page per test."""
    context = browser_instance.new_context(viewport={"width": 1440, "height": 900})
    new_page = context.new_page()
    try:
        yield new_page
    finally:
        context.close()


@pytest.fixture(autouse=True)
def case_metadata(request: pytest.FixtureRequest, record_property) -> None:
    """Publish the `case_id` marker into JUnit XML for the report."""
    marker = request.node.get_closest_marker("case_id")
    if marker and marker.args:
        record_property("case_id", ", ".join(str(arg) for arg in marker.args))


@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item, call):  # noqa: ARG001
    """Capture a Chromium screenshot automatically when a test call fails."""
    outcome = yield
    rep = outcome.get_result()
    if rep.when != "call" or not rep.failed:
        return
    test_page = item.funcargs.get("page")
    if test_page is None:
        return
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", item.name)
    with contextlib.suppress(PlaywrightError, OSError):
        test_page.screenshot(path=str(SCREENSHOT_DIR / f"failure_{safe_name}.png"), full_page=True)
