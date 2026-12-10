"""Page Object for the attachments block of the issue panel."""

from __future__ import annotations

from playwright.sync_api import Locator, expect

from tests.e2e.pages.base_page import BasePage


class IssueAttachmentsPage(BasePage):
    """Encapsulates the file picker, validation messages and the attachment list inside the issue dialog."""

    def open_issue(self, project_id: str, issue_code: str) -> Locator:
        self.goto(f"/projects/{project_id}/board?issue={issue_code}")
        dialog = self.page.get_by_role("dialog", name=f"Chi tiết issue {issue_code}")
        expect(dialog).to_be_visible(timeout=15_000)
        expect(dialog.get_by_text("Tệp đính kèm", exact=True)).to_be_visible()
        return dialog

    def picker(self, dialog: Locator) -> Locator:
        return dialog.get_by_label("Chọn tệp đính kèm")

    def choose(self, dialog: Locator, *, name: str, mime: str, content: bytes) -> None:
        self.picker(dialog).set_input_files({"name": name, "mimeType": mime, "buffer": content})
