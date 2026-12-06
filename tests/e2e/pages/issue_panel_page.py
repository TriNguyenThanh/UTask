"""Page Object for the issue detail modal panel (`IssuePanel`)."""

from __future__ import annotations

from playwright.sync_api import Locator, expect

from .base_page import BasePage


class IssuePanelPage(BasePage):
    """Encapsulates assertions and actions inside the opened IssuePanel dialog."""

    def panel(self, issue_key: str) -> Locator:
        return self.page.get_by_role("dialog", name=f"Chi tiết issue {issue_key}")

    def expect_open(self, issue_key: str) -> Locator:
        dialog = self.panel(issue_key)
        expect(dialog).to_be_visible(timeout=15_000)
        expect(dialog.get_by_text("Chi tiết & Thuộc tính")).to_be_visible(timeout=15_000)
        return dialog

    def expect_blocked_reason(self, issue_key: str, reason: str) -> None:
        dialog = self.expect_open(issue_key)
        expect(dialog.get_by_text(reason)).to_be_visible()
        expect(dialog.get_by_text(reason, exact=True)).to_be_visible()

    def expect_github_link_text(self, issue_key: str, expected_text: str) -> None:
        dialog = self.expect_open(issue_key)
        section = dialog.locator("section", has_text="GitHub Development")
        expect(section).to_be_visible()
        expect(section.get_by_text(expected_text)).to_be_visible()

    def close(self, issue_key: str) -> None:
        dialog = self.panel(issue_key)
        dialog.get_by_role("button", name="Đóng chi tiết issue").click()
        expect(dialog).to_be_hidden()
