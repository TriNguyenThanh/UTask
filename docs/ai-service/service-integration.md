# Kết nối của AI Service với các service khác

## Sơ đồ giao tiếp

```text
Client ── REST ──> AI Service
                     ├── REST ──> Identity: JWKS, trạng thái phiên
                     ├── REST ──> Work: kiểm tra quyền, Project/Task/team/progress context
                     └── REST ──> Integration: GitHub activity context

AI Service ── Redis/Celery ──> worker thuộc AI Service
```

Các request cần phản hồi trong cùng luồng phân tích dùng REST. Redis/Celery
chuyển job nội bộ giữa các process AI, không phải giao tiếp liên service.
Kafka dành cho sự kiện bất đồng bộ; không dùng Kafka request-response để hỏi
quyền hoặc lấy context.

## Client và AI API

Client gửi access token và request tới `POST /api/ai/v1/requests`, kèm
`Idempotency-Key`. Request đang xử lý trả `202 Accepted` và URL trạng thái;
request hoàn tất trong thời gian chờ của POST trả `200 OK`. Client đọc trạng
thái và kết quả qua `GET /api/ai/v1/requests/{request_id}`.

Schema đầy đủ, intent, lỗi và response được quy định trong
[API contract](../../contracts/api/ai-service-v1.yaml). Gateway chỉ định tuyến
request; AI vẫn chịu trách nhiệm xác minh danh tính, quyền sở hữu và quyền truy
cập tài nguyên.

## Identity

AI đọc JWKS tại `/.well-known/jwks.json` của Identity để xác minh chữ ký RS256,
issuer, audience và các claim bắt buộc của access token. Sau đó AI gọi
`POST /api/v1/internal/auth/session-status` với Bearer token của user và
`X-Service-Key` riêng của caller `ai` để kiểm tra phiên còn hoạt động.

AI thực hiện xác thực này khi nhận request và xác minh lại token trong worker.
Token hết hạn, phiên bị thu hồi hoặc lỗi phụ thuộc không được bỏ qua để tiếp
tục xử lý.

Trong Compose, base URL mặc định là `http://identity-service:8000`; cấu hình
dùng `AI_IDENTITY_BASE_URL` và `AI_IDENTITY_SERVICE_KEY`. Issuer/audience phải
khớp Identity qua `AI_JWT_ISSUER` và `AI_JWT_AUDIENCE`.

## Work

AI dùng hai endpoint nội bộ trong [Work AI context contract](../../contracts/api/work-ai-context-v1.yaml):

- `POST /api/v1/internal/ai/targets/{target_type}/{target_id}/authorize`
  với `action: ai.analyze` và intent của request.
- `GET /api/v1/internal/ai/targets/{target_type}/{target_id}/contexts/{domain}`
  để lấy context `project`, `task`, `team` hoặc `progress`.

Request gửi Bearer actor để Work kiểm tra quyền người dùng và service key của
caller `ai`. Contract Work yêu cầu cả hai header; cấu hình AI phải bật gửi
`AI_WORK_SERVICE_KEY` bằng `AI_WORK_SERVICE_AUTH_ENABLED=true`.

AI kiểm tra quyền trước khi nhận job. Worker kiểm tra lại quyền trong lúc thực
thi; Work cũng tự kiểm quyền trên từng lần đọc context. AI không gửi `actor_id`
để Work tin cậy và không kết nối trực tiếp tới database Work.

URL mặc định dùng DNS nội bộ `work-service:8000`. Có thể ghi đè các map bằng
`AI_AUTHORIZATION_URLS` và `AI_CONTEXT_URLS`. Cấu hình caller dùng
`AI_WORK_SERVICE_AUTH_ENABLED=true` và `AI_WORK_SERVICE_KEY`; key này phải
khớp caller `ai` phía Work.

## Integration và GitHub

Khi phân tích rủi ro Project cần GitHub activity, AI gọi
`GET /api/v1/internal/projects/{project_id}/github/context` của Integration,
gửi Bearer actor và key riêng AI→Integration. Endpoint và response nằm trong
[Integration API contract](../../contracts/api/integration-service-v1.yaml).

Integration kiểm tra trạng thái liên kết/consent, xin Work xác minh quyền
`github.read` bằng credential Integration→Work, rồi gọi GitHub API. AI không
gọi GitHub trực tiếp và không gọi Work lần thứ hai để authorize nhánh
GitHub; Integration là bên chịu trách nhiệm cho boundary đó.

GitHub context chỉ được cấp cho phân tích rủi ro Project khi request yêu cầu
loại context này. Lỗi quyền hoặc context không hợp lệ làm request thất bại; AI
không thay dữ liệu thật bằng fixture trong luồng tích hợp.

Để dùng kết nối này, bật `AI_GITHUB_CONTEXT_ENABLED`, cấu hình
`AI_INTEGRATION_SERVICE_KEY` và thêm URL
`project:github_activity` vào `AI_CONTEXT_URLS`. Khi ghi đè map này, cần giữ
các mapping Work mặc định nếu request vẫn dùng authorize hoặc context từ Work;
giá trị ghi đè thay toàn bộ map, không gộp với mặc định. URL mặc định của
Integration không được tạo tự động trong Settings; nó phải trỏ tới đúng endpoint
nội bộ trong contract.

