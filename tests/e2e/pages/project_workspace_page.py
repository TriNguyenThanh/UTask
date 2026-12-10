"""Page Object tổng hợp cho không gian dự án UTask (Board, Backlog, Code, Settings, UAssistant)."""

from __future__ import annotations

import re
from pathlib import Path

from playwright.sync_api import Locator, Page, expect

from .base_page import BasePage
from .login_page import LoginPage


class ProjectWorkspacePage(BasePage):
    """Đóng gói thao tác UI theo role/label thật dùng dữ liệu fixture động."""

    def __init__(
        self,
        page: Page,
        base_url: str,
        screenshot_dir: Path,
        project_id: str,
        project_name: str,
    ) -> None:
        super().__init__(page, base_url, screenshot_dir)
        self.project_id = project_id
        self.project_name = project_name

    def sign_in(self, email: str, password: str, route: str = "board") -> None:
        """Đi vào route được bảo vệ để giữ returnTo thật qua `/login`."""
        self.goto(f"/projects/{self.project_id}/{route}")
        expect(self.page.get_by_role("heading", name="Đăng nhập vào UTask")).to_be_visible()
        login = LoginPage(self.page, self.base_url, self.screenshot_dir)
        login.login(email, password)
        expect(self.page.get_by_role("heading", name=self.project_name, exact=True)).to_be_visible(
            timeout=15_000
        )

    def open_route(self, route: str) -> None:
        self.goto(f"/projects/{self.project_id}/{route}")
        expect(self.page.get_by_role("heading", name=self.project_name, exact=True)).to_be_visible(
            timeout=15_000
        )

    def card(self, task_key: str) -> Locator:
        return self.page.locator(f'article[data-issue-key="{task_key}"]')

    def panel(self, task_key: str) -> Locator:
        return self.page.get_by_role("dialog", name=f"Chi tiết issue {task_key}")

    def open_issue(self, task_key: str) -> Locator:
        self.card(task_key).get_by_role(
            "button", name=re.compile(rf"^Mở chi tiết issue {re.escape(task_key)}")
        ).click()
        dialog = self.panel(task_key)
        expect(dialog.get_by_text("Chi tiết & Thuộc tính", exact=True)).to_be_visible(
            timeout=15_000
        )
        return dialog

    def close_issue(self, task_key: str) -> None:
        dialog = self.panel(task_key)
        dialog.get_by_role("button", name="Đóng chi tiết issue", exact=True).click()
        expect(dialog).to_be_hidden()

    def action(self, task_key: str, label: str) -> None:
        self.card(task_key).get_by_role("button", name=f"Thao tác cho {task_key}").click()
        self.page.get_by_role("menuitem", name=label, exact=True).click()

    def block(self, task_key: str, reason: str) -> Locator:
        self.action(task_key, "Đánh dấu bị chặn…")
        dialog = self.page.get_by_role("dialog", name=f"Đánh dấu {task_key} bị chặn")
        dialog.get_by_label("Lý do", exact=True).fill(reason)
        dialog.get_by_role("button", name="Đánh dấu bị chặn", exact=True).click()
        return dialog

    def open_chat(self) -> Locator:
        self.page.get_by_role("button", name="Mở UAssistant", exact=True).click()
        dialog = self.page.get_by_role("dialog", name=re.compile(r"^UAssistant(?: Đang trả lời)?$"))
        expect(dialog.locator("#agent-chat-message")).to_be_visible(timeout=10_000)
        return dialog

    def send(self, message: str, target: str | None = None) -> Locator:
        dialog = self.open_chat()
        if target:
            dialog.get_by_label("Ngữ cảnh", exact=True).select_option(f"task:{target}")
        dialog.get_by_label("Tin nhắn cho UAssistant", exact=True).fill(message)
        dialog.get_by_role("button", name="Gửi", exact=True).click()
        return dialog
