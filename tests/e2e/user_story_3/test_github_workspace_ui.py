"""US1-01/05 (hợp nhất US1-01/US3-03): liên kết PR & kho GitHub thật trên Postgres 16 + Redis."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from external_boundary_stubs import install_github_picker_stub
from pages import ProjectWorkspacePage
from playwright.sync_api import Page, expect

_GITHUB_LINKS_FRAGMENT = "/github-links/"
_PROJECT_ID_KEY = "project_id"
_PROJECT_NAME_KEY = "project_name"
_MEMBER_EMAIL_KEY = "member_email"


@pytest.mark.case_id("TC_US1_01_019")
def test_TC_US1_01_019_member_views_and_confirms_existing_candidate(
    page: Page,
    vite_base_url: str,
    us3_fixtures: dict,
    screenshot_dir: Path,
    recorder,
) -> None:
    """Xem URL an toàn và xác nhận ứng viên PENDING ghi xuống Core DB thật (0 stub Core)."""
    task = us3_fixtures["tasks"]["confirm_link"]
    link_title = us3_fixtures["confirm_link_title"]
    link_id = us3_fixtures["confirm_link_id"]

    ui = ProjectWorkspacePage(
        page,
        vite_base_url,
        screenshot_dir,
        us3_fixtures[_PROJECT_ID_KEY],
        us3_fixtures[_PROJECT_NAME_KEY],
    )
    ui.sign_in(us3_fixtures[_MEMBER_EMAIL_KEY], us3_fixtures["password"])
    ui.open_issue(task["key"])

    links = ui.panel(task["key"]).get_by_role("list", name="Liên kết GitHub")
    expect(links.get_by_text("Chờ xác nhận", exact=True)).to_be_visible(timeout=15_000)
    link = links.get_by_role("link", name=link_title, exact=True)
    expect(link).to_have_attribute("href", "https://github.com/nhom-nexus/nexus/pull/42")
    expect(link).to_have_attribute("target", "_blank")
    expect(link).to_have_attribute("rel", "noreferrer noopener")

    links.get_by_role("button", name=f"Xác nhận liên kết {link_title}", exact=True).click()
    expect(links.get_by_text("Đã xác nhận", exact=True)).to_be_visible(timeout=15_000)
    expect(links.get_by_text("Chờ xác nhận", exact=True)).to_be_hidden()

    writes = recorder.by_path_suffix("/confirm/")
    assert len(writes) == 1
    assert writes[0]["path"] == f"/api/work/tasks/{task['id']}/github-links/{link_id}/confirm/"
    assert writes[0]["key"]

    ui.close_issue(task["key"])
    expect(page).not_to_have_url(re.compile(r"[?&]issue="))
    page.reload(wait_until="domcontentloaded")
    ui.open_issue(task["key"])
    expect(
        ui.panel(task["key"])
        .get_by_role("list", name="Liên kết GitHub")
        .get_by_text("Đã xác nhận", exact=True)
    ).to_be_visible(timeout=15_000)


@pytest.mark.case_id("TC_US1_01_022")
def test_TC_US1_01_022_member_removes_link_only_after_confirmation(
    page: Page,
    vite_base_url: str,
    us3_fixtures: dict,
    screenshot_dir: Path,
    recorder,
) -> None:
    """Hủy dialog không gửi DELETE; xác nhận mới xóa mềm trong Core DB và reload giữ nguyên."""
    task = us3_fixtures["tasks"]["remove_link"]
    link_title = us3_fixtures["remove_link_title"]
    link_id = us3_fixtures["remove_link_id"]

    ui = ProjectWorkspacePage(
        page,
        vite_base_url,
        screenshot_dir,
        us3_fixtures[_PROJECT_ID_KEY],
        us3_fixtures[_PROJECT_NAME_KEY],
    )
    ui.sign_in(us3_fixtures[_MEMBER_EMAIL_KEY], us3_fixtures["password"])
    panel = ui.open_issue(task["key"])

    remove = panel.get_by_role("button", name=f"Gỡ liên kết {link_title}", exact=True)
    remove.click()
    confirm = page.get_by_role("dialog", name="Gỡ liên kết GitHub?", exact=True)
    confirm.get_by_role("button", name="Hủy", exact=True).click()
    expect(confirm).to_be_hidden()
    assert recorder.by_method("DELETE", _GITHUB_LINKS_FRAGMENT) == []

    remove.click()
    confirm.get_by_role("button", name="Gỡ liên kết", exact=True).click()
    expect(panel.get_by_text("Chưa có liên kết mã nguồn.", exact=True)).to_be_visible(
        timeout=15_000
    )

    ui.close_issue(task["key"])
    expect(page).not_to_have_url(re.compile(r"[?&]issue="))
    page.reload(wait_until="domcontentloaded")
    reloaded_panel = ui.open_issue(task["key"])
    expect(reloaded_panel.get_by_text("Chưa có liên kết mã nguồn.", exact=True)).to_be_visible(
        timeout=15_000
    )

    writes = recorder.by_method("DELETE", _GITHUB_LINKS_FRAGMENT)
    assert len(writes) == 1
    assert writes[0]["path"] == f"/api/work/tasks/{task['id']}/github-links/{link_id}/"


@pytest.mark.case_id("TC_US3_03_015")
def test_TC_US3_03_015_leader_views_repository_and_real_picker_controls(
    page: Page,
    vite_base_url: str,
    us3_fixtures: dict,
    screenshot_dir: Path,
    recorder,
) -> None:
    """Trạng thái kho đọc từ Postgres 16 thật; chỉ 3 endpoint OAuth picker ngoài được stub."""
    install_github_picker_stub(
        page,
        leader_id=us3_fixtures["leader_id"],
        repo_id=us3_fixtures["repo_id"],
    )
    ui = ProjectWorkspacePage(
        page,
        vite_base_url,
        screenshot_dir,
        us3_fixtures[_PROJECT_ID_KEY],
        us3_fixtures[_PROJECT_NAME_KEY],
    )
    ui.sign_in(us3_fixtures["leader_email"], us3_fixtures["password"], "settings")

    section = page.get_by_role("region", name="Repository GitHub", exact=True)
    expect(section.get_by_text("Đã kết nối", exact=True)).to_be_visible(timeout=15_000)
    expect(section.get_by_text("nhom-nexus/nexus", exact=True)).to_be_visible()
    expect(section.get_by_text("· nhánh main", exact=True)).to_be_visible()
    expect(section.get_by_role("button", name="Ngắt kết nối", exact=True)).to_be_visible()

    section.get_by_role("button", name="Đổi repository", exact=True).click()
    picker = page.get_by_role("dialog", name="Chọn repository GitHub", exact=True)
    expect(picker.get_by_role("combobox", name="Tài khoản GitHub", exact=True)).to_be_visible(
        timeout=15_000
    )
    expect(picker.get_by_role("button", name="Chọn nhom-nexus/nexus", exact=True)).to_be_visible()
    page.keyboard.press("Escape")
    expect(picker).to_be_hidden()

    assert [
        call
        for call in recorder.calls
        if call["method"] != "GET" and "/github/repository/" in call["path"]
    ] == []


@pytest.mark.case_id("TC_US3_03_015", "TC_US3_03_003")
def test_TC_US3_03_015_TC_US3_03_003_member_reads_code_but_cannot_connect_repository(
    page: Page,
    vite_base_url: str,
    us3_fixtures: dict,
    screenshot_dir: Path,
    recorder,
) -> None:
    """Member xem tab Mã nguồn qua Core + Redis thật (0 stub); bị chặn khi vào thẳng Cài đặt."""
    ui = ProjectWorkspacePage(
        page,
        vite_base_url,
        screenshot_dir,
        us3_fixtures[_PROJECT_ID_KEY],
        us3_fixtures[_PROJECT_NAME_KEY],
    )
    ui.sign_in(us3_fixtures[_MEMBER_EMAIL_KEY], us3_fixtures["password"], "code")
    expect(page.get_by_text("nhom-nexus/nexus", exact=True)).to_be_visible(timeout=15_000)

    nav = page.get_by_role("navigation", name="Project navigation", exact=True)
    expect(nav.get_by_role("link", name="Cài đặt", exact=True)).to_be_hidden()
    for label in ("Chọn repository", "Đổi repository", "Ngắt kết nối"):
        expect(page.get_by_role("button", name=label, exact=True)).to_be_hidden()

    page.goto(f"{vite_base_url}/projects/{us3_fixtures[_PROJECT_ID_KEY]}/settings")
    expect(page.get_by_text("Không đủ quyền truy cập", exact=True)).to_be_visible(timeout=15_000)
    expect(page.get_by_role("region", name="Repository GitHub", exact=True)).to_be_hidden()

    assert [
        call
        for call in recorder.calls
        if call["method"] != "GET" and "/github/repository/" in call["path"]
    ] == []
