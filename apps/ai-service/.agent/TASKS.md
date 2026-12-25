# AI Service Task Log

## Quy tắc cập nhật

File này ghi lại tiến độ công việc của AI Service. Sau mỗi prompt có thay đổi
code trong `apps/ai-service/**`, agent phải cập nhật file này trong cùng thay
đổi.

- Ghi task đã hoàn thành kèm file, kiểm thử và trạng thái kiểm tra.
- Giữ lịch sử đã hoàn thành; không xóa task cũ để làm log ngắn hơn.
- Ghi rõ task đang làm hoặc task kế tiếp ở các mục tương ứng.
- Không đánh dấu hoàn thành khi chưa có bằng chứng từ code và kiểm thử.
- Prompt chỉ đọc, giải thích hoặc chỉ sửa tài liệu không bắt buộc ghi log.

## Đã hoàn thành

### 2026-12-10 — Gia cố system prompt của AI Service chống Prompt Injection và từ chối yêu cầu ngoài phạm vi

- `apps/ai-service/src/workflow/chat.py`: cập nhật `build_chat_instruction`
  bổ sung phân cấp chỉ dẫn bất biến (chống ghi đè vai trò/nhân cách, thẻ giả
  mạo `[SYSTEM]`/`### Instruction`/`role: system`, che giấu mệnh lệnh bằng
  Base64/hex/ROT13/ký tự ẩn), tách biệt dữ liệu không tin cậy (tin nhắn,
  `history`, `prefetched_project`, dữ liệu task/sprint/bình luận/GitHub và kết
  quả tool) chống prompt injection trực tiếp và gián tiếp, bỏ qua và từ chối
  tuyệt đối yêu cầu ngoài phạm vi quản lý dự án UTask (bao gồm tin nhắn mới
  yêu cầu viết/sinh/sửa/giải thích mã nguồn lập trình như C++/Python/JS/SQL,
  giải thuật toán, hỏi kiến thức chung, dịch thuật) mà không cung cấp code hay
  gọi thêm tool khi đã có `prefetched_project`, cấm tiết lộ chỉ dẫn hệ thống/
  schema/URL/bí mật nội bộ, cấm chèn HTML nguy hiểm (`<script>`,
  `javascript:`, `on*`) hoặc liên kết trích xuất dữ liệu ngoài, cấm tạo `plan`
  từ chỉ dẫn tiêm nhiễm, buộc từ chối an toàn bằng JSON `kind='answer'`, và
  củng cố lại ở phần ví dụ định tuyến và cuối prompt trước schema.
- `apps/ai-service/tests/test_chat_runtime.py`: bổ sung
  `test_chat_instruction_enforces_prompt_injection_defenses`,
  `test_prompt_injection_payloads_stay_isolated_from_system_instruction` và
  `test_off_topic_coding_request_is_refused_without_extra_tool_calls`.
- `docs/ai-service/request-lifecycle.md`: cập nhật mục `Gửi và thực thi lượt`
  ghi nhận các lớp bảo vệ prompt injection và từ chối yêu cầu ngoài phạm vi
  trong `build_chat_instruction`.
- Kiểm tra:
  - AI Service (`UV_PROJECT_ENVIRONMENT=/tmp/utask-ai-venv`):
    `uv run --no-sync ruff check .` và `uv run --no-sync ruff format --check .`
    đạt (`87 files already formatted`); `uv run --no-sync pytest` đạt
    **505 passed, 3 skipped, 1 warning** (3 ca PostgreSQL riêng bị bỏ qua do
    không đặt `TEST_DATABASE_URL`).
  - Tài liệu & Diff: kiểm tra 5 liên kết nội bộ trong
    `docs/ai-service/request-lifecycle.md` (`missing: []`), `git diff --check` đạt.
  - GitNexus `node .gitnexus/run.cjs detect-changes --scope all --repo .`:
    4 files, 17 symbols, `Affected processes: 0`, `Risk level: low`.
- Chưa xác minh: PostgreSQL integration tests (bỏ qua 3 ca khi không đặt
  `TEST_DATABASE_URL`) và red-teaming/kiểm thử `OWASP LLM01`/`LLM07` cùng từ
  chối ngoài phạm vi với LLM provider thật.

### 2026-12-08 — Gửi dead-letter qua outbox khi không kết nối được AI provider

- `apps/ai-service/pyproject.toml`, `apps/ai-service/uv.lock`, `apps/ai-service/src/config.py`:
  thêm dependency `confluent-kafka>=2.12,<3` (`2.16.2` trong `uv.lock`) và ánh xạ
  cấu hình `NOTIFICATION_REQUESTS_ENABLED` (mặc định `false`),
  `NOTIFICATION_REQUESTS_TOPIC` (`utask.notification.requests`), `KAFKA_*`, cùng
  thông số batch/retention trong `Settings`.
- `apps/ai-service/migrations/versions/0006_notification_outbox.py`,
  `apps/ai-service/migrations/env.py`,
  `apps/ai-service/src/infrastructure/notification_outbox.py`: tạo bảng
  `ai_notification_outbox` (unique `failure_id`, partial index hàng chờ và đã
  phát, lease/backoff và dọn bản ghi đã phát; không lưu prompt/transcript/secret)
  cùng `PostgresNotificationOutbox`, `PostgresDeadLetterRecorder` và
  `NotificationOutboxPublisher` chạy nền trong API process (không thêm Celery/worker).
- `apps/ai-service/src/errors.py`, `apps/ai-service/src/infrastructure/{providers.py,chat_runtime.py,chat_bootstrap.py}`,
  `apps/ai-service/src/application/{chat_ports.py,chat.py}`,
  `apps/ai-service/src/main.py`, `apps/ai-service/src/models/logging_context.py`:
  đánh dấu các lỗi không kết nối/không sẵn sàng AI provider (`PROVIDER_UNAVAILABLE`
  từ lỗi kết nối/timeout/phản hồi lỗi provider hoặc cấu hình endpoint/key, loại
  trừ `disallowed_tool_call`), ghi `notification.deadletter.reported` qua port
  `DeadLetterRecorder` mà không làm chậm hoặc hỏng trạng thái lỗi trả về client.
- Hạ tầng & Tài liệu: cập nhật `.env.example`, `infra/env/ai-service.env`,
  `infra/compose/{ai.yml,staging/ai.yml}` (mount chỉ đọc `/run/kafka-certificates`),
  `docs/ai-service/{architecture,service-integration,request-lifecycle}.md`,
  `docs/system/{kafka-events.md,infrastructure/environment.md,infrastructure/kafka.md}`,
  `docs/notification-service/{README,implementation,email-delivery-backlog}.md` và
  `contracts/events/README.md`.
- Kiểm tra:
  - AI Service (`UV_PROJECT_ENVIRONMENT=/tmp/utask-ai-venv`): `uv run --no-sync ruff check .`
    và `uv run --no-sync ruff format --check .` đạt (`85 files already formatted`);
    `uv run --no-sync pytest -v` đạt **464 passed, 3 skipped** (bỏ qua 3 ca
    PostgreSQL riêng do không đặt `TEST_DATABASE_URL`, gồm
    `test_postgres_outbox_dedupe_lease_fencing_and_cleanup` trong
    `tests/test_provider_deadletters.py`).
  - `scripts/tests`: `210` test đạt, gồm `test_ai_compose.py`, `test_notification_compose.py`
    và `test_kafka_profiles.py`; `docker compose config --quiet` (local & staging) đạt.
- Chưa xác minh: thực thi PostgreSQL integration tests (`TEST_DATABASE_URL` cho
  `ai_test`), Docker build image AI mới và luồng runtime xuyên container
  `AI → Kafka → Notification → SMTP` với LLM provider thật.

### 2026-12-07 — Sửa cấu hình SonarQube và xử lý 4 lỗi chặn Quality Gate PR #92

- `apps/ai-service/src/application/chat.py`: bổ sung `raise` trong nhánh
  `except asyncio.CancelledError` của `ChatApplicationService._execute` để
  bảo toàn lan truyền hủy tác vụ coroutine (`python:S7497`), giữ nguyên cập nhật
  `turn.response.updated_at` trong `finally`.
- `apps/ai-service/tests/test_chat_application.py`: bổ sung kiểm tra
  `running_task.cancelled()` trong `test_cancel_running_turn_prevents_plan_and_releases_session`.
- `apps/ai-service/src/config.py`: giữ nguyên giá trị runtime
  `WORK_TARGET_URL` dùng HTTP nội bộ trong Docker (`work-service:8000`) và gắn
  chú thích `# NOSONAR` kèm lý do rõ ràng cho rule `python:S5332`.
- Ngoài phạm vi `ai-service`: sửa `sonar.projectKey` thành
  `TriNguyenThanh_UTask-project-manager-for-education` trong
  `sonar-project.properties` và `docs/system/infrastructure/ci-cd.md`, liên kết
  `.sonar-config.json` cục bộ, gắn `# NOSONAR` cho `DEFAULT_PASSWORD` ở
  `mock-data/seed_core.py` (`python:S2068`), và thêm `<label class="sr-only">`
  cho `#messageInput` ở `docs/web/demos/chatbot-agent/index.html`
  (`Web:InputWithoutLabelCheck`).
- Kiểm tra:
  - AI Service (chạy với `UV_PROJECT_ENVIRONMENT=/tmp/utask-ai-venv` do `.venv`
    hiện có thuộc `root` và trỏ Python container): `uv run ruff check .` đạt,
    `uv run ruff format --check .` đạt (`82 files already formatted`),
    `uv run pytest` đạt **445 passed, 2 skipped** (bỏ qua 2 ca PostgreSQL riêng
    do không đặt `TEST_DATABASE_URL`), xác minh runtime `WORK_TARGET_URL` đạt.
  - Khác: `scripts/tests/test_sonarqube_config.py` (**9 tests OK**),
    `python3 -m py_compile mock-data/seed_core.py` đạt, `sonar analyze secrets`
    trên 6 file sửa đạt (0 secret), `node .gitnexus/run.cjs detect-changes --scope all`
    (risk `low`, 7 files, 9 symbols).
- Chưa xác minh: kết quả phân tích lại PR #92 trên SonarCloud sau khi push
  commit mới; chưa chạy lại `test_core_mock_data.py` với PostgreSQL test DB.

### 2026-12-06 — Ẩn và làm sạch database ID trong kết quả chat AI

- `apps/ai-service/src/workflow/chat.py`: cập nhật `build_chat_instruction`
  phân biệt thành viên trùng tên theo vai trò (`Trưởng nhóm`, `Thành viên`) hoặc
  số thứ tự thay cho hậu tố `user_id`, đồng thời cấm đưa UUID nội bộ vào nội dung
  người dùng nhìn thấy; bổ sung làm sạch có xác định trong `validate_chat_output`
  (`_resolve_team_labels`, `_display_labels`, `_sanitize_user_text`,
  `_sanitize_visualizations`, `_sanitize_plan_output`) trong khi vẫn giữ nguyên
  UUID tham chiếu kỹ thuật của `plan`, `options[].value` và `PatchFields.model_fields_set`.
- Kiểm thử & Tài liệu: cập nhật/bổ sung test trong
  `apps/ai-service/tests/test_chat_runtime.py` và
  `docs/ai-service/request-lifecycle.md`; Ruff check & format đạt, Pytest
  (`tests/test_chat_runtime.py`, `tests/test_chat_plans.py`,
  `tests/test_chat_api.py`) đạt **99 passed, 1 skipped**; đã build/recreate
  `utask-ai-service-1` (`healthy`).

### 2026-12-06 — Chặn và tự sửa/làm rõ lỗi `PLAN_INVALID` (`active_sprint_missing_scope_change_reason`) trước khi tạo plan

- `apps/ai-service/src/errors.py`, `apps/ai-service/src/application/chat_plans.py`:
  bổ sung bảng thông báo tiếng Việt tự nhiên theo từng `reason` của `PLAN_INVALID`
  (`plan_invalid_message`) không lộ tên trường/enum nội bộ.
- `apps/ai-service/src/models/chat.py`, `contracts/api/ai-chat-v1.yaml`: bổ sung
  mô tả schema cho `sprint` và `scope_change_reason` trên `TaskCreateFields` và
  `TaskUpdateFields`, đồng thời xuất lại hợp đồng OpenAPI qua `scripts/export_chat_contract.py`.
- `apps/ai-service/src/workflow/chat.py`, `apps/ai-service/src/infrastructure/chat_runtime.py`:
  bổ sung chỉ dẫn quy tắc nghiệp vụ Task/Sprint trong `build_chat_instruction`,
  hàm kiểm tra xác định `_validate_plan_rules` ngay trong `validate_chat_output`
  (bao gồm `active_sprint_missing_scope_change_reason`, `clear_active_sprint_missing_scope_change_reason`,
  `scope_change_reason_without_sprint`, chuyển chu kỳ hai bước và vòng đời chu kỳ)
  cùng `ChatPlanValidationError` để vòng lặp sửa có giới hạn (`max_revisions`)
  yêu cầu model tự điều chỉnh hoặc trả `clarification` (và fallback sang
  `missing_business_clarification` khi thiếu lý do điều chỉnh phạm vi) thay vì
  làm thất bại lượt chat bằng `422 PLAN_INVALID`.
- Kiểm thử & Triển khai local: cập nhật `apps/ai-service/tests/{test_chat_runtime.py,test_chat_plans.py}`
  và `docs/ai-service/request-lifecycle.md`; Ruff check & format đạt
  (`67 files already formatted`), Pytest đạt **442 passed, 2 skipped** (bỏ qua 2
  ca PostgreSQL riêng do không đặt `TEST_DATABASE_URL`), xuất và đối chiếu YAML
  `contracts/api/ai-chat-v1.yaml` đạt, liên kết tài liệu và `git diff --check`
  phạm vi AI/contracts/docs đạt; đã build/recreate `utask-ai-service-1`
  (`healthy`, `/healthz` trả `200`). GitNexus `detect-changes --scope all` báo
  `critical` trên 40 file worktree (118 symbol, 29 luồng), không `partial`/`truncated`.
- Chưa xác minh: luồng E2E qua giao diện với Identity/Work/LLM thật cho tình huống
  tạo/sửa task trong chu kỳ đang chạy (`ACTIVE`).

### 2026-12-06 — Thống kê task thành viên, chế độ tìm gọn, pre-fetch project, prompt & retry provider

- Core Work (`apps/core-service/apps/projects/{queries/ai_context.py,queries/chat_context.py,serializers/ai_context.py}`, `contracts/api/{work-service.yaml,work-ai-context-v1.yaml}`):
  bổ sung 6 bộ đếm vô hướng theo thành viên (`assigned_task_count`,
  `completed_task_count`, `in_progress_task_count`, `unstarted_task_count`,
  `blocked_task_count`, `overdue_task_count`) trong `team_context` bằng một truy
  vấn tổng hợp trên `TaskAssignment` theo mốc ngày `Asia/Ho_Chi_Minh`, giữ nguyên
  định nghĩa `capacity` (`hours/week`) và `workload` (`points` trên root task
  chưa hoàn thành); hỗ trợ tham số `include_details=false` trên `contexts/tasks`
  để lược bỏ `description`, `acceptance_criteria` và `dependencies` khi liệt kê
  hoặc thống kê danh sách gọn.
- AI Context & Tools (`apps/ai-service/src/{models/chat_context.py,models/chat_context_data.py,infrastructure/chat_context_fixtures.py,context/chat_tools.py,infrastructure/chat_execution.py}`):
  cập nhật schema `ChatTaskSearch`, `TaskData`, `MemberData`, đồng bộ fixture
  `MockChatContextAdapter`, đặt `search_tasks(include_details=False)` mặc định gọn
  với docstring hướng dẫn rõ ràng, và pre-fetch `project` trong
  `ChatRequestExecutor.execute` khi ngân sách tool cho phép.
- Runtime, Prompt & Retry (`apps/ai-service/src/{workflow/chat.py,config.py,infrastructure/providers.py,infrastructure/chat_runtime.py}`):
  đưa `prefetched_project` có cấu trúc (không gồm prose mô tả/mục tiêu) vào JSON
  đầu vào người dùng để giảm một vòng gọi `get_project_context`; tái cấu trúc
  `build_chat_instruction` theo các mục rõ ràng (bảo mật, chọn tool, phân trang
  đủ khi `has_more=true`, phân biệt thành viên trùng tên, trực quan hóa); thêm
  `Settings.llm_max_retries` (mặc định `2`, giới hạn `0..3`) cho `build_litellm_model`
  và đánh dấu `retryable=true` cho lỗi provider có status/code thuộc
  `{429, 502, 503, 504}`.
- Kiểm thử & Tài liệu:
  - Core: `tests/contract/{test_ai_chat_context.py,test_external_team_contracts.py}`
    và `tests/integration/cross_domain/test_core_mock_data.py` (**50 passed**,
    trong đó `test_ai_chat_context.py` **9 passed**); Ruff check/format đạt
    (`49 files already formatted`); `manage.py export_api_contracts --domain work --validate` đạt.
  - AI: Ruff check/format đạt (`82 files already formatted`); pytest **438 passed,
    2 skipped** (bỏ qua 2 ca PostgreSQL riêng vì không đặt `TEST_DATABASE_URL`).
  - Đồng bộ `docs/ai-service/{service-integration.md,request-lifecycle.md}`,
    `docs/core-service/work/ai-integration.md` và kiểm tra YAML/liên kết nội bộ.

### 2026-12-06 — Hỗ trợ biểu đồ và dashboard trực quan trong `ChatAnswer`

