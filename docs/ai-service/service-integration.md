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
