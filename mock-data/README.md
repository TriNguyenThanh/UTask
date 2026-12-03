# Dữ liệu mẫu Core và AI (`mock-data/`)

Thư mục này chứa bộ dữ liệu mẫu mở rộng tại root của repository để kiểm thử đầy đủ AI Agent (cả luồng phân tích `v1` và `chatbot`) mà không làm thay đổi các fixture tối thiểu mặc định của unit test trong `apps/ai-service/src/infrastructure/fixtures/`.

`core.json` và `seed_core.py` bổ sung dữ liệu Identity, Classroom và Work để nạp
thủ công vào database Core dành cho development/test. Cách chạy, tài khoản và
phạm vi dữ liệu nằm tại [hướng dẫn seed Core](../docs/core-service/development-data.md).
Script yêu cầu nhập mật khẩu, nạp trong một giao dịch và từ chối ghi đè khi trùng
dữ liệu. Các lệnh kích hoạt AI dưới đây chỉ đọc `domain.json` và `chat.json`.

## 1. Thành phần trong thư mục

- `domain.json`: dữ liệu mẫu cho `FixtureContextAdapter` (`POST /api/ai/v1/requests`), hỗ trợ `backlog_generation`, `task_decomposition`, `risk_analysis` trên các target `project`, `task` (`UTASK-1`, `UTASK-2`) và `sprint` (`Sprint 1`, `Sprint 2`), kèm hoạt động GitHub ở trạng thái `CONNECTED`.
- `chat.json`: dữ liệu mẫu cho `MockChatContextAdapter` (`POST /api/ai/v1/chat/turns`), phủ đầy đủ các kịch bản thực tế:
  - **25 task (`UTASK-1`..`UTASK-25`)**: vượt ngưỡng `page_size=20` để test phân trang (`has_more: true`), gồm đủ 6 trạng thái Kanban (`BACKLOG`, `UNSTARTED`, `STARTED`, `REVIEW`, `COMPLETED`, `CANCELLED`), task quá hạn (`UTASK-2` hạn `2026-12-02`), task bị chặn (`UTASK-2`, `UTASK-9`), task chưa giao (`UTASK-12`, `UTASK-14`..`18`, `UTASK-23`..`25`), và **3 subtask** (`UTASK-5`, `UTASK-6`, `UTASK-7`).
  - **3 sprint**: `Sprint 0` (`COMPLETED`), `Sprint 1` (`ACTIVE`), `Sprint 2` (`DRAFT` — dùng test kết thúc Sprint 1 chuyển việc dở sang Sprint 2).
  - **5 thành viên**:
    - `00000000-0000-4000-8000-000000000001` — `Minh` (`LEADER`, `ACTIVE`, 7/20 points) — khớp token `mock-owner.jwt` từ `apps/ai-service/scripts/setup_mock.py`.
    - `77777777-7777-4777-8777-777777777777` — `Nam` (`MEMBER`, `ACTIVE`, **16/12 points — quá tải**).
    - `88888888-8888-4888-8888-888888888888` — `Nam` (`MEMBER`, `ACTIVE`, 5/12 points — **trùng tên với thành viên trên** để test agent hỏi làm rõ).
    - `99999999-9999-4999-8999-999999999999` — `Linh` (`MEMBER`, `ACTIVE`, 5/10 points).
    - `cccccccc-0000-4000-8000-000000000005` — `Huy` (`MEMBER`, `LEFT` — đã rời nhóm, không được giao việc).
  - **22 bình luận**: 21 bình luận trên `UTASK-1` (test phân trang comment với `page_size=20`) và 1 bình luận trên `UTASK-2`.
  - **GitHub (`development`)**: `mapping_status: "CONNECTED"` với 3 commit, 3 PR (`pr-42`, `pr-41`, `pr-39`), 2 issue (`issue-18`, `issue-21`) và `task_mappings` để test khi bật `AI_GITHUB_CONTEXT_ENABLED=true`.
- `requests/`: các JSON payload mẫu cho cả `/api/ai/v1/requests` và `/api/ai/v1/chat/turns`.

## 2. Cách kích hoạt khi chạy local

> Chỉ bật trong môi trường `development` / `test` khi `MOCK_TEST=true`. Không dùng trên `staging` / `production`.

1. **Chạy qua Docker Compose root** (đã mount sẵn `./mock-data:/app/mock-data:ro` trong `infra/compose/ai.yml`):
   Đặt trong `.env` tại root:
   ```dotenv
   AI_ENVIRONMENT=development
   MOCK_TEST=true
   AI_CHAT_ENABLED=true
   AI_GITHUB_CONTEXT_ENABLED=true
   AI_MOCK_DATA_DIR=/app/mock-data
   ```
   Sau đó tạo lại các container AI (`docker compose --profile ai-service up -d --force-recreate`).

2. **Chạy trực tiếp trên host từ `apps/ai-service`**:
   ```bash
   AI_ENVIRONMENT=development MOCK_TEST=true AI_CHAT_ENABLED=true AI_GITHUB_CONTEXT_ENABLED=true AI_MOCK_DATA_DIR=../../mock-data uv run uvicorn main:app --app-dir src --port 8000
   ```

3. **Sinh JWT mock local** (nếu cần gọi HTTP trực tiếp):
   Chạy từ `apps/ai-service`: `uv run python scripts/setup_mock.py` (tạo `.env.mock/mock-owner.jwt` cho `Minh` và `.env.mock/mock-outsider.jwt` cho user ngoài project để test `403`).