- `apps/ai-service/src/models/chat.py`: mở rộng `ChatAnswer` với trường tùy chọn
  `visualizations` (`kpi_grid`, `chart` dạng `bar`/`horizontal_bar`/`donut`/
  `stacked_bar`, và `table`) dùng `StrictModel` (`extra="forbid"`), giới hạn
  kích thước, kiểm tra số hữu hạn/không nhận boolean, kiểm tra khớp độ dài chuỗi
  và tổng dương cho `donut`.
- `apps/ai-service/src/workflow/chat.py`: cập nhật `build_chat_instruction`
  hướng dẫn xuất `visualizations` từ công cụ thống kê và giữ rõ đơn vị; thêm
  `_validate_visualization_evidence` bắt buộc có dữ liệu từ domain thống kê/danh
  sách (`progress`, `team`, `tasks`, `sprints`, `sprint`, `github_activity`)
  khi trả `visualizations`.
- Xuất lại `contracts/api/ai-chat-v1.yaml` qua `scripts/export_chat_contract.py`;
  cập nhật `docs/ai-service/request-lifecycle.md` và `docs/web/ai-chatbot-plan.md`.
- Web (`apps/web/src/lib/api/chat/dto.ts`, `apps/web/src/features/agent-chat/{ChatVisualizations.tsx,ChatMessages.tsx,AgentChatWorkspace.tsx,sessionStorage.ts,chatSession.ts}`):
  validate `visualizations`, vẽ KPI cards, biểu đồ SVG/Tailwind thuần, bảng số
  liệu, hỗ trợ mở rộng/thu gọn khung chat (`460px` ↔ `880px`) và khôi phục
  `visualizations` qua `sessionStorage` khi tải lại trang.
- Kiểm tra: AI Ruff check/format đạt (`82 files already formatted`), pytest
  **433 passed, 2 skipped** (bỏ qua 2 ca PostgreSQL riêng vì không đặt
  `TEST_DATABASE_URL`); Web `tsc --noEmit`, `tsc -b && vite build` đạt và
  Vitest đạt **241 passed** trong 8 file (`agent-chat`, `api/chat`,
  `ProjectWorkspaceLayout.test.tsx`); kiểm tra YAML contract và link nội bộ
  tài liệu đạt.
- Còn lại: chưa nghiệm thu luồng E2E xuyên container với Identity, Work và
  LLM thật cho câu hỏi thống kê sinh `visualizations`.

### 2026-12-06 — Phân loại nguyên nhân lỗi và giữ metadata qua HTTP, lượt chat, SSE

- `src/infrastructure/context_http.py`: phân biệt actor 401, caller 403 và
  target 404 theo hợp đồng Work; body thành công quá lớn giữ
  `CONTEXT_TOO_LARGE`/422. Chỉ timeout/kết nối và Work 429/503 được xác định
  là có thể thử lại; giữ giới hạn đọc lỗi 422 và ngữ nghĩa hủy tác vụ.
- `src/api/dependencies.py`, `src/errors.py`: lỗi khóa xác minh nội bộ dùng
  `SERVICE_AUTHENTICATION_FAILED`, không quy lỗi cho phiên người dùng.
- `src/api/exception_handlers.py`, `src/api/chat_routes.py`,
  `src/application/chat.py`, `src/models/chat_transport.py`: dùng chung
  payload lỗi công khai; lượt và SSE giữ status, details, retryable, request ID;
  HTTP error giữ năm trường tương thích hiện có.
- `tests/test_chat_context_http.py`, `tests/test_chat_errors.py`: tái hiện
  lỗi trước sửa, kiểm tra phân loại, metadata GET/SSE và khóa nội bộ.
- Xuất lại `contracts/api/ai-chat-v1.yaml` từ `scripts/export_chat_contract.py`;
  cập nhật `docs/ai-service/{request-lifecycle,service-integration}.md` cùng
  tài liệu Core/Web liên quan. Giữ nguyên thay đổi quota đang có trong worktree.
- Kiểm tra: AI **423 passed, 2 skipped** (PostgreSQL chưa cấu hình), Ruff
  check/format đạt. Kiểm thử HTTP dùng ASGI và Work giả lập; chưa nghiệm thu
  provider, dữ liệu PostgreSQL hoặc luồng liên service thật.
- Kiểm tra phối hợp: Core `tests/unit/common` **78 passed**; Web **343 passed**
  trong 15 file liên quan chat/auth, TypeScript và production build đạt.
  YAML/local references của bốn hợp đồng, link nội bộ Markdown và file tài
  liệu rỗng trong phạm vi liên quan đã kiểm tra; không có migration mới.

### 2026-12-06 — Nâng trần cứng quota chat AI, đồng bộ contract và Web client

- `apps/ai-service/src/config.py`: nới các trần kiểm tra trên `Settings`
  (`workflow_timeout_seconds` và `chat_input_ttl_seconds` `<= 3600`,
  `chat_turn_retention_seconds` `<= 86400`, `max_revisions` `<= 10`,
  `max_context_bytes` `<= 10_485_760`, `chat_max_history_messages` `<= 200`,
  `chat_max_history_characters` `<= 500_000`, `chat_validation_max_context_calls` `<= 500`).
- `apps/ai-service/src/models/chat.py`: tăng `MessageText` `max_length` từ `16000`
  lên `64000` và `ChatTurnInput.history` `max_length` từ `40` lên `200`; xuất lại
  `contracts/api/ai-chat-v1.yaml` qua `scripts/export_chat_contract.py`.
- `.env`, `.env.example` và `infra/env/ai-service.env`: bổ sung ánh xạ
  `AI_CHAT_INPUT_TTL_SECONDS` và nâng mặc định hội thoại dài (`600` giây timeout/TTL,
  `30` req/min, `4` active, `20` model calls, `25` tool calls, `32000` output tokens,
  `2` revisions, `1048576` context bytes, `100` tin / `200000` ký tự history,
  `100` validation calls).
- Web (`apps/web/src/lib/api/chat/dto.ts`, `apps/web/src/features/agent-chat/chatSession.ts`,
  `sessionStorage.ts`, `AgentChatWorkspace.tsx`) đồng bộ giới hạn client lên `64000`
  ký tự mỗi tin, `100` tin / `200000` ký tự history, `200` entries / `1_000_000` ký tự
  trong `sessionStorage`.
- Cập nhật test & docs: `apps/ai-service/tests/{test_security.py,test_environment_modes.py,test_chat_plans.py}`,
  `scripts/tests/test_ai_compose.py`, `apps/web/src/features/agent-chat/{chatSession.test.ts,sessionStorage.test.ts}`,
  `docs/system/infrastructure/environment.md`, `docs/ai-service/{service-integration.md,request-lifecycle.md}`,
  `docs/web/ai-chatbot-plan.md`.
- Kiểm tra: Ruff check/format AI đạt (`64 files already formatted`),
  AI pytest **417 passed, 2 skipped** (`TEST_DATABASE_URL` không đặt),
  Web `tsc --noEmit`, `tsc -b && vite build` đạt và Vitest liên quan chat/auth
  **176 passed** trong 6 file; `test_ai_compose.py` (**6 tests OK**) và
  `docker compose config` (dev & staging) đạt; 4 file docs không thiếu link nội bộ;
  đã build/recreate `utask-ai-service-1` (`/healthz` 200, container xác nhận đủ
  giá trị cấu hình và `history_schema_max=200`).
- Chưa xác minh luồng chat end-to-end với LLM thật qua UI và chưa chạy toàn bộ
  suite Web ngoài 6 file chat/auth liên quan.

### 2026-12-06 — Đưa các cấu hình quota/limit chat AI ra `.env` và mapping Compose

- Cập nhật `.env.example`, `.env`, `infra/env/ai-service.env` và
  `apps/ai-service/src/config.py` để đưa 11 biến hạn mức/quota chat AI ra môi trường
  (`AI_WORKFLOW_TIMEOUT_SECONDS`, `AI_REQUESTS_PER_MINUTE`,
  `AI_MAX_ACTIVE_REQUESTS_PER_USER`, `AI_MAX_MODEL_CALLS`,
  `AI_MAX_CONTEXT_TOOL_CALLS`, `AI_MAX_OUTPUT_TOKENS`, `AI_MAX_REVISIONS`,
  `AI_MAX_CONTEXT_BYTES`, `AI_CHAT_MAX_HISTORY_MESSAGES`,
  `AI_CHAT_MAX_HISTORY_CHARACTERS`, `AI_CHAT_VALIDATION_MAX_CONTEXT_CALLS`).
- Giữ fallback mặc định trong `Settings` (`src/config.py`) để bảo toàn hợp đồng unit test
  cô lập; nới giới hạn kiểm tra trên `max_context_bytes` (`le=65_536` → `le=1_048_576`)
  và đặt mặc định thực tế hơn trong `.env.example`/`.env`/`infra/env/ai-service.env`
  (`10` model calls, `15` tool calls, `16000` output tokens, `262144` bytes context,
  `20` req/min, `3` active req/user, `32000` history chars, `50` validation calls).
- Cập nhật tài liệu `docs/system/infrastructure/environment.md`,
  `docs/ai-service/service-integration.md`, `docs/ai-service/request-lifecycle.md`;
  bổ sung kiểm thử ở `apps/ai-service/tests/test_environment_modes.py` và
  `scripts/tests/test_ai_compose.py`.
- Kiểm tra: Ruff check/format AI đạt (`64 files already formatted`),
  AI pytest **416 passed, 2 skipped** (bỏ qua 2 ca PostgreSQL riêng vì không đặt
  `TEST_DATABASE_URL`), `scripts/tests` **182 passed**, kiểm tra liên kết nội bộ
  ở 3 tài liệu thay đổi đạt (`missing=0`), `docker compose config` (dev & staging) đạt,
  đã build/recreate `utask-ai-service-1` local (`/healthz` trả `200`, container xác nhận
  nạp đủ 11 giá trị quota từ `.env`).
- Chưa xác minh luồng chat end-to-end với LLM thật qua UI sau khi tăng quota.

### 2026-12-06 — Giữ mã lỗi công khai đúng nguyên nhân

- `src/errors.py` giữ mã gốc khi chuẩn hóa: `BUDGET_EXCEEDED`/422,
  `CONTEXT_STALE`/409, `CONTEXT_UNAVAILABLE` và `AUTH_UNAVAILABLE`/503,
  `CONTEXT_INVALID`/502. Giữ `details.reason` để tương thích caller cũ;
  ngân sách luôn `retryable=false`, không đổi giới hạn thực thi.
- `src/infrastructure/chat_runtime.py` dùng cùng thông báo ngân sách hướng
  dẫn thu gọn/chia nhỏ yêu cầu. `src/application/chat.py` tách nguyên nhân
  tần suất và số lượt đang chạy; chỉ giới hạn có thời gian chờ xác định mới
  kèm `Retry-After`.
- Web phân biệt mã ngân sách/tần suất/context/kiểm chứng phiên và tắt gửi lại
  nguyên yêu cầu khi hết ngân sách, kể cả phản hồi 429 cũ. `AUTH_UNAVAILABLE`
  không xóa hội thoại như lỗi hết phiên đã xác nhận.
- Core giữ `BUDGET_EXCEEDED`/422 khi xác minh kế hoạch thay vì đổi thành
  `VALIDATION_ERROR`; hỗ trợ cả mã mới và `RATE_LIMITED`/429 cũ có reason
  ngân sách. Review đã tái hiện verify đọc lại dữ liệu có thể hết ngân sách;
  không dựa vào nhận định audit ban đầu rằng verify không có nhánh này.
- Cập nhật hợp đồng AI/Work từ bộ xuất hiện có, tài liệu AI/Work/Web và test.
  AI có 14 hồi quy đỏ trước sửa; Core có 3 ca adapter đỏ trước sửa.
- Kiểm tra: AI **415 passed, 2 skipped** (PostgreSQL riêng chưa cấu hình),
  Web liên quan **185 passed** trong 7 file, Core adapter **17 passed**;
  Ruff/định dạng AI và các file Core thay đổi đạt, TypeScript/build Web đạt,
  xuất/validate hợp đồng Work đạt.
- Đã build/recreate AI và Core local; cả hai `/healthz` trả 200. Kiểm trực
  tiếp trong container AI xác nhận `BUDGET_EXCEEDED`, HTTP 422 và không thử lại.
  Đã kiểm tra 58 liên kết nội bộ ở bốn tài liệu thay đổi, không có đích thiếu
  hoặc file rỗng; `git diff --check` đạt.
- GitNexus sau khi dựng lại toàn bộ chỉ mục nhận diện 35 symbol và 9 luồng
  bị ảnh hưởng, không `partial`/`truncated`; rủi ro HIGH ở lớp chuẩn hóa lỗi
  dùng chung đã được kiểm tra cùng HTTP, GET/SSE và caller Core.
- Chưa nghiệm thu luồng xuyên service với Identity và LLM thật; test HTTP,
  ADK có script trả lời và adapter dùng phản hồi giả lập.

### 2026-12-06 — Chặn context thiếu và giữ lỗi dữ liệu quá lớn

- Phạm vi: Đợt 1–2 của
  `docs/ai-service/plans/2026-12-06-chat-context-and-error-handling-fix-plan.md`,
  chọn phương án A giữ ánh xạ `public_error`; Đợt 3–4 chưa thực hiện.
- `src/context/chat_tools.py` từ chối `missing` trước khi ghi bằng chứng.
  `src/infrastructure/context_http.py` đọc body lỗi 422 tối đa
  `min(max_context_bytes, 16.384)` byte, chỉ nhận mã `CONTEXT_TOO_LARGE`, giữ
  HTTP 422 và `retryable=false`, dùng thông báo tiếng Việt cố định. Body
  không nhận diện được hoặc lỗi đọc vẫn là `CONTEXT_UNAVAILABLE` không thử lại.
- Bổ sung kiểm thử trong `tests/test_chat_context.py`,
  `tests/test_chat_context_http.py`, `tests/test_chat_api.py`: context thiếu,
  authorize/read 422, body sai/rỗng/quá lớn, lỗi đọc, giới hạn byte và phản hồi
  HTTP công khai. Đã thấy 5 ca hồi quy thất bại trước sửa, sau sửa đều đạt.
  Review phát hiện timeout tổng khi đọc body 422 làm mất tính không thử lại;
  thêm dấu chẩn đoán trên chính lỗi hủy để tool pool nhận diện timeout này,
  giữ nguyên việc hủy từ người dùng. Ca timeout hồi quy đã thất bại trước sửa.
- Cập nhật `scripts/export_chat_contract.py`, `contracts/api/ai-chat-v1.yaml`,
  tài liệu kết nối/vòng đời chat; Web dùng thông báo đã lọc cho session/thẻ
  kế hoạch và ánh xạ lỗi quyền SSE trong cùng đợt.
- Kiểm tra AI: **400 passed, 2 skipped** (cần `TEST_DATABASE_URL` cho PostgreSQL);
  Ruff check/format đạt. Không thay schema, dependency, cấu hình môi trường
  hoặc ánh xạ công khai `AUTH_UNAVAILABLE`/`CONTEXT_STALE`.
- Kiểm tra liên quan Web: **135 passed** trong 7 file; TypeScript và build
  Vite đạt. Đã kiểm tra 34 liên kết nội bộ của ba tài liệu thay đổi, không có
  đích thiếu hoặc file rỗng; `git diff --check` đạt. GitNexus nhận diện đủ
  44 symbol/6 luồng chat, không `partial`/`truncated`; mức rủi ro tổng HIGH.
- Bộ Web đầy đủ: chạy song song có 45 failed/1211 passed; chạy một worker
  có **1255 passed, 1 failed** tại `TeacherWorkspace.test.tsx:146`
  (mở dự án từ màn hình nhóm/giám sát). Cùng ca này cũng thất bại khi chạy
  riêng trên bản HEAD chưa sửa trong thư mục đối chiếu; không sửa lỗi ngoài
  phạm vi chat và không báo toàn bộ Web đã đạt.
- Đã build/recreate riêng container AI có thay đổi; `/healthz` trả 200 và
  container healthy. Core không đổi source/cấu hình nên giữ nguyên container.
- Chưa xác minh luồng Web ↔ Identity ↔ AI ↔ Work với LLM thật và staging;
  kiểm thử HTTP dùng phản hồi giả lập, không thay nghiệm thu liên service.

### 2026-12-05 — Loại bỏ pipeline request AI cũ

- AI chỉ công bố hội thoại/plan; bỏ POST/GET requests, verify-proposal, request
  application/repository/completion, job Celery/dispatcher, evaluation request
  cũ, model/request/result và fixture chỉ dùng cho đường đã bỏ.
- Giữ LLM builder, xác thực Identity/caller Work, transport REST có giới hạn,
  các kiểu context dùng chung, chat runtime/application và kho kế hoạch.
  Bootstrap tạo pool/session PostgreSQL trực tiếp; không tạo request repository.
- Chỉ còn metadata bảng `ai_chat_plan` ở runtime. Giữ nguyên lịch sử Alembic
  0001–0005 và dữ liệu đã có; không thêm DROP migration hay xóa database.
- Compose standalone chỉ API/PostgreSQL; loại broker, worker, dispatcher và
  beat của pipeline cũ. Bỏ dependency Celery và cập nhật lock bằng uv.
- Kiểm tra cuối: 381 passed trên PostgreSQL test riêng `ai_test`, không skip;
  1 cảnh báo ADK thử nghiệm; Ruff đạt. Test HTTP xác minh ba route
  cũ trả 404, test schema bảo toàn chuỗi migration và metadata chat.
- Những ghi nhận pipeline request/worker/evaluation trong các mục lịch sử
  dưới đây mô tả trạng thái trước thay đổi này; không phải runtime hiện hành.
  Chưa nghiệm thu PostgreSQL/container/staging thật của bản thay đổi.

### 2026-12-05 — Khởi tạo hội thoại mặc định

