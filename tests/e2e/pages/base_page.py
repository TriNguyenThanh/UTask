"""Shared base Page Object with navigation and screenshot helpers."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from playwright.sync_api import Page

VIETNAM_TZ = timezone(timedelta(hours=7))


def today_vn() -> date:
    """Calendar date in the zone Work metrics use (Asia/Ho_Chi_Minh, no DST)."""
    return datetime.now(VIETNAM_TZ).date()


class BasePage:
    """Base Page Object encapsulating Playwright page, base URL, and screenshots."""

    def __init__(self, page: Page, base_url: str, screenshot_dir: Path) -> None:
        self.page = page
        self.base_url = base_url.rstrip("/")
        self.screenshot_dir = screenshot_dir

    def goto(self, path: str) -> None:
        """Navigate to an application route relative to Vite base URL."""
        normalized = path if path.startswith("/") else f"/{path}"
        self.page.goto(f"{self.base_url}{normalized}", wait_until="domcontentloaded")

    def save_screenshot(self, filename: str) -> Path:
        """Save a PNG screenshot under the configured E2E evidence directory."""
        self.screenshot_dir.mkdir(parents=True, exist_ok=True)
        target = self.screenshot_dir / filename
        self.page.screenshot(path=str(target), full_page=True)
        return target
