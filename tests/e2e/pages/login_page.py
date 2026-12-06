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

    def expect_error_visible(self) -> str:
        alert = self.page.get_by_role("alert")
        expect(alert).to_be_visible()
        text = alert.inner_text().strip()
        assert text, "Expected non-empty login error message"
        return text

    def expect_logged_in(self) -> None:
        expect(self.page).not_to_have_url(re.compile(r"/login(?:\?|$)"))
        expect(self.page.get_by_role("navigation", name="Điều hướng chính")).to_be_visible(
            timeout=15_000
        )
        # The authenticated layout renders `<main>`. The sidebar is off-canvas below the `lg` breakpoint and
        # teacher/admin layouts name it differently, so the main landmark is the viewport-independent signal.
        expect(self.page.get_by_role("main").first).to_be_visible(timeout=15_000)
