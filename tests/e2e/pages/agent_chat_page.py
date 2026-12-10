"""Page Object for the floating `UAssistant` project AI chat panel (`US1-02`)."""

from __future__ import annotations

from playwright.sync_api import Locator, expect

from .base_page import BasePage


class AgentChatPage(BasePage):
    """Encapsulates interactions with `AgentChatWorkspace` and `ChatPlanCard`."""

    @property
    def dialog(self) -> Locator:
        return self.page.get_by_role("dialog", name="UAssistant")

    @property
    def plan_card(self) -> Locator:
        return self.dialog.get_by_role("region", name="Đề xuất thay đổi").last

    def open(self) -> None:
        self.page.get_by_role("button", name="Mở UAssistant").click()
        expect(self.dialog).to_be_visible(timeout=15_000)
        expect(self.dialog.locator("#agent-chat-message")).to_be_visible(timeout=10_000)

    def close(self) -> None:
        self.dialog.get_by_role("button", name="Ẩn UAssistant").click()
        expect(self.dialog).to_be_hidden(timeout=10_000)

    def send_message(self, message: str) -> None:
        composer = self.dialog.locator("#agent-chat-message")
        composer.fill(message)
        self.dialog.get_by_role("button", name="Gửi", exact=True).click()

    def expect_plan_version(self, version: int) -> None:
        expect(self.plan_card).to_be_visible(timeout=15_000)
        expect(self.plan_card.get_by_text(f"Đề xuất · v{version}", exact=True)).to_be_visible(
            timeout=10_000
        )

    def remove_action(self, one_based_index: int) -> None:
        self.plan_card.get_by_role("button", name=f"Bỏ hành động {one_based_index}").click()

    def expect_dirty_blocks_apply(self) -> None:
        expect(
            self.plan_card.get_by_text("Lưu sửa hoặc hủy sửa trước khi áp dụng kế hoạch.")
        ).to_be_visible(timeout=10_000)
        expect(self.plan_card.get_by_role("button", name="Áp dụng", exact=True)).to_be_disabled()

    def cancel_revision(self) -> None:
        self.plan_card.get_by_role("button", name="Hủy sửa", exact=True).click()

    def save_revision(self) -> None:
        self.plan_card.get_by_role("button", name="Lưu sửa", exact=True).click()

    def apply_plan(self) -> None:
        btn = self.plan_card.get_by_role("button", name="Áp dụng", exact=True)
        expect(btn).to_be_enabled(timeout=10_000)
        btn.click()

    def expect_applied_receipt(self, count: int, task_code: str) -> None:
        expect(self.plan_card.get_by_text(f"Đã áp dụng {count} thao tác vào dự án.")).to_be_visible(
            timeout=15_000
        )
        expect(self.plan_card.get_by_text(task_code)).to_be_visible(timeout=10_000)
        expect(self.plan_card.get_by_role("button", name="Đã áp dụng", exact=True)).to_be_disabled()
