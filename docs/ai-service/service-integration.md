# Kết nối của AI Service với các service khác

AI nhận yêu cầu qua API chat. Lượt chạy trong process API, lấy context Work qua
REST và lưu plan cấu trúc trong PostgreSQL AI. **Runtime AI↔Identity/Work, LLM
và staging Chưa xác minh.** AI không gọi GitHub hoặc đọc database service khác.

```text
Client → AI chat API → Chat application → ADK executor / domain tools
                         ├── REST → Identity: JWT/JWKS và trạng thái phiên
                         ├── REST → Work: authorize Project và context
                         └── PostgreSQL AI: plan cấu trúc

Work → AI internal REST: xác minh plan/version/digest (không apply)
```

Không có API phân tích request v1, Celery worker, dispatcher, Redis broker
hoặc completion listener trong luồng hiện hành. Lượt chat tạm nằm trong RAM;
plan có cấu trúc và outbox cảnh báo dead-letter (`ai_notification_outbox`) nằm
trong PostgreSQL AI. Khi `NOTIFICATION_REQUESTS_ENABLED=true`, publisher nền trong
process API phát `notification.deadletter.reported` lên Kafka khi không kết nối
được với AI provider (`PROVIDER_UNAVAILABLE`). Việc bỏ pipeline cũ không xóa lịch
sử Alembic hoặc bản ghi đã có.

## Cấu hình

| Nơi đặt | Giá trị |
| --- | --- |
| `.env` root và `infra/env/ai-service.env` | `AI_DATABASE_URL`, model/LLM endpoint/key, issuer/audience JWT, `AI_IDENTITY_SERVICE_KEY`, `AI_WORK_SERVICE_KEY`, `MOCK_TEST`, cấu hình log, các biến hạn mức/quota chat (`AI_WORKFLOW_TIMEOUT_SECONDS`, `AI_CHAT_INPUT_TTL_SECONDS`, `AI_REQUESTS_PER_MINUTE`, `AI_MAX_ACTIVE_REQUESTS_PER_USER`, `AI_MAX_MODEL_CALLS`, `AI_MAX_CONTEXT_TOOL_CALLS`, `AI_MAX_OUTPUT_TOKENS`, `AI_MAX_REVISIONS`, `AI_MAX_CONTEXT_BYTES`, `AI_CHAT_MAX_HISTORY_MESSAGES`, `AI_CHAT_MAX_HISTORY_CHARACTERS`, `AI_CHAT_VALIDATION_MAX_CONTEXT_CALLS`) và bộ biến Kafka/rollout dead-letter (`KAFKA_*`, `NOTIFICATION_REQUESTS_ENABLED`, `NOTIFICATION_REQUESTS_TOPIC`). |
| `src/config.py` | URL nội bộ Identity/Work, fallback mặc định của quota khi chạy không qua Compose, `llm_max_retries` (mặc định `2`, giới hạn `0..3`), `http_timeout_seconds`, `context_max_age_seconds`, TTL lượt/plan và thông số batch/retention cho outbox dead-letter. |

AI→Work REST luôn gửi Bearer actor và `X-Service-Key: AI_WORK_SERVICE_KEY`;
không có chế độ tắt service key. Khóa phải hợp lệ tối thiểu 32 ký tự ASCII.
`MOCK_TEST=true` chỉ hợp lệ trong development/test và dùng fixture mà không
gọi REST Work. `MOCK_TEST=false` chọn REST adapter; lỗi REST không fallback
sang fixture. Chat routes luôn được khởi tạo, không có cờ bật chat.

AI cần PostgreSQL cho plan. Redis không thuộc luồng chat. Không xóa volume,
Alembic migration hoặc bảng cũ trong khi gỡ worker/request v1; dữ liệu cũ
được giữ nguyên.

## API chat

Contract công khai hiện hành là [AI Chat v1](../../contracts/api/ai-chat-v1.yaml).
Các route chính:

- `POST /api/ai/v1/chat/turns`: gửi message/history và Project; Bearer cùng
  `Idempotency-Key` bắt buộc.
- `GET /api/ai/v1/chat/turns/{turn_id}`, `GET .../events` và
  `POST .../cancel`: đọc trạng thái, stream SSE và hủy lượt tạm.
