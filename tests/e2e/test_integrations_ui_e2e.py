"""T4 — Integrations as seen in the browser, against the real Docker gateway.

The default Docker stack runs only the core service. Notification, Integration and AI services are not
started, so the gateway answers 503 for them and nothing here can reach GitHub, an AI model, a mailbox or
object storage. These tests therefore check what a user really sees when a provider is unavailable: honest
error states, no invented data, working recovery controls and correct role gating. Happy paths that need a
live provider (connect GitHub, accept AI proposals, notification content, stored attachments, delivered
email) are NOT covered here and are reported as gated/not verified.
"""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from pages import (
    GitHubIntegrationPage,
    IssueAttachmentsPage,
    IssuePanelPage,
    NotificationCenterPage,
    PasswordRecoveryPage,
    ProjectBacklogPage,
)
from playwright.sync_api import Locator, Page, expect
from work_api_support import WorkProject, WorkWorld, ok

expect.set_options(timeout=15_000)

# Raw gateway error bodies must never be read out to a user.
RAW_ERROR_MARKERS = ("<html", "<head>", "nginx")


def _visible_text(page: Page) -> str:
    return page.locator("body").inner_text()


def _expect_retry_response(page: Page, button: Locator, path: str) -> None:
    with page.expect_response(
        lambda response: response.request.method == "GET" and urlsplit(response.url).path == path,
    ) as retry:
        button.click()
    assert retry.value.status == 503


@pytest.mark.case_id("T4_INT_NOTIFICATIONS")
def test_notification_bell_reports_unavailable_service_without_inventing_items(
    page: Page, vite_providers_url: str, screenshot_dir: Path, sign_in
) -> None:
    sign_in("member", vite_providers_url)
    center = NotificationCenterPage(page, vite_providers_url, screenshot_dir)
    center.open_bell()
    center.expect_bell_unavailable()
    expect(center.bell).to_have_attribute("aria-label", "Thông báo")  # no unread counter made up

    _expect_retry_response(page, center.popover.get_by_role("button", name="Thử lại"), "/api/notifications/")
    center.expect_bell_unavailable()


@pytest.mark.case_id("T4_INT_NOTIFICATIONS")
def test_notification_inbox_shows_error_and_empty_counters_while_service_is_down(
    page: Page, vite_providers_url: str, screenshot_dir: Path, sign_in
) -> None:
    sign_in("leader", vite_providers_url)
    center = NotificationCenterPage(page, vite_providers_url, screenshot_dir)
    center.open_inbox()
    center.expect_inbox_unavailable()
    expect(page.get_by_role("button", name="Thử lại")).to_be_enabled()
    for tab in ("Tất cả", "Môn học & Nhóm", "Jira Tasks & PR", "Cảnh báo AI & Tiến độ"):
        expect(page.get_by_role("tab", name=re.compile(f"^{re.escape(tab)}"))).to_contain_text("0")
    center.save_screenshot("T4_INT_NOTIFICATIONS_inbox_unavailable.png")


@pytest.mark.case_id("T4_INT_NOTIFICATIONS")
def test_email_notification_preferences_show_error_instead_of_fake_toggles(
    page: Page, vite_providers_url: str, sign_in
) -> None:
    sign_in("member", vite_providers_url)
    page.goto(f"{vite_providers_url}/settings/profile")
    section = page.get_by_role("region", name="Thông báo qua email")
    expect(section).to_be_visible()
    expect(section.get_by_text("Không thể tải dữ liệu")).to_be_visible(timeout=30_000)
    expect(section.get_by_role("checkbox")).to_have_count(0)
    expect(section.get_by_role("button", name="Thử lại")).to_be_visible()


