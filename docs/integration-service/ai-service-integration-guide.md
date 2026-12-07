# Tích hợp GitHub context từ AI Service

**Trạng thái: Một phần.** Provider Integration và adapter AI đã có source/test
cho `github_activity`, Bearer actor, service key riêng và typed response.
E2E AI → Integration → Work/GitHub với credential staging **Chưa xác minh**;
provider authorize Work đã có source/config/test. Contract chuẩn là
[Integration Service v1](../../contracts/api/integration-service-v1.yaml).

Boundary giao tiếp AI–Integration được tóm tắt tại
[kết nối AI với các service](../ai-service/service-integration.md). Cấu hình
Integration và rollout thuộc tài liệu Integration này.

## Phạm vi và luồng

AI Service lấy context theo yêu cầu đồng bộ qua REST khi workflow gọi domain
tool `github_activity`. Không thêm projection Kafka hoặc lưu bản sao context
trong AI Service. Agent chỉ nhận dữ liệu đã lọc; Integration vẫn sở hữu mapping
GitHub và là service duy nhất gọi GitHub API.

```text
AI Context Layer ── GET project GitHub context ──> Integration
       │                         │                    │
       │ Bearer actor +          │                    ├─ kiểm tra mapping/consent
       │ X-Service-Key           │                    └─ Work authorize github.read
       └<── ContextDocument: github_activity ─────────┘
```

Request dùng `GET /api/v1/internal/projects/{project_id}/github/context`, gửi
Bearer của actor đã xác thực và `X-Service-Key` của AI Service. Contract giới
hạn mỗi loại tối đa 20 item. Không đưa key
service vào tool/agent hoặc chuyển tiếp nó như danh tính người dùng. Integration
dùng Bearer để yêu cầu Work kiểm tra quyền `github.read`; quyền được đánh giá
tại thời điểm đọc, không cache ở AI. AI không gọi Work trực tiếp cho quyền
GitHub và không đọc database của Work hay Integration.

Response là `ContextDocument` với `domain: "github_activity"`, `as_of`,
`status`, `source_version` nullable, `data` và `warning` nullable. `data` có
`commits`, `pull_requests`, `issues` (mỗi loại tối đa 20 item) và
`mapping_status`. Enum mapping hiện được contract chốt là `CONNECTED`,
`DISCONNECTED` hoặc `REAUTH_REQUIRED`; AI không tự suy ra trạng thái mapping
từ mảng rỗng. Mỗi item hiện theo schema `GitHubActivityItem` trong contract.

## Cấu hình adapter hiện tại

Đặt secret `AI_INTEGRATION_SERVICE_KEY` trong `.env` root/server; Compose inject
environment cho API/worker/dispatcher/beat, cùng image và cấu hình. Không ghi key vào
`infra/env/ai-service.env`, log, lỗi trả client hoặc nội dung gửi model. Khai báo
URL `project:github_activity` trong `Settings.context_urls` tại
[`apps/ai-service/src/config.py`](../../apps/ai-service/src/config.py), với dạng
`http://integration-service:8000/api/v1/internal/projects/{target_id}/github/context`;
adapter hiện thay `{target_id}` từ project đã validate. Dùng host/port nội bộ
đúng network môi trường; ví dụ trên là Compose root. Không dùng placeholder
`{project_id}` vì adapter chưa hỗ trợ tên đó, và không hard-code host trong
agent. URL domain nội bộ chấp nhận HTTP/HTTPS với host tĩnh; lựa chọn TLS theo
network triển khai, không nhầm quy tắc HTTPS của LLM provider với HTTP nội bộ.
Bật `AI_GITHUB_CONTEXT_ENABLED=true` chỉ sau khi nghiệm thu quyền/context;
đây vẫn là cờ triển khai qua môi trường và mặc định false. Các thuộc tính
`Settings.identity_base_url`, `Settings.authorization_urls` và
`Settings.context_urls` vẫn được adapter sử dụng, nhưng URL được cấu hình trong
`config.py`; các biến môi trường URL cũ không còn là cách cấu hình. Tool chỉ cấp
cho risk Project khi focus rỗng hoặc có
`github_activity`; risk Sprint không gọi Integration và runtime thêm limitation
xác định, không dựa vào prompt model. Flag tắt cũng thêm limitation tương ứng.