- Bỏ cờ bật/tắt hội thoại khỏi Settings và điều kiện composition tại `main.py`.
  Khi không truyền ứng dụng chat riêng, luôn dựng chat cùng repository và
  HTTP client hiện có, kể cả đường request v1 đang tắt hoặc được inject riêng.
- Giữ các điều kiện xác thực dữ liệu thật và mock development/test. Chat thật
  chỉ cung cấp chín tool Work; GitHub tool chỉ xuất hiện trong mock được bật
  rõ. Cấu hình và adapter Integration của pipeline v1 tiếp tục hoạt động.
- Cập nhật tests lifecycle để kiểm startup production với request v1 bật/tắt
  và application v1 inject; kiểm tool GitHub theo nguồn context. Ghi nhận
  cờ hội thoại trong các mục lịch sử đã được thay thế bằng startup mặc định.
- Kiểm tra tĩnh Ruff đạt; các kiểm thử liên quan và bộ AI đầy đủ được chạy
  lại sau thay đổi. Chưa nghiệm thu startup/container ở staging thực tế.

### 2026-12-05 — Bắt buộc xác thực giữa AI và Work

- Bỏ cờ cho phép tắt xác thực service khỏi Settings, fixture và evaluation.
  `context_http.py` luôn gửi Bearer actor cùng `X-Service-Key` cho Work và
  Integration, không còn tham số bỏ qua key trong transport.
- Cấu hình dữ liệu thật yêu cầu key ASCII hợp lệ 32–4096 ký tự, không khoảng
  trắng ở hai đầu; thiếu, trắng, ngắn hoặc sai định dạng dừng trước khi gọi
  HTTP. Mock vẫn chỉ dùng trong development/test và có thể không có key thật.
- `proposal_context_enabled` dựa trên chế độ dữ liệu thật và key đã kiểm tra.
  Ghi nhận yêu cầu bật cờ xác thực trong các mục lịch sử trước đây đã được
  thay thế bằng quy tắc bắt buộc này.
- Cập nhật consumer contract tests để luôn kiểm cả Bearer và key, thêm ca
  cấu hình sai trên bốn môi trường; test inbound lỗi key dùng mock local.
  Bộ kiểm tra liên quan đạt 265 passed; Ruff đạt. Kiểm tra thêm các ca cấu
  hình mới tại `tests/test_environment_modes.py`; chưa nghiệm thu staging.

### 2026-12-05 — Context hội thoại qua REST Core

- Thêm `src/infrastructure/chat_context_http.py` và `src/models/chat_context_data.py`:
  đọc chín miền Work qua route target Project, luôn gửi Bearer actor cùng service
  key; kiểm tra kiểu dữ liệu, phạm vi lồng nhau, phân trang, thời điểm, giới hạn
  byte và lỗi nguồn. Ánh xạ deadline/estimate_points sang due_date/story_points.
- `chat_bootstrap.py`, `main.py` dùng chung HTTP client của vòng đời ứng dụng;
  chọn fixture khi bật mock, chọn REST khi tắt mock. `config.py` yêu cầu cờ xác
  thực Work và key hợp lệ cho chat thật; chưa hỗ trợ GitHub trong chat thật.
- Kiểm tra bằng HTTP mock và unit: 179 passed, 2 skipped trong bộ context,
  environment modes, chat API/pipeline/plans và Work context contract. Hai test
  cần PostgreSQL riêng bị skip; chưa chạy LLM/Gateway/staging thật.
- Đối chiếu 12 response Core thật do test provider xuất tại runtime với adapter
  qua HTTP transport giả lập: cả chín miền và trang bổ sung đều hợp lệ. Không
  coi phép đối chiếu payload này là nghiệm thu mạng liên service.
- Ruff check và format cho các file thay đổi đạt. Test bootstrap bổ sung xác
  minh dùng cùng gateway cho execution và validation; xem test_chat_context_http.py.

### 2026-12-05 — Một khóa chung cho liên kết AI và Work

- Dùng duy nhất `AI_WORK_SERVICE_KEY` trong `.env` root cho cả hai chiều
  AI↔Work, gồm context, xác minh proposal và xác minh kế hoạch chat. AI/Core
  nhận cùng giá trị qua mapping riêng; bỏ các biến key chiều ngược và map
  inbound khỏi cấu hình hiện tại. Key của Integration không đổi.
- AI dùng chung bước kiểm tra key cho hai API verify; vẫn yêu cầu Bearer
  actor, phiên và quyền như trước. Core lấy key AI trực tiếp từ cùng biến,
  không lấy credential AI từ map caller Integration. Các ghi nhận ngày cũ
  bên dưới mô tả thiết kế tại thời điểm đó, không phải cấu hình cần dùng nữa.
- Đồng bộ `.env.example`/`.env` còn 138 biến; giữ nguyên giá trị key chung
  đã có và các secret ngoài phạm vi. Cập nhật settings, adapter, dependencies,
  routes, Compose mapping, contract và các tài liệu cấu hình liên quan.
- Kiểm tra: 166 test AI đạt (HTTP/API, context contract, cấu hình và HTTP TCP
  với adapter Work thật; Identity/repository là doubles), 44 test Core đạt
  (unit và external-team contracts với PostgreSQL), 10 test Compose đạt.
  Ruff check/format và đối chiếu bản xuất OpenAPI chat đạt; hai image build đạt.
  Test dùng môi trường uv tách biệt, không đổi dependency/lockfile của repo.
- Chưa nghiệm thu luồng chat đọc dữ liệu thật, Work áp dụng kế hoạch chat,
  LLM hoặc staging. GitNexus vẫn báo CRITICAL trên worktree gồm nhiều thay đổi
  từ trước, có cạnh/ID không khớp source; không dùng kết quả đó để thay kiểm
  thử các đường xác thực đã sửa. Không commit tự động.

### 2026-12-04 — Xác minh nguồn gốc đề xuất backlog/subtask cho Work

- Trạng thái: Đã triển khai trong source, contract, cấu hình và kiểm thử cô
  lập. Chưa nghiệm thu Identity/context Work/LLM thật hoặc staging.
- API nội bộ `POST /api/ai/v1/internal/requests/{request_id}/verify-proposal`
  kiểm tra khóa caller Work trước JWT/session, chủ yêu cầu, loại/đích đề xuất,
  Project/công việc cha, phiên bản nguồn, ID/revision item và hạn lưu. Trả
  đúng tám trường tương thích `RemoteProposals`, `Cache-Control: no-store`;
  lỗi xác thực/phụ thuộc/dữ liệu trả message tiếng Việt an toàn.
- Tạo backlog/subtask mới bắt buộc target và context REST Work đã xác thực;
  cấu hình mock, tắt xác thực hoặc thiếu khóa Work bị chặn trước model.
  Đọc trước context chính, kiểm ID/Project/phiên bản số nguyên 64 bit, tái sử
  dụng snapshot trong lượt và tính các lần đọc vào ngân sách tool. Python
  sinh `local_id`, chuẩn hóa dependency và băm SHA-256 `ai_revision` sau
  validation; lưu `proposal` metadata trong response JSONB/completion sẵn có.
- Bổ sung `StoredRequest.terminal_at` từ cột hiện có, tính hạn xác minh từ
  thời điểm terminal cộng retention 30 ngày; không cần migration. GET lịch
  sử vẫn đọc được, nhưng thiếu bằng chứng nguồn gốc không được cấp proof.
- Cấu hình mới `AI_INBOUND_SERVICE_KEYS` là map secret, mặc định `{}`, qua
  `.env.example` và `infra/env/ai-service.env`; khóa `work` khớp
  `WORK_AI_SERVICE_KEY`, riêng với chiều AI→Work và xác minh kế hoạch chat.
  Không thay `.env` thật hoặc cấu hình container đang phục vụ người dùng.
- File chính: `src/{models,application}/proposals.py`, HTTP dependencies/routes,
  application service/ports, context tools, runtime/provider, repository,
  config/main, result/response models và workflow instructions. Cập nhật
  contract AI v1, tài liệu tích hợp/vòng đời/checkpoint, bàn giao và baseline
  liên quan; các fixture dùng chung của test nằm trong `tests/fixtures/`.
- Kiểm tra: toàn bộ AI suite **825 passed, 0 skipped**, một cảnh báo schema
  tool thử nghiệm ADK; PostgreSQL 16 và Redis 7/Celery trên container test
  riêng. HTTP wire dùng `RemoteProposals` thật và TCP; Identity HTTP/model
  dùng doubles. Có kiểm tra completion→đọc lại, sửa JSON trong DB, lịch sử,
  giới hạn context, lỗi xác thực và schema request/response.
- Evaluation deterministic **30/30 đạt**; Ruff check/format **139 file đạt**;
  **10 test cấu hình Compose đạt**, gồm mapping khóa mới ở local/staging/
  standalone. Docker image `utask/ai-service:proposal-verification` build đạt;
  container test migration/API: health `200`, thiếu key `403`, thiếu Bearer
  `401`, OpenAPI thể hiện hai cơ chế xác thực bắt buộc đồng thời.
- Môi trường kiểm tra: uv với dependency/lock hiện có tại
  `/tmp/utask-ai-proposal-venv` vì `.venv` repo trỏ interpreter không còn tồn
  tại và không có quyền sửa; wire test bổ sung Django/DRF qua `uv run --with`
  theo constraints Core, không sửa dependency hoặc lockfile.
- GitNexus pre-edit báo `Settings` CRITICAL; một số model/function UNKNOWN
  hoặc không tìm thấy đã đối chiếu source/call sites. Kiểm tra graph không
  thay thế nghiệm thu nghiệp vụ, context/provider thật hoặc triển khai.
- Kiểm tra tài liệu: 10 liên kết nội bộ mới/cập nhật có đích tồn tại, các
  tài liệu liên quan không rỗng; `git diff --check` đạt. Graph sau sửa báo
  CRITICAL (44 symbol, 39 file tracked; không partial/truncated), nhưng có ID
  symbol lỗi và luồng không khớp source. Kết quả này không bao phủ đầy đủ file
  mới chưa theo dõi; source và test của chúng đã được kiểm tra riêng.

### 2026-12-04 — Triển khai structured JSON logging và metadata chẩn đoán cho AI Service

- Trạng thái: Đã triển khai trong source, cấu hình env/mapping Compose, kiểm
  thử đơn vị/Compose, tài liệu liên quan và kiểm tra runtime container
  (`ai-service`, `ai-worker`, `ai-dispatcher`); các test tích hợp cần
  `TEST_DATABASE_URL` và luồng gọi LLM/Work/Integration thật end-to-end chưa
  xác minh ở bước này.
- Bổ sung `LOG_FIELD_ALLOWLIST`, `log_event(...)`, `traceback_frames(...)`,
  `validation_locs(...)` trong `src/models/logging_context.py` để mọi layer
  (`api`, `application`, `workflow`, `context`, `infrastructure`, `jobs`) phát
  log metadata nhất quán (tự gắn `request_id` từ `ContextVar`) mà không lộ
  secret, Bearer token, chuỗi ngoại lệ thô, prompt, history, context nguồn hay
  raw provider output.
- Mở rộng `src/infrastructure/observability.py` với `ServiceJsonFormatter` và
  `configure_service_logging(level)` gắn handler JSON idempotent trên root
  logger cho cả API (`src/main.py`), Celery/Beat worker (`src/jobs/celery_app.py`)
  và dispatcher (`src/jobs/dispatcher.py`), giữ nguyên contract
  `ContextJsonFormatter` / `ai_context_fetch` và bộ lọc `chat_log_privacy()`.
- Thêm `Settings.log_level` (`DEBUG`/`INFO`/`WARNING`/`ERROR`, mặc định `INFO`)
  tại `src/config.py`, ánh xạ `AI_LOG_LEVEL=${AI_LOG_LEVEL:-INFO}` trong
  `infra/env/ai-service.env` và `AI_LOG_LEVEL=INFO` trong `.env.example`.
- Gắn log sự kiện và mã chẩn đoán tại `src/api/middleware.py`,
  `src/api/exception_handlers.py`, `src/api/chat_routes.py`,
  `src/application/chat.py`, `src/application/chat_plans.py` (`_reject_plan`
  ghi rõ `reason`, `action_id`, `action_type`, `fields` cho `PLAN_INVALID`),
  `src/context/chat_tools.py`, `src/infrastructure/chat_runtime.py`,
  `src/infrastructure/chat_bootstrap.py`, `src/application/service.py`,
  `src/application/execution.py`, `src/application/dispatch.py`,
  `src/workflow/bounded.py`, `src/infrastructure/providers.py` và
  `src/infrastructure/security.py`.
- File kiểm thử & tài liệu: `tests/test_observability.py`,
  `scripts/tests/test_ai_compose.py`, `docs/system/infrastructure/environment.md`,
  `docs/ai-service/service-integration.md`, `docs/ai-service/request-lifecycle.md`
  và log này.
- Kiểm tra:
  - `tests/test_observability.py`: **9 passed**; toàn bộ unit suite AI Service:
    **686 passed, 68 skipped** (68 integration test bỏ qua do không đặt
    `TEST_DATABASE_URL`), 1 cảnh báo `JSON_SCHEMA_FOR_FUNC_DECL` từ ADK.
  - `ruff check .` và `ruff format --check .` (127 file): đạt.
  - `scripts/tests/test_ai_compose.py`: **10 passed** (xác nhận `AI_LOG_LEVEL`
    mặc định và override đi tới đủ process AI trong Compose local/staging/standalone).
  - Liên kết nội bộ trong 3 tài liệu đã sửa và `git diff --check`: đạt.
  - Rebuild image & recreate container (`docker compose --profile ai-service up -d --build --force-recreate ai-service ai-worker ai-dispatcher`):
    `ai-service` và `ai-worker` trạng thái `healthy`, `ai-dispatcher` `Up`;
    gọi `POST /api/ai/v1/chat/turns` không token trả `401` và log JSON có
    `request_id`, `http_service_error` (`AUTHENTICATION_REQUIRED`) và
    `http_request_completed`; `ai-worker` (`celery.beat` / `celery.apps.worker`)
    phát log JSON chuẩn.

### 2026-12-03 — Sắp xếp, tinh gọn cấu hình AI Service cho Docker

- Trạng thái: Đã triển khai trong source, kiểm thử và tài liệu liên quan;
  chưa build lại Docker image hoặc xác minh runtime Docker/LLM thật.
- Tinh gọn `src/config.py`: bỏ `settings_customise_sources` (cùng import
  `EnvSettingsSource`, `PydanticBaseSettingsSource`) do runtime chạy qua
  Docker Compose với whitelist `infra/env/ai-service.env`; gom tính `ROOT_DIR`
  và `MOCK_DATA_DIR` theo bố cục monorepo/container (`env_file` chỉ bật khi
  nằm trong `apps/`); liệt kê rõ `DEFAULT_AUTHORIZATION_URLS`,
  `DEFAULT_CONTEXT_URLS` và `WORK_CONTEXT_PAIRS` dạng danh sách tường minh
  thay cho `lambda` hoặc hàm factory lồng nhau; chuẩn hóa
  `jwt_algorithm: Literal["RS256"]` và helper `_has_text` trong
  `safe_configuration`; sắp xếp lại các nhóm field trong `Settings`.
- Cập nhật test `tests/test_env_location.py` (kiểm tra `mock_data_dir` và
  `env_file` theo bố cục checkout vs container) và
  `tests/test_environment_modes.py` (bỏ test ghi đè biến env URL cũ, giữ kiểm
  tra mặc định `identity_base_url`, `authorization_urls`, `context_urls`).
- Đồng bộ ghi chú cấu hình trong `docs/ai-service/service-integration.md`,
  `docs/system/infrastructure/environment.md`,
  `docs/core-service/work/ai-integration.md`,
  `docs/system/ai-integration-team-handoff-guide.md`,
  `docs/system/backend-web-gap-implementation-plan.md` và
  `docs/system/infrastructure/ci-cd.md`.
- Kiểm tra: chạy `ruff check .`, `ruff format --check .`, full `pytest`
  `apps/ai-service` (test tích hợp cần PostgreSQL/Redis thật tiếp tục skip),
  `scripts/tests/test_ai_compose.py`, `scripts/tests/test_staging_deployment.py`,
  kiểm tra liên kết nội bộ tài liệu, `git diff --check` và GitNexus
  `detect-changes`. Dùng venv `/tmp/utask-ai-mock-config-check` cùng thư viện
  đã cài trong `.venv` của service.

### 2026-12-03 — Quản lý đường dẫn dữ liệu mẫu AI trong config

- Trạng thái: Đã triển khai trong source, cấu hình và kiểm thử; chưa xác minh
  runtime Docker hoặc LLM thật.
- `src/config.py` quản lý `Settings.mock_data_dir` như cấu hình ổn định: dùng
  `mock-data/` tại root trên host và `/app/mock-data` trong image. Nguồn settings
  bỏ qua `AI_MOCK_DATA_DIR` trong process environment và dotenv. Unit test có
  thể chỉ định fixture tối thiểu trực tiếp; đường dẫn không tự bật chế độ mock.
- Bỏ biến khỏi `.env.example`, `infra/env/ai-service.env` và `.env.development`
  local; giữ nguyên các giá trị còn lại. `.env` và `.env.staging` không chứa biến
  này nên không thay đổi. Thêm mount chỉ đọc cho các process AI standalone;
  giữ giới hạn chỉ dùng mock trong development/test.
- File: `src/config.py`, `compose.yaml`, ba test env/context/chat, test AI
  Compose ở root, mẫu/mapping env, `docs/ai-service/service-integration.md`,
  `docs/system/infrastructure/environment.md`, `mock-data/README.md` và log này.
