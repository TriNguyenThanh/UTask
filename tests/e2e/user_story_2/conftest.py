"""Pytest fixtures and local Vite launcher for User Story 2 E2E tests."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

E2E_DIR = Path(__file__).resolve().parent.parent
if str(E2E_DIR) not in sys.path:
    sys.path.insert(0, str(E2E_DIR))

from playwright_vite_plugin import (  # noqa: E402
    SuiteRuntimeConfig,
    _bind_e2e_runtime_config,
    browser_instance,
    build_suite_runtime_config,
    case_metadata,
    fixtures,
    page,
    pytest_runtest_makereport,
    screenshot_dir,
    vite_base_url,
)

__all__ = [
    "_bind_e2e_runtime_config",
    "browser_instance",
    "case_metadata",
    "e2e_runtime_config",
    "fixtures",
    "page",
    "pytest_runtest_makereport",
    "screenshot_dir",
    "vite_base_url",
]


@pytest.fixture(scope="session")
def e2e_runtime_config() -> SuiteRuntimeConfig:
    """Configure local Vite and screenshot output for User Story 2 E2E tests."""
    return build_suite_runtime_config(
        suite_file=__file__,
        report_subpath=("tests", "reports", "e2e", "user_story_2", "screenshots"),
        port_env="E2E_US2_VITE_PORT",
        default_port=5175,
        runner_script="tests/e2e/user_story_2/run_user_story_2_e2e_tests.sh",
    )
