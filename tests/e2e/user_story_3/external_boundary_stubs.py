"""Stub đúng ranh giới ngoài (LLM stream và GitHub OAuth picker) cho E2E full-stack US3.

Cấm tuyệt đối chặn hoặc giả lập `/api/auth/`, `/api/classroom/` hoặc `/api/work/`.
Mọi luồng Core đi thẳng tới Docker Nginx Gateway `http://localhost:8080` và PostgreSQL 16 thật.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from urllib.parse import urlparse
from uuid import uuid4

from playwright.sync_api import Page, Request, Route

FORBIDDEN_INTERNAL_PREFIXES = ("/api/auth/", "/api/classroom/", "/api/work/")
_JSON_CONTENT_TYPE = "application/json"
ALLOWED_EXTERNAL_PREFIXES = (
    "**/api/ai/v1/chat/turns",
    "**/api/ai/v1/chat/plans/",
    "**/api/integrations/api/v1/github/account",
    "**/api/integrations/api/v1/github/installations",
)


def _register_external_route(page: Page, pattern: str, handler) -> None:
    """Bảo vệ ranh giới full-stack: ném ValueError nếu stub chạm vào Auth/Classroom/Work."""
    for forbidden in FORBIDDEN_INTERNAL_PREFIXES:
        if forbidden in pattern or forbidden.rstrip("/") in pattern:
            raise ValueError(f"Cấm stub route nội bộ UTask: {pattern}")
    if not any(pattern.startswith(prefix) for prefix in ALLOWED_EXTERNAL_PREFIXES):
        raise ValueError(f"Pattern route ngoài không nằm trong danh sách cho phép: {pattern}")
    page.route(pattern, handler)


class RequestRecorder:
    """Bộ ghi request thụ động qua `page.on('request')`, không can thiệp network."""

    def __init__(self, page: Page) -> None:
        self.calls: list[dict] = []
        page.on("request", self._on_request)

    def _on_request(self, request: Request) -> None:
        parsed = urlparse(request.url)
        if not parsed.path.startswith("/api/"):
            return
        body = None
        if request.post_data:
            try:
                body = request.post_data_json
            except ValueError:
                body = None
        self.calls.append(
            {
                "method": request.method,
                "path": parsed.path,
                "body": body,
                "key": request.headers.get("idempotency-key"),
            }
        )

    def by_path_suffix(self, suffix: str) -> list[dict]:
        return [call for call in self.calls if call["path"].endswith(suffix)]

    def by_method(self, method: str, path_fragment: str = "") -> list[dict]:
        return [
            call
            for call in self.calls
            if call["method"] == method and path_fragment in call["path"]
        ]


class LlmTurnStubController:
    """Điều khiển phản hồi lượt chat LLM để kiểm chứng trạng thái Đang trả lời / Hủy lượt."""

    def __init__(self) -> None:
        self.pending_event: Route | None = None
        self.turn_payload: dict | None = None
        self.hold_events = False
        self.turn_requests: list[dict] = []

    def finish_turn(self) -> None:
        if self.pending_event is None or self.turn_payload is None:
            raise AssertionError("Chưa nhận request SSE `/events` từ giao diện UAssistant.")
        body = f"event: status\ndata: {json.dumps(self.turn_payload, ensure_ascii=False)}\n\n"
        self.pending_event.fulfill(
            status=200,
            content_type="text/event-stream; charset=utf-8",
            body=body,
        )
        self.pending_event = None
        self.hold_events = False


def install_llm_turn_stub(
    page: Page,
    *,
    project_id: str,
    plan: dict | None = None,
    answer_only: bool = False,
    hold_events: bool = False,
    stub_plan_get: bool = False,
) -> LlmTurnStubController:
    """Chỉ stub ranh giới LLM (`/api/ai/v1/chat/turns*`); `chat-plans/apply/` chạy thật."""
    ctrl = LlmTurnStubController()
    ctrl.hold_events = hold_events

    def make_turn_payload(body: dict) -> tuple[str, dict]:
        now = datetime.now(UTC)
        created = now.isoformat()
        expires = (now + timedelta(minutes=30)).isoformat()
        turn_id = str(uuid4())
        if answer_only:
            result = {
                "kind": "answer",
                "message": "Có thể chia nhỏ công việc; hãy tạo subtask thủ công theo quyền được giao.",
            }
        else:
            if plan is None:
                raise ValueError("Cần truyền plan khi answer_only=False.")
            result = {
                "kind": "plan",
                "message": "Đề xuất công việc ở dạng bản nháp.",
                "plan": plan,
            }
        turn_obj = {
            "turn_id": turn_id,
            "session_id": body["session_id"],
            "project_id": project_id,
            "status": "succeeded",
            "created_at": created,
            "updated_at": created,
            "expires_at": expires,
            "result": result,
        }
        return turn_id, turn_obj

    def handle_create_turn(route: Route) -> None:
        if route.request.method != "POST":
            route.continue_()
            return
        body = route.request.post_data_json or {}
        ctrl.turn_requests.append(
            {
                "body": body,
                "key": route.request.headers.get("idempotency-key"),
            }
        )
        _, turn_obj = make_turn_payload(body)
        ctrl.turn_payload = turn_obj
        queued = {**turn_obj, "status": "queued", "result": None}
        route.fulfill(
            status=202,
            content_type=_JSON_CONTENT_TYPE,
            body=json.dumps(queued, ensure_ascii=False),
        )

    def handle_turn_events(route: Route) -> None:
        if ctrl.turn_payload is None:
            route.continue_()
            return
        ctrl.pending_event = route
        if not ctrl.hold_events:
            ctrl.finish_turn()

    def handle_turn_poll(route: Route) -> None:
        if urlparse(route.request.url).path.endswith("/events"):
            route.fallback()
            return
        if ctrl.turn_payload is None:
            route.continue_()
            return
        payload = (
            {**ctrl.turn_payload, "status": "running", "result": None}
            if ctrl.hold_events
            else ctrl.turn_payload
        )
        route.fulfill(
            status=200,
            content_type=_JSON_CONTENT_TYPE,
            body=json.dumps(payload, ensure_ascii=False),
        )

    _register_external_route(page, "**/api/ai/v1/chat/turns/*", handle_turn_poll)
    _register_external_route(page, "**/api/ai/v1/chat/turns/*/events", handle_turn_events)
    _register_external_route(page, "**/api/ai/v1/chat/turns", handle_create_turn)

    if stub_plan_get and plan is not None:

        def handle_plan_get(route: Route) -> None:
            if route.request.method != "GET":
                route.continue_()
                return
            route.fulfill(
                status=200,
                content_type=_JSON_CONTENT_TYPE,
                body=json.dumps(plan, ensure_ascii=False),
            )

        _register_external_route(
            page, f"**/api/ai/v1/chat/plans/{plan['plan_id']}", handle_plan_get
        )

    return ctrl


def install_github_picker_stub(
    page: Page,
    *,
    leader_id: str,
    repo_id: str,
    owner: str = "nhom-nexus",
    repo: str = "nexus",
) -> None:
    """Chỉ stub 3 endpoint đọc GitHub OAuth picker khi Compose không có App OAuth token thật."""
    stamp = datetime.now(UTC).isoformat()

    def send_raw(route: Route, data: dict) -> None:
        route.fulfill(
            status=200,
            content_type=_JSON_CONTENT_TYPE,
            body=json.dumps({"success": True, "data": data}, ensure_ascii=False),
        )

    def make_handler(body_data: dict):
        return lambda route: send_raw(route, body_data)

    for pattern, payload in (
        (
            "**/api/integrations/api/v1/github/account",
            {
                "user_id": leader_id,
                "status": "LINKED",
                "github_user_id": "12345",
                "github_username": owner,
                "verified_at": stamp,
                "linked_at": stamp,
                "revoked_at": None,
                "source_version": 1,
                "authorization_status": "ACTIVE",
            },
        ),
        (
            "**/api/integrations/api/v1/github/installations",
            {
                "items": [
                    {
                        "installation_id": "900",
                        "app_id": "1",
                        "account": {"id": "7", "login": owner, "type": "Organization"},
                        "repository_selection": "selected",
                        "suspended_at": None,
                    }
                ],
                "next_page": None,
            },
        ),
        (
            "**/api/integrations/api/v1/github/installations/*/repositories",
            {
                "items": [
                    {
                        "repository_id": repo_id,
                        "name": repo,
                        "full_name": f"{owner}/{repo}",
                        "private": False,
                    }
                ],
                "next_page": None,
            },
        ),
    ):
        handler = make_handler(payload)
        _register_external_route(page, pattern, handler)
        _register_external_route(page, f"{pattern}?*", handler)
