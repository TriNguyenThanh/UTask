"""Page Object for `/projects/:projectId/board` Kanban board, create issue, and block flows."""

from __future__ import annotations

import re

from playwright.sync_api import Locator, expect
from work_api_support import today_vn

from .base_page import BasePage


class ProjectBoardPage(BasePage):
    """Encapsulates Scrum board interactions for US-03 and US-04."""

    def open(self, project_id: str) -> None:
        """Open the board and wait for the toolbar, which renders with or without an active sprint."""
        self.goto(f"/projects/{project_id}/board")
        expect(self.page.get_by_label("Tìm kiếm issue")).to_be_visible(timeout=15_000)

    def column(self, state_name: str) -> Locator:
        """Board column named after a backend State (names are project data, not constants)."""
        return self.page.get_by_role("region", name=state_name, exact=True)

    def expect_empty_state(self, title: str) -> None:
        expect(self.page.get_by_role("heading", name=title)).to_be_visible(timeout=15_000)

    def expect_create_issue_visible(self, visible: bool) -> None:
        btn = self.page.get_by_role("button", name="Tạo Issue")
        if visible:
            expect(btn).to_be_visible()
        else:
            expect(btn).to_be_hidden()

    def open_create_issue_dialog(self) -> Locator:
        self.page.get_by_role("button", name="Tạo Issue").click()
        dialog = self.page.get_by_role("dialog")
        expect(dialog).to_be_visible()
        return dialog

    def expect_create_submit_disabled(self, disabled: bool) -> None:
        dialog = self.page.get_by_role("dialog")
        btn = dialog.get_by_role("button", name="Tạo Issue")
        if disabled:
            expect(btn).to_be_disabled()
        else:
            expect(btn).to_be_enabled()

    def create_issue_in_sprint(
        self,
        *,
        title: str,
        description: str,
        points: str,
        assignee_name: str,
        sprint_reason: str,
        due_date: str | None = None,
        expect_closed: bool = True,
    ) -> None:
        dialog = self.open_create_issue_dialog()
        dialog.locator("#ci-title").fill(title)
        dialog.locator("#ci-description").fill(description)
        dialog.locator("#ci-points").fill(points)
        resolved_due = today_vn().isoformat() if due_date is None else due_date
        if resolved_due:
            dialog.locator("#ci-due").fill(resolved_due)
        dialog.get_by_label(assignee_name).check()
        sprint_reason_box = dialog.locator("#ci-sprint-reason")
        if sprint_reason_box.is_visible():
            sprint_reason_box.fill(sprint_reason)
        dialog.get_by_role("button", name="Tạo Issue").click()
        if expect_closed:
            expect(dialog).to_be_hidden(timeout=15_000)

    def expect_card_in_column(self, column_name: str, issue_key: str) -> None:
        column = self.column(column_name)
        expect(column).to_be_visible(timeout=15_000)
        expect(column.locator(f'article[data-issue-key="{issue_key}"]')).to_be_visible(
            timeout=15_000
        )

    def expect_project_not_found(self) -> None:
        expect(self.page.get_by_text("Không tìm thấy dự án", exact=True)).to_be_visible(
            timeout=15_000
        )

    def card(self, issue_key: str) -> Locator:
        return self.page.locator(f'article[data-issue-key="{issue_key}"]')

    def card_by_title(self, title: str) -> Locator:
        return self.page.locator("article[data-issue-key]", has_text=title)

    def expect_card_assigned(self, title: str, assignee_name: str) -> Locator:
        """Verify issue card and assignee avatar tooltip appear on the board."""
        card = self.card_by_title(title)
        expect(card).to_be_visible(timeout=15_000)
        expect(card.get_by_title(assignee_name, exact=True)).to_be_visible(timeout=15_000)
        return card

    def open_card_actions(self, issue_key: str) -> None:
        self.card(issue_key).get_by_role("button", name=f"Thao tác cho {issue_key}").click()

    def click_block_action(self, issue_key: str) -> None:
        self.open_card_actions(issue_key)
        self.page.get_by_role("menuitem", name="Đánh dấu bị chặn…").click()
        expect(self.page.get_by_role("dialog")).to_be_visible()

    def submit_block_reason(self, reason: str) -> None:
        dialog = self.page.get_by_role("dialog")
        dialog.get_by_label("Lý do").fill(reason)
        dialog.get_by_role("button", name="Đánh dấu bị chặn").click()

    def cancel_reason_dialog(self) -> None:
        dialog = self.page.get_by_role("dialog")
        dialog.get_by_role("button", name="Hủy").click()
        expect(dialog).to_be_hidden()

    def expect_reason_error(self) -> str:
        dialog = self.page.get_by_role("dialog")
        alert = dialog.get_by_role("alert")
        expect(alert).to_be_visible()
        return alert.inner_text().strip()

    def expect_card_blocked(self, issue_key: str, *, blocked: bool) -> None:
        article = self.card(issue_key)
        badge = article.get_by_text("Bị chặn", exact=True)
        if blocked:
            expect(self.page.get_by_role("dialog")).to_be_hidden(timeout=15_000)
            expect(badge).to_be_visible(timeout=15_000)
            expect(article).to_have_class(re.compile(r"border-rose-300"))
        else:
            expect(badge).to_be_hidden(timeout=15_000)

    def unblock_card(self, issue_key: str) -> None:
        self.open_card_actions(issue_key)
        self.page.get_by_role("menuitem", name="Bỏ đánh dấu bị chặn").click()

    def open_issue_panel(self, issue_key: str) -> None:
        self.card(issue_key).get_by_role(
            "button", name=re.compile(rf"^Mở chi tiết issue {re.escape(issue_key)}")
        ).click()