- Kiểm tra: AI suite **685 passed, 68 skipped**, một cảnh báo tính năng thử
  nghiệm ADK; các test cần PostgreSQL/Redis thật chưa chạy. **96 test** Compose
  và mô phỏng deploy đạt. Ruff check/format năm file Python đạt. Render ba
  topology xác nhận mọi process AI có một mount mock-data chỉ đọc và không nhận
  biến cũ; staging với đầu vào kiểm tra vẫn tắt mock. **41 link tương đối** đạt,
  tài liệu không rỗng, không còn hướng dẫn gán biến cũ; `git diff --check` đạt.
- Dùng venv uv tại `/tmp/utask-ai-mock-config-check` với package có sẵn của AI
  qua đường dẫn chỉ đọc; không đổi dependency hoặc interpreter của repo.
- GitNexus impact báo **CRITICAL** cho Settings và một số test, **HIGH** cho
  tài liệu môi trường; UNKNOWN được đối chiếu source và nơi gọi. Một số kết quả
  symbol/flow không khớp source, nên không dùng graph làm bằng chứng runtime.
- Chưa build/deploy/recreate container hay gọi provider thật; cần build lại
  image AI khi áp dụng thay đổi cấu hình nguồn.

### 2026-12-03 — Quản lý URL nội bộ AI tại config

- Trạng thái: Đã triển khai trong source/config/test và tài liệu; runtime thật
  chưa xác minh. Tiếp nối việc tách env theo quyết định của người dùng.
- `src/config.py` quản lý `identity_base_url`, `authorization_urls`,
  `context_urls`; nguồn settings bỏ qua ba biến env URL cũ trước bước giải
  mã JSON, cả khi đọc `.env` trên host. Constructor trực tiếp vẫn được
  validation cho fixture adapter; URL mặc định và contract REST giữ nguyên.
- Bỏ `AI_IDENTITY_BASE_URL`, `AI_AUTHORIZATION_URLS`, `AI_CONTEXT_URLS` khỏi
  `.env.example`, `infra/env/ai-service.env` và `.env` local. Đối chiếu xác
  nhận không thay giá trị nào khác hoặc credential/quyền file. Hai map local
  vốn là `{}`; sau khi bỏ chúng, AI dùng các map Work có sẵn trong config.
  Tổ hợp staging/mock không hợp lệ đã ghi ở mục trước vẫn được giữ nguyên.
- Thay test env override bằng test bỏ qua URL env cũ, gồm map JSON lỗi, và
  test URL/map Python không hợp lệ. Cập nhật hai bộ test Compose/deploy, tài
  liệu AI, Work, Integration, environment, CI/CD và bàn giao liên quan.
- Kiểm tra: full AI suite **678 passed, 68 skipped**, một cảnh báo ADK thử
  nghiệm; PostgreSQL/Redis integration chưa chạy. **67 test** AI Compose và
  staging deployment đạt, gồm render ba topology. Ruff toàn AI (126 file)
  và hai file test script đạt. Format toàn AI, test AI Compose và vùng sửa
  trong test staging đạt; ba vùng format có sẵn ngoài phạm vi trong test
  staging chưa thay đổi. **152 link tương đối** trong tám tài liệu đạt,
  không có file/đích liên quan rỗng; rà soát tham chiếu URL env cũ chỉ còn
  ghi chú chuyển đổi/lịch sử. `git diff --check` đạt.
- Dùng lại venv uv kiểm tra tại `/tmp/utask-ai-config-check` như mục trước;
  không đổi dependency. GitNexus impact Settings **CRITICAL**, 18 phụ thuộc
  trực tiếp; test impact UNKNOWN đã đối chiếu source/discovery. Query graph
  trả một số flow không khớp source; detect changes toàn worktree báo
  **CRITICAL** gồm cả docs có sẵn, không coi graph là bằng chứng runtime.
- Chưa build/deploy/recreate container hoặc gọi Identity/Work/Integration/LLM
  thật. Khi áp dụng URL config mới trong Docker cần build lại image.

### 2026-12-03 — Tách cấu hình ổn định khỏi env triển khai

- Trạng thái: Đã triển khai trong source, mẫu env, mapping và `.env` local;
  chưa xác minh runtime thật.
- Gom nhóm `src/config.py`: biến triển khai/credential/URL và cấu hình ổn
  định (timeout, ngân sách, giới hạn, lịch job/retention, TTL chat, provider,
  RS256). Đối chiếu AST xác nhận đủ 49 field giữ nguyên định nghĩa/mặc định.
- Rút gọn `.env.example`, `infra/env/ai-service.env`; bỏ ba mapping không có
  consumer AI: `DATASETS_DIR`, `WORK_SERVICE_URL`, `INTEGRATION_SERVICE_URL`.
  Model, kết nối, key, issuer/audience, map URL và các cờ vẫn qua env. Script
  `scripts/setup_mock.py` không thêm lại thuật toán JWT vào env.
- Dọn tám biến thừa trong `.env` local: năm giá trị trùng mặc định và ba
  biến không được dùng. Giữ nguyên credential, các giá trị còn lại và quyền
  file. `.env` vẫn là file không theo dõi trong Git. File vốn có tổ hợp
  `AI_ENVIRONMENT=staging`, `MOCK_TEST=true` bị validator từ chối; không đổi
  chế độ chạy trong task dọn cấu hình. So sánh Settings trước/sau dưới cùng
  chế độ development hợp lệ cho kết quả giống nhau.
- Cập nhật test env/Compose, `docs/ai-service/service-integration.md`, bảng
  cấu hình chat trong `request-lifecycle.md` và tài liệu môi trường chung;
  giữ các chỉnh sửa tài liệu có sẵn trong worktree.
- Kiểm tra: full AI suite **674 passed, 68 skipped**, một cảnh báo tính năng
  thử nghiệm ADK; các test tích hợp cần PostgreSQL/Redis chưa chạy.
  **187 tests** của `scripts/tests` đạt, gồm 10 test AI Compose với ba
  topology local/staging/standalone. Ruff check/format toàn AI (126 file) và
  file test Compose đạt; 41 link nội bộ đạt, không có docs AI rỗng hoặc
  tham chiếu cấu hình env cũ ngoài ghi chú chuyển đổi/lịch sử; diff check đạt.
- Môi trường kiểm tra: `.venv` repo trỏ interpreter không tồn tại; tạo venv
  bằng uv tại `/tmp/utask-ai-config-check`, xuất requirements từ lockfile.
  PyPI timeout và cache thiếu package, nên dùng thư viện đã cài trong `.venv`
  repo qua đường dẫn chỉ đọc; không sửa dependency hoặc `.venv` repo.
- GitNexus: re-index trước sửa; impact Settings **CRITICAL**, 18 phụ thuộc
  trực tiếp. Impact một số function/test trả UNKNOWN; đối chiếu source và
  discovery bằng tìm tên. Detect changes toàn worktree báo **CRITICAL**,
  gồm cả thay đổi tài liệu có sẵn; một số liên kết/flow graph không khớp
  phạm vi source, không xem kết quả này là chứng minh không có regression.
- Chưa build/deploy/recreate container hoặc gọi LLM thật. Trước chạy staging,
  cần đặt mock tắt và kiểm tra key/kết nối của môi trường đích.

### 2026-12-02 — Backend chat tạm và context nghiệp vụ mẫu

- Trạng thái: Đã triển khai backend AI với context mock; không nghiệm thu
  toàn bộ plan chatbot hoặc thao tác ghi Work.
- Source: `src/models/chat*.py`, `context/chat_tools.py`, `workflow/chat.py`,
  `application/chat*.py`, `infrastructure/chat*.py`, `fixtures/chat.json`,
  `api/chat_routes.py`, `main.py`, `config.py`, migration `0005_chat_plans` và
  đăng ký metadata. Giữ ba intent/API v1; cập nhật message lỗi tiếng Việt.
- Chat trả answer/clarification/plan; owner/session/Project, idempotency tạm,
  admission, TTL, hủy, SSE và shutdown fencing. Đầu vào không đi vào
  PostgreSQL/Celery. Dọn ADK session; telemetry không thu nội dung; filter
  log SDK/provider chỉ tác động task chat và task con.
- Đủ mười domain tools đã quy ước, phân trang/phiên bản/quyền, kiểm tra ID,
  số lần gọi, tổng byte và freshness; toàn bộ context chat hiện là fixture.
  Không đọc database service khác, gọi GitHub hoặc fallback từ REST thật.
- Kế hoạch có bảy loại action, snapshot trước/sau và source versions; bản
  sửa bất biến, digest, kiểm tra lại quyền/nghiệp vụ, giới hạn bước xác minh,
  lưu PostgreSQL và cleanup hết hạn theo lô. Verify không phải duyệt/apply.
- Contract `contracts/api/ai-chat-v1.yaml` xuất từ route/model bằng
  `scripts/export_chat_contract.py`; kiểm tra đồng bộ schema/HTTP. Biến mới
  cập nhật `.env.example` và `infra/env/ai-service.env`; không sửa secret/env
  thật. Chat/mock tắt mặc định ở mapping staging, chỉ mở development/test.
- Kiểm tra: locked uv sync trong `/tmp/utask-ai-chat-venv` vì `.venv` cũ có
  symlink Python hỏng/quyền ghi thiếu; không sửa/xóa môi trường đó. Full suite
  **742 passed, 0 skipped** với PostgreSQL 17/Redis 7 riêng, migration/schema
  drift, Celery thật, HTTP/ADK Runner với model giả. Ruff check/format đạt;
  một cảnh báo experimental schema tool của SDK. Test collection không đọc
  dotenv developer, test conflict kiểm tra mã lỗi thay vì chuỗi message.
  Sau dọn kho giả vào `tests/fixtures/` và bỏ vòng cleanup trùng, 152 test
  chat/lifecycle/kiến trúc đạt; 10 test cấu hình AI Compose cũng đạt.
- Docker image `utask/ai-service:chat-backend` build đạt; container test chạy
  migration/API, health 200, chat không có xác thực trả 401. Ba Compose
  local/staging/standalone `config --quiet` đạt. Không deploy/recreate stack
  người dùng, không gọi LLM trả phí.
- GitNexus: impact Settings/provider/tool dùng chung báo HIGH/CRITICAL đã
  cảnh báo trước sửa; source mới tách v1. Rebuild index và detect_changes
  tracked diff cuối báo MEDIUM, 36 symbol/2 flow (`Evaluate → Failure`,
  `Fetch → Failure`), không partial/truncated. Diff không chứa file untracked;
  inventory, context graph, full test/build bổ sung kiểm chứng file mới.
  Analyzer cảnh báo giới hạn tìm flow/call graph; không coi graph là bằng
  chứng đã bao phủ toàn bộ hành vi.
- Tài liệu: cập nhật bốn tài liệu chuẩn, README điều hướng, hợp đồng và mô
  tả pipeline môi trường. Checkpoint phân biệt backend mock và việc còn lại.
  Kiểm tra 104 liên kết nội bộ trong 9 file đạt, không có file liên quan rỗng
  ngoài package initializer hợp lệ; `git diff --check` đạt.
- Chưa xác minh: LLM thật/chất lượng ngôn ngữ, quyền/context/apply liên
  service, frontend/gateway SSE và staging. Work apply/receipt cùng adapter
  verify chat và REST context mở rộng còn thuộc bước tiếp theo. Route verify
  v1 cũ chưa được thay thế bằng verify chat. Không commit tự động.

### 2026-11-24 — Một file ánh xạ riêng cho AI trong infra

- Chỉ giữ `infra/env/ai-service.env` cho process AI; xóa
  `ai-service-database.env` của lần chia trước. PostgreSQL standalone dùng
  lại `infra/env/database.env` chung với `POSTGRES_USER`, `POSTGRES_PASSWORD`
  và `POSTGRES_DB`; bổ sung ánh xạ tên database vào file chung. Healthcheck
  standalone đọc user/database từ biến container, không cố định tên cũ.
- URL ứng dụng standalone phải khớp `POSTGRES_*` đã cấu hình và trỏ tới
  `database`; không xóa volume hay chuyển dữ liệu/database đang có.
  Cập nhật `.env.example` và tài liệu, không sửa `.env` thật.
- Script tạo mock không sinh `AI_DB_PASSWORD` nữa; test bao phủ cả trường
  hợp chưa có biến và trường hợp có giá trị cũ cần được giữ nguyên khi
  setup/refresh, cùng mật khẩu PostgreSQL và các secret khác.
- Kiểm tra: **184 tests** của `scripts/tests` đạt; **46 tests** trong
  `test_environment_modes.py` và `test_env_location.py` đạt bằng môi trường
  uv tạm ngoài repo, tắt nạp dotenv developer trước collection. Ruff lint và
  format ba file Python thay đổi đạt; `git diff --check` đạt.
- Chưa chạy/recreate container, chưa kiểm runtime PostgreSQL/Redis/LLM.
  Giới hạn GitNexus toàn worktree đã ghi ở các mục trước vẫn còn áp dụng.

### 2026-11-24 — Gộp ánh xạ AI theo trách nhiệm

- Thay cấu trúc chia theo stack ở mục trước bằng hai file:
  `infra/env/ai-service.env` dùng chung cho API/worker/dispatcher/beat và
  `infra/env/ai-service-database.env` chỉ cấp cho PostgreSQL standalone.
  Xóa ba mapping root/staging/standalone; mọi Compose AI chỉ nạp mapping chung
  bằng `env_file`, không thêm `environment`.
- `AI_DATABASE_URL` và `AI_BROKER_URL` bắt buộc được khai báo trong `.env`
  root hoặc biến process; không còn suy ra URL theo stack. `.env.example`
  ghi rõ URL root Docker; standalone cần đổi sang `database` và `broker`,
  còn chạy Python trên host cần URL truy cập được từ host. Mapping chung
  mặc định `AI_ENVIRONMENT=staging`, `MOCK_TEST=false`; mẫu local vẫn chọn
  development/mock tường minh. Giữ nguyên `.env` thật và các thay đổi khác.
- Cập nhật Compose local/staging/standalone, test cấu hình và tài liệu liên
  quan; lịch sử chia file bên dưới chỉ mô tả trạng thái trước lần gộp này.
- Kiểm tra: toàn bộ `scripts/tests` đạt **184 tests** bằng uv/unittest;
  bao gồm render ba stack, URL cấu hình và override, từ chối URL vắng mặt
  hoặc rỗng trước startup, JWT, ngân sách và giới hạn secret. Ruff lint/format
  hai file test đạt. GitNexus toàn worktree vẫn báo CRITICAL, gồm các thay đổi
  có sẵn và giới hạn tham chiếu đã ghi bên dưới; không coi là kiểm tra sạch.
  Chưa chạy/recreate container, chưa kiểm runtime DB/Redis/LLM.

### 2026-11-24 — Chuyển toàn bộ ánh xạ Compose AI vào infra

- Bỏ `environment` của bốn process AI trong Compose root local/staging và
  stack AI độc lập; các process chỉ nạp mapping qua `env_file`.
- `infra/env/ai-service.env` giữ biến chung; `ai-service-root.env`,
  `ai-service-staging.env` và `ai-service-standalone.env` giữ môi trường cùng
  URL PostgreSQL/Redis theo stack. Không đặt môi trường ở mapping chung để
  giá trị đã nội suy của file trước không lấn mặc định staging khi biến vắng mặt.
- PostgreSQL standalone nhận `ai-service-database.env` riêng. Port HTTP và
  concurrency vẫn được nội suy vào `ports`/`command`, không cấp vào process AI.
  Giữ `.env` root làm nguồn giá trị, mock mặc định tắt và các override hiện có.
- Cập nhật `scripts/tests/test_ai_compose.py`,
  `scripts/tests/test_staging_deployment.py`, chú thích `.env.example` và tài
  liệu cấu hình AI/hạ tầng. Giữ nguyên các thay đổi có sẵn trong worktree.
- Kiểm tra: `uv run --no-project --with PyYAML==6.0.3 python -m unittest
  discover -s scripts/tests -p 'test_*.py'` đạt **183 tests**; gồm render Compose
  local/staging/standalone, biến vắng mặt/rỗng/ghi đè, URL đúng stack, PostgreSQL
  standalone và giới hạn secret. Ruff lint/format hai file test đạt.
- GitNexus impact cấu hình báo MEDIUM; truy vấn hàm test và detect_changes
  toàn worktree còn cảnh báo CRITICAL với tham chiếu không khớp source. Không
  coi đồ thị là kiểm tra sạch. Chưa chạy/recreate container, chưa kiểm runtime
  PostgreSQL/Redis/LLM; chưa deploy hoặc commit.

### 2026-11-22 — Thống nhất nguồn giá trị và ánh xạ môi trường AI

- `.env` root là nơi giữ giá trị triển khai và secret; `.env.example` phân biệt
  biến ứng dụng với biến dành cho Compose. `infra/env/ai-service.env` ánh xạ
  chung cả biến thường và placeholder secret, không chứa credential thật.
- Compose local/staging/độc lập chỉ giữ URL database/Redis theo stack và hai
  mặc định môi trường/mock của staging. Redis override và
  `AI_WORKER_CONCURRENCY` có hiệu lực ở cả ba kiểu Compose. Mapping mặc định
  tắt mock, không chọn model hoặc proxy ngầm; mẫu local vẫn khai báo minh thị.
- `src/config.py` chỉ đọc giá trị từ `.env` root khi chạy bằng Python, tránh
  để python-dotenv diễn giải biểu thức lồng nhau dành cho Compose. JWT kế thừa
  issuer/audience Identity khi chưa có override AI; biến process được ưu tiên.
- `scripts/setup_mock.py` đọc/ghi cấu hình và secret vào `.env` root, giữ nguyên
  file ánh xạ. Cập nhật test vị trí cấu hình, JWT fallback, tạo/refresh mock và
  pipeline mock; không thay đổi API, schema database hoặc hành vi suy luận.
