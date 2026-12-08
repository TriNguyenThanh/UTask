"""Page Object for `/my-work` student assigned tasks view."""

from __future__ import annotations

from playwright.sync_api import expect

from .base_page import BasePage


class MyWorkPage(BasePage):
    """Encapsulates student assigned-task assertions and navigation from `/my-work`."""

    def open(self) -> None:
        self.goto("/my-work")
        expect(self.page.get_by_role("heading", name="Nhiệm vụ của tôi")).to_be_visible(
            timeout=15_000
        )

    def expect_task_visible(self, title: str, *, visible: bool = True) -> None:
        section = self.page.locator("section#my-tasks")
        expect(section).to_be_visible(timeout=15_000)
        task_link = section.get_by_text(title, exact=True)
        if visible:
            expect(task_link).to_be_visible(timeout=15_000)
        else:
            expect(task_link).to_be_hidden(timeout=15_000)

    def open_task(self, title: str) -> None:
        section = self.page.locator("section#my-tasks")
        section.get_by_role("link", name=title, exact=True).click()
