"""Page Object for `/courses` student enrollment by join code and class access."""

from __future__ import annotations

from playwright.sync_api import expect

from .base_page import BasePage


class CoursesPage(BasePage):
    """Encapsulates student join-class-by-code and course list visibility."""

    def open(self) -> None:
        self.goto("/courses")
        expect(self.page.get_by_role("button", name="Tham gia lớp bằng mã")).to_be_visible(
            timeout=15_000
        )

    def open_join_class_dialog(self) -> None:
        self.page.get_by_role("button", name="Tham gia lớp bằng mã").click()
        dialog = self.page.get_by_role("dialog")
        expect(dialog).to_be_visible()
        expect(dialog.get_by_role("heading", name="Tham gia lớp bằng mã")).to_be_visible()

    def submit_class_code(self, code: str) -> None:
        dialog = self.page.get_by_role("dialog")
        dialog.get_by_label("Mã lớp", exact=True).fill(code)
        dialog.get_by_role("button", name="Tham gia", exact=True).click()

    def expect_dialog_error(self) -> str:
        dialog = self.page.get_by_role("dialog")
        alert = dialog.get_by_role("alert")
        expect(alert).to_be_visible(timeout=10_000)
        text = alert.inner_text().strip()
        assert text, "Expected non-empty error alert inside join-class dialog"
        return text

    def expect_joined_class(self, class_name: str, class_id: str) -> None:
        expect(self.page.get_by_role("dialog")).to_be_hidden(timeout=15_000)
        link = self.page.locator(f'a[href="/courses/{class_id}/team"]').first
        expect(link).to_be_visible(timeout=15_000)
        expect(self.page.get_by_text(class_name, exact=False).first).to_be_visible(timeout=15_000)

    def expect_single_class_entry(self, class_id: str) -> None:
        title_links = self.page.locator(f'main h4 a[href="/courses/{class_id}/team"]')
        expect(title_links).to_have_count(1, timeout=15_000)

    def expect_class_team_unavailable(self, class_id: str) -> None:
        self.goto(f"/courses/{class_id}/team")
        expect(self.page.get_by_text("Không tìm thấy môn học", exact=True)).to_be_visible(
            timeout=15_000
        )