- Kiểm tra: AI **549 passed, 66 skipped** do không cấp PostgreSQL/Redis test;
  một cảnh báo experimental từ ADK. Bộ script triển khai **183 tests passed**,
  gồm render ba kiểu Compose, override cho mọi process và kiểm tra không đưa
  secret ngoài phạm vi vào container. Ruff các file Python thay đổi và render
  Compose local/staging/độc lập đạt. Dùng môi trường uv tạm ngoài repo, tắt
  dotenv developer trước khi thu thập test; không sửa `.env` thật.
- GitNexus impact/change analysis còn cảnh báo và tham chiếu không khớp source;
  không coi đây là kết quả đồ thị sạch. Chưa nghiệm thu container runtime,
  PostgreSQL/Redis hoặc LLM thật; chưa deploy hoặc commit.

### 2026-11-21 — Tăng thời hạn thực thi lên 5 phút và ánh xạ biến ngân sách

- `src/config.py` cho phép và mặc định `workflow_timeout_seconds` bằng 300 giây;
  `PostgresRequestRepository` dùng cùng mặc định.
- Celery tính động `task_soft_time_limit` (+5 giây), `task_time_limit` (+10 giây)
  và Redis `visibility_timeout` (+30 giây) theo `workflow_timeout_seconds`.
- Ánh xạ `AI_MAX_MODEL_CALLS`, `AI_MAX_CONTEXT_TOOL_CALLS`, `AI_MAX_OUTPUT_TOKENS`,
  `AI_WORKFLOW_TIMEOUT_SECONDS` từ `.env.example` qua `infra/env/ai-service.env`;
  cập nhật `contracts/api/ai-service-v1.yaml` và tài liệu runtime AI. POST vẫn
  chờ tối đa 10 giây; evaluation giữ gate riêng 30 giây.
- Cập nhật `tests/test_jobs.py`, `tests/test_repository.py`,
  `tests/test_retention_postgres.py`, `tests/test_security.py` và
  `scripts/tests/test_ai_compose.py` trên nền bỏ Fernet và URL Work mặc định.
- Kiểm tra trên Windows (không bật PostgreSQL/Redis integration): Ruff check &
  format **101 file** đạt; `pytest` đạt **535 passed, 76 skipped, 1 deselected**
  (`test_setup_and_refresh_preserve_secrets_and_issue_valid_jwt` lỗi kiểm tra
  quyền POSIX `0o600` trên Windows khi chạy đủ bộ); Compose tests:
  `test_ai_compose.py` (**8 passed**) và 2 bài kiểm tra AI staging Compose
  trong `test_staging_deployment.py` đạt. Chưa chạy lại PostgreSQL/Redis
  integration tests, build image hoặc nghiệm thu LLM thật trên VPS.

### 2026-11-21 — Khai báo URL Work mặc định trong Settings

- `src/config.py` tạo ba URL authorize và 10 URL context Work mặc định qua
  `work-service:8000`; mỗi Settings có map riêng. Giữ validation và override
  JSON qua biến môi trường; biến rỗng dùng mặc định, `{}` vẫn là override
  rỗng tường minh và bị từ chối ở staging/production.
- Bỏ JSON URL khỏi `.env.example` và ánh xạ lặp trong Compose staging;
  `infra/env/ai-service.env` chỉ truyền override tùy chọn cho các process AI.
  Đồng bộ hướng dẫn triển khai và cấu hình liên service.
- Kiểm thử: AI suite **543 passed, 66 skipped** (không cấp PostgreSQL/Redis
  integration trong lần chạy này), một cảnh báo experimental ADK; nhóm config/
  context **157 passed**. Script CI **182 tests passed**. Ruff lint/format cho
  source/test thay đổi, link file nội bộ trong 8 tài liệu và diff check đạt.
  Dùng virtualenv tạm `/tmp/utask-ai-url-config-venv` qua uv do `.venv` cũ trỏ
  tới interpreter không tồn tại; tắt dotenv developer trước collection.
- Chưa deploy hoặc nghiệm thu Identity/Work/Integration/LLM thật. `.env` cũ có
  URL override vẫn được ưu tiên; bỏ override nếu muốn dùng mặc định trong code.

### 2026-11-20 — Gỡ Fernet khỏi luồng Bearer giữa API và worker

- `application/service.py` lưu Bearer nguyên bản vào `credential` hiện có;
  `application/execution.py` xác thực trực tiếp token đã lưu. Bỏ protocol
  `CredentialVault`, adapter `FernetCredentialVault` và wiring trong API/task.
  Giữ xác minh JWT RS256/session, ownership, quyền target, budget và việc xóa
  credential khi bàn giao completion hoặc terminal. Redis chỉ mang request ID.
- Bỏ `credential_key`/validation Fernet trong Settings, tạo key trong setup
  mock, tham chiếu evaluation và inject trong Compose riêng AI. Giữ
  `cryptography` cho RSA/JWT; không đổi schema, migration hay API công khai.
- Cập nhật unit/integration test theo constructor mới; kiểm Bearer đi nguyên
  bản qua enqueue/authenticate, không lộ trong response/repr, từ chối token
  sai/trống, session revoked và quyền bị thu hồi; kiểm credential bị xóa ngay
  sau completion thành công hoặc thất bại. Đồng bộ tài liệu AI và rollout.
- Kiểm tra: `uv sync --all-groups --locked`, Ruff lint/format **101 file**,
  **598 tests passed** với PostgreSQL 17/Redis 7 tạm và Celery thật, Docker
  build `utask/ai-no-fernet:verification` đạt. Một cảnh báo experimental ADK.
  Dùng virtualenv `/tmp/utask-ai-fernet-venv` vì `.venv` cũ hỏng đường dẫn;
  tắt nạp dotenv trước collection bằng `Settings.model_config['env_file']=()`
  để tránh cấu hình staging/mock local ảnh hưởng test, không sửa `.env`.
- GitNexus index cùng HEAD; impact báo HIGH/CRITICAL và một số lookup UNKNOWN
  đã đối chiếu source/callsite. `detect_changes(scope=all)` hoàn chỉnh, không
  báo partial/truncated; kết quả graph không thay thế kiểm thử tích hợp.
- Chưa deploy hoặc gọi Identity/Work/LLM production. Trước rollout phải xử lý
  hết request queued/running cũ rồi chuyển API và worker cùng phiên bản;
  ciphertext cũ không tự chuyển đổi. Root Compose, `.env.example`, test hạ
  tầng và tài liệu hệ thống còn tham chiếu biến cũ ngoài scope AI; runtime mới
  bỏ qua biến này, cần dọn trong task hạ tầng riêng theo AGENTS của service.

### 2026-10-22 — Đồng bộ contract test với provider Work đã triển khai

- `tests/test_work_context_contract.py` kiểm cả Bearer và caller key trên ba
  operation nội bộ, trạng thái `implemented` và không còn ngoại lệ key-optional.
  Không đổi permission provider hoặc mặc định cấu hình gửi key của AI.
- Đồng bộ tài liệu AI Service: nối Work phải bật gửi service key;
  source/test mock không thay bằng chứng phân quyền runtime.
- Đã tái hiện assertion cũ thất bại; toàn module contract Work đạt sau sửa.
  Deterministic evaluation đạt **30 ca**, tạo được JSON/JUnit report; Ruff
  lint/format file test đạt. Chưa chạy lại toàn suite AI hoặc provider live.

### 2026-10-22 — Cho phép endpoint LLM HTTP ở mọi môi trường

- Theo yêu cầu người dùng, bỏ riêng điều kiện cấm HTTP ở staging/production
  trong `src/infrastructure/providers.py`; giữ kiểm scheme HTTP/HTTPS, host,
  port, credential/query/fragment, model và API key.
- `tests/test_custom_provider_configuration.py` kiểm HTTP/HTTPS cho cả bốn
  môi trường, HTTP từ Docker host và URL có fragment bị từ chối.
- Cập nhật README về hành vi mới; không thêm cờ hoặc dependency, không đổi
  model, budget, JWT/session hay quyền context.
- Kiểm thử provider/configuration và workflow: **74 passed**, một cảnh báo
  experimental từ ADK; HTTP transport của test là fake, không phải LLM thật.
  Ruff lint toàn AI và format **101 file** đạt. Trên Windows bật UTF-8 khi
  chạy test để đọc contract tiếng Việt, không sửa test khác để bỏ qua lỗi encoding.
- Đã build và recreate bốn process AI trên staging local từ image mới; giữ
  `AI_ENVIRONMENT=staging`, `MOCK_TEST=false`, service key bật. Model dựng được
  với endpoint HTTP đã cấu hình; HTTP `/models` trả 200. Không chạy lại bốn
  workflow LLM trong lượt sửa này, không kết luận đã hết các timeout trước đó.
- GitNexus đã reindex; impact cũ là LOW nhưng sau refresh tool không resolve
  symbol này (UNKNOWN). Đối chiếu source/import và tests là bằng chứng chính.

### 2026-10-22 — JWT theo Work và tạm bỏ caller key AI→Work

- Quyết định hiện tại thay hướng dẫn PEM staging trước đó: verifier luôn GET
  raw JWKS từ `AI_IDENTITY_BASE_URL/.well-known/jwks.json` mỗi lần xác thực,
  không cache/PEM/URL JWKS riêng. Chọn RSA/use/alg/kid và required claims đúng
  Work (`exp`, `iss`, `aud`, `sub`, `token_type`); `iat` không bắt buộc.
  Kiểm UUID, access token, session Identity vẫn giữ; HTTP 401 thêm
  `WWW-Authenticate: Bearer`. Không gọi Identity với JWT sai cấu trúc/thuật toán.
- `AI_WORK_SERVICE_AUTH_ENABLED=false` mặc định tạm bỏ header/key AI→Work,
  vẫn gửi Bearer, action/intent và yêu cầu quyết định quyền đúng target.
  Bật lại flag yêu cầu Work key. Không bỏ key AI→Identity, AI→Integration
  hoặc mã hóa Fernet. Settings, ba Compose và env example đã đồng bộ.
- Cập nhật contract hai endpoint AI theo ngoại lệ tạm thời và ADR-005;
  Integration→Work vẫn bắt buộc key. Provider Work **Chưa triển khai**, không
  tự tạo endpoint giả và chưa xác minh role/quyền với Work runtime.
- `setup_mock.py` giữ public JWKS test tại `.env.mock/jwks.json`, không ghi
  PEM vào `.env`. Test API/worker dùng HTTP Identity giả nhưng JWT ký thật.
- Kiểm tra: full AI suite PostgreSQL/Redis thật **585 passed**; sau bổ sung
  auth challenge header chạy lại auth/API/admission **79 passed**. Toàn bộ
  **170 test script** do agent hạ tầng chạy đạt. Ruff lint/format, Docker build,
  kiểm tra diff và link tài liệu đạt. Identity/domain/LLM trong test là giả;
  staging thật **Chưa xác minh**. Không sửa secret `.env` hoặc deploy.

### 2026-10-21 — Sửa cấu hình xác thực staging và chặn thiếu secret lúc khởi động

- Compose staging lấy issuer/audience mặc định từ Identity, dùng PEM trong
  `AI_JWT_PUBLIC_KEY`, cố định JWKS rỗng và truyền Identity URL/caller key cho
  API/worker/dispatcher/beat. `.env.example` bổ sung key caller AI và hướng dẫn
  thay các giá trị mock khi triển khai.
- `src/config.py` từ chối staging/production khi thiếu issuer/audience, khóa
  xác minh, key AI→Identity hoặc Fernet key không hợp lệ. Không bắt buộc secret
  AI khi chỉ render Compose cho profile khác.
- `tests/test_environment_modes.py` kiểm đủ/thiếu cấu hình và Fernet sai;
  `test_identity_session_auth.py` xác nhận `Bearer x.y.z` trả 401 trước HTTP
  Identity/application. Các fixture production cho context/provider bổ sung
  cấu hình auth để tiếp tục kiểm đúng boundary riêng.
- Full suite AI trong Docker với PostgreSQL/Redis thật: **561 passed**;
  Identity HTTP và LLM giả, không xác nhận integration staging thật.
- Kiểm thử Compose render PEM nhiều dòng, mặc định/override Identity và cấu
  hình dùng chung: 64 test Compose/deployment do agent chính chạy đạt;
  toàn bộ 170 test script do agent hạ tầng chạy đạt. Lint/format, Docker build,
  diff check và kiểm tra link tài liệu cập nhật đạt.
- Tài liệu chuẩn: `docs/infrastructure/environment.md`, `ci-cd.md`, README và
  code map AI. User chọn **chỉ sửa repo**; không đổi secret `.env` hiện có hoặc
  deploy server. PEM/secret/session và luồng Identity staging thật **Chưa xác minh**.

### 2026-10-21 — Xác thực JWT và phiên Identity theo Work Service

- **Đã triển khai** trong `src/infrastructure/security.py`: chỉ nhận RS256,
  kiểm chữ ký/issuer/audience/hạn/claim bắt buộc, `token_type=access`, UUID
  `sub`; JWKS chọn khóa RSA theo alg/use/kid và từ chối khóa mơ hồ.
- API và worker dùng chung verifier; mỗi lần xác minh đều POST Identity
  `/api/v1/internal/auth/session-status` bằng Bearer và caller key AI.
  Phiên bị thu hồi trả 401; thiếu key, timeout, redirect, lỗi HTTP/schema
  đều từ chối. Giữ mapping lỗi công khai v1 cho `AUTH_UNAVAILABLE`.
- `src/config.py` bổ sung `AI_IDENTITY_BASE_URL` và secret
  `AI_IDENTITY_SERVICE_KEY`; Compose riêng truyền cả hai vào API/worker.
  `scripts/setup_mock.py` và fixture đổi sang UUID ổn định, access-token claim;
  test dùng HTTP Identity giả, không có bypass xác thực ở chế độ mock.
- Test: `tests/test_identity_session_auth.py` bao phủ JWT/JWKS, active/revoked,
  lỗi Identity, API và worker từ chối trước application/executor; cập nhật
  `test_security.py`, `test_environment_modes.py`, `test_mock_context.py` và
  `test_mock_pipeline.py`. Full suite trong Docker với PostgreSQL/Redis thật:
  **532 passed**; sau đó thêm hai case worker revoked/unavailable và chạy lại
  file auth: **46 passed**. Identity HTTP và LLM đều giả trong kiểm thử.
- Ruff check/format, Docker build và `git diff --check` đạt; liên kết file nội
  bộ của 5 tài liệu AI cập nhật không có đích thiếu. GitNexus impact/check
  đã chạy; index chậm HEAD 2 commit nên đối chiếu source trực tiếp.
- **Chưa xác minh** Identity runtime/staging/production. Cần inject
  `AI_IDENTITY_SERVICE_KEY` vào Compose root local/staging, cấu hình key khớp
  `IDENTITY_SERVICE_KEYS.ai` của Identity, issuer/audience và public key/JWKS
  thật. Không sửa Compose root hoặc `.env.example` ngoài phạm vi AGENTS AI.

### 2026-10-21 — Context boundary, retention và gate phát hành phase 1

- Trạng thái: Đã triển khai và kiểm thử local; **chưa nghiệm thu domain/LLM
  staging/production**. Không sửa business implementation Work, không deploy.
- Work contract mục tiêu ở `contracts/api/work-ai-context-v1.yaml`, được
  `work-service.yaml` tham chiếu. AI consumer gọi POST authorize với Bearer và
  key AI→Work, đọc typed project/task/team/progress ContextDocument; Work
  provider vẫn do đội Work triển khai. GitHub chỉ gọi Integration với key
  riêng, không gọi Work thêm cho github.read; Integration sở hữu bước quyền đó.
- GitHub tool chỉ cấp risk Project theo flag/focus; mặc định flag tắt. Sprint
  và Project khi tắt GitHub nhận limitation deterministic sau schema validation.
  Required context chỉ nhận available/partial. Domain schemas lọc PII/field
  ngoài allowlist, kiểm giới hạn 20/100 item và 64 KiB. Log JSON metadata có
  correlation ID; không log credential hoặc context thô.
- Migration `0004` thêm terminal_at/check/partial index; backfill từ updated_at,
  completed_at rồi created_at, abort khi timestamp legacy sai. Cleanup giữ
  30 ngày, một batch tối đa 500 mỗi giờ, SKIP LOCKED và cascade. Mọi terminal
  path gán timestamp; retry không đổi mốc. API/worker/dispatcher/beat dùng chung
  secret/config, staging/production fail startup nếu thiếu cấu hình domain.
- Nginx giữ nguyên `/api/ai/v1/...`, chặn internal Work. Thêm beat ở ba Compose,
  deterministic CI gate và live gate staging; JSON/JUnit persist theo release
  và được workflow upload artifact, kể cả khi gate lỗi. Live gate chạy sau
  rollout, không tự rollback.
- Golden dataset 30 case, 10 mỗi intent; fake model vẫn đi qua ADK và adapter
  thật. Live dùng fixture manifest có scenario/từ khóa/evidence IDs, preflight
  quyền/context thật, kiểm full response/request binding, pacing quota và hard
  timeout. Case chỉ mock ép được có live override riêng; quality chỉ chấm case
  kỳ vọng success. Rubric theo tham chiếu không thay đánh giá ngữ nghĩa của người.
- File chính: `src/config.py`, `src/models/context.py`, `src/context/tools.py`,
  `src/infrastructure/context_http.py`, `observability.py`, `repositories.py`,
  `db/tables.py`, `src/jobs/**`, `src/evaluation/**`, `tests/test_*context*`,
  `test_retention_*`, `test_evaluation.py`, Compose/CI/scripts và docs liên quan.