- `GET /api/ai/v1/chat/plans/{plan_id}` và
  `POST .../revisions`: đọc/sửa plan bất biến.
- `POST /api/ai/v1/internal/chat/plans/{plan_id}/verify`: Work gọi trong mạng
  nội bộ bằng Bearer actor và `AI_WORK_SERVICE_KEY`; xác minh plan, không duyệt
  hoặc apply.

Gateway chặn `/api/ai/v1/internal`; verify chỉ dùng mạng nội bộ.

## Identity

AI lấy JWKS từ `Settings.identity_base_url` cộng `/.well-known/jwks.json` để
xác minh RS256, issuer và audience; sau đó gọi
`POST /api/v1/internal/auth/session-status` bằng Bearer actor và
`AI_IDENTITY_SERVICE_KEY`. Phiên bị thu hồi hoặc lỗi xác minh không được bỏ
qua. Cấu hình staging thực tế **Chưa xác minh**.

## Work

AI gọi endpoint nội bộ trong [Work AI context contract](../../contracts/api/work-ai-context-v1.yaml):

- `POST /api/v1/internal/ai/targets/project/{project_id}/authorize` với
  `action: ai.analyze`, `intent: chat_context`.
- `GET /api/v1/internal/ai/targets/project/{project_id}/contexts/{domain}` để
  đọc chín domain `project`, `tasks`, `task`, `team`, `progress`, `sprints`,
  `sprint`, `comments`, `permissions`. Trong đó `tasks` hỗ trợ query
  `include_details=false` (tool `search_tasks` mặc định gọn để giảm dung lượng
  trang, chỉ đọc `description`/`acceptance_criteria`/`dependencies` khi cần) và
  `team` bổ sung bộ đếm tiến độ task theo từng thành viên (`assigned_task_count`,
  `completed_task_count`, `in_progress_task_count`, `unstarted_task_count`,
  `blocked_task_count`, `overdue_task_count`).

Mọi lần gọi cần Bearer actor cùng service key. Work xác minh Project và quyền
trên mỗi lần đọc; AI không gửi actor ID để Work tin cậy, không tự mở rộng
Project scope và không đọc `core_db`.

Work gọi API verify plan của AI trước khi áp dụng kế hoạch; verify không phải
biên nhận và không chứng minh thay đổi đã được ghi. Hiện trạng triển khai và
giới hạn nghiệm thu được ghi tại [checkpoint](checkpoint.md).

## Integration và GitHub

Chat REST hiện không có domain/tool GitHub hoặc adapter Integration. Dữ liệu
GitHub mẫu chỉ dùng trong mock development/test khi `AI_GITHUB_CONTEXT_ENABLED`
và `MOCK_TEST=true`. AI không gọi Integration trong luồng chat thật;
Integration vẫn là service duy nhất gọi GitHub API.

## Lỗi và dữ liệu

Adapter giới hạn timeout, response theo `max_context_bytes`, schema và độ mới context; từ
chối target, dữ liệu sai/cũ hoặc lỗi REST theo contract. Không ghi Bearer,
service key, raw context hay transcript vào log. AI chỉ lưu plan cấu trúc có
owner, Project, actions, version/digest và TTL; nguồn dữ liệu nghiệp vụ vẫn là
Work.

Tool pool từ chối context có trạng thái `missing` hoặc `unavailable` với
`CONTEXT_UNAVAILABLE`; trạng thái `stale` vẫn bị từ chối riêng. Khi Work trả
HTTP `422`, transport chỉ đọc tối đa `min(max_context_bytes, 16.384)` byte để
nhận diện `error.code == CONTEXT_TOO_LARGE`. Trường hợp này giữ mã và HTTP
`422`, không thử lại tự động, kèm thông báo tiếng Việt cố định hướng dẫn thu
gọn phạm vi hoặc giảm số mục mỗi trang. Không dùng thông báo thô của Work.
Body rỗng, sai cấu trúc, vượt giới hạn hoặc không đọc được vẫn trả
`CONTEXT_UNAVAILABLE` với `retryable=false`.