## Dữ liệu và lỗi giao tiếp

Mỗi service là nguồn chuẩn cho dữ liệu của mình. AI chỉ giữ request, kết quả
proposal và metadata cần cho lần phân tích; context được lọc theo schema, không
được dùng làm bằng chứng cấp quyền.

Adapter giới hạn timeout và kích thước response, không theo redirect, kiểm tra
domain/schema và freshness của context. Từ chối quyền, context thiếu/sai/cũ,
hoặc lỗi phụ thuộc được chuyển thành lỗi AI có mã máy ổn định. Message gửi
client phải nêu vấn đề bằng tiếng Việt và bước tiếp theo hữu ích; không đưa
exception hoặc chi tiết nội bộ vào response.

## Context cho chat mock

Luồng chat mới dùng `MockChatContextAdapter`, tách khỏi adapter context v1.
Chỉ bật khi `AI_CHAT_ENABLED=true`, `MOCK_TEST=true` và
`AI_ENVIRONMENT=development` hoặc `test`. Cấu hình chat với mock tắt bị từ
chối; staging/production không được bật mock. Chưa có adapter REST cho bộ
context chat mở rộng và không tự chuyển sang fixture khi REST lỗi.

Các hàm trong
[`ChatContextToolPool`](../../apps/ai-service/src/context/chat_tools.py)
được gắn sẵn actor và một Project; model không truyền URL hoặc credential:

| Hàm | Dữ liệu được đọc |
| --- | --- |
| `get_project_context()` | Project, phiên bản, workflow và trạng thái mặc định. |
| `search_tasks(...)` | Task theo từ khóa, trạng thái, người phụ trách, Sprint, ưu tiên, chặn và khoảng hạn; phân trang. |
| `get_task_context(task_id)` | Chi tiết, người phụ trách, phụ thuộc, Sprint và phiên bản Task. |
| `get_team_context()` | Thành viên, tên hiển thị, vai trò, khối lượng và đơn vị. |
| `get_progress_context(sprint_id?)` | Số liệu xác định cho toàn Project hoặc Sprint. |
| `get_development_context()` | Hoạt động GitHub mẫu khi `AI_GITHUB_CONTEXT_ENABLED=true`. |
| `list_sprints(page, page_size)` | Danh sách Sprint có phân trang. |
| `get_sprint_context(sprint_id)` | Trạng thái, ngày, mục tiêu, danh sách Task và phiên bản Sprint. |
| `get_comments_context(task_id, page, page_size)` | Bình luận của Task có phân trang. |
| `get_action_permissions()` | Quyền hiện hành theo action của actor. |

Mỗi lần đọc kiểm tra lại quyền, Project và ID đối tượng. Envelope có
`as_of`, `status`, `source_version` và cảnh báo dữ liệu minh họa. Phân trang
trả `total`, `has_more`, `complete`; trang đơn không được dùng làm số liệu
toàn Project. Giới hạn trang tối đa 50 mục, số lần đọc, tổng byte, độ mới và
timeout được kiểm tra ở backend. Đọc đối tượng ban đầu cũng tính ngân sách.
Capacity có đơn vị `hours/week`, workload là `points`; không quy đổi hai đơn
vị hoặc suy diễn năng lực cá nhân từ GitHub.

Fixture nằm tại
[`fixtures/chat.json`](../../apps/ai-service/src/infrastructure/fixtures/chat.json).
Project mẫu `11111111-1111-4111-8111-111111111111`, Task
`22222222-2222-4222-8222-222222222222`, Sprint
`33333333-3333-4333-8333-333333333333`; actor trưởng nhóm mẫu
`00000000-0000-4000-8000-000000000001`. Fixture có thành viên trùng tên để
kiểm tra hỏi làm rõ. Chữ ký JWT và trạng thái phiên vẫn được xác minh qua
Identity; bật mock context không bỏ qua xác thực.

API chat và schema action nằm trong
[`ai-chat-v1.yaml`](../../contracts/api/ai-chat-v1.yaml), xuất lại bằng
`uv run python scripts/export_chat_contract.py` từ thư mục AI Service.
Endpoint `/api/ai/v1/internal/chat/plans/{plan_id}/verify` yêu cầu Bearer
actor cùng `X-Service-Key` khớp `AI_CHAT_VERIFY_SERVICE_KEY`. Đây là key
Work→AI riêng, không dùng lại `AI_WORK_SERVICE_KEY` của chiều AI→Work.
Gateway hiện chặn toàn bộ `/api/ai/v1/internal/`; caller phải dùng mạng nội bộ.

Xác minh trả đúng kế hoạch, owner, phiên bản và digest sau khi kiểm tra dữ
liệu hiện hành; không đánh dấu đã duyệt hoặc đã thực thi. Adapter Work cũ
vẫn gọi `verify-proposal` cho BACKLOG/SUBTASK; route xác minh chat mới không
thay thế contract đó. Áp dụng nguyên tử, receipt và xác nhận người dùng tại
Work theo plan chatbot chưa thuộc backend mock này.
