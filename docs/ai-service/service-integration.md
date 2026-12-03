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

## Phân chia env và config

**Đã triển khai trong source và mapping Compose:** `.env` root giữ bí mật và
giá trị thay đổi theo môi trường/đợt triển khai. Cấu hình ổn định được quản lý
cùng mã nguồn tại [`src/config.py`](../../apps/ai-service/src/config.py).

| Nơi đặt | Giá trị |
| --- | --- |
| `.env` root | Key LLM và key giữa các service; URL PostgreSQL/Redis, endpoint LLM; model; issuer/audience JWT. |
| `.env` root | Môi trường, `AI_LOG_LEVEL` (`DEBUG`/`INFO`/`WARNING`/`ERROR`, mặc định `INFO`), cờ mock/chat/GitHub/xác thực Work; số process worker, cổng HTTP standalone và tên database bootstrap của Compose. |
| `src/config.py` | URL Identity và map URL authorize/context; đường dẫn dữ liệu giả lập `Settings.mock_data_dir` (thư mục `mock-data/` ở root khi chạy trên máy, `/app/mock-data` trong Docker); tên ứng dụng, provider LiteLLM, thuật toán RS256; timeout, ngân sách gọi model/tool/token, giới hạn tiếp nhận và context; lịch giao job/tiếp nhận kết quả, thời hạn lưu dữ liệu, TTL (thời gian tồn tại) và giới hạn lịch sử/xác minh chat. |

[`infra/env/ai-service.env`](../../infra/env/ai-service.env) chỉ ánh xạ nhóm
env cho API, worker, dispatcher và Beat; không lặp lại các mặc định cấu hình.
`DATASETS_DIR`, `AI_MOCK_DATA_DIR`, `WORK_SERVICE_URL`, `INTEGRATION_SERVICE_URL`
đã bỏ khỏi mẫu và mapping. `Settings.mock_data_dir` là cấu hình ổn định trong
source, không ánh xạ qua env Compose. Đường dẫn fixture
được xác định theo nơi chạy; các URL nội bộ cũng được xác định trong source.

URL nội bộ dùng `Settings.identity_base_url`, `Settings.authorization_urls`
và `Settings.context_urls` tại `src/config.py`. Ba biến env cũ
`AI_IDENTITY_BASE_URL`, `AI_AUTHORIZATION_URLS`, `AI_CONTEXT_URLS` không còn
được khai báo trong `.env.example` hay ánh xạ vào container Compose. Muốn đổi
URL, sửa cấu hình trong source rồi build lại image. Tham số Python trực tiếp
vẫn được validation để phục vụ các fixture kiểm thử adapter.

Khi chỉnh timeout, ngân sách hoặc thời hạn dữ liệu, sửa mặc định trong config
và kiểm tra các giới hạn validation tại cùng file; build lại image để áp dụng
trong Docker. Khi đổi env, tạo lại các container AI liên quan. Các biến điều
chỉnh giới hạn, đường dẫn fixture và URL nội bộ không còn được Compose truyền
vào container. Trước khi dọn `.env` triển khai cũ, đối chiếu giá trị giới hạn
tùy chỉnh với config để tránh làm mất cấu hình đang dùng. Quy trình nạp env và
URL theo từng stack nằm trong
[cấu hình môi trường](../system/infrastructure/environment.md#cấu-hình-ai-trong-compose-root).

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

Trong Compose, base URL là `http://identity-service:8000`, cấu hình bằng
`Settings.identity_base_url` trong `src/config.py`; key dùng env
`AI_IDENTITY_SERVICE_KEY`. Issuer/audience phải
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

URL mặc định dùng DNS nội bộ `work-service:8000`. Các map nằm tại
`Settings.authorization_urls` và `Settings.context_urls` trong `src/config.py`.
Cấu hình caller dùng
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
`project:github_activity` vào `Settings.context_urls` tại `src/config.py`.
Giữ các mapping Work hiện có nếu request vẫn dùng authorize hoặc context từ Work.
URL mặc định của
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

Fixture tối thiểu nằm tại
[`fixtures/chat.json`](../../apps/ai-service/src/infrastructure/fixtures/chat.json).
Khi `MOCK_TEST=true` trong `development` hoặc `test`, adapter mặc định đọc dữ liệu
từ [`mock-data/`](../../mock-data/README.md). `Settings.mock_data_dir` chọn đường dẫn
theo cách bố trí: thư mục `mock-data/` ở root khi chạy trên máy hoặc
`/app/mock-data` trong Docker. Không cấu hình đường dẫn này qua env. Khi kiểm thử
adapter cần fixture tối thiểu, có thể truyền `fixture_path` hoặc đặt
`mock_data_dir=None` trực tiếp trong test.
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
