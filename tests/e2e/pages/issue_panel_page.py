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
        expect(dialog.get_by_text(reason, exact=True)).to_be_visible()

    def expect_github_link_text(self, issue_key: str, expected_text: str) -> None:
        dialog = self.expect_open(issue_key)
        section = dialog.locator("section", has_text="GitHub Development")
        expect(section).to_be_visible()
        expect(section.get_by_text(expected_text)).to_be_visible()

    def expect_status_editable(self, issue_key: str, *, editable: bool) -> None:
        dialog = self.expect_open(issue_key)
        select = dialog.locator("#issue-status-select")
        expect(select).to_be_visible(timeout=15_000)
        if editable:
            expect(select).to_be_enabled()
        else:
            expect(select).to_be_disabled()

    def expect_status_options(self, issue_key: str, *labels: str) -> None:
        dialog = self.expect_open(issue_key)
        options = dialog.locator("#issue-status-select option").all_inner_texts()
        for label in labels:
            assert label in options, f"Missing status option {label!r} in {options!r}"

    def change_status(self, issue_key: str, target_label: str) -> None:
        dialog = self.expect_open(issue_key)
        select = dialog.locator("#issue-status-select")
        expect(select).to_be_enabled(timeout=15_000)
        with self.page.expect_response(
            lambda resp: resp.request.method == "PATCH" and "/transition/" in resp.url and resp.ok,
            timeout=15_000,
        ):
            select.select_option(label=target_label)

    def expect_selected_status(self, issue_key: str, expected_label: str) -> None:
        dialog = self.expect_open(issue_key)
        select = dialog.locator("#issue-status-select")
        selected = select.evaluate("el => el.options[el.selectedIndex]?.text ?? ''")
        assert selected == expected_label, f"Expected status {expected_label!r}, got {selected!r}"

    def expect_history_entry_with_timestamp(self, issue_key: str, text_fragment: str) -> None:
        dialog = self.expect_open(issue_key)
        section = dialog.locator("section", has_text="Lịch sử (History)")
        expect(section).to_be_visible(timeout=15_000)
        item = section.locator("li", has_text=text_fragment).first
        expect(item).to_be_visible(timeout=15_000)
        timestamp = item.locator("time")
        expect(timestamp).to_be_visible()
        datetime_attr = timestamp.get_attribute("datetime") or ""
        assert datetime_attr, (
            f"Expected non-empty datetime attribute on history item {text_fragment!r}"
        )

    def close(self, issue_key: str) -> None:
        dialog = self.panel(issue_key)
        dialog.get_by_role("button", name="Đóng chi tiết issue").click()
        expect(dialog).to_be_hidden()
