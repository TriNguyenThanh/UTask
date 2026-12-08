"""Page Object for `/projects/:projectId/info`: project facts, dashboard and archive controls."""

from __future__ import annotations

from playwright.sync_api import Locator, expect

from .base_page import BasePage


class ProjectInfoPage(BasePage):
    """Reads the project dashboard and drives the archive/unarchive confirmation."""

    def open(self, project_id: str) -> None:
        self.goto(f"/projects/{project_id}/info")
        expect(self.page.get_by_role("heading", name="Thông tin dự án")).to_be_visible(
            timeout=15_000
        )

    @property
    def dashboard(self) -> Locator:
        return self.page.get_by_role("region", name="Bảng điều khiển dự án")

    def metric(self, label: str) -> Locator:
        """The `<dd>` that follows the dashboard `<dt>` named `label`."""
        return self.dashboard.locator("dt", has_text=label).locator(
            "xpath=following-sibling::dd[1]"
        )

    def _stat_value(self, label: str) -> str:
        dd = self.metric(label).first
        expect(dd).to_be_visible(timeout=15_000)
        return dd.inner_text().strip()

    def expect_progress(
        self, *, percent_text: str, done_items_text: str, done_points_text: str
    ) -> None:
        expect(self.dashboard.locator("dd", has_text=percent_text).first).to_be_visible(
            timeout=15_000
        )
        assert self._stat_value("Hoàn thành") == percent_text
        assert self._stat_value("Việc xong") == done_items_text
        assert self._stat_value("Điểm xong") == done_points_text

    def archive_or_restore(self, *, archive: bool) -> None:
        """Press the archive (or restore) button and confirm in the dialog."""
        name = "Lưu trữ dự án" if archive else "Mở lại dự án"
        self.page.get_by_role("button", name=name).click()
        dialog = self.page.get_by_role("dialog")
        expect(dialog).to_be_visible()
        dialog.get_by_role("button", name="Lưu trữ" if archive else "Mở lại", exact=True).click()
        expect(dialog).to_be_hidden(timeout=15_000)
