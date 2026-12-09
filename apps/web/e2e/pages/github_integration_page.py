"""Page Object for GitHub integration surfaces: account settings, project repository and code tab."""

from __future__ import annotations

from playwright.sync_api import Locator, expect

from tests.e2e.pages.base_page import BasePage

UNAVAILABLE_MESSAGE = "Chưa kết nối được tới GitHub lúc này. Vui lòng thử lại sau."
UNAVAILABLE_TIMEOUT = 30_000


class GitHubIntegrationPage(BasePage):
    """Encapsulates `/settings/integrations`, project settings repository card and the Code tab."""

    def open_account_settings(self) -> None:
        self.goto("/settings/integrations")

    def expect_account_unavailable(self) -> None:
        expect(self.page.get_by_text(UNAVAILABLE_MESSAGE)).to_be_visible(
            timeout=UNAVAILABLE_TIMEOUT
        )
        expect(self.page.get_by_role("button", name="Thử lại")).to_be_visible()

    def expect_no_connection_claimed(self) -> None:
        """The page must neither claim a link nor offer the connect/disconnect actions while GitHub is unreachable."""
        for text in ("Kết nối GitHub", "Ngắt kết nối", "Đã kết nối"):
            expect(self.page.get_by_text(text)).to_have_count(0)

    def open_project_settings(self, project_id: str) -> None:
        self.goto(f"/projects/{project_id}/settings")

    @property
    def repository_card(self) -> Locator:
        return self.page.locator(
            "section", has=self.page.get_by_text("Repository GitHub", exact=True)
        )

    def open_repository_picker(self) -> Locator:
        self.page.get_by_role("button", name="Chọn repository").click()
        dialog = self.page.get_by_role("dialog", name="Chọn repository GitHub")
        expect(dialog).to_be_visible()
        return dialog

    def open_code_tab(self, project_id: str) -> None:
        self.goto(f"/projects/{project_id}/code")
