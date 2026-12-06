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
plan có cấu trúc nằm trong PostgreSQL AI. Việc bỏ pipeline cũ không xóa lịch
sử Alembic hoặc bản ghi đã có.

## Cấu hình

| Nơi đặt | Giá trị |
| --- | --- |
| `.env` root và `infra/env/ai-service.env` | `AI_DATABASE_URL`, model/LLM endpoint/key, issuer/audience JWT, `AI_IDENTITY_SERVICE_KEY`, `AI_WORK_SERVICE_KEY`, `MOCK_TEST` và cấu hình log. |
| `src/config.py` | URL nội bộ Identity/Work, timeout, giới hạn context/model/history, TTL lượt và plan. |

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
  `sprint`, `comments`, `permissions`.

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

Adapter giới hạn timeout, response 65.536 byte, schema và độ mới context; từ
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

Ánh xạ công khai hiện có được giữ: `CONTEXT_UNAVAILABLE`/`CONTEXT_STALE` thành
`PROVIDER_UNAVAILABLE` (`502`), `AUTH_UNAVAILABLE` thành `INTERNAL_ERROR`
(`500`), kèm nguyên nhân trong `details.reason`. `CONTEXT_TOO_LARGE` không bị
đổi mã; lỗi trong khi chạy lượt được ghi vào `turn.error`, còn lỗi trước khi
tạo lượt trả qua envelope HTTP. Xem [vòng đời chat](request-lifecycle.md).
