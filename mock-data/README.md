# Dữ liệu mẫu Core và AI (`mock-data/`)

Thư mục này chứa dữ liệu nạp mẫu cho Core, dữ liệu giả lập cho AI khi ứng dụng chạy và các JSON ví dụ về dự án, công việc, GitHub cùng khối lượng công việc. `domain.json` và `chat.json` là dữ liệu giả lập được adapter AI đọc khi cấu hình tương ứng được bật; các JSON ví dụ chỉ để tham khảo, chưa được ứng dụng hoặc chương trình đánh giá đọc tự động. Fixture tối thiểu mặc định của unit test vẫn nằm trong `apps/ai-service/src/infrastructure/fixtures/`.

`core.json` và `seed_core.py` bổ sung dữ liệu Identity, Classroom và Work để nạp
thủ công vào database Core dành cho development/test. Cách chạy, tài khoản và
phạm vi dữ liệu nằm tại [hướng dẫn seed Core](../docs/core-service/development-data.md).
Script tự gán mật khẩu mặc định thỏa mãn chính sách (`DevelopmentSeed123!`)
cho các tài khoản mẫu, nạp trong một giao dịch và từ chối ghi đè khi trùng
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
- Các JSON ví dụ:
  - `projects/ai-first-project.json`: dự án mẫu cho các kịch bản AI.
  - `tasks/overloaded-member.json`: công việc mẫu cho kịch bản thành viên quá tải.
  - `github/github-activity-gap.json`: hoạt động GitHub mẫu để minh họa khoảng trống dữ liệu.
  - `evaluations/workload-overload.json`: ví dụ cấu trúc đầu vào/kết quả kỳ vọng cho kịch bản quá tải khối lượng công việc; tham chiếu `projects/ai-first-project.json` và `tasks/overloaded-member.json`.

Các file này chưa phải bộ ca đánh giá chuẩn đang được dùng. Mã nguồn của chương trình đánh giá hiện đọc `apps/ai-service/src/evaluation/cases.json`; việc đặt JSON trong `mock-data/evaluations/` không tự đưa chúng vào lượt đánh giá.

## 2. Cách kích hoạt khi chạy local

> Chỉ bật trong môi trường `development` / `test` khi `MOCK_TEST=true`. Không dùng trên `staging` / `production`.

1. **Chạy qua Docker Compose root** (đã mount sẵn `./mock-data:/app/mock-data:ro` trong `infra/compose/ai.yml`):
   Đặt trong `.env` tại root:
   ```dotenv
   AI_ENVIRONMENT=development
   MOCK_TEST=true
   AI_CHAT_ENABLED=true
   AI_GITHUB_CONTEXT_ENABLED=true
   ```
   Sau đó tạo lại các container AI (`docker compose --profile ai-service up -d --force-recreate`).

2. **Chạy trực tiếp trên host từ `apps/ai-service`**:
   ```bash
   AI_ENVIRONMENT=development MOCK_TEST=true AI_CHAT_ENABLED=true AI_GITHUB_CONTEXT_ENABLED=true uv run uvicorn main:app --app-dir src --port 8000
   ```

   Khi chạy trên máy, cấu hình `Settings.mock_data_dir` tự chọn thư mục
   `mock-data/` ở root; trong Docker, cấu hình này trỏ tới `/app/mock-data`.

3. **Sinh JWT mock local** (nếu cần gọi HTTP trực tiếp):
   Chạy từ `apps/ai-service`: `uv run python scripts/setup_mock.py` (tạo `.env.mock/mock-owner.jwt` cho `Minh` và `.env.mock/mock-outsider.jwt` cho user ngoài project để test `403`).
