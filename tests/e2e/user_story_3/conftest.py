"""Playwright Python + Vite riêng cho UI automation User Story 3."""

from __future__ import annotations

import os
import socket
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

import pytest
from network_fixtures import WorkspaceFixture
from playwright.sync_api import sync_playwright

SUITE_DIR = Path(__file__).resolve().parent
REPO_ROOT = SUITE_DIR.parents[2]
WEB_DIR = REPO_ROOT / "apps" / "web"
REPORT_DIR = SUITE_DIR / "reports"


def pytest_addoption(parser):
    parser.addoption(
        "--us3-headed", action="store_true", default=False, help="Hiện Chromium cho bộ UI US3."
    )


@pytest.fixture(autouse=True)
def case_metadata(request, record_property):
    marker = request.node.get_closest_marker("case_id")
    if marker:
        record_property("case_id", ", ".join(marker.args))


@pytest.fixture(scope="session")
def vite_base_url():
    """Không mượn server cũ: tránh chạy nhầm cổng hoặc nhầm chế độ thật/MSW."""
    external = os.environ.get("E2E_US3_BASE_URL", "").rstrip("/")
    if external:
        parsed = urlparse(external)
        if parsed.scheme != "http" or not parsed.hostname or parsed.port in (5174, 5175):
            raise pytest.UsageError(
                "E2E_US3_BASE_URL phải là HTTP của server US3 riêng, không dùng 5174/5175."
            )
        with urllib.request.urlopen(f"{external}/login", timeout=5) as response:
            if response.status != 200:
                raise RuntimeError("Server US3 bên ngoài chưa sẵn sàng.")
        yield external
        return
    port = int(os.environ.get("E2E_US3_VITE_PORT", "5176"))
    if port in (5174, 5175):
        raise pytest.UsageError("US3 không dùng cổng 5174/5175 của bộ test khác.")
    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", port)) == 0:
            raise pytest.UsageError(f"Cổng {port} đang được dùng; chọn E2E_US3_VITE_PORT khác.")
    env = os.environ.copy()
    env.update(
        {
            "VITE_ENABLE_MOCKS": "false",
            "VITE_REAL_SERVICES": "auth,classroom,work,integrations",
            "VITE_API_BASE_URL": "",
            "VITE_API_PROXY_TARGET": "http://127.0.0.1:9",
            "BROWSER": "none",
        }
    )
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    # Đường dẫn tương đối chạy được cả Node Linux và Node Windows gọi từ WSL.
    with (REPORT_DIR / "vite.log").open("w", encoding="utf-8") as log:
        proc = subprocess.Popen(
            [
                os.environ.get("E2E_US3_NODE", "node"),
                "node_modules/vite/bin/vite.js",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--strictPort",
            ],
            cwd=WEB_DIR,
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            base = f"http://127.0.0.1:{port}"
            deadline = time.monotonic() + 45
            while True:
                try:
                    with urllib.request.urlopen(f"{base}/login", timeout=2) as response:
                        if response.status == 200:
                            break
                except (urllib.error.URLError, TimeoutError, OSError):
                    pass
                if proc.poll() is not None or time.monotonic() >= deadline:
                    raise RuntimeError(f"Vite chưa sẵn sàng; xem {REPORT_DIR / 'vite.log'}")
                time.sleep(0.25)
            yield base
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)


@pytest.fixture(scope="session")
def browser(request):
    """Chromium thật, không dùng thư viện giả lập DOM."""
    with sync_playwright() as driver:
        launched = driver.chromium.launch(
            headless=not (
                request.config.getoption("--us3-headed") or os.environ.get("E2E_HEADED") == "1"
            ),
        )
        yield launched
        launched.close()


@pytest.fixture
def page(browser, request):
    """Context mới mỗi ca; chặn service worker để HTTP fixture không bị MSW nuốt."""
    context = browser.new_context(
        viewport={"width": 1440, "height": 1000},
        timezone_id="Asia/Ho_Chi_Minh",
        service_workers="block",
    )
    tab = context.new_page()
    tab.set_default_timeout(15_000)
    tab.on(
        "console",
        lambda message: print(f"Browser: {message.text}") if message.type == "error" else None,
    )
    tab.on("pageerror", lambda error: print(f"Browser exception: {error}"))
    yield tab
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    tab.screenshot(path=str(REPORT_DIR / f"{request.node.name}.png"), full_page=True)
    context.close()


@pytest.fixture
def workspace(page):
    """Chỉ giả lập HTTP; các test vẫn tương tác qua trang và selector thật."""
    fixture = WorkspaceFixture()
    fixture.install(page)
    yield fixture
    assert not fixture.unhandled, f"Cần đối chiếu hợp đồng route chưa phục vụ: {fixture.unhandled}"
