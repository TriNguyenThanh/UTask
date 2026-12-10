"""US3-01/02 (hợp nhất US1-02): UAssistant nối `chat-plans/apply/` + DB thật; chỉ stub lượt LLM."""

from __future__ import annotations

from pathlib import Path

import pytest
from external_boundary_stubs import install_llm_turn_stub
from pages import ProjectWorkspacePage
from playwright.sync_api import Page, expect

_PROJECT_ID_KEY = "project_id"
_PROJECT_NAME_KEY = "project_name"
_PROPOSE_CHANGES_LABEL = "Đề xuất thay đổi"
_HIDE_ASSISTANT_LABEL = "Ẩn UAssistant"


def _apply_calls(recorder) -> list[dict]:
    return recorder.by_path_suffix("/chat-plans/apply/")


@pytest.mark.case_id("TC_US3_01_014")
def test_TC_US3_01_014_member_requests_decomposition_without_creating_tasks(
    page: Page,
    vite_base_url: str,
    us3_fixtures: dict,
    screenshot_dir: Path,
    recorder,
) -> None:
    """Member xem phản hồi phân rã tham khảo; `/backlog` trên DB thật không phát sinh task mới."""
    task = us3_fixtures["tasks"]["ai_member"]
    stub = install_llm_turn_stub(
        page,
        project_id=us3_fixtures[_PROJECT_ID_KEY],
        answer_only=True,
        hold_events=True,
    )
    ui = ProjectWorkspacePage(
        page,
        vite_base_url,
        screenshot_dir,
        us3_fixtures[_PROJECT_ID_KEY],
        us3_fixtures[_PROJECT_NAME_KEY],
    )
    ui.sign_in(us3_fixtures["member_email"], us3_fixtures["password"])

    with page.expect_request("**/api/ai/v1/chat/turns/*/events"):
        chat = ui.send("Phân rã task US3-1 thành các subtask nhỏ", target=task["id"])

    expect(chat.locator("header").get_by_role("status")).to_have_text("Đang trả lời")
    expect(chat.get_by_role("button", name="Hủy lượt", exact=True)).to_be_visible()
    stub.finish_turn()

    expect(chat.get_by_role("article", name="Trợ lý")).to_contain_text(
        "Có thể chia nhỏ công việc", timeout=15_000
    )
    expect(chat.get_by_role("button", name="Áp dụng", exact=True)).to_be_hidden()

    assert len(stub.turn_requests) == 1
    req = stub.turn_requests[0]
    assert req["body"][_PROJECT_ID_KEY] == us3_fixtures[_PROJECT_ID_KEY]
    assert req["body"]["message"] == "Phân rã task US3-1 thành các subtask nhỏ"
    assert req["body"]["initial_target"] == {"type": "task", "id": task["id"]}
    assert req["key"]
    assert _apply_calls(recorder) == []

    chat.get_by_role("button", name=_HIDE_ASSISTANT_LABEL).click()
    ui.open_route("backlog")
    expect(page.get_by_text(task["title"], exact=True)).to_be_visible(timeout=15_000)
    expect(page.get_by_text(us3_fixtures["ai_title"], exact=True)).to_be_hidden()


@pytest.mark.case_id("TC_US1_02_025")
def test_TC_US1_02_025_leader_previews_draft_without_changing_backlog(
    page: Page,
    vite_base_url: str,
    us3_fixtures: dict,
    screenshot_dir: Path,
    recorder,
) -> None:
    """Đề xuất bản nháp hiện trong UAssistant nhưng `/backlog` trên DB thật không đổi khi chưa Áp dụng."""
    preview_plan = us3_fixtures["ai_plans"]["preview"]
    preview_title = us3_fixtures["ai_preview_title"]
    task = us3_fixtures["tasks"]["ai_leader"]

    install_llm_turn_stub(
        page,
        project_id=us3_fixtures[_PROJECT_ID_KEY],
        plan=preview_plan,
        stub_plan_get=False,
    )
    ui = ProjectWorkspacePage(
        page,
        vite_base_url,
        screenshot_dir,
        us3_fixtures[_PROJECT_ID_KEY],
        us3_fixtures[_PROJECT_NAME_KEY],
    )
    ui.sign_in(us3_fixtures["leader_email"], us3_fixtures["password"])

    chat = ui.send("Đề xuất backlog nháp cho dự án")
    plan_region = chat.get_by_role("region", name=_PROPOSE_CHANGES_LABEL)
    expect(plan_region.get_by_text("Đề xuất · v1", exact=True)).to_be_visible(timeout=15_000)
    expect(plan_region.get_by_role("textbox").first).to_have_value(preview_title)
    expect(plan_region.get_by_role("button", name="Áp dụng", exact=True)).to_be_enabled()
    assert _apply_calls(recorder) == []

    chat.get_by_role("button", name=_HIDE_ASSISTANT_LABEL).click()
    ui.open_route("backlog")
    expect(page.get_by_text(task["title"], exact=True)).to_be_visible(timeout=15_000)
    expect(page.get_by_text(preview_title, exact=True)).to_be_hidden()


