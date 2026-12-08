"""Page Object for `/login` authentication flow."""

from __future__ import annotations

import re

from playwright.sync_api import expect

from .base_page import BasePage


class LoginPage(BasePage):
    """Encapsulates interactions with the UTask login form."""

    def open(self) -> None:
        self.goto("/login")
        expect(self.page.get_by_role("heading", name="Đăng nhập vào UTask")).to_be_visible()

    def login(self, email: str, password: str) -> None:
        self.page.get_by_label("Email trường học", exact=True).fill(email)
        self.page.get_by_label("Mật khẩu", exact=True).fill(password)
        self.page.get_by_role("button", name="Đăng nhập", exact=True).click()

    def submit_empty(self) -> None:
        self.page.get_by_role("button", name="Đăng nhập", exact=True).click()

    def expect_field_validation_errors(self, *messages: str) -> None:
        for msg in messages:
            expect(self.page.get_by_text(msg, exact=True)).to_be_visible()

    def expect_error_visible(self) -> str:
        alert = self.page.get_by_role("alert")
        expect(alert).to_be_visible()
        text = alert.inner_text().strip()
        assert text, "Expected non-empty login error message"
        return text

    def expect_logged_in(self) -> None:
        expect(self.page).not_to_have_url(re.compile(r"/login(?:\?|$)"))
        # The authenticated layout renders `<main>`. The sidebar is off-canvas below the `lg` breakpoint and
        # teacher/admin layouts name it differently, so the main landmark is the viewport-independent signal.
        expect(self.page.get_by_role("main").first).to_be_visible(timeout=15_000)

    def expect_logged_in_teacher(self) -> None:
        expect(self.page).to_have_url(re.compile(r"/teacher(?:/|$)"), timeout=15_000)
        expect(self.page.get_by_role("navigation", name="Điều hướng giảng viên")).to_be_visible(
            timeout=15_000
        )

    def logout(self, display_name_or_email: str) -> None:
        sidebar = self.page.locator("aside").first
        sidebar.get_by_role("button", name=re.compile(re.escape(display_name_or_email))).click()
        self.page.get_by_role("menuitem", name=re.compile(r"Đăng xuất")).click()
        expect(self.page).to_have_url(re.compile(r"/login(?:\?|$)"), timeout=15_000)
