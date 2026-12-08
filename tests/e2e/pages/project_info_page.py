"""Page Object for `/projects/:projectId/info` project progress dashboard."""

from __future__ import annotations

from playwright.sync_api import expect

from .base_page import BasePage


class ProjectInfoPage(BasePage):
    """Encapsulates project progress metrics rendered by `ProjectDashboardSection`."""

    def open(self, project_id: str) -> None:
        self.goto(f"/projects/{project_id}/info")
        expect(self.page.get_by_role("heading", name="Tổng quan tiến độ")).to_be_visible(
            timeout=15_000
        )

    def _stat_value(self, label: str) -> str:
        section = self.page.get_by_role("region", name="Bảng điều khiển dự án")
        dt = section.locator("dt", has_text=label).first
        dd = dt.locator("xpath=following-sibling::dd[1]")
        expect(dd).to_be_visible(timeout=15_000)
        return dd.inner_text().strip()

    def expect_progress(
        self, *, percent_text: str, done_items_text: str, done_points_text: str
    ) -> None:
        section = self.page.get_by_role("region", name="Bảng điều khiển dự án")
        expect(section.locator("dd", has_text=percent_text).first).to_be_visible(timeout=15_000)
        assert self._stat_value("Hoàn thành") == percent_text
        assert self._stat_value("Việc xong") == done_items_text
        assert self._stat_value("Điểm xong") == done_points_text