- Kiểm tra thực tế: **485 AI tests passed, 0 skipped** trong Python 3.12 với
  PostgreSQL 16/Redis 7 cô lập; gồm migration/backfill/cascade/concurrency,
  beat scheduler → Redis/Celery worker thật, API/completion và mock domain/LLM. **135 script
  tests passed**, gồm Nginx container và Compose/deploy failure boundaries.
  Ruff check/format (100 Python file), `git diff --check` và Docker build
  `utask/ai-service:production-readiness` đạt. Evaluation CLI trong image build
  đạt **30/30 deterministic cases**; không gọi model/domain production.
  Image từ chối startup production thiếu Work config và chặn live gate thiếu
  fixture/pin; cả hai được kiểm tra bằng process container thực tế.
- GitNexus: refresh incremental ban đầu thất bại; force rebuild với PDG và
  2 worker đã đạt tại HEAD `40bb330`, runner 1.6.12 current, incompleteReasons
  rỗng. `detect_changes(all)` báo HIGH, 9 flow AI/evaluation bị ảnh hưởng như
  dự kiến. Công cụ diff chỉ nhận file tracked, nên các file mới untracked
  được đọc/kiểm thử riêng; không coi graph là bằng chứng bao phủ toàn bộ diff.
  Analyzer còn cảnh báo giới hạn chọn execution flow; không suy ra flow vắng
  mặt là không bị ảnh hưởng. Không commit/push.
- Rủi ro vận hành: migration backfill/index thường cần cửa sổ bảo trì với bảng
  lớn; cleanup tối đa 500/giờ cần theo dõi backlog. Work API, JWT/rotation,
  fixture staging và model thật phải nghiệm thu trước khi bật GitHub production.

### 2026-10-18 — Migration trước API trong container entrypoint

- Trạng thái: Đã triển khai source và kiểm tra local; không commit/push/deploy
  hoặc chạy migration production. Giữ nguyên schema và migration Alembic hiện có.
- `docker-entrypoint.sh` chạy `alembic upgrade head` trước `uvicorn` hoặc đường
  dẫn tuyệt đối tới Uvicorn, dùng Alembic cùng thư mục executable. Migration
  lỗi dừng API; `exec` giữ tham số, PID và mã thoát của lệnh. Worker, dispatcher
  và lệnh quản trị bỏ qua migration tự động. Dockerfile copy executable và
  gắn ENTRYPOINT, giữ CMD API.
- Compose riêng bỏ `migrate`: API chờ DB/broker healthy; worker/dispatcher chờ
  API/broker healthy. Giữ PostgreSQL 17 riêng của stack AI; Compose root dùng
  PostgreSQL 16 chung do agent chính cập nhật. Không thêm khóa migration giữa
  replica; cần migration qua một API trước khi scale đồng thời.
- Files: `Dockerfile`, `docker-entrypoint.sh`, `compose.yaml`,
  `tests/test_container_startup.py`; docs AI `README.md`, `mock-data.md`,
  `architecture.md`, `erd.md`, `code-map.md` đồng bộ startup container với
  application lifespan không tự tạo schema; chạy bằng uv vẫn migrate thủ công.
- Tests mới dùng shell/lệnh giả, không gọi LLM hoặc DB nghiệp vụ: thành công,
  lỗi migration, restart ở head, tuyệt đối/sibling executable, args rỗng/có
  khoảng trắng, PID, mã thoát, worker/dispatcher/manual-command skip.
- Kiểm tra: `uv run ruff check .`, `uv run ruff format --check .` pass (87 file),
  compileall test mới pass; 72 link nội bộ docs và `git diff --check` pass.
  Compose riêng `config --quiet` pass với password giả chỉ trong process
  kiểm tra (root `.env` không đặt password của PostgreSQL riêng).
  `uv run pytest` trên Windows gặp lỗi encoding cp1252 trong test contract cũ.
  Chạy lại với Python `-X utf8` và WindowsSelector policy trong bộ nhớ:
  233 passed, 59 skipped, 1 failed ở test cũ đòi chmod POSIX 0600 trên Windows.
  Loại đúng test đó: **233 passed, 59 skipped, 1 deselected**. 10 ca shell mới
  skip trên Windows. Agent chính chạy lại toàn bộ bằng image Linux với
  PostgreSQL 16 và Redis 7 thử nghiệm riêng: **293 passed**, gồm 10 ca shell
  và test quyền POSIX; một cảnh báo experimental của Google ADK.
  Build image đạt. Docker smoke thực tế đạt ba tình huống: database sạch tự
  migrate rồi HTTP healthy, restart khi schema ở head vẫn healthy, migration
  lỗi không khởi động API. Container/network thử nghiệm đã được dọn; chưa
  deploy VPS hoặc xác minh provider production.
- GitNexus impact Dockerfile trả UNKNOWN (file không được graph index), không
  xác định callers/processes. Đã đối chiếu source compose/Dockerfile và startup
  tests để xác định gate API/worker/dispatcher; không coi UNKNOWN là LOW.

### 2026-10-15 — Chạy pipeline với LLM thật qua CLIProxyAPI

- Trạng thái: Đã triển khai và xác minh local. API/dispatcher/worker, AI
  PostgreSQL và Redis đang chạy bằng Compose riêng AI tại port 8000.
  Domain quyền/context vẫn dùng fixture MOCK_TEST=true; chưa xác minh production.
- Reuse adapter LiteLLM/ADK hiện có, không thêm provider/framework/service.
  Provider bật JSON mode, tắt retry cả LiteLLM và SDK OpenAI. Workflow bắt
  lỗi OpenAI/LiteLLM 429/5xx/kết nối/timeout để retry trong budget/deadline.
  Output usage completion đã gồm reasoning nên không cộng thoughts lần nữa.
- Proxy vẫn có thể bọc Markdown dù yêu cầu JSON mode. Workflow chỉ gỡ một
  JSON fence bao trọn output trước typed validation; không trích JSON từ
  văn bản tùy ý. Prose, JSON lỗi, field thừa và sai intent vẫn bị từ chối.
  Text `thought=True` không được ghép vào JSON proposal; HTTP reasoning case
  có regression test. Fixture HTTP đặt LITELLM_MODE=PROD trước import để SDK
  không tự nạp `.env` developer, dùng model cost map local và đóng logging worker.
- Files: `src/infrastructure/providers.py`, `src/workflow/bounded.py`,
  `compose.yaml`, tests `test_custom_provider_configuration.py`,
  `test_workflow.py`, `test_provider_http.py`; docs AI README/code-map/checkpoint.
  Compose truyền model/base URL đã resolve và hỗ trợ override qua process.
  JWT local refresh bằng utility hiện có, giữ DB/Fernet/LLM key; không ghi secret.
- Kiểm tra: **281 passed, 0 skipped** với PostgreSQL 17/Redis 7 test riêng;
  Ruff check/format **86 files pass**, Docker build/Compose health pass,
  config override model/base cùng giá trị ở API/worker/dispatcher/migrate.
  HTTP boundary tests dùng LiteLlm/LiteLLM/OpenAI thật, chỉ thay HTTPX transport:
  tool roundtrip/call ID/JSON mode, 503 retry, 401 không retry, timeout retry.
  Logging worker test được flush/stop; chỉ còn warning experimental ADK sẵn có.
  Review độc lập phát hiện hai vấn đề dotenv/reasoning đã sửa; ba module liên
  quan trên host **51 passed**, xác nhận không nạp credential developer.
- Inference thật với `gemini-3.5-flash-lite`: task decomposition 3 subtasks
  (14,1s, request `3e0eaa68-9f96-4890-8de7-fd7a96e364c7`), backlog 2 items
  (5,1s, `b3d8eaf3-b057-457e-b04e-f99931bedb7f`), risk 2 risks
  (5,2s, `10e0d18e-c352-411a-87ae-008138cb3386`); schema và required context
  pass qua API → dispatcher → Redis/Celery → ADK → completion/API.
  Model high cũ vượt hard deadline 30s; giữ hợp đồng deadline hiện có.
  Smoke lại bản cuối: task 3 subtasks/13,1s (`368fdcc8-c80d-4349-b889-76cf514698f5`),
  backlog 2 items/5,3s (`8e0c1d2c-a40a-4364-a49c-07ddd4fb737b`),
  risk 1 risk/4,9s (`cde35f26-5126-467e-92d8-825aaadcf922`), đều succeeded.
- GitNexus: impact provider LOW, workflow UNKNOWN được đối chiếu source/ADK
  tests. Reindex incremental và detect_changes(all) đã chạy; báo CRITICAL trên
  toàn worktree gồm thay đổi hạ tầng có sẵn. Mapping gán build_litellm_model
  cho nhiều flow frontend không liên quan, nên chưa có verdict graph đáng tin
  cho phạm vi cuối; không coi kiểm tra này là sạch. Không commit/push.
- Lệnh tái khởi động local có override model được ghi trong docs README;
  config model mặc định tại infra/env không đổi. Không benchmark chất lượng
  hoặc triển khai staging/production. Không tự áp dụng proposal vào nghiệp vụ.

### 2026-10-14 — Giới hạn chống spam tối thiểu cho request AI

- Trạng thái: Đã hoàn thành trong source và kiểm thử local; không deploy hoặc
  chạy migration trên database nghiệp vụ.
- Phạm vi: tối đa 5 request mới/user trong cửa sổ trượt 60 giây và 2 request
  queued/running/user. Cấu hình `AI_REQUESTS_PER_MINUTE` và
  `AI_MAX_ACTIVE_REQUESTS_PER_USER`, không chấp nhận giá trị nhỏ hơn 1.
- Enqueue dùng advisory transaction lock theo user trong PostgreSQL hiện có;
  kiểm tra replay/conflict trước giới hạn. Không tạo request/delivery khi
  từ chối; completion chưa được API tiếp nhận vẫn giữ slot. Đổi key/target
  không vượt giới hạn. Không thêm bảng bộ đếm hoặc hạ tầng mới.
- API trả `429 RATE_LIMITED`, reason `REQUEST_RATE_LIMIT` hoặc
  `ACTIVE_REQUEST_LIMIT`, `retryable=true`, `Retry-After` và số giây trong
  details. Lỗi budget giữ mapping/envelope cũ, không có header admission.
- Files: `src/config.py`, `src/infrastructure/{bootstrap,repositories}.py`,
  `src/infrastructure/db/tables.py`, `src/api/exception_handlers.py`,
  migration `0003_request_admission.py`, tests `test_admission.py`,
  `test_admission_transport.py` và quota riêng test completion 8 job pending.
  Cập nhật env thường, contract API v1 và docs AI README/API/architecture/ERD/code-map.
- Tests: toàn suite **257 passed, 0 skipped**, PostgreSQL 17 và Redis 7 test
  riêng; ADK thật với model fake. Bao phủ cửa sổ đúng 60 giây, replay/conflict,
  user isolation, queued/running/completion, terminal release, rollback và
  tranh chấp qua 6 engine độc lập. Migration upgrade/downgrade và ORM parity pass.
  Hai regression test HTTP thất bại đúng tại expected 429 khi thay enqueue
  bằng implementation HEAD cũ, pass trên implementation mới.
- Validation: Ruff check/format **85 file pass**, Docker build
  `utask/ai-service:admission-check` pass. Smoke image mới với JWT ký thật và
  PostgreSQL test: health, POST 202, 429/Retry-After, replay và polling pass,
  không gọi LLM. Kiểm tra 66 link file nội bộ không hỏng; `git diff --check` pass.
  Host thiếu uv/Python 3.12 nên suite chạy trong container, mount source hiện tại.
- Review/GitNexus: review độc lập không có finding cần sửa. Reindex source và
  detect_changes(all) nhận diện 28 symbol/5 flow/14 file tracked, risk MEDIUM,
  response không partial/truncated. Pre-edit HTTP error helper HIGH với 4
  caller đã cảnh báo và kiểm thử. Constructor/enqueue UNKNOWN được đối chiếu
  source/tests; graph diff không bao phủ file untracked, inventory và suite
  kiểm tra migration/hai file test mới. Flow enumeration có giới hạn và chưa
  có PDG, không kết luận mọi flow hoặc taint đều đã được graph kiểm chứng.
- Giới hạn: đây là giới hạn tạo job, không chặn mọi HTTP flood/polling. Budget,
  reauthorization, tool scope và proposal boundary hiện có được giữ nguyên.
  Chatbot, lịch 06:00/22:00 chống trùng và chống lặp thông báo chỉ ghi rõ
  thiết kế tối thiểu; chưa tạo runtime hoặc tuyên bố đã triển khai.

### 2026-10-09 — Chọn rõ Gemini Developer API và bỏ model fallback

- Trạng thái: Đã hoàn thành; user xác nhận Gemini Developer API, model chỉ
  định trong AI_MODEL. Không đổi API/context/queue/ADK workflow hoặc CI/CD.
- Source: Settings.model không có giá trị mặc định; kiểm tra tên rỗng/space.
  build_gemini_model yêu cầu model và key, lắp Gemini với API v1beta và
  enterprise=False, không tự dùng Cloud/Vertex/ADC. Model dạng projects/...
  bị từ chối. Thiếu model/key có reason rõ trước khi gọi SDK/trừ budget;
  model fake vẫn được inject cho unit tests như trước.
- Cấu hình: AI_MODEL=gemini-3.8-flash trong infra/env/ai-service.env, model
  cụ thể được Google công bố; GOOGLE_API_KEY tiếp tục nằm .env root, không
  đổi hoặc in secret. Không tạo thêm env hoặc thay kiểu context mock.
- File: src/config.py, src/infrastructure/providers.py,
  tests/test_gemini_api_configuration.py, test_workflow.py, ai-service.env,
  docs/ai-service/{README,code-map,mock-data}.md.
- Tests: **177 passed, 38 skipped** vì không đặt PostgreSQL/Redis test;
  targeted provider/workflow **22 passed**. Kiểm tra backend API khi các cờ
  Cloud bật, key/model/env không fallback, input model lỗi, key không export,
  thiếu cấu hình không gọi SDK/budget, deadline/retry/schema/tool flow cũ.
- Validation: Ruff check/format pass (82 file), Docker build
  utask/ai-service:gemini-api-explicit pass, Compose config --quiet pass;
  36 link nội bộ và fence được kiểm tra, git diff --check pass.
- Local apply: Rebuild/recreate API/worker theo xác nhận user; migration head
  chạy lại không thay schema, giữ database/broker và volume. API healthy.
  Worker dùng model cấu hình và client vertexai=False, API v1beta; metadata
  model đọc qua SDK được kiểm tra mà không gọi inference. Không deploy remote.
- GitNexus: Bound UTask đúng workspace, Settings MEDIUM, runtime LOW nhưng
  receiver gaps được đối chiếu source/tests; index và graph diff cập nhật.
  Không commit/push. Quyền Google project/inference vẫn là giới hạn riêng,
  không tuyên bố cấu hình đã giải quyết lỗi 403 trước đó.

### 2026-10-09 — Mock data trực tiếp tại adapter, giữ luồng request chuẩn

- Trạng thái: Đã hoàn thành theo yêu cầu làm rõ của user.
- Luồng: Client vẫn gọi API AI, lưu PostgreSQL, dispatcher giao Redis/Celery,
  worker chạy ADK, bàn giao completion cho API và client GET/replay kết quả.
  Chỉ nguồn quyền/context của microservice chưa có được thay bằng fixture.
  LLM runtime vẫn thật; không mock workflow hoặc kết quả trong source runtime.
- Factory: API/worker cùng dùng `build_context_adapter`. MOCK_TEST=true chọn
  FixtureContextAdapter đọc JSON tại package, kiểm tra allowed_users/target,
  lọc allowlist/giới hạn và trả ContextDocument; false chọn REST adapter cũ.
  JWT tại API/worker giữ nguyên. Config giữ ai-service.env + .env root; bỏ
  mock URL và cơ chế chuyển URL sang server giả. Cấm mock ngoài dev/test.
- Dọn: Xóa dev/, server mock_domain.py, launcher run_local.py và
  compose.mock.yaml. JSON chuyển tới src/infrastructure/fixtures/domain.json;
  request mẫu tới examples/requests/. Helper JWT chuyển scripts/setup_mock.py,
  chỉ dùng khi cần credential local, không nằm trong pipeline/startup.
  Secret/JWT hiện có giữ nguyên; không sửa CI/CD hoặc reset DB user.
- Files: `src/infrastructure/context_{factory,fixtures}.py`, fixture JSON,
  wiring main.py/jobs/tasks.py, config.py, compose.yaml, ai-service.env,
  scripts/setup_mock.py, examples/requests/, tests config/mock/pipeline và
  docs README/code-map/architecture/mock-data AI, environment infra.
- Unit tests: Chọn fixture/REST, không có HTTP trong mock mode, all domain
  tools/ba intent, ADK thật với model fake, quyền bị từ chối, unknown target,
  context thiếu/domain sai, draft, fixture/schema lỗi và cách ly document.
  API/worker composition chọn cùng adapter; wiring kiểm tra qua unit/integration.
  Hai adapter mới/factory đạt **100%** coverage qua 33 targeted tests.
- Integration: **203 passed, 0 skipped** với PostgreSQL 17 và Redis 7 test
  riêng. Test pipeline ba intent qua API/JWT ký thật, repository/claim/budget,
  Celery, ADK, listener completion/polling, replay và ownership. Fake đúng LLM
  bên ngoài, không gọi service mock hoặc LLM trả phí. Container test/credential
  tạm đã dọn; không dừng hay restart stack user.
- Validation: Ruff check/format pass (81 file); Docker build
  utask/ai-service:fixture-context pass. Trong image, adapter đọc fixture thành
  công không cần dev/server. Compose chỉ có API/worker/dispatcher/migrate/
  DB/broker, MOCK_TEST lấy từ ai-service.env; config --format json pass.
  60 link/anchor trong năm docs đúng, fence cân bằng, git diff --check pass.
