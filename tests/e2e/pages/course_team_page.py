"""Page Object for `/courses/:classId/team` team formation and group join flows."""

from __future__ import annotations

from playwright.sync_api import expect

from .base_page import BasePage


class CourseTeamPage(BasePage):
    """Encapsulates student team formation and join-group-by-code interactions."""

    def open(self, class_id: str) -> None:
        self.goto(f"/courses/{class_id}/team")
        expect(self.page.get_by_role("heading", name="Thành lập Nhóm Đồ án")).to_be_visible(
            timeout=15_000
        )

    def open_join_group_dialog(self) -> None:
        self.page.get_by_role("button", name="Tham gia nhóm bằng mã").click()
        dialog = self.page.get_by_role("dialog")
        expect(dialog).to_be_visible()
        expect(dialog.get_by_role("heading", name="Tham gia nhóm bằng mã")).to_be_visible()

    def submit_invite_code(self, code: str) -> None:
        dialog = self.page.get_by_role("dialog")
        dialog.get_by_label("Mã mời nhóm").fill(code)
        dialog.get_by_role("button", name="Tham gia", exact=True).click()

    def expect_dialog_error(self) -> str:
        dialog = self.page.get_by_role("dialog")
        alert = dialog.get_by_role("alert")
        expect(alert).to_be_visible(timeout=10_000)
        text = alert.inner_text().strip()
        assert text, "Expected non-empty invite code error inside dialog"
        return text

    def expect_joined_team(self, team_name: str, project_id: str) -> None:
        expect(self.page.get_by_role("dialog")).to_be_hidden(timeout=15_000)
        expect(self.page.get_by_text(team_name, exact=True)).to_be_visible(timeout=15_000)
        project_link = self.page.get_by_role("link", name="Vào dự án")
        expect(project_link).to_be_visible(timeout=15_000)
        href = project_link.get_attribute("href") or ""
        assert project_id in href, f"Expected project link to contain {project_id}, got {href!r}"
