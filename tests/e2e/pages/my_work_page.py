"""Page Object for `/my-work`: assigned-task tabs and the current-sprint progress cards."""

from __future__ import annotations

from playwright.sync_api import Locator, expect

from .base_page import BasePage


class MyWorkPage(BasePage):
    """Encapsulates the task list tabs, task assertions, and sprint cards of the student home."""

    def open(self) -> None:
        self.goto("/my-work")
        self.expect_loaded()

    def expect_loaded(self) -> None:
        expect(self.page.get_by_role("region", name="Nhiệm vụ của tôi")).to_be_visible(
            timeout=15_000
        )

    @property
    def tasks(self) -> Locator:
        return self.page.get_by_role("region", name="Nhiệm vụ của tôi")

    def expect_task_visible(self, title: str, *, visible: bool = True) -> None:
        expect(self.tasks).to_be_visible(timeout=15_000)
        task_link = self.tasks.get_by_text(title, exact=True)
        if visible:
            expect(task_link).to_be_visible(timeout=15_000)
        else:
            expect(task_link).to_be_hidden(timeout=15_000)

    def open_task(self, title: str) -> None:
        self.tasks.get_by_role("link", name=title, exact=True).click()

    def select_tab(self, name: str) -> None:
        """`name` is one of `Hôm nay`, `Tuần này`, `Quá hạn`, `Chưa đặt hạn`."""
        self.page.get_by_role("tab", name=name).click()
        expect(self.page.get_by_role("tab", name=name)).to_have_attribute("aria-selected", "true")

    def sprint_cards(self) -> Locator:
        return self.page.get_by_role("region", name="Tiến độ Đồ án trong kỳ")

    def open_sidebar_home(self) -> None:
        """In-app navigation to `Trang chủ`; keeps the client cache alive (no reload)."""
        self.page.get_by_role("navigation", name="Điều hướng chính").get_by_role(
            "link", name="Trang chủ"
        ).click()
        self.expect_loaded()