@pytest.mark.case_id("T4_INT_GITHUB")
def test_github_account_settings_report_unreachable_github_and_offer_retry(
    page: Page, vite_providers_url: str, screenshot_dir: Path, sign_in
) -> None:
    sign_in("leader", vite_providers_url)
    github = GitHubIntegrationPage(page, vite_providers_url, screenshot_dir)
    github.open_account_settings()
    github.expect_account_unavailable()
    github.expect_no_connection_claimed()

    _expect_retry_response(page, page.get_by_role("button", name="Thử lại"), "/api/integrations/api/v1/github/account")
    github.expect_account_unavailable()
    github.expect_no_connection_claimed()


@pytest.mark.case_id("T4_INT_GITHUB")
def test_project_without_repository_explains_it_and_leader_repository_picker_reports_github_down(
    page: Page, vite_providers_url: str, screenshot_dir: Path, sign_in, project: WorkProject
) -> None:
    sign_in("leader", vite_providers_url)
    github = GitHubIntegrationPage(page, vite_providers_url, screenshot_dir)
    github.open_code_tab(project.id)
    expect(page.get_by_text("Dự án chưa kết nối repository GitHub")).to_be_visible()
    page.get_by_role("link", name="Mở cài đặt dự án").click()
    expect(page).to_have_url(re.compile(rf"/projects/{project.id}/settings$"))

    expect(github.repository_card.get_by_text("Chưa kết nối", exact=True)).to_be_visible()
    picker = github.open_repository_picker()
    expect(picker.get_by_text("Chưa kết nối được tới GitHub lúc này. Vui lòng thử lại sau.")).to_be_visible(
        timeout=30_000
    )
    picker.get_by_role("button", name="Đóng").first.click()
    expect(picker).to_be_hidden()
    expect(github.repository_card.get_by_text("Chưa kết nối", exact=True)).to_be_visible()


@pytest.mark.case_id("T4_INT_GITHUB")
def test_member_sees_project_without_repository_but_cannot_change_it(
    page: Page, vite_providers_url: str, screenshot_dir: Path, sign_in, project: WorkProject
) -> None:
    sign_in("member", vite_providers_url)
    github = GitHubIntegrationPage(page, vite_providers_url, screenshot_dir)
    github.open_code_tab(project.id)
    expect(page.get_by_text("Dự án chưa kết nối repository GitHub")).to_be_visible()
    github.open_project_settings(project.id)
    # The T1 matrix makes project settings forbidden for plain members: no settings content, no repository control.
    expect(page.get_by_role("heading", name="Không đủ quyền truy cập")).to_be_visible()
    expect(page.get_by_role("link", name="Thông tin")).to_be_visible()
    expect(page.get_by_role("heading", name="Nhãn", exact=True)).to_have_count(0)
    expect(page.get_by_role("button", name="Chọn repository")).to_have_count(0)


@pytest.mark.case_id("T4_INT_AI")
def test_ai_backlog_form_blocks_generation_until_the_description_is_valid(
    page: Page, vite_base_url: str, screenshot_dir: Path, sign_in, project: WorkProject
) -> None:
    sign_in("leader")
    backlog = ProjectBacklogPage(page, vite_base_url, screenshot_dir)
    backlog.open(project.id)
    backlog.open_ai_backlog_dialog()
    dialog = page.get_by_role("dialog")
    description = dialog.locator("#ai-backlog-description")
    description.fill("")
    expect(dialog.get_by_role("button", name="Tạo gợi ý")).to_be_disabled()
    expect(dialog.get_by_role("alert").first).to_be_visible()
    description.fill("Hệ thống quản lý thư viện cho sinh viên: mượn trả sách và nhắc hạn.")
    expect(dialog.get_by_role("button", name="Tạo gợi ý")).to_be_enabled()


