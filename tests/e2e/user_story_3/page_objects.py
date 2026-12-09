"""Page Object nhỏ, dùng role/label/thuộc tính đang có trong source."""

from __future__ import annotations

import re

from network_fixtures import PROJECT_ID, TASK_KEY
from playwright.sync_api import expect


class ProjectPage:
    def __init__(self, page, base_url):
        self.page = page
        self.base_url = base_url

    def sign_in(self, role="member", route="board"):
        # Đi vào route được bảo vệ để LoginForm giữ returnTo thật của Router.
        self.page.goto(f"{self.base_url}/projects/{PROJECT_ID}/{route}")
        expect(self.page.get_by_role("heading", name="Đăng nhập vào UTask")).to_be_visible()
        self.page.get_by_label("Email trường học", exact=True).fill(f"{role}@utask.test")
        self.page.get_by_label("Mật khẩu", exact=True).fill("demo1234")
        self.page.get_by_role("button", name="Đăng nhập", exact=True).click()
        expect(
            self.page.get_by_role("heading", name="Dự án kiểm thử US3", exact=True)
        ).to_be_visible()

    def open_route(self, route):
        self.page.goto(f"{self.base_url}/projects/{PROJECT_ID}/{route}")
        expect(
            self.page.get_by_role("heading", name="Dự án kiểm thử US3", exact=True)
        ).to_be_visible()

    @property
    def card(self):
        return self.page.locator(f'article[data-issue-key="{TASK_KEY}"]')

    @property
    def panel(self):
        return self.page.get_by_role("dialog", name=f"Chi tiết issue {TASK_KEY}")

    def open_issue(self):
        self.card.get_by_role("button", name=re.compile(rf"^Mở chi tiết issue {TASK_KEY}")).click()
        expect(self.panel.get_by_text("Chi tiết & Thuộc tính", exact=True)).to_be_visible()

    def close_issue(self):
        self.panel.get_by_role("button", name="Đóng chi tiết issue", exact=True).click()
        expect(self.panel).to_be_hidden()

    def action(self, label):
        self.card.get_by_role("button", name=f"Thao tác cho {TASK_KEY}").click()
        self.page.get_by_role("menuitem", name=label, exact=True).click()

    def block(self, reason):
        self.action("Đánh dấu bị chặn…")
        dialog = self.page.get_by_role("dialog", name=f"Đánh dấu {TASK_KEY} bị chặn")
        dialog.get_by_label("Lý do", exact=True).fill(reason)
        dialog.get_by_role("button", name="Đánh dấu bị chặn", exact=True).click()
        return dialog

    def open_chat(self):
        self.page.get_by_role("button", name="Mở UAssistant", exact=True).click()
        # Badge xử lý nằm trong Dialog.Title nên accessible name đổi khi gửi tin.
        dialog = self.page.get_by_role("dialog", name=re.compile(r"^UAssistant(?: Đang trả lời)?$"))
        expect(dialog.locator("#agent-chat-message")).to_be_visible()
        return dialog

    def send(self, message, target=None):
        dialog = self.open_chat()
        if target:
            dialog.get_by_label("Ngữ cảnh", exact=True).select_option(f"task:{target}")
        dialog.get_by_label("Tin nhắn cho UAssistant", exact=True).fill(message)
        dialog.get_by_role("button", name="Gửi", exact=True).click()
        return dialog
