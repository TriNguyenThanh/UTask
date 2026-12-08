"""Page Object for the notification bell (top bar) and `/notifications` inbox."""

from __future__ import annotations

import re

from playwright.sync_api import Locator, expect

from tests.e2e.pages.base_page import BasePage

# The Notification service answers after React Query has retried (about 7 s), so errors need a longer wait.
UNAVAILABLE_TIMEOUT = 30_000


class NotificationCenterPage(BasePage):
    """Encapsulates the bell popover and the inbox page."""

    @property
    def bell(self) -> Locator:
        return self.page.get_by_role("button", name=re.compile(r"^Thông báo"))

    @property
    def popover(self) -> Locator:
        return self.page.locator("[data-radix-popper-content-wrapper]")

    def open_bell(self) -> Locator:
        self.bell.click()
        expect(self.popover.get_by_text("Thông báo", exact=True)).to_be_visible()
        return self.popover

    def expect_bell_unavailable(self) -> None:
        popover = self.popover
        expect(popover.get_by_text("Không thể tải thông báo.")).to_be_visible(
            timeout=UNAVAILABLE_TIMEOUT
        )
        expect(popover.get_by_role("button", name="Thử lại")).to_be_visible()
        expect(popover.get_by_text("Không có thông báo nào.")).to_be_hidden()

    def open_inbox(self) -> None:
        self.goto("/notifications")

    def expect_inbox_unavailable(self) -> Locator:
        state = self.page.get_by_text("Không thể tải dữ liệu")
        expect(state).to_be_visible(timeout=UNAVAILABLE_TIMEOUT)
        expect(self.page.get_by_role("button", name="Thử lại")).to_be_visible()
        return state
