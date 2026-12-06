"""Xuất hợp đồng chat từ route/model thật, không đọc .env hoặc kết nối service."""

import sys
from pathlib import Path

import yaml
from fastapi import FastAPI

SERVICE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SERVICE_ROOT / "src"))

from api.chat_routes import router  # noqa: E402


def chat_contract():
    app = FastAPI(title="UTask AI Chat", version="1.0.0")
    app.include_router(router)
    document = app.openapi()
    document["info"]["description"] = (
        "API chatbot dùng REST tới Core hoặc dữ liệu mẫu trong development/test. "
        "Đầu vào và kết quả hội thoại chỉ giữ tạm trong bộ nhớ API process; "
        "chỉ kế hoạch có cấu trúc được lưu ở PostgreSQL AI. "
        "Xác minh kế hoạch không phải xác nhận của người dùng hoặc áp dụng thay đổi Work. "
        "Nghiệm thu liên service chưa được xác minh trong phạm vi này. "
        "Lỗi Work 422 CONTEXT_TOO_LARGE được giữ mã và HTTP 422 khi nhận diện được "
        "từ body có giới hạn, retryable=false và thông báo tiếng Việt cố định; "
        "không chuyển tiếp thông báo thô của Work. "
        "Mã lỗi công khai giữ đúng nguyên nhân: BUDGET_EXCEEDED (422), "
        "CONTEXT_STALE (409), CONTEXT_UNAVAILABLE/AUTH_UNAVAILABLE (503), "
        "CONTEXT_INVALID (502); details.reason giữ cùng mã nguyên nhân để tương thích. "
        "BUDGET_EXCEEDED không thử lại nguyên yêu cầu; cần thu gọn hoặc chia nhỏ. "
        "RATE_LIMITED (429) chỉ dành cho giới hạn tần suất hoặc số lượt đang chạy, "
        "phân biệt bằng REQUEST_RATE_LIMIT/ACTIVE_REQUEST_LIMIT trong details.reason. "
        "Retry-After chỉ có khi xác định được thời gian chờ. "
        "Work 401 thành AUTHENTICATION_REQUIRED/401; Work 403 thành "
        "CONTEXT_UNAVAILABLE/503 không thử lại; Work 404 thành TARGET_ACCESS_DENIED/403. "
        "Phản hồi thành công vượt max_context_bytes thành CONTEXT_TOO_LARGE/422. "
        "Khóa caller verify sai thành SERVICE_AUTHENTICATION_FAILED/403, "
        "không quy lỗi cho phiên người dùng. "
        "Lỗi trước khi tạo lượt trả qua HTTP; lỗi thực thi nằm trong turn.error qua GET/SSE. "
        "turn.error và sự kiện SSE error giữ code/message, kèm status_code, details, "
        "retryable và request_id; HTTP error giữ năm trường hiện có."
    )
    document["x-context-mode"] = "owner-rest-or-development-fixture"
    document["x-context-tools"] = [
        "get_project_context",
        "search_tasks",
        "get_task_context",
        "get_team_context",
        "get_progress_context",
        "list_sprints",
        "get_sprint_context",
        "get_comments_context",
        "get_action_permissions",
    ]
    document["x-development-only-context-tools"] = ["get_development_context"]
    summaries = {
        "create_chat_turn": "Gửi lượt chat tạm trong một dự án",
        "get_chat_turn": "Đọc trạng thái và kết quả tạm của lượt chat",
        "cancel_chat_turn": "Hủy lượt đang xử lý; không hoàn tác dữ liệu nghiệp vụ",
        "stream_chat_turn": "Nhận trạng thái và kết quả qua SSE có Bearer",
        "get_chat_plan": "Đọc kế hoạch bất biến thuộc người dùng",
        "revise_chat_plan": "Tạo bản sửa kế hoạch sau khi kiểm tra lại dữ liệu",
        "verify_chat_plan": "Xác minh kế hoạch với Bearer và khóa caller Work",
    }
    for path, operations in document["paths"].items():
        for operation in operations.values():
            identifier = operation["operationId"]
            operation["summary"] = next(
                title for name, title in summaries.items() if identifier.startswith(name + "_")
            )
            if path.endswith("/verify"):
                operation["security"] = [{"HTTPBearer": [], "WorkCaller": []}]
            if path.endswith("/events"):
                operation["responses"]["200"] = {
                    "description": (
                        "Sự kiện status, error và heartbeat; không lưu để phát lại. "
                        "Sự kiện error là object phẳng có code, message, status_code, "
                        "details, retryable, request_id; không đổi HTTP 200 đã gửi."
                    ),
                    "content": {"text/event-stream": {"schema": {"type": "string"}}},
                }
    return document


def main():
    destination = SERVICE_ROOT.parents[1] / "contracts" / "api" / "ai-chat-v1.yaml"
    destination.write_text(
        yaml.safe_dump(chat_contract(), allow_unicode=True, sort_keys=False), encoding="utf-8"
    )
    print(destination.relative_to(SERVICE_ROOT.parents[1]))


if __name__ == "__main__":
    main()