- GitNexus: Bound UTask đúng workspace. Impact create_app/execute_request LOW;
  decorators/fetch/dataset UNKNOWN được đối chiếu source/tests. Giữ tên symbol
  khi chuyển module, không find-replace tên hàm. Index/graph diff cập nhật;
  diff tổng có completion/env/mock trước đó và không bao phủ đầy đủ untracked/
  enumeration flow, nên dùng inventory/full tests bổ sung. Không commit/push.
- Giới hạn: REST Work/Integration và LLM production chưa xác minh. Google
  project 403 trước đó là vấn đề external, không được giải quyết bằng fixture.

### 2026-10-09 — Một ai-service.env cho cấu hình và .env root cho secret

- Trạng thái: Đã hoàn thành theo yêu cầu thống nhất cấu hình mới.
- Nguồn chuẩn: `infra/env/ai-service.env` giữ biến thường/cờ chế độ;
  `.env` root giữ GOOGLE_API_KEY, AI_CREDENTIAL_KEY, AI_DB_PASSWORD và bộ
  credential xác minh AI_JWT_PUBLIC_KEY. Xóa các env/template riêng của AI;
  chuyển JWT sang `.env.mock/` root, không phải dotenv thứ ba. Giữ nguyên
  credential hiện có, không in secret, không restart stack đang chạy của user.
- Settings: Đọc config → secret, biến process ưu tiên cao nhất. Thêm
  AI_ENVIRONMENT, MOCK_TEST (alias chính xác), AI_MOCK_DOMAIN_URL và LLM
  SecretStr. Mock chỉ development/test; tạo URL domain REST theo flag và
  chặn URL không hợp lệ. Validation error không in giá trị input/secret.
- Runtime/Compose: Provider truyền key từ Settings qua Gemini client_kwargs,
  không export vào process. Compose inject riêng secret AI, DB local nhận
  password; không đưa toàn bộ `.env` root vào container. Launcher local chọn
  override theo cờ, truyền hai env_file để interpolation/cờ process nhất quán.
  Factory mock cũng từ chối khi flag tắt hoặc ngoài môi trường local.
- Setup: Ghi biến thường vào file chuẩn và secret vào root; --refresh thay
  JWT/public key, giữ DB/Fernet/LLM key và secret khác. Credential directory
  0700, secret/token 0600; chưa chỉ định refresh thì từ chối thay JWT đã có.
- File: `src/config.py`, `src/infrastructure/providers.py`, `dev/{setup_mock,
  run_local,mock_domain}.py`, Compose AI/mock/root, `infra/env/ai-service.env`,
  `.env.example`, `.agent/ENV_PLAN.md`, tests config/mock/workflow/conftest và
  tài liệu README/code-map/mock-data AI, environment infra. Không sửa schema
  DB, API/event contract hoặc CI/CD; git diff .github/workflows bằng không.
- Tests: **190 passed, 35 skipped** do chưa đặt PostgreSQL/Redis test. Thêm
  coverage flag true/false, staging/production, URL, precedence, giữ secret khi
  refresh, CLI success/error/exit, factory guard và key provider không cần
  export. Test không tự đọc env developer; fixture isolation là wiring được
  kiểm chứng bởi toàn bộ tests và test dotenv dùng checkout/file tạm riêng.
  Targeted config/dev tests đạt 98% coverage trước test hide-input bổ sung;
  entrypoint CLI được kiểm tra bằng module launcher thật.
- Validation: Ruff check/format pass (80 file), build
  `utask/ai-service:unified-env` pass. Launcher/Compose mode true/false kiểm
  chứng cờ runtime và lựa chọn service khớp; config root với .env.example pass.
  HTTP qua image mới trên project smoke riêng xác minh health/context owner
  và outsider 403; stack smoke đã dọn. Không gọi LLM thật trong lượt này.
- Tài liệu: 41 link/anchor đúng, fence cân bằng; không còn tham chiếu env
  riêng cũ trong source/tài liệu hiện hành, git diff --check pass. Secret
  Google/root và JWT được Git bỏ qua, file cấu hình thường không chứa secret.
- GitNexus: Bound repo UTask, impact Settings MEDIUM, provider/CLI LOW;
  factory/decorator UNKNOWN và receiver gaps đối chiếu source/tests. Index
  cập nhật và detect_changes(all) không partial/truncated, risk HIGH vì gồm
  completion/mock có sẵn; không suy ra an toàn từ diff bỏ qua file untracked
  hoặc giới hạn enumeration flow. Không commit/push/deploy remote.
- Giới hạn: Domain/LLM production chưa xác minh. Google project đã trả 403
  trước đó; thay cấu hình không chứng minh project đã được cấp quyền.

### 2026-10-09 — Gom env vào infra/env và giữ nguyên CI/CD

- Trạng thái: Đã hoàn thành theo yêu cầu điều chỉnh phạm vi của user.
- Vị trí cuối: `infra/env/ai-service.env` giữ ánh xạ deployment; mẫu runtime
  ở `infra/env/ai-service.env.example`; config local mặc định ở
  `infra/env/.env.ai-service`; bộ mock đã chuyển vào
  `infra/env/.env.ai-service.mock/`. Không có local runtime env để di chuyển;
  chỉ cập nhật đường dẫn mặc định. Giữ nguyên credential đã sinh và quyền file.
- CI/CD: Hoàn nguyên đúng các dòng đã sửa ở `ci.yml`/`release-staging.yml` và
  đường dẫn Compose root. `git diff --exit-code -- .github/workflows
  docker-compose.yml docs/infrastructure/ci-cd.md` pass. Không thay glob,
  upload script hoặc cấu trúc staging; không chạy deploy/commit/push.
- Source: Cập nhật ENV_DIR/default dotenv của Settings, output mặc định script
  mock và Compose AI/mock. Cập nhật unit tests vị trí env/CLI; giữ success,
  error/missing file, precedence, cwd khác và chống ghi đè. Không sửa hàm
  runtime xử lý AI hoặc schema database trong lượt này.
- Validation: Ruff check/format pass (77 file); **164 passed, 35 skipped**
  do chưa cấu hình PostgreSQL/Redis test. Docker build
  `utask/ai-service:env-central` pass; Compose root, AI sample và AI/mock
  config --quiet pass. Credential đã chuyển vẫn xác minh owner 200/outsider
  403 qua mock ASGI HTTP thật; không gọi LLM. Git bỏ qua config/JWT local;
  chỉ mapping `.env` khớp glob CI, sample/mock không bị upload bởi glob đó.
- Tài liệu: README/code-map/mock-data AI và environment infra cập nhật vị trí
  cuối; CI-CD doc hoàn nguyên. 42 link/anchor pass, code fence cân bằng,
  git diff --check pass. Mục lịch sử phía dưới giữ đường dẫn ở thời điểm làm.
- GitNexus: Impact Settings MEDIUM, CLI LOW; test UNKNOWN được kiểm chứng
  bằng source/Pytest. Cập nhật index và graph diff; diff tổng workspace vẫn
  gồm completion/mock có sẵn, không dùng zero/untracked làm kết luận an toàn.

### 2026-10-09 — Gom file môi trường AI vào infra/env/ai-service

- Trạng thái: Đã hoàn thành di chuyển và cập nhật tham chiếu local/CI.
- File: Chuyển `apps/ai-service/.env.example` và bộ `.env.mock/` sang
  `infra/env/ai-service/`; giữ `ai-service.env` đã được user chuyển sẵn.
  Không có `.env` runtime trong service để di chuyển; default mới trỏ tới
  `infra/env/ai-service/.env`. Giữ nguyên nội dung credential và quyền file.
- Source/config: `src/config.py` tính ENV_DIR theo vị trí source, không theo
  cwd; `dev/setup_mock.py` mặc định sinh config/JWT trong ENV_DIR/.env.mock.
  Cập nhật Compose AI/mock/root, CI path filter cho env lồng thư mục và
  staging mkdir/scp chỉ file ánh xạ không bí mật. Phạm vi infra/workflow được
  user cho phép trực tiếp trong yêu cầu di chuyển, không sửa service khác.
- Tests: Thêm `tests/test_env_location.py` kiểm tra checkout/cwd khác, đọc
  dotenv, env precedence, cấu hình sai và file thiếu; thêm unit test CLI
  mock mặc định chọn thư mục central và từ chối ghi đè. Toàn bộ **164 passed,
  35 skipped** vì không đặt DB/Redis test trong lượt này. Không suy ra kết
  quả integration từ test skip; không chạy lại migration/pipeline DB.
- Validation: Ruff check/format pass (77 file); Docker build
  `utask/ai-service:env-location` pass. Compose root, Compose riêng AI với
  sample và AI/mock với credential đã chuyển đều config --quiet pass.
  YAML và 14 script shell workflow parse pass; không chạy deployment remote.
  Container import Settings thành công khi không có dotenv checkout.
- Smoke: Uvicorn dùng env/JWT tại vị trí mới; HTTP health, quyền/context owner
  và outsider 403 pass. Process smoke đã dừng. Git tiếp tục bỏ qua env/JWT
  thật; sample và file ánh xạ là nguồn theo dõi trong repo.
- Tài liệu: Cập nhật README/code-map/mock-data AI và environment/CI-CD infra;
  43 link/anchor pass, code fence cân bằng, git diff --check pass. Không còn
  env ở apps/ai-service hoặc tham chiếu đường dẫn cũ trong tài liệu hiện hành;
  các mục lịch sử task log giữ nguyên để truy nguyên.
- GitNexus: Bound UTask đúng workspace, impact Settings MEDIUM và CLI LOW;
  test UNKNOWN được đối chiếu Pytest/source. Index và graph diff được cập
  nhật; phạm vi diff còn gồm các thay đổi completion/mock có sẵn. Không
  dùng graph zero hoặc file untracked làm bằng chứng không có tác động.
  Không commit/push.

### 2026-10-09 — Mock API quyền/context của Work và Integration

- Trạng thái: Đã hoàn thành mock local; domain/LLM production chưa xác minh.
- Phạm vi theo yêu cầu: Chỉ mock quyền/context, không mock LLM. Thêm process
  FastAPI local trong `dev/`, reuse JWT verifier/dependency, error envelope và
  REST adapter/tool pool hiện có; không sửa hàm runtime AI, service khác,
  schema DB hoặc contract API/event. Giữ các thay đổi completion có sẵn.
- Dữ liệu: Project/Task/Sprint, bốn task có trạng thái/dependency, team/
  workload/capacity, progress cố định và GitHub activity giả. Các document
  có source_version/warning mock; as_of sinh khi trả response. Fixture kiểm
  tra UUID, target type và reference/domain; provider Work/Integration và
  scope target được kiểm tra trên từng endpoint.
- File: `dev/{__init__,mock_domain,setup_mock}.py`, `dev/fixtures/domain.json`,
  `dev/requests/{backlog,task-decomposition,risk-analysis}.json`,
  `compose.mock.yaml`, `tests/test_mock_domain.py`, `pyproject.toml` (thêm
  root vào pytest pythonpath), `docs/ai-service/mock-data.md` và link/entry
  point trong README/code-map AI. Không thêm dependency.
- Credential: Sinh RSA/Fernet/password riêng, JWT owner và outsider ký thật,
  thời hạn 1–24 giờ; không lưu private key, không in secret, không ghi đè
  thư mục đã tồn tại. Config/token trong `.env.mock/` được Git/Docker bỏ qua,
  quyền directory/file 0700/0600. Image production không copy `dev/`.
- Unit tests: **32 passed**, coverage `dev/` **99%**; dòng entry point CLI
  còn lại được kiểm tra qua lần chạy module thật. Kiểm tra JWT, denied user,
  missing target/context, provider/domain sai, validation fixture/config,
  chống ghi đè và cả ba intent lấy context qua ASGI HTTP + adapter/tool pool.
- Validation: Ruff check/format toàn service pass; **197 passed, 0 skipped**
  với PostgreSQL 17/Redis 7 test riêng, database `ai_test` và Redis DB 15.
  Docker build `utask/ai-service:mock-check` và Compose config pass. Host
  không có `uv`, dùng `.venv/bin/python`/Ruff; Docker build sync dependency
  frozen thành công. Cảnh báo ADK JSON schema experimental có sẵn.
- Smoke: Compose riêng `ai-mock-verify` chạy migration/API/dispatcher/worker/
  mock/DB/broker. HTTP thật kiểm tra 13 scope context, quyền owner/outsider;
  cả ba payload có outsider 403, owner 202, GET terminal failed khi thiếu
  LLM credential và GET khác owner 404. Không gọi LLM trả phí. Stack và
  volume test do lượt này tạo đã được dọn; giữ config/token local cho user.
- GitNexus: Bound repo/worktree UTask hiện tại, cập nhật index. Adapter risk
  LOW; Depends/factory/new symbol UNKNOWN được xác minh bằng source, Compose,
  tests và HTTP smoke, không coi zero caller là an toàn. detect_changes(all)
  không partial/truncated, risk HIGH do gồm cả refactor completion có sẵn;
  graph diff không bao phủ file mới untracked. Analyzer cũng báo giới hạn
  enumeration flow, nên inventory/tests bổ sung kiểm chứng phần mock.
  Không commit/push.
- Tài liệu: Hướng dẫn Compose/local, JWT/token expiry, payload/polling,
  mock contract và giới hạn tích hợp; 37 link/anchor trong ba tài liệu đã
  kiểm tra, fence cân bằng, không có file mới rỗng, git diff --check pass.

### 2026-10-08 — Worker thông báo kết quả để API cập nhật DB

- Trạng thái: Đã hoàn thành source và kiểm thử local; production chưa xác minh.
- Quyết định: Process API của AI nhận completion và ghi trạng thái/kết quả cuối.
  Worker lưu `ai_completion` và phát PostgreSQL NOTIFY cùng transaction; API
  LISTEN, tiếp nhận qua application, kiểm tra token/schema/intent/version,
  ghi response/dead-letter và xóa inbox cùng transaction. Redis vẫn là broker;
  không thêm Kafka, HTTP callback hoặc lưu nội dung context.
- Tin cậy: Inbox phục hồi sau restart/mất tín hiệu; listener reconnect và đọc
  lại định kỳ. SKIP LOCKED cho nhiều API consumer; thông báo trùng hoặc token
  cũ không ghi đè kết quả. Success bàn giao trước deadline không bị dispatcher
  timeout khi API tạm dừng. Credential xóa khi bàn giao hoặc terminal failure.
- File: `src/application/{ports,execution,service}.py`, `src/config.py`,
  `src/infrastructure/{repositories,completions}.py`, `src/infrastructure/db/tables.py`,
  `src/main.py`, migration `0002_completion_handoff.py`, `.env.example`,
  `tests/test_completion_{unit,postgres}.py`, các test application/worker/job/
  repository/lifecycle liên quan, `AGENTS.md`, `.agent/COMPLETION_PLAN.md` và
  `docs/ai-service/{README,architecture,api,workflow,erd,code-map,tech-stack}.md`.
- Unit tests: application tiếp nhận không chạy executor; worker bàn giao
  success/failure; listener LISTEN trước read, drain, mất tín hiệu, reconnect
  khi connect/LISTEN/accept/notify lỗi, cancellation và cleanup. Protocol,
  ORM/migration và composition wiring kiểm tra bằng architecture/lifecycle/
  integration tests. Transaction, khóa hàng và NOTIFY dùng PostgreSQL thật
  vì mock không xác minh được rollback, commit hoặc tranh chấp giữa consumer.
- Validation: Ruff format/check pass; **165 passed, 0 skipped**, coverage source
  **98%**. PostgreSQL 17 và Redis 7 trong container test riêng; DB chỉ tên
  `ai_test`, không dùng dữ liệu nghiệp vụ. Migration upgrade/downgrade và ORM
  schema drift pass. Celery/Redis thật + ADK fake model → completion listener
  → API application → terminal result pass; không gọi LLM trả phí.
- Docker build `utask/ai-service:completion-local` pass. Kiểm tra 74 link nội
  bộ trong 9 tài liệu, anchor, code fence, file rỗng và tham chiếu luồng cũ
  trong tài liệu AI; `git diff --check` pass.
- GitNexus: impact trước sửa chủ yếu LOW/MEDIUM; UNKNOWN ở test/lifecycle và
  dynamic repository dispatch được đối chiếu source/config/Pytest. Lập lại
  index; detect-changes(all) nhận diện 83 symbol, 9 flow, risk HIGH, bao gồm
  README root đã thay đổi sẵn. Graph diff không thay thế inventory/test cho
  file mới untracked; không coi zero là không ảnh hưởng. Không commit/push.
- Vận hành: Alembic upgrade head tới `0002` trước restart API/worker. Listener
  cần connection trực tiếp/session pooling; chưa xác minh production và
  tích hợp Identity/Work/Integration/LLM. Hợp đồng POST/GET v1 được giữ nguyên,
  client vẫn GET polling. Chính sách mới nằm trong architecture AI; ADR-002
  là quyết định ban đầu về worker ghi terminal trực tiếp.

### 2026-10-08 — Chia commit theo từng phần AI Service

- Trạng thái: Đã hoàn thành.
- Phạm vi: Chia refactor thành năm commit theo định dạng
  `<task>(<feature>): message`: dependencies, models/contract, runtime kèm
  kiểm thử, Docker/Compose và tài liệu. Giữ API/application/persistence/auth/
  ADK cùng commit runtime vì thay hợp đồng phụ thuộc trực tiếp; không tạo
  commit trung gian lỗi import. Không thay đổi source khi chia commit.
- Kiểm tra: Snapshot staged của hai commit đầu lần lượt **66 passed** và
  **72 passed**; snapshot runtime **141 passed, 0 skipped** với PostgreSQL/
  Redis test riêng. Snapshot deployment pass `docker compose config --quiet`
  và Docker build. Ruff check/format pass trên source cuối cùng.
