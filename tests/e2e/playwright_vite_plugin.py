"""Shared Playwright and local Vite fixtures for UTask E2E suites."""

from __future__ import annotations

import contextlib
import json
import os
import re
import socket
import subprocess
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import pytest
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

__all__ = [
    "SuiteRuntimeConfig",
    "_bind_e2e_runtime_config",
    "browser_instance",
    "build_suite_runtime_config",
    "case_metadata",
    "fixtures",
    "page",
    "pytest_runtest_makereport",
    "screenshot_dir",
    "vite_base_url",
]


@dataclass(frozen=True)
class SuiteRuntimeConfig:
    """Resolved paths and server configuration for an E2E suite."""

    web_dir: Path
    screenshot_dir: Path
    vite_port: int
    gateway_url: str
    runner_script: str


def build_suite_runtime_config(
    *,
    suite_file: str,
    report_subpath: tuple[str, ...],
    port_env: str,
    default_port: int,
    runner_script: str,
) -> SuiteRuntimeConfig:
    """Build suite runtime configuration relative to the calling suite conftest."""
    repo_root = Path(suite_file).resolve().parents[3]
    return SuiteRuntimeConfig(
        web_dir=repo_root / "apps" / "web",
        screenshot_dir=repo_root.joinpath(*report_subpath),
        vite_port=int(os.environ.get(port_env, str(default_port))),
        gateway_url=os.environ.get("E2E_GATEWAY_URL", "http://localhost:8080"),
        runner_script=runner_script,
    )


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


@pytest.fixture(autouse=True, scope="session")
def _bind_e2e_runtime_config(
    request: pytest.FixtureRequest,
    e2e_runtime_config: SuiteRuntimeConfig,
) -> None:
    """Store suite screenshot directory on pytest config for failure hooks."""
    request.config._utask_e2e_screenshot_dir = e2e_runtime_config.screenshot_dir


@pytest.fixture(scope="session")
def fixtures(e2e_runtime_config: SuiteRuntimeConfig) -> dict:
    """Load seeded E2E fixture identifiers and temporary credentials."""
    path_str = os.environ.get("E2E_FIXTURES_FILE", "").strip()
    if not path_str:
        raise RuntimeError(
            "Thieu bien moi truong E2E_FIXTURES_FILE. "
            f"Hay chay qua {e2e_runtime_config.runner_script}."
        )
    fixture_path = Path(path_str)
    if not fixture_path.is_file():
        raise RuntimeError(f"Khong tim thay file fixture: {fixture_path}")
    return json.loads(fixture_path.read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def screenshot_dir(e2e_runtime_config: SuiteRuntimeConfig) -> Path:
    """Ensure the suite E2E screenshot directory exists."""
    e2e_runtime_config.screenshot_dir.mkdir(parents=True, exist_ok=True)
    return e2e_runtime_config.screenshot_dir


@pytest.fixture(scope="session")
def vite_base_url(e2e_runtime_config: SuiteRuntimeConfig) -> str:
    """Ensure local Vite runs on the suite port with real gateway services enabled."""
    vite_base = f"http://127.0.0.1:{e2e_runtime_config.vite_port}"
    if _is_port_open("127.0.0.1", e2e_runtime_config.vite_port):
        _wait_for_http(f"{vite_base}/login", timeout_s=10.0)
        yield vite_base
        return

    vite_bin = e2e_runtime_config.web_dir / "node_modules" / "vite" / "bin" / "vite.js"
    if not vite_bin.is_file():
        raise RuntimeError(
            f"Khong tim thay Vite tai {vite_bin}. Hay cai dat dependencies trong apps/web."
        )

    env = os.environ.copy()
    env.update(
        {
            "VITE_ENABLE_MOCKS": "false",
            "VITE_REAL_SERVICES": "auth,classroom,work",
            "VITE_API_PROXY_TARGET": e2e_runtime_config.gateway_url,
            "BROWSER": "none",
        }
    )
    proc = subprocess.Popen(
        [
            "node",
            str(vite_bin),
            "--host",
            "127.0.0.1",
            "--port",
            str(e2e_runtime_config.vite_port),
            "--strictPort",
        ],
        cwd=str(e2e_runtime_config.web_dir),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        _wait_for_http(f"{vite_base}/login", timeout_s=45.0)
        yield vite_base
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
def pytest_runtest_makereport(item, call):
    """Capture a Chromium screenshot automatically when a test call fails."""
    del call
    outcome = yield
    rep = outcome.get_result()
    if rep.when != "call" or not rep.failed:
        return
    test_page = item.funcargs.get("page")
    if test_page is None:
        return
    target_dir = item.funcargs.get("screenshot_dir") or getattr(
        item.config, "_utask_e2e_screenshot_dir", None
    )
    if target_dir is None:
        return
    target_dir.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", item.name)
    with contextlib.suppress(PlaywrightError, OSError):
        test_page.screenshot(path=str(target_dir / f"failure_{safe_name}.png"), full_page=True)
