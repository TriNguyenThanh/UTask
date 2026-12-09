"""US3-04/05: phần GitHub có thật trên UI; thiếu form thêm được skip rõ ràng."""

import pytest
from network_fixtures import PROJECT_ID, TASK_ID
from page_objects import ProjectPage
from playwright.sync_api import expect

LINK_TITLE = "US3-1 triển khai phân quyền"


@pytest.mark.case_id("TC_US3_04_016")
@pytest.mark.skip(
    reason=(
        "Chưa có UI thêm liên kết thủ công: apps/web/src/features/projects/components/"
        "RealGitLinks.tsx:61-103 chỉ render danh sách, Xác nhận và Gỡ; không có form nhập số PR."
    )
)
def test_TC_US3_04_016_member_manually_adds_pull_request(page):
    """Không bịa nút Thêm liên kết hay giả PASS bằng POST trực tiếp."""


@pytest.mark.case_id("TC_US3_04_009")
def test_TC_US3_04_009_member_views_and_confirms_existing_candidate(page, vite_base_url, workspace):
    """UI đã có: xem URL an toàn và xác nhận candidate đã tồn tại (không phải pipeline webhook)."""
    ui = ProjectPage(page, vite_base_url)
    ui.sign_in()
    ui.open_issue()
    links = ui.panel.get_by_role("list", name="Liên kết GitHub")
    expect(links.get_by_text("Chờ xác nhận", exact=True)).to_be_visible()
    link = links.get_by_role("link", name=LINK_TITLE, exact=True)
    expect(link).to_have_attribute("href", "https://github.com/nhom-nexus/nexus/pull/42")
    expect(link).to_have_attribute("target", "_blank")
    expect(link).to_have_attribute("rel", "noreferrer noopener")
    links.get_by_role("button", name=f"Xác nhận liên kết {LINK_TITLE}", exact=True).click()
    expect(links.get_by_text("Đã xác nhận", exact=True)).to_be_visible()
    expect(links.get_by_text("Chờ xác nhận", exact=True)).to_be_hidden()
    writes = [call for call in workspace.calls if call["path"].endswith("/confirm/")]
    assert len(writes) == 1
    assert writes[0]["path"] == f"/api/work/tasks/{TASK_ID}/github-links/link-1/confirm/"
    assert writes[0]["key"]
    page.reload()
    expect(
        page.get_by_role("list", name="Liên kết GitHub").get_by_text("Đã xác nhận", exact=True)
    ).to_be_visible()


@pytest.mark.case_id("TC_US3_04_013")
def test_TC_US3_04_013_member_removes_link_only_after_confirmation(page, vite_base_url, workspace):
    """Hủy dialog không gửi DELETE; đồng ý mới gỡ và tải lại vẫn không còn link."""
    workspace.links[0]["confirmation_status"] = "CONFIRMED"
    ui = ProjectPage(page, vite_base_url)
    ui.sign_in()
    ui.open_issue()
    remove = ui.panel.get_by_role("button", name=f"Gỡ liên kết {LINK_TITLE}", exact=True)
    remove.click()
    confirm = page.get_by_role("dialog", name="Gỡ liên kết GitHub?", exact=True)
    confirm.get_by_role("button", name="Hủy", exact=True).click()
    expect(confirm).to_be_hidden()
    assert not [call for call in workspace.calls if call["method"] == "DELETE"]
    remove.click()
    confirm.get_by_role("button", name="Gỡ liên kết", exact=True).click()
    expect(ui.panel.get_by_text("Chưa có liên kết mã nguồn.", exact=True)).to_be_visible()
    page.reload()
    expect(page.get_by_text("Chưa có liên kết mã nguồn.", exact=True)).to_be_visible()
    writes = [call for call in workspace.calls if call["method"] == "DELETE"]
    assert len(writes) == 1
    assert writes[0]["path"] == f"/api/work/tasks/{TASK_ID}/github-links/link-1/"


@pytest.mark.case_id("TC_US3_05_015")
def test_TC_US3_05_015_leader_views_repository_and_real_picker_controls(
    page, vite_base_url, workspace
):
    """Kho nằm trong Cài đặt, không phải tab Thông tin; kiểm đúng route sản phẩm."""
    ui = ProjectPage(page, vite_base_url)
    ui.sign_in("leader", "settings")
    section = page.get_by_role("region", name="Repository GitHub", exact=True)
    expect(section.get_by_text("Đã kết nối", exact=True)).to_be_visible()
    expect(section.get_by_text("nhom-nexus/nexus", exact=True)).to_be_visible()
    expect(section.get_by_text("· nhánh main", exact=True)).to_be_visible()
    expect(section.get_by_role("button", name="Ngắt kết nối", exact=True)).to_be_visible()
    section.get_by_role("button", name="Đổi repository", exact=True).click()
    picker = page.get_by_role("dialog", name="Chọn repository GitHub", exact=True)
    expect(picker.get_by_role("combobox", name="Tài khoản GitHub", exact=True)).to_be_visible()
    expect(picker.get_by_role("button", name="Chọn nhom-nexus/nexus", exact=True)).to_be_visible()
    page.keyboard.press("Escape")
    expect(picker).to_be_hidden()
    assert not [
        call
        for call in workspace.calls
        if call["method"] != "GET" and "/github/repository/" in call["path"]
    ]


@pytest.mark.case_id("TC_US3_05_015", "TC_US3_05_003")
def test_TC_US3_05_015_TC_US3_05_003_member_reads_code_but_cannot_connect_repository(
    page, vite_base_url, workspace
):
    """Member xem tab Mã nguồn; vào thẳng Cài đặt bị chặn thay vì thấy picker."""
    ui = ProjectPage(page, vite_base_url)
    ui.sign_in("member", "code")
    expect(page.get_by_text("nhom-nexus/nexus", exact=True)).to_be_visible()
    nav = page.get_by_role("navigation", name="Project navigation", exact=True)
    expect(nav.get_by_role("link", name="Cài đặt", exact=True)).to_be_hidden()
    for label in ("Chọn repository", "Đổi repository", "Ngắt kết nối"):
        expect(page.get_by_role("button", name=label, exact=True)).to_be_hidden()
    page.goto(f"{vite_base_url}/projects/{PROJECT_ID}/settings")
    expect(page.get_by_text("Không đủ quyền truy cập", exact=True)).to_be_visible()
    expect(page.get_by_role("region", name="Repository GitHub", exact=True)).to_be_hidden()
    assert not [
        call
        for call in workspace.calls
        if call["method"] != "GET" and "/github/repository/" in call["path"]
    ]
