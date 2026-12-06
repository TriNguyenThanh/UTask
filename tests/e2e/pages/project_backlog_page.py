"""Page Object for `/projects/:projectId/backlog` and AI Backlog generation dialog."""

from __future__ import annotations

from playwright.sync_api import expect

from .base_page import BasePage


class ProjectBacklogPage(BasePage):
    """Encapsulates Backlog view and AI backlog proposal review interactions (US-02)."""

    AI_BACKLOG_LABEL = "AI gợi ý backlog"

    def open(self, project_id: str) -> None:
        """Open the backlog and wait for the filter bar, which renders even when the backlog is empty."""
        self.goto(f"/projects/{project_id}/backlog")
        expect(self.page.get_by_label("Tìm kiếm issue")).to_be_visible(timeout=15_000)

    def expect_ai_button_visible(self, visible: bool) -> None:
        btn = self.page.get_by_role("button", name=self.AI_BACKLOG_LABEL)
        if visible:
            expect(btn).to_be_visible()
        else:
            expect(btn).to_be_hidden()

    def open_ai_backlog_dialog(self) -> None:
        self.page.get_by_role("button", name=self.AI_BACKLOG_LABEL).click()
        dialog = self.page.get_by_role("dialog")
        expect(dialog).to_be_visible()
        expect(dialog.get_by_role("heading", name=self.AI_BACKLOG_LABEL)).to_be_visible()

    def generate_ai_proposals(self, description_override: str | None = None) -> None:
        dialog = self.page.get_by_role("dialog")
        desc = dialog.locator("#ai-backlog-description")
        if description_override is not None:
            desc.fill(description_override)
        expect(desc).not_to_have_value("", timeout=10_000)
        dialog.get_by_role("button", name="Tạo gợi ý").click()
        expect(dialog.get_by_role("checkbox", name="Chọn đề xuất 1")).to_be_visible(timeout=15_000)

    def cancel_ai_proposals(self) -> None:
        dialog = self.page.get_by_role("dialog")
        dialog.get_by_role("button", name="Hủy").click()
        # Footer "Đóng" (bỏ gợi ý) đứng trước nút X của hộp thoại trong DOM.
        dialog.get_by_role("button", name="Đóng").first.click()
        expect(dialog).to_be_hidden()

    def toggle_proposal(self, index_1based: int) -> None:
        dialog = self.page.get_by_role("dialog")
        dialog.get_by_role("checkbox", name=f"Chọn đề xuất {index_1based}").click()

    def edit_proposal_title(self, index_1based: int, new_title: str) -> None:
        dialog = self.page.get_by_role("dialog")
        dialog.get_by_label(f"Tiêu đề đề xuất {index_1based}").fill(new_title)

    def confirm_selected_proposals(self, expected_count: int) -> None:
        dialog = self.page.get_by_role("dialog")
        dialog.get_by_role("button", name=f"Tạo {expected_count} issue").click()
        expect(dialog).to_be_hidden(timeout=15_000)

    def expect_issue_title_visible(self, title: str, *, visible: bool) -> None:
        locator = self.page.get_by_text(title)
        if visible:
            expect(locator.first).to_be_visible(timeout=15_000)
        else:
            expect(locator).to_have_count(0)