@pytest.mark.case_id("TC_US1_02_021")
def test_TC_US1_02_021_leader_confirms_and_sees_receipt_then_backlog(
    page: Page,
    vite_base_url: str,
    us3_fixtures: dict,
    screenshot_dir: Path,
    recorder,
) -> None:
    """Bấm Áp dụng gửi POST `chat-plans/apply/` qua Core -> AI (`ai_chat_plan` thật) -> Core DB."""
    apply_plan = us3_fixtures["ai_plans"]["apply"]
    ai_title = us3_fixtures["ai_title"]

    install_llm_turn_stub(
        page,
        project_id=us3_fixtures[_PROJECT_ID_KEY],
        plan=apply_plan,
        stub_plan_get=False,
    )
    ui = ProjectWorkspacePage(
        page,
        vite_base_url,
        screenshot_dir,
        us3_fixtures[_PROJECT_ID_KEY],
        us3_fixtures[_PROJECT_NAME_KEY],
    )
    ui.sign_in(us3_fixtures["leader_email"], us3_fixtures["password"])

    chat = ui.send("Đề xuất backlog để áp dụng chính thức")
    plan_region = chat.get_by_role("region", name=_PROPOSE_CHANGES_LABEL)
    button = plan_region.get_by_role("button", name="Áp dụng", exact=True)
    expect(button).to_be_enabled(timeout=15_000)
    assert _apply_calls(recorder) == []

    with page.expect_response(
        lambda resp: (
            resp.request.method == "POST"
            and resp.url.endswith(
                f"/api/work/projects/{us3_fixtures[_PROJECT_ID_KEY]}/chat-plans/apply/"
            )
            and resp.status == 200
        ),
        timeout=20_000,
    ):
        button.click()

    expect(plan_region.get_by_text("Đã áp dụng 1 thao tác vào dự án.", exact=True)).to_be_visible(
        timeout=15_000
    )
    expect(plan_region.get_by_role("button", name="Đã áp dụng", exact=True)).to_be_disabled()

    writes = _apply_calls(recorder)
    assert len(writes) == 1
    assert writes[0]["key"]
    assert writes[0]["body"] == {
        "plan_id": apply_plan["plan_id"],
        "version": apply_plan["version"],
        "digest": apply_plan["digest"],
    }

    chat.get_by_role("button", name=_HIDE_ASSISTANT_LABEL).click()
    ui.open_route("backlog")
    expect(page.get_by_text(ai_title, exact=True)).to_be_visible(timeout=15_000)


@pytest.mark.case_id("TC_US1_02_023", "TC_US3_01_007")
def test_TC_US1_02_023_TC_US3_01_007_member_has_no_leader_apply_action(
    page: Page,
    vite_base_url: str,
    us3_fixtures: dict,
    screenshot_dir: Path,
) -> None:
    """Member không thấy nút Áp dụng cho kế hoạch quản lý (create_task); Auth/Work chạy stack thật."""
    preview_plan = us3_fixtures["ai_plans"]["preview"]
    install_llm_turn_stub(
        page,
        project_id=us3_fixtures[_PROJECT_ID_KEY],
        plan=preview_plan,
        stub_plan_get=True,
    )
    ui = ProjectWorkspacePage(
        page,
        vite_base_url,
        screenshot_dir,
        us3_fixtures[_PROJECT_ID_KEY],
        us3_fixtures[_PROJECT_NAME_KEY],
    )
    ui.sign_in(us3_fixtures["member_email"], us3_fixtures["password"])

    chat = ui.send("Đề xuất backlog cho dự án")
    plan_region = chat.get_by_role("region", name=_PROPOSE_CHANGES_LABEL)
    expect(plan_region.get_by_text("Đề xuất · v1", exact=True)).to_be_visible(timeout=15_000)
    expect(plan_region.get_by_role("button", name="Áp dụng", exact=True)).to_have_count(0)
    expect(
        plan_region.get_by_text(
            "Chỉ trưởng nhóm mới có quyền áp dụng các thao tác quản lý trong kế hoạch này.",
            exact=True,
        )
    ).to_be_visible()
