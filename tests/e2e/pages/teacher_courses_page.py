"""Page Object for `/teacher/*` class creation, join code issuance, and isolation."""

from __future__ import annotations

import re

from playwright.sync_api import Locator, expect

from .base_page import BasePage


class TeacherCoursesPage(BasePage):
    """Encapsulates teacher class creation, listing, and join-code issuance flows."""

    def open(self) -> None:
        self.goto("/teacher/courses")
        expect(self.page.get_by_role("heading", name="Lớp phụ trách")).to_be_visible(timeout=15_000)

    def open_create_dialog(self) -> Locator:
        self.page.get_by_role("button", name="Tạo lớp", exact=True).click()
        dialog = self.page.get_by_role("dialog", name="Tạo lớp")
        expect(dialog).to_be_visible()
        return dialog

    def submit_create_form(self) -> None:
        dialog = self.page.get_by_role("dialog", name="Tạo lớp")
        dialog.get_by_role("button", name="Tạo lớp", exact=True).click()

    def expect_validation_message(self, message: str) -> None:
        dialog = self.page.get_by_role("dialog", name="Tạo lớp")
        expect(dialog.get_by_text(message, exact=True)).to_be_visible()

    def create_class(
        self,
        *,
        course_id: str,
        class_code: str,
        term: str,
        name: str,
        starts_on: str,
        ends_on: str,
        min_members: str = "1",
        max_members: str = "5",
    ) -> str:
        dialog = self.open_create_dialog()
        dialog.get_by_label("Môn học", exact=True).select_option(value=course_id)
        dialog.get_by_label("Mã lớp", exact=True).fill(class_code)
        dialog.get_by_label("Học kỳ", exact=True).fill(term)
        dialog.get_by_label("Tên lớp", exact=True).fill(name)
        dialog.get_by_label("Ngày bắt đầu", exact=True).fill(starts_on)
        dialog.get_by_label("Ngày kết thúc", exact=True).fill(ends_on)
        dialog.get_by_label("Sĩ số nhóm tối thiểu", exact=True).fill(min_members)
        dialog.get_by_label("Sĩ số nhóm tối đa", exact=True).fill(max_members)
        self.submit_create_form()
        expect(self.page).to_have_url(re.compile(r"/teacher/courses/[0-9a-f-]+$"), timeout=15_000)
        match = re.search(r"/teacher/courses/([0-9a-f-]+)$", self.page.url)
        assert match, f"Expected new class UUID in URL, got {self.page.url!r}"
        return match.group(1)

    def expect_class_visible_in_list(self, class_name: str) -> None:
        self.open()
        expect(self.page.get_by_text(class_name, exact=False).first).to_be_visible(timeout=15_000)

    def open_course_settings(self, class_id: str) -> None:
        self.goto(f"/teacher/courses/{class_id}/settings")
        expect(self.page.get_by_text("Mã tham gia", exact=True)).to_be_visible(timeout=15_000)

    def issue_join_code(self) -> str:
        self.page.get_by_role("button", name="Tạo mã mới", exact=True).click()
        code_el = self.page.locator('span[aria-label="Mã tham gia vừa cấp"]')
        expect(code_el).to_be_visible(timeout=15_000)
        code = code_el.inner_text().strip()
        assert code, "Expected non-empty class join code"
        return code

    def expect_instructor_listed(self, instructor_name: str) -> None:
        expect(self.page.get_by_text(instructor_name, exact=False).first).to_be_visible(
            timeout=15_000
        )

    def expect_course_unavailable(self, class_id: str) -> None:
        self.goto(f"/teacher/courses/{class_id}")
        expect(self.page.get_by_text("Không tìm thấy lớp học", exact=True)).to_be_visible(
            timeout=15_000
        )

    def expect_forbidden(self) -> None:
        expect(self.page.get_by_text("Không đủ quyền truy cập", exact=True)).to_be_visible(
            timeout=15_000
        )