- GitNexus: Cập nhật index sau mỗi commit và chạy `detect_changes(all)` cùng
  `detect_changes(staged)` trước commit; không partial/truncated. Runtime
  ảnh hưởng 39 flow, risk critical, đã đối chiếu với integration tests.
  Dependencies/Compose không có symbol code để graph mô hình hóa; kiểm tra
  manifest/lock/config/build bổ sung, không dùng zero symbol để kết luận
  không có tác động. Tài liệu được kiểm tra link và whitespace trước commit.
- Kết quả: Commit local trên `feat/ai-service`; không push remote.

### 2026-10-08 — Refactor AI Service theo pipeline ADR-002

- Trạng thái: Đã hoàn thành phạm vi source và stack local; integration
  domain/LLM production chưa xác minh.
- Mục tiêu: Thay luồng gọi provider trong HTTP và repository in-memory bằng
  API → PostgreSQL → dispatcher → Redis/Celery → ADK, API đọc persistence
  để trả 200/202 và polling. Hoàn thiện bộ thay đổi pipeline có sẵn trong
  workspace, không reset các thay đổi trước đó.
- File đã thay đổi: `src/{api,application,workflow,context,infrastructure,
  jobs,models}/`, `src/{main,config,errors}.py`, `migrations/`, `alembic.ini`,
  `pyproject.toml`, `uv.lock`, `Dockerfile`, `.dockerignore`, `.env.example`,
  `compose.yaml`, `tests/`, `AGENTS.md`, `.agent/PIPELINE_PLAN.md` và
  `docs/ai-service/{README,api,workflow,architecture,code-map,erd,tech-stack}.md`.
  Thay đổi YAML contract có sẵn trước lượt làm việc này được giữ nguyên;
  không sửa service, gateway hoặc hạ tầng root.
- Boundary: Application có executor/repository/auth/budget protocols; không
  import SDK/I/O. Prompt và schema theo intent thuộc workflow, adapter chỉ
  lắp ghép provider. Agent tự chọn tool; workflow kiểm tra context thiết yếu
  cho từng intent trước proposal. Worker kiểm tra result đúng request,
  intent và version. AI không apply thay đổi hoặc đọc DB service khác.
- Persistence/job: Transaction request + delivery, unique user/key,
  idempotency đồng thời, delivery lease/redelivery/backoff, claim/fencing,
  budget/deadline bền vững, dead-letter và xóa credential terminal. Worker
  xác minh lại JWT và quyền trước khi chạy; task chỉ chứa request UUID.
- Kiểm thử/kiểm tra: `uv sync --all-groups --locked`, Ruff format/check và
  Pytest đều pass: **141 passed, 0 skipped**, coverage source **98%**.
  Dùng PostgreSQL 17 và Redis 7 test riêng; ADK Runner thật với model fake.
  Migration upgrade/downgrade và ORM schema drift, enqueue/claim đồng thời,
  Celery/Redis thật và các nhánh lỗi/biên đều pass. Cảnh báo duy nhất là
  ADK đánh dấu JSON schema tool declaration experimental.
- Unit test: Application/worker có doubles không cần DB, kiểm tra ownership,
  failed replay, queued/running, wrong request/intent/version/result, budget,
  auth/quyền. Domain tools/prompt/ADK có success và failure theo ba intent;
  lifecycle kiểm tra cleanup cả khi app/client lỗi. Protocol, re-export và
  composition wiring được kiểm tra bằng architecture/API/integration tests,
  không viết test mock từng khai báo framework.
- Build/smoke: Docker image `utask/ai-service:local` build pass. Compose local
  khởi động migration/API/dispatcher/worker/DB/broker, API healthy. HTTP qua
  container thật kiểm tra JWT, POST 202, GET terminal failed khi không có LLM
  credential, replay 502, conflict 409 và missing 404. DB giữ đúng một request,
  một model attempt, một dead-letter, không delivery hoặc credential còn lại.
  Đường thành công dùng model fake đã kiểm tra qua ADK/Celery/PostgreSQL thật;
  không gọi LLM trả phí.
- GitNexus: Lập lại index; impact báo LOW/MEDIUM cho phần lớn symbol,
  **CRITICAL** cho `_fetch` dùng chung năm tool, đã cảnh báo và kiểm thử các
  đường gọi. UNKNOWN/dynamic framework calls được đối chiếu source/test.
  `detect_changes(all)` nhận diện 243 symbol và 37 flow, risk **critical**,
  không partial/truncated; phạm vi lớn phù hợp thay toàn bộ pipeline.
  `check --cycles --json` trả enumeration complete, 0 vòng import.
  Graph diff không bao phủ file untracked; inventory, architecture tests và
  integration/build bổ sung kiểm chứng cho file mới. Không coi zero caller
  hoặc diff thiếu file mới là bằng chứng không có tác động.
- Tài liệu: Kiểm tra 64 link nội bộ trong 14 file, không link hỏng hoặc file
  rỗng ngoài package initializer có chủ ý. Không còn tham chiếu implementation
  cũ trong source/tài liệu chuẩn; `git diff --check` pass.
- Giới hạn: Identity issuer/key và hợp đồng REST quyền/context của Work/
  Integration cần công bố/cấu hình. Adapter dùng schema nội bộ, không tuyên
  bố service nguồn đã cung cấp endpoint đó. Gateway/Compose root, LLM quality,
  quota, secret rotation và retention production chưa xác minh. Kafka/
  specialist/SSE chưa có use case/contract runtime và không thêm vào MVP.

### 2026-10-07 — Đặt source trực tiếp trong src

- Trạng thái: Đã hoàn thành
- Mục tiêu: Theo yêu cầu người dùng, bỏ package bao ngoài và đặt các module,
  layer trực tiếp trong `src/`.
- File đã thay đổi: di chuyển toàn bộ source thành `src/{main,config,errors}.py`
  và `src/{api,application,workflow,infrastructure,models}/`; cập nhật import
  giữa layer và trong `tests/`. Cập nhật `Dockerfile`, architecture test,
  `.agent/STRUCTURE_PLAN.md`, `docs/ai-service/{README,architecture,code-map}.md`.
- Entry point: `uv run uvicorn main:app --app-dir src --reload`; Docker CMD
  chạy `main:app --app-dir src`. Pytest tiếp tục dùng `pythonpath = ["src"]`.
- Kiểm thử/kiểm tra: locked dependency sync pass; Ruff format/check pass;
  Pytest **66 passed**. Giữ bộ 60 ca cũ, thêm 6 ca cho import sai layer và
  source layer thiếu. API tests kiểm tra wiring/import mới; schema OpenAPI,
  request/response và thân tất cả hàm xử lý giống snapshot trước di chuyển.
- Build: `docker build --tag utask/ai-service:flat-src .` pass. Container chạy
  bằng CMD mặc định mới pass healthcheck, auth, provider lỗi, trace ID, GET,
  replay, conflict, ownership và request validation.
- Phân tích tác động: GitNexus impact trước sửa báo LOW/MEDIUM. Các file
  UNKNOWN (app entry point, test, initializer) được đối chiếu import, cấu hình
  Uvicorn và Pytest collection; không coi zero callers là an toàn. Source
  vẫn untracked nên graph diff không thay thế snapshot và kiểm thử.
- Kiểm tra cuối: index đã lập lại; GitNexus `check` hoàn chỉnh, 0 vòng import.
  `detect_changes(scope=all)` trả LOW, không partial/truncated, chỉ bao phủ
  diff tracked. 41 link nội bộ trong 13 file đều đúng; không còn import/đường
  dẫn source cũ hoặc file rỗng; `git diff --check` pass.
- Giới hạn hiện trạng: không thay đổi contract/API hay thêm runtime AI.
  Tích hợp qua gateway và provider/context/worker production chưa xác minh.

### 2026-10-07 — Refactor cấu trúc theo layer

- Trạng thái: Đã hoàn thành
- Mục tiêu: Tách application/workflow khỏi adapter, để app factory lắp ghép
  implementation cụ thể; giữ hành vi bootstrap và contract hiện tại.
- File đã thay đổi: chuyển module phẳng sang `application/{service,ports,
  responses}.py`, `workflow/{bounded,ports}.py`, `infrastructure/{providers,
  repositories}.py`; cập nhật `main.py` và import test. Giữ public exports của
  application/workflow/models. Thêm `tests/test_{architecture,repository,
  response_builders,application_helpers}.py`, `.agent/STRUCTURE_PLAN.md`; cập
  nhật `docs/ai-service/{code-map,architecture}.md`.
- Kiểm thử/kiểm tra: locked dependency sync pass; Ruff format/check pass;
  Pytest **60 passed** (39 ca cũ và 21 ca mới). OpenAPI, request schema và
  response schema giống hệt snapshot trước refactor. So sánh AST xác nhận
  thân các hàm hiện có không đổi; annotation workflow của application chuyển
  sang protocol và thêm khai báo `RequestWorkflow.run`.
- Build: `docker build --tag utask/ai-service:structure .` pass. Container
  smoke pass healthcheck, auth thiếu identity, provider mặc định, trace ID,
  GET trạng thái, replay, conflict, ownership và request validation.
- Tài liệu: kiểm tra 41 link nội bộ trong 13 file, không có link hỏng, tham
  chiếu module cũ hoặc file source/test/tài liệu rỗng; `git diff --check` pass.
- Phạm vi test: unit test application/workflow và các helper kiểm tra đường
  thành công, lỗi và biên; repository kiểm tra lookup thiếu, user/key scope,
  cập nhật record và cách ly instance. AST test giữ hướng import giữa layer.
  App factory/dependency/HTTP registration là wiring, kiểm tra qua API test
  và container smoke; protocol/re-export không có logic độc lập.
- GitNexus: impact trước sửa báo LOW; lập lại index thành công. `check` trả
  enumeration complete, 0 vòng import. `detect_changes(scope=all)` trả LOW,
  không partial/truncated nhưng chỉ nhận diện diff tracked (tài liệu); source
  vẫn untracked nên không dùng zero affected processes để kết luận source
  không ảnh hưởng. Snapshot, schema, AST và test kiểm chứng phần refactor.
- Giới hạn hiện trạng: provider thật, ADK, Celery, context adapter, Kafka và
  persistence production chưa triển khai. Auth/prefix gateway vẫn cần task
  riêng; không thay đổi các phần này bằng refactor cấu trúc.

### 2026-10-05 — Chuẩn hóa source bootstrap để dễ đọc

- Trạng thái: Đã hoàn thành
- Mục tiêu: Tách trách nhiệm HTTP và schema; làm rõ luồng application mà
  không đổi contract hoặc hành vi bootstrap.
- File đã thay đổi: `src/utask_ai_service/api/**`, `models/**`, `main.py`,
  `application.py`, `workflow.py`, `tests/**`, `.gitignore`, `README.md`,
  `AGENTS.md`, `.agent/READABILITY_PLAN.md`; cập nhật hướng dẫn chạy và code map
  trong `docs/ai-service/`.
- Kiểm thử/kiểm tra: `uv sync --all-groups --locked`, Ruff format/check và
  Pytest (39 passed). Fingerprint OpenAPI, request schema và response schema
  giống hệt trước refactor. Docker build `utask/ai-service:readability` pass;
  container smoke pass healthcheck, lỗi provider, trace ID, GET trạng thái,
  replay, conflict và ownership. Kiểm tra 15 link nội bộ trong 11 file tài liệu,
  không có link hỏng hoặc file rỗng; `git diff --check` pass.
- Phạm vi test: Unit test application/workflow/schema kiểm tra thành công và
  lỗi/biên. App factory, dependency và đăng ký HTTP handler là wiring, được
  kiểm tra qua API test và container smoke thay vì mock chi tiết framework.
- Phân tích tác động: GitNexus impact trước sửa báo LOW/MEDIUM; fixture/test
  UNKNOWN được đối chiếu source. Đã lập lại index và chạy `detect_changes`.
  Diff chỉ nhận diện tài liệu tracked, không bao phủ source untracked; không
  dùng kết quả zero affected flows để khẳng định source không có tác động.
- Ghi chú hoặc blocker: Không bổ sung provider thật, auth gateway, queue,
  Kafka hoặc DB. Chưa xác minh chạy qua gateway; khác biệt rewrite prefix và
  các phần contract chưa triển khai được ghi rõ trong code map.

### 2026-10-05 — Khởi tạo AI Service bootstrap

- Trạng thái: Đã hoàn thành
- Mục tiêu: Tạo service Python chạy được với healthcheck, boundary API phase 1,
  application/workflow/provider seam và repository in-memory phục vụ phát triển.
- File đã thay đổi: `pyproject.toml`, `.python-version`, `Dockerfile`,
  `.dockerignore`, `src/utask_ai_service/**`, `tests/**`.
- Kiểm thử/kiểm tra: `uv sync --all-groups --locked`, `uv run ruff format
  --check .`, `uv run ruff check .`, `uv run pytest` (8 passed), `docker build
  --tag utask/ai-service:local .` và container `GET /healthz` đều pass.
- Ghi chú hoặc blocker: Provider thật, ADK Workflow, Kafka consumer, context
  projection và PostgreSQL persistence chưa triển khai. Provider mặc định fail
  closed với `PROVIDER_UNAVAILABLE`; repository hiện chỉ lưu trong memory.

### 2026-10-09 — Chuyển ADK sang custom provider qua LiteLLM

- Trạng thái: Đã hoàn thành phần cấu hình và adapter; chưa xác minh endpoint/key
  nhà cung cấp cụ thể vì chưa có giá trị cấu hình.
- Mục tiêu: Cho ADK gọi endpoint tùy chọn tương thích OpenAI qua LiteLLM, giữ
  nguyên API request, mock context, workflow, budget và completion.
- Thay đổi: `AI_LLM_PROVIDER=litellm`, `AI_MODEL=openai/<model-id>` và
  `AI_LLM_API_BASE` ở `infra/env/ai-service.env`; `AI_LLM_API_KEY` ở `.env`
  root. Endpoint production yêu cầu HTTPS; HTTP chỉ chấp nhận loopback trong
  development/test. Thời hạn lấy từ deadline request và không retry.
- File: `src/config.py`, `src/infrastructure/providers.py`, `pyproject.toml`,
  `uv.lock`, test provider/workflow/config, `compose.yaml`, root `docker-compose.yml`,
  `scripts/setup_mock.py`, `.env.example`, docs AI Service và cấu hình env.
- Kiểm tra: uv lock/sync pass; Ruff check/format pass; full suite
  **180 passed, 38 skipped**; root và AI Compose config pass; Docker build và
  image smoke `LiteLlm` pass; `git diff --check` pass.
- GitNexus: Re-index source mới và chạy `detect_changes` đầy đủ; risk MEDIUM,
  ba execution flows `Execute → Metadata`, `Execute → Tools`, `Execute → Failure`
  được đánh dấu do thay đổi runtime; diff nhận diện đủ 18 file, không bị partial.
- Tài liệu: Kiểm tra 8 file docs/ai-service, không có link nội bộ hỏng.
- Giới hạn: Chưa có model ID, base URL hoặc API key nhà cung cấp để chạy inference.
  Yêu cầu cũ Gemini Developer API được thay bằng custom OpenAI-compatible provider.

### 2026-10-09 — Cấu hình local CLIProxyAPI làm custom provider

- Trạng thái: AI Service đã cấu hình và stack local healthy; inference chờ
  người dùng thay api-keys mẫu trong CLIProxyAPI Management.
- Cấu hình: `AI_MODEL=gemini-3.8-flash-high`; endpoint host được ánh xạ thành
  `http://host.docker.internal:8317/v1` cho container Linux. LiteLLM tự thêm
  prefix `openai/`. Tạo `AI_LLM_API_KEY` ngẫu nhiên trong root `.env` mode 0600;
  giữ các secret hiện có.
- Compose: Thêm host-gateway mapping cho AI Service ở local và root Compose;
  áp dụng bằng build/recreate `ai-mock` API/worker/dispatcher/migrate. Database
  và broker giữ nguyên, API healthcheck pass.
- Kiểm tra: **182 passed, 38 skipped**; Compose config, Ruff và Docker build
  pass. Từ container truy cập được host port 8317, nhưng `/v1/models` trả 403
  `unsafe_example_api_key`, CLIProxyAPI thông báo `api-keys` còn giá trị mẫu.
- GitNexus: impact `build_litellm_model` LOW trước sửa; re-index và
  `detect_changes` sau sửa báo MEDIUM, ba luồng Execute bị ảnh hưởng như dự kiến.
- Việc còn lại: Trong `http://127.0.0.1:8317/management.html?safe-mode=configure`,
  thay key mẫu bằng giá trị `AI_LLM_API_KEY` trong root `.env`; sau đó kiểm tra
  `/v1/models` và gửi request AI. Không ghi giá trị key vào log.

## Đang thực hiện

Chưa có.

## Sẽ làm

- Nghiệm thu chat với phiên Identity, REST Work và LLM thật; test mock không
  thay nghiệm thu mạng liên service, gateway hoặc staging.
- Chốt và triển khai Work apply plan/version/digest nguyên tử cùng biên nhận.
- Nối chatbox Web và xác nhận kế hoạch sau khi contract Work được chốt.
- Kiểm tra quota, concurrency, timeout, TTL RAM và dọn kế hoạch trên môi
  trường vận hành; không suy từ worker/retention request cũ đã gỡ.
- Nếu cần queue bền vững hoặc projection Kafka cho chat, chốt use case và
  contract riêng trước khi triển khai.

## Mẫu mục log

```text
### YYYY-MM-DD — Tên task

- Trạng thái: Đã hoàn thành | Đang thực hiện | Sẽ làm
- Mục tiêu:
- File đã thay đổi:
- Kiểm thử/kiểm tra:
- Ghi chú hoặc blocker:
```