@pytest.mark.case_id("T4_INT_AI")
def test_ai_backlog_reports_unavailable_service_and_creates_no_issue(
    page: Page, vite_providers_url: str, screenshot_dir: Path, sign_in, project: WorkProject, work_world: WorkWorld
) -> None:
    sign_in("leader", vite_providers_url)
    backlog = ProjectBacklogPage(page, vite_providers_url, screenshot_dir)
    backlog.open(project.id)
    backlog.open_ai_backlog_dialog()
    dialog = page.get_by_role("dialog")
    dialog.locator("#ai-backlog-description").fill("Hệ thống quản lý thư viện cho sinh viên: mượn trả sách và nhắc hạn.")
    dialog.get_by_role("button", name="Tạo gợi ý").click()

    expect(dialog.get_by_role("alert").filter(has_not_text="Mô tả")).to_be_visible(timeout=30_000)
    expect(dialog.get_by_role("checkbox")).to_have_count(0)
    expect(dialog.get_by_role("button", name="Tạo gợi ý")).to_be_enabled()
    backlog.save_screenshot("T4_INT_AI_unavailable.png")

    dialog.get_by_role("button", name="Đóng").first.click()
    expect(dialog).to_be_hidden()
    expect(page.get_by_text("Backlog trống")).to_be_visible()
    stored = ok(work_world.actor("leader").get(f"/api/work/projects/{project.id}/tasks/"))
    assert stored == [] or stored.get("results") == []


@pytest.mark.case_id("T4_INT_AI")
@pytest.mark.parametrize("actor", ["member", "teacher"])
def test_ai_backlog_button_is_hidden_from_non_leaders(
    page: Page, vite_base_url: str, screenshot_dir: Path, sign_in, project: WorkProject, actor: str
) -> None:
    sign_in(actor)
    backlog = ProjectBacklogPage(page, vite_base_url, screenshot_dir)
    page.goto(f"{vite_base_url}/projects/{project.id}/backlog")
    expect(page.get_by_label("Tìm kiếm issue")).to_be_visible()
    backlog.expect_ai_button_visible(False)


ATTACHMENT_REJECTIONS = [
    pytest.param("chuong-trinh.exe", "application/x-msdownload", b"MZ", "Chỉ nhận ảnh JPEG/PNG/WebP, PDF, ZIP, văn bản thuần và JSON.", id="wrong-type"),
    pytest.param("rong.txt", "text/plain", b"", "Tệp rỗng, hãy chọn tệp khác.", id="empty"),
    pytest.param("qua-lon.zip", "application/zip", b"0" * (25 * 1024 * 1024 + 1), "vượt giới hạn 25.0 MB", id="over-25mb"),
]


@pytest.mark.case_id("T4_INT_ATTACHMENT")
@pytest.mark.parametrize(("name", "mime", "content", "message"), ATTACHMENT_REJECTIONS)
def test_invalid_attachment_is_rejected_in_the_panel_before_any_upload_request(
    page: Page, vite_base_url: str, screenshot_dir: Path, sign_in, project: WorkProject, name, mime, content, message
) -> None:
    task = project.task(assignees=["member"], title="Việc kiểm tra tệp đính kèm")
    project.active_sprint(task_ids=[task["id"]])
    sign_in("leader")
    upload_requests: list[str] = []
    page.on("request", lambda req: upload_requests.append(req.url) if "/attachments" in req.url and req.method == "POST" else None)

    attachments = IssueAttachmentsPage(page, vite_base_url, screenshot_dir)
    dialog = attachments.open_issue(project.id, task["code"])
    attachments.choose(dialog, name=name, mime=mime, content=content)

    expect(dialog.get_by_role("alert").filter(has_text=message)).to_be_visible()
    expect(dialog.get_by_text("Chưa có tệp đính kèm.")).to_be_visible()
    assert upload_requests == []