`InternalContextAdapter` gắn key Integration cho GET GitHub, key Work cho
POST authorize/GET context Work; không dùng lẫn key. Adapter giữ Bearer actor,
timeout, không redirect và đọc streaming tối đa 65536 byte. Nhánh fetch GitHub
không gọi Work authorize từ AI lần nữa; Integration chịu trách nhiệm quyền
`github.read`. Việc authorize request AI lúc tiếp nhận/worker vẫn giữ nguyên.
Adapter kiểm soát `ContextDocument`: `available` dùng bình thường; `partial` trả cho
workflow cùng warning để kết luận thận trọng; `stale` trả lỗi `CONTEXT_STALE`;
`missing` phải được tool/workflow biểu diễn tường minh là không có context; không
biến nó thành context `available` hoặc dữ liệu rỗng có vẻ đầy đủ.
`partial` hiện phản ánh một loại hoạt động không được cấp quyền; mỗi danh sách
là cửa sổ tối đa 20 item, không phải lịch sử đầy đủ. Agent phải thấy warning.
Contract trả HTTP 200 cho `available`/`partial`, còn `stale`/`missing` cũng
dùng cùng schema; lỗi khả dụng hiện trả HTTP 503/error envelope. Schema vẫn
dành `unavailable` cho context không có nguồn dùng được; adapter phải kiểm tra `status`, không chỉ
HTTP status. Lỗi HTTP 401/403 là lỗi xác thực/phân quyền; 429 và 503 là lỗi
dịch vụ cần xử lý theo retry/deadline hiện có.
HTTP 409 (`VERSION_CONFLICT` hoặc `GITHUB_REAUTH_REQUIRED`) không được dùng
như context: adapter trả `CONTEXT_UNAVAILABLE`, không retry và không fallback
fixture. Chi tiết xử lý đồng bộ/cấp quyền lại thuộc Integration/client.
`unavailable`, timeout, lỗi 5xx hoặc cấu hình thiếu phải báo context không sẵn
sàng, có retry theo chính sách hiện hành nếu lỗi tạm thời. Payload sai schema,
sai domain, quá lớn hoặc thời điểm không hợp lệ trả `CONTEXT_INVALID`.

Giữ allowlist domain `github_activity` chỉ gồm `commits`, `pull_requests`,
`issues`, `mapping_status` và các trường con đã có trong contract. Không cho
phép response tùy ý mở rộng dữ liệu đưa vào prompt. Kiểm tra giới hạn item,
độ sâu và kích thước trước khi chuyển tiếp; giới hạn contract hiện tại là 20
item mỗi loại.

## Kiểm thử và rollout

Unit test adapter cần bao phủ tối thiểu:

- Thành công: GET đúng URL, gửi cả Bearer và service key; parse domain đúng,
  lọc trường và giữ metadata `as_of`/`source_version`.
- Phân quyền: Integration từ chối hoặc Work không cho `github.read` thì không
  trả context cho agent; không thử endpoint thay thế.
- Thiếu/partial/stale: mapping thiếu được biểu diễn rõ; partial giữ warning;
  stale không được dùng như dữ liệu hiện hành.
- Lỗi biên: key/config thiếu, 5xx, timeout, JSON/schema/domain sai và payload
  vượt giới hạn được ánh xạ đúng; response/log không chứa service key hay token.

Để bật context GitHub, cần `INTEGRATION_CONNECTIONS_ENABLED=true`,
`INTEGRATION_AI_CONTEXT_ENABLED=true`, caller `ai` trong
`INTEGRATION_SERVICE_KEYS` và key Integration→Work hợp lệ. GitHub App cần được
cấu hình riêng; Work cần caller `integration` và luồng kết nối repository được
bật nếu chưa có mapping. Xem [cấu hình biến môi trường AI](../system/infrastructure/environment.md#cấu-hình-ai-trong-compose-root)
để kiểm tra các key của từng kết nối.

Rollout theo thứ tự: đối chiếu schema response với contract hiện hành;
cấu hình secret và xác nhận URL trong `config.py` phù hợp topology staging; xác
minh quyền allow/deny, partial, stale và missing với Integration thật; sau đó
mới bật cho workflow cần `github_activity`. Source/test adapter đã có trong
`test_context.py` và `test_context_contract.py`; test transport fake không
chứng minh request production. Tình trạng runtime gần nhất được ghi trong
[checkpoint AI](../ai-service/checkpoint.md).
Không coi fixture `MOCK_TEST` là
bằng chứng Integration hoặc GitHub thật hoạt động.

## Tham chiếu

- [Giao tiếp AI với các service](../ai-service/service-integration.md#dữ-liệu-và-lỗi-giao-tiếp)
- [Context Layer và domain tools](../ai-service/architecture.md#workflow-và-context-layer)
- [Adapter HTTP hiện tại](../../apps/ai-service/src/infrastructure/context_http.py)
- [Mô hình ContextDocument](../../apps/ai-service/src/models/context.py)