Transport phân biệt lỗi theo hợp đồng Work: `401` là Bearer actor không hợp
lệ → `AUTHENTICATION_REQUIRED`/401; `403` là caller nội bộ không hợp lệ →
`CONTEXT_UNAVAILABLE`/503, `retryable=false`; `404` →
`TARGET_ACCESS_DENIED`/403 để không tiết lộ sự tồn tại của tài nguyên.
Timeout/lỗi kết nối và Work `429`/`503` cho phép thử lại; trạng thái không
được nhận diện không tự suy ra khả năng thử lại. Body thành công vượt giới
hạn dung lượng trả `CONTEXT_TOO_LARGE`/422; JSON/schema sai trả
`CONTEXT_INVALID`/502. Không gộp lỗi dung lượng vào lỗi cấu trúc dữ liệu.

Endpoint xác minh kế hoạch trả `SERVICE_AUTHENTICATION_FAILED`/403 nếu khóa
caller sai hoặc thiếu. Core chuyển mã này thành `AI_DEPENDENCY_UNAVAILABLE`/503,
`retryable=false`; không yêu cầu người dùng đăng nhập lại vì lỗi kết nối nội bộ.
Khi cập nhật các thành phần đang chạy, triển khai Core hỗ trợ mã mới trước,
sau đó AI rồi Web; đây là thứ tự tương thích, không phải bằng chứng đã nghiệm
thu liên service.

Mã lỗi công khai giữ đúng nguyên nhân. Quy tắc sau thay thế việc gộp lỗi
context vào `PROVIDER_UNAVAILABLE`/`INTERNAL_ERROR` và lỗi ngân sách vào
`RATE_LIMITED`; `details.reason` vẫn giữ mã nguyên nhân để tương thích với
caller cũ, bao gồm bước xác minh kế hoạch của Core.

| Mã lỗi | HTTP khi lỗi phát sinh trực tiếp | Ý nghĩa |
| --- | --- | --- |
| `BUDGET_EXCEEDED` | 422 | Một lượt vượt ngân sách gọi mô hình, đọc dữ liệu, dung lượng hoặc nội dung đầu ra; cần thu gọn hoặc chia nhỏ yêu cầu. `retryable=false`. |
| `CONTEXT_STALE` | 409 | Dữ liệu đã cũ; cần đọc lại trước khi tiếp tục. |
| `CONTEXT_UNAVAILABLE` | 503 | Chưa lấy được dữ liệu cần thiết; giữ khả năng thử lại do nơi phát sinh lỗi xác định. |
| `CONTEXT_INVALID` | 502 | Dữ liệu nguồn nhận được chưa hợp lệ để xử lý. |
| `AUTH_UNAVAILABLE` | 503 | Chưa kiểm chứng được phiên; không đồng nghĩa phiên đã hết hạn và không yêu cầu đăng nhập lại bằng HTTP 401. |
| `PROVIDER_UNAVAILABLE` | 502 | Nhà cung cấp mô hình chưa trả được phản hồi hợp lệ. |
| `RATE_LIMITED` | 429 | Giới hạn tiếp nhận yêu cầu theo tần suất hoặc số lượt đang chạy; `retryable=true`. |

`RATE_LIMITED` có `details.reason=REQUEST_RATE_LIMIT` khi gửi quá nhanh, kèm
`Retry-After` từ thời gian chờ đã xác định. Nếu có quá nhiều lượt đang chạy,
`details.reason=ACTIVE_REQUEST_LIMIT` và thông báo hướng dẫn chờ hoàn tất hoặc
hủy một lượt; không tự hứa thời điểm có thể gửi lại bằng `Retry-After`.

`CONTEXT_TOO_LARGE` tiếp tục giữ mã và HTTP 422. Lỗi trong khi chạy lượt được
ghi vào `turn.error` với `code`, `message`, `status_code`, `details`,
`retryable`, `request_id` để GET/SSE đọc; sự kiện SSE `error` dùng cùng các
trường trong object phẳng. HTTP error giữ năm trường hiện có, không thêm
`status_code` vào body;
HTTP 200 khi đọc một lượt thất bại không phải HTTP status của nguyên nhân lỗi.
Lỗi trước khi tạo lượt trả qua envelope HTTP. Xem [vòng đời chat](request-lifecycle.md).