@pytest.mark.case_id("T4_INT_ATTACHMENT")
def test_valid_attachment_shows_storage_failure_and_leaves_the_list_empty_after_reload(
    page: Page, vite_base_url: str, screenshot_dir: Path, sign_in, project: WorkProject
) -> None:
    task = project.task(assignees=["member"], title="Việc tải tệp lên kho lưu trữ")
    project.active_sprint(task_ids=[task["id"]])
    sign_in("leader")
    attachments = IssueAttachmentsPage(page, vite_base_url, screenshot_dir)
    dialog = attachments.open_issue(project.id, task["code"])
    attachments.choose(dialog, name="ghi-chu.txt", mime="text/plain", content=b"noi dung kiem thu")

    expect(dialog.get_by_role("alert").filter(has_text="Không tải được tệp lên kho lưu trữ")).to_be_visible(timeout=30_000)
    expect(dialog.get_by_text("Chưa có tệp đính kèm.")).to_be_visible()
    expect(attachments.picker(dialog)).to_be_enabled()
    attachments.save_screenshot("T4_INT_ATTACHMENT_storage_unavailable.png")

    page.reload()
    dialog = IssuePanelPage(page, vite_base_url, screenshot_dir).expect_open(task["code"])
    expect(dialog.get_by_text("Chưa có tệp đính kèm.")).to_be_visible()
    expect(dialog.get_by_text("ghi-chu.txt")).to_have_count(0)


@pytest.mark.case_id("T4_INT_EMAIL")
def test_password_recovery_form_validates_the_email_before_sending(
    page: Page, vite_base_url: str, screenshot_dir: Path
) -> None:
    recovery = PasswordRecoveryPage(page, vite_base_url, screenshot_dir)
    recovery.open()
    recovery.submit("khong-phai-email")
    expect(page.get_by_text("Nhập địa chỉ email trường học hợp lệ.")).to_be_visible()
    expect(page.get_by_role("status").filter(has_text="Đã tiếp nhận yêu cầu")).to_have_count(0)


@pytest.mark.case_id("T4_INT_EMAIL")
def test_password_recovery_gives_the_same_answer_for_known_and_unknown_accounts(
    page: Page, vite_base_url: str, screenshot_dir: Path, work_world: WorkWorld
) -> None:
    recovery = PasswordRecoveryPage(page, vite_base_url, screenshot_dir)
    recovery.open()
    recovery.submit(work_world.email("leader"))
    known = recovery.expect_neutral_confirmation()

    recovery.open()
    recovery.submit("khong.ton.tai.t4@st.edu.vn")
    unknown = recovery.expect_neutral_confirmation()
    assert known == unknown
    assert "không tồn tại" not in unknown.lower()


@pytest.mark.case_id("T4_INT_EMAIL")
def test_incomplete_reset_link_is_rejected_and_leads_back_to_a_new_request(
    page: Page, vite_base_url: str
) -> None:
    page.goto(f"{vite_base_url}/auth/reset")
    expect(page.get_by_role("heading", name="Liên kết đặt lại mật khẩu không hợp lệ")).to_be_visible()
    page.get_by_role("link", name="Yêu cầu liên kết mới").click()
    expect(page).to_have_url(re.compile(r"/forgot-password$"))
    expect(page.get_by_role("heading", name="Quên mật khẩu?")).to_be_visible()


@pytest.mark.case_id("T4_INT_ERROR_TEXT")
def test_provider_errors_do_not_read_out_gateway_pages_on_github_and_picker_surfaces(
    page: Page, vite_providers_url: str, screenshot_dir: Path, sign_in, project: WorkProject
) -> None:
    """Guards the surfaces that already word provider outages for users (GitHub screens)."""
    sign_in("leader", vite_providers_url)
    page.goto(f"{vite_providers_url}/settings/integrations")
    expect(page.get_by_text("Chưa kết nối được tới GitHub lúc này.")).to_be_visible(timeout=30_000)
    text = _visible_text(page).lower()
    assert not any(marker in text for marker in RAW_ERROR_MARKERS)

    github = GitHubIntegrationPage(page, vite_providers_url, screenshot_dir)
    github.open_project_settings(project.id)
    picker = github.open_repository_picker()
    expect(picker.get_by_text("Chưa kết nối được tới GitHub lúc này.")).to_be_visible(timeout=30_000)
    assert not any(marker in picker.inner_text().lower() for marker in RAW_ERROR_MARKERS)
