"""Playwright Python + Vite + Docker Gateway E2E full-stack cho User Story 3."""

from __future__ import annotations

import base64
import contextlib
import importlib.util
import json
import os
import re
import socket
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

import pytest
from playwright.sync_api import Browser, BrowserContext, Page, sync_playwright
from playwright.sync_api import Error as PlaywrightError

SUITE_DIR = Path(__file__).resolve().parent
E2E_DIR = SUITE_DIR.parent
REPO_ROOT = E2E_DIR.parent.parent
if str(E2E_DIR) not in sys.path:
    sys.path.insert(0, str(E2E_DIR))

from external_boundary_stubs import RequestRecorder  # noqa: E402

REPORT_DIR = REPO_ROOT / "tests" / "reports" / "e2e" / "user_story_3"
SCREENSHOT_DIR = REPORT_DIR / "screenshots"
ENV_START_MARKER = "__UTASK_US3_E2E_ENV_START__"
ENV_END_MARKER = "__UTASK_US3_E2E_ENV_END__"
AI_PLAN_START_MARKER = "__UTASK_US3_AI_PLAN_START__"
AI_PLAN_END_MARKER = "__UTASK_US3_AI_PLAN_END__"


def _load_parent_serve_vite():
    spec = importlib.util.spec_from_file_location("btl_e2e_root_conftest", E2E_DIR / "conftest.py")
    if spec is None or spec.loader is None:
        raise RuntimeError("Không nạp được tests/e2e/conftest.py.")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.serve_vite


def _extract_json_block(raw: str, start_marker: str, end_marker: str) -> dict:
    start_idx = raw.index(start_marker) + len(start_marker)
    end_idx = raw.index(end_marker)
    return json.loads(raw[start_idx:end_idx].strip())


def _seed_via_docker() -> dict:
    seed_b64 = base64.b64encode((SUITE_DIR / "seed_us3_e2e_fixtures.py").read_bytes()).decode(
        "ascii"
    )
    loader = f"import base64; exec(base64.b64decode({seed_b64!r}).decode('utf-8'))"
    core_proc = subprocess.run(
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
    payload = _extract_json_block(core_proc.stdout, ENV_START_MARKER, ENV_END_MARKER)

    ai_proc = subprocess.run(
        [
            "docker",
            "exec",
            "-i",
            "-e",
            f"US3_PROJECT_ID={payload['project_id']}",
            "-e",
            f"US3_OWNER_ID={payload['leader_id']}",
            "-e",
            f"US3_TODO_STATE_ID={payload['todo_state_id']}",
            "-e",
            f"US3_AI_TITLE={payload['ai_title']}",
            "-e",
            f"US3_AI_PREVIEW_TITLE={payload['ai_preview_title']}",
            "utask-ai-service-1",
            "/app/.venv/bin/python",
            "-",
        ],
        input=(SUITE_DIR / "seed_us3_ai_plan.py").read_text(encoding="utf-8"),
        text=True,
        encoding="utf-8",
        capture_output=True,
        check=True,
    )
    payload["ai_plans"] = _extract_json_block(
        ai_proc.stdout, AI_PLAN_START_MARKER, AI_PLAN_END_MARKER
    )
    return payload


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--us3-headed", action="store_true", default=False, help="Hiện Chromium cho bộ E2E US3."
    )


@pytest.fixture(autouse=True)
def case_metadata(request: pytest.FixtureRequest, record_property) -> None:
    marker = request.node.get_closest_marker("case_id")
    if marker and marker.args:
        record_property("case_id", ", ".join(str(arg) for arg in marker.args))


@pytest.fixture(scope="session")
def us3_fixtures() -> dict:
    """Nạp dữ liệu thật đã seed ở Core DB + AI DB (hoặc từ E2E_FIXTURES_FILE)."""
    fixture_file = os.environ.get("E2E_FIXTURES_FILE", "").strip()
    if fixture_file:
        path = Path(fixture_file)
        if not path.is_file():
            raise RuntimeError(f"Không tìm thấy tệp fixture E2E_FIXTURES_FILE: {path}")
        return json.loads(path.read_text(encoding="utf-8"))
    return _seed_via_docker()


@pytest.fixture(scope="session")
def screenshot_dir() -> Path:
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    return SCREENSHOT_DIR


@pytest.fixture(scope="session")
def vite_base_url():
    """Khởi chạy Vite build nối Docker Nginx Gateway (`http://localhost:8080`) tại cổng 5176."""
    external = os.environ.get("E2E_US3_BASE_URL", "").rstrip("/")
    if external:
        parsed = urlparse(external)
        if parsed.scheme != "http" or not parsed.hostname or parsed.port in (5174, 5175):
            raise pytest.UsageError(
                "E2E_US3_BASE_URL phải là URL HTTP riêng cho US3, không dùng 5174/5175."
            )
        yield external
        return

    port = int(os.environ.get("E2E_US3_VITE_PORT", "5176"))
    if port in (5174, 5175):
        raise pytest.UsageError("US3 không dùng cổng 5174/5175 của bộ test khác.")
    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", port)) == 0:
            raise pytest.UsageError(f"Cổng {port} đang được dùng; chọn E2E_US3_VITE_PORT khác.")

    serve_vite = _load_parent_serve_vite()
    yield from serve_vite("auth,classroom,work,integrations", str(port), REPORT_DIR)


@pytest.fixture(scope="session")
def browser(request: pytest.FixtureRequest) -> Browser:
    """Khởi chạy Chromium thật cho E2E full-stack."""
    headed = bool(request.config.getoption("--us3-headed")) or os.environ.get("E2E_HEADED") == "1"
    with sync_playwright() as driver:
        launched = driver.chromium.launch(headless=not headed, slow_mo=120 if headed else 0)
        try:
            yield launched
        finally:
            launched.close()


@pytest.fixture
def page(browser: Browser) -> Page:
    """Context mới mỗi ca; chặn service worker để không bị MSW can thiệp."""
    context: BrowserContext = browser.new_context(
        viewport={"width": 1440, "height": 1000},
        timezone_id="Asia/Ho_Chi_Minh",
        service_workers="block",
    )
    tab = context.new_page()
    tab.set_default_timeout(15_000)
    yield tab
    context.close()


@pytest.fixture
def recorder(page: Page) -> RequestRecorder:
    """Ghi nhận request HTTP thụ động, không chặn hoặc sửa route."""
    return RequestRecorder(page)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo[None]):
    """Chụp ảnh minh chứng sau khi test lỗi, xfail hoặc hoàn tất."""
    del call
    outcome = yield
    report = outcome.get_result()
    if report.when == "call":
        tab = item.funcargs.get("page")
        if tab is not None:
            SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
            prefix = (
                "xfail_"
                if getattr(report, "wasxfail", False)
                else ("failure_" if report.failed else "")
            )
            safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", item.name)[:120]
            with contextlib.suppress(PlaywrightError, OSError):
                tab.screenshot(
                    path=str(SCREENSHOT_DIR / f"{prefix}{safe_name}.png"), full_page=True
                )
