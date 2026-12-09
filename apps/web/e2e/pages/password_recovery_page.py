"""Page Object for the password recovery request (`/forgot-password`) and the invalid reset link screen."""

from __future__ import annotations

from playwright.sync_api import expect

from tests.e2e.pages.base_page import BasePage

NEUTRAL_MESSAGE = "Nếu email tồn tại, bạn sẽ nhận được hướng dẫn."


class PasswordRecoveryPage(BasePage):
    """Encapsulates the email form that asks for a recovery link."""

    def open(self) -> None:
        self.goto("/forgot-password")
        expect(self.page.get_by_role("heading", name="Quên mật khẩu?")).to_be_visible()

    def submit(self, email: str) -> None:
        self.page.get_by_label("Email trường học").fill(email)
        self.page.get_by_role("button", name="Gửi liên kết khôi phục").click()

    def expect_neutral_confirmation(self) -> str:
        notice = self.page.get_by_role("status").filter(has_text="Đã tiếp nhận yêu cầu")
        expect(notice).to_be_visible(timeout=15_000)
        expect(notice).to_contain_text(NEUTRAL_MESSAGE)
        return notice.inner_text().strip()
