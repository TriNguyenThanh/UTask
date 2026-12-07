# Tích hợp GitHub — Miền Work (Core Service)

Tài liệu đặc tả luồng kết nối repository GitHub cho Project, xác nhận liên kết branch/commit/PR vào Task và cơ chế phục hồi thao tác giữa miền Work ([`apps/core-service`](../../../apps/core-service/README.md)) và `integration-service`.

- **Thành phần thực thi:** `apps/integrations` (Work), `core-worker` (tác vụ `recover_connections` mỗi 10 giây) và `core-consumer` (`python manage.py consume_integration`, profile `integration-service`)
- **Cấu hình:** `infra/env/core-service.env` (xem [Vận hành Core Service](../operations.md))
- **Trạng thái tích hợp ngoài:** Tính năng mặc định tắt (`WORK_GITHUB_CONNECTION_ENABLED=false`, adapter `UnavailableIntegration`); nghiệm thu provider GitHub thật và môi trường staging phụ thuộc cấu hình từng môi trường.

## Trách nhiệm và phần dùng lại

Work kiểm quyền Project/Task, giữ kết nối repository đã được chấp nhận và
liên kết Task–GitHub. Integration là bên duy nhất gọi GitHub, giữ credential
và xác minh quyền repository live. Hai service giao tiếp bằng REST và event,
không đọc database của nhau.

Triển khai dùng [adapter HTTP](../../../apps/core-service/infrastructure/integration.py),
[operation service](../../../apps/core-service/apps/integrations/services/operations.py),
[repository service](../../../apps/core-service/apps/integrations/services/repositories.py)
và [Task link service](../../../apps/core-service/apps/integrations/services/links.py).
Chỉ thêm một model `GitHubConnectionOperation`; dùng lại Project barrier,
Activity/Outbox, receipt HTTP, Celery/Beat, Kafka config, `ConsumedEvent` và DLQ.
Không có framework dispatcher hoặc hệ thống job mới.

Hợp đồng provider theo [ADR-005](../../system/adr/005-integration-work-ai-contracts.md),
[guide wire](../../integration-service/work-service-integration-guide.md),
[OpenAPI Integration](../../../contracts/api/integration-service-v1.yaml) và
[event v1](../../../contracts/events/integration.project.connection.changed.v1.json).
API phía Work được sinh tại [OpenAPI Work](../../../contracts/api/work-service.yaml).

## API Work

Qua gateway, các đường công khai dưới đây có prefix `/api/work`.

| Method/path | Quyền và hành vi |
| --- | --- |
| GET `/projects/{project_id}/github/repository/` | Quyền đọc Project hiện có; chỉ đọc Work, không gọi provider. |
| GET `/projects/{project_id}/github/activity/` | Thành viên ACTIVE hoặc giảng viên phụ trách lớp; trả ngay `DISCONNECTED`/`PENDING` từ `core_db` nếu chưa kết nối; khi `CONNECTED` gọi `RemoteIntegration.fetch_project_activity()` có cache Redis theo `(project_id, connection_generation)` (chỉ cache `CONNECTED`/`PARTIAL`) và luôn gộp `linked_task_ids` đã `CONFIRMED` từ `core_db`. |
| POST cùng path | Leader ACTIVE trên Project còn ghi được; body `github_repo_id` là chuỗi số nguyên dương, `operation_id`, `expected_connection_generation`. |
| DELETE cùng path | Leader ACTIVE; body `operation_id`, `expected_connection_generation`; không gỡ GitHub App của Project khác. |
| POST `/tasks/{task_id}/github-links/` | Thành viên ACTIVE có quyền ghi; gửi `link_type` và `github_ref_id`, metadata lấy từ Integration. |
| GET/confirm/DELETE Task link | Giữ quyền, receipt và tombstone hiện có; xác nhận/merge PR không hoàn thành Task. |

POST/DELETE kết nối trả **202 PENDING** sau khi Work commit quyết định chấp
nhận. `Idempotency-Key` tùy chọn; khi không có, dùng `operation_id` làm key.
Retry cùng actor/operation/nội dung trả lại kết quả đã ghi; đổi payload hoặc
chiếm operation của actor khác bị từ chối. `operation_id` dài tối đa 100 ký tự
ASCII chữ/số/`._:-`, không nhận riêng `.` hoặc `..`.

GET repository có `command_generation`: dùng giá trị này cho
`expected_connection_generation` của lệnh tiếp theo. `connection_generation`
là generation của dữ liệu binding đang hiển thị; không suy cursor command
từ binding cũ sau abort/expiry. Khi có operation pending, response hiển thị
PENDING cùng operation/snapshot đó; các trường repository trên Project vẫn
giữ binding đã confirm để phục hồi. Pending chặn liên kết Task mới. Khi đang
abort, GET giữ binding hiện hành và cursor đã dành; request mới vẫn bị chặn
cho tới khi operation kết thúc.

Lỗi provider được ánh xạ sang thông báo tiếng Việt an toàn; không đưa raw
response/exception hoặc credential ra client. Dữ liệu nguồn không hợp lệ hay
timeout không được đổi thành kết quả cho phép.

Work từ chối ref COMMIT không phải 7–40 ký tự hex bằng lỗi validation 400
trước khi gọi Integration; provider cũng kiểm cùng định dạng ở boundary nội
bộ. Adapter Work giữ timeout kết nối 30 giây, đọc 30 giây cho các lượt kiểm
GitHub tuần tự, vẫn từ chối khi hết hạn và không giữ transaction qua HTTP.

Khi liên kết thủ công cùng PR lần nữa, snapshot đã xác minh có thể cập nhật
tiêu đề/trạng thái dù `source_version` của connection giữ nguyên. Work dùng
`synced_at` từ provider để bỏ qua snapshot cũ; không dùng version connection
như version riêng của PR. Đường ingest fact thông thường vẫn kiểm conflict
version như trước. Cập nhật PR không tự hoàn thành Task.

## Ghi dữ liệu và phục hồi

1. Work kiểm quyền và cursor dưới khóa Project, lưu định danh operation trước
   khi gọi prepare. Operation là nơi lưu công việc bền vững, không chứa Bearer.
2. Gọi Integration ngoài transaction. Prepare/reference dùng service key và
   Bearer actor; confirm/abort/status dùng service key, không giả danh bằng JWT cũ.
3. Khóa lại Project, kiểm quyền/generation lần hai. Nếu hợp lệ, commit snapshot
   prepare, receipt chấp nhận bất biến, ý định confirm và Activity/Outbox/receipt
   HTTP trong một transaction. Nếu quyền/trạng thái đã đổi, lưu ý định abort;
   trả lỗi không được làm rollback mất công việc cần hủy.
4. Celery task `apps.integrations.tasks.recover_connections` đọc status rồi
   confirm/abort; response cuối và Kafka cùng dùng service áp dụng kết quả.
   Integration chỉ confirm sau khi đọc receipt Work đã commit.
5. Nếu process chết sau prepare nhưng trước Work chấp nhận, recovery chỉ abort
   reservation tìm được; không tự chấp nhận thay người dùng. Retry request có
   Bearer mới có thể tiếp tục cùng operation khi còn ở trạng thái NEW.

Beat quét mỗi 10 giây, tối đa 20 operation/lượt; NEW intent có khoảng đợi 30
giây để không tranh với prepare đang chạy. Retry tăng dần tối đa 300 giây,
tự động tối đa 10 lần cho confirm/abort, giữ record và log lỗi an toàn khi hết
giới hạn. Khi retry có Bearer mới được chấp nhận, ngân sách retry được đặt lại
để Beat vẫn phục hồi được nếu giao task sau commit thất bại.
Không giả định worker singleton; khóa Project và idempotency provider bảo vệ
khi task được giao nhiều lần.

NEW vẫn được đọc status sau khi hết số lần thử vì chưa có kết quả cuối.
Nếu status 404 và khoảng đợi prepare đã hết, Work đóng intent thành FAILED,
không tạo receipt chấp nhận và không khóa lệnh mới/Leader mới. Record này vẫn
được theo dõi bằng task hiện có: sau 30 giây rồi tối đa mỗi 300 giây. Reservation
đến muộn bị abort; generation thực tế được giữ lại. Khi một generation mới
đã được cấp, prepare cũ không thể thắng kiểm tra generation của provider nên
Work dừng theo dõi intent cũ. Không xóa record chưa đối chiếu xong theo retention.

Sau khi sửa nguyên nhân, có thể yêu cầu xử lý lại đúng record bằng task đang
có, không sửa state hoặc xóa receipt bằng SQL:

```python
from apps.integrations.tasks import recover_connections
recover_connections.delay("<UUID record GitHubConnectionOperation>")
```

Thực hiện trong shell quản trị của chính Work với đúng môi trường. Task có
ID cụ thể cho phép thử lại sau khi hết giới hạn tự động; vẫn kiểm operation
hiện hành. Không dùng `operation_id` nghiệp vụ thay UUID record.

Receipt operation giữ tối thiểu 30 ngày; không dọn binding đang được Project
tham chiếu, operation chưa rõ kết quả hoặc record đang giữ cursor mới nhất.
Receipt HTTP chung vẫn giữ cơ chế/hạn hiện có. Migration mới bảo vệ identity
operation và các trường receipt đã chấp nhận khỏi sửa đổi sau commit.

Work phát `project.repository.requested` sau chấp nhận pending và
`project.repository.updated` khi binding thực sự đổi; các event này đi qua
Outbox Work cùng transaction tương ứng.

## Receipt nội bộ và Kafka

Integration gọi trực tiếp trên mạng backend:

`GET /api/v1/internal/integration/projects/{project_id}/github/operations/{operation_id}`

Endpoint chỉ nhận key chiều Integration→Work, không dùng Bearer làm thay thế.
Trả đúng `applied`, `project_id`, `operation_id`, `generation`, `status=PENDING`,
`repo_id`, `source_version` từ receipt đã commit; đây là bằng chứng chấp nhận,
không phải projection mới nhất. Không có/chưa chấp nhận trả 404. Không nhận
query/body. Gateway chặn `/api/work/api/v1/internal` và mọi path con bằng 404.

Command `consume_integration` đọc topic `utask.integration.events` và định tuyến theo `event_type` cho 3 sự kiện hợp đồng: `integration.project.connection.changed`, `integration.github.account.changed` (đồng bộ `ProjectMember.is_github_verified` qua `apply_account_fact`) và `integration.github.reference.detected` (giải mã `task_code` và gọi `ingest_reference` tạo ứng viên `PENDING`, bỏ qua an toàn mã task/generation không khớp). Envelope Integration dùng `payload`, không phải `data` của Work/Identity/Classroom.
Chống lặp theo event ID/hash, kiểm producer/schema/binding và operation đã được
Work chấp nhận trước khi áp dụng. Receipt event commit cùng mutation; offset
chỉ commit sau đó hoặc sau DLQ ACK. Lỗi tạm thời thử lại tối đa 5 lần, sau đó
đưa DLQ có ACK; lỗi DLQ không cho offset đi tiếp.

Event thu hồi binding cũ vẫn được áp dụng khi operation mới pending. Cursor
command không thay generation binding cho kiểm tra này. Event cũ hoặc trùng
không đổi binding mới và không tự xác nhận Task link.

## Cấu hình và khởi động

Pipeline: `.env` của môi trường → `infra/env/core-service.env` (cùng `database.env` và `django.env`) → Compose
`env_file` → settings `core-service`. Mẫu tại `.env.example`; không ghi secret thật vào
mapping hay tài liệu.

| Biến Work | Giá trị mặc định / mục đích |
| --- | --- |
| `WORK_INTEGRATION_ADAPTER` | `infrastructure.integration.UnavailableIntegration`; chọn `infrastructure.integration.RemoteIntegration` khi môi trường sẵn sàng. |
| `WORK_GITHUB_CONNECTION_ENABLED` | `false`; bật nhận connect/disconnect mới. |
| `WORK_GITHUB_ACTIVITY_CACHE_TTL_SECONDS` | `45`; thời gian lưu cache Redis (giây, giới hạn `0..300`) cho hoạt động GitHub trạng thái `CONNECTED`/`PARTIAL`. |
| `WORK_INTEGRATION_BASE_URL` | `http://integration-service:8000`; origin nội bộ, không có path/query/credential. |
| `WORK_INTEGRATION_SERVICE_KEY` | Key outbound Work→Integration, khớp caller `work` trong `INTEGRATION_SERVICE_KEYS` phía Integration. |
| `WORK_INTEGRATION_INBOUND_KEYS` | JSON list 1–2 key hiện tại/trước của Integration→Work; mặc định `[]`. Key hiện hành khớp `INTEGRATION_WORK_SERVICE_KEY` phía Integration. |
| `WORK_INTEGRATION_KAFKA_GROUP` | `work-integration-connections-v1`. |
| `WORK_INTEGRATION_DLQ_TOPIC` | `utask.work.integration.dlq`. |

Mỗi key là chuỗi ASCII in được 32–4096 ký tự, không có khoảng trắng đầu/cuối;
keys hai chiều khác nhau. Inbound list không được trùng key; cấu hình sai đóng
receipt endpoint. Khi xoay khóa chỉ giữ previous trong tối đa 24 giờ theo
contract, sau đó operator loại bỏ. Không lưu secret trong operation/event.

Integration cần connection/Kafka enabled và key/URL callback đúng theo
[hướng dẫn provider](../../integration-service/runtime-connections.md).
Không thay source hoặc hợp đồng Integration/Identity/AI để bật Work. Môi trường
local Kafka startup tạo topic nghiệp vụ và DLQ; broker bên ngoài cần provision
topic cùng ACL Integration produce / Work consume và quyền ghi DLQ phù hợp.

`apps/core-service` chạy một container consumer duy nhất là **`core-consumer`** (profile `integration-service`, lệnh `python manage.py consume_integration`) chuyên đọc topic `utask.integration.events` với group `work-integration-connections-v1` và DLQ `utask.work.integration.dlq`. Tắt cờ `WORK_GITHUB_CONNECTION_ENABLED` không dừng `core-consumer` để vẫn xử lý hoàn tất backlog đã commit khi rollback.

Ví dụ khởi động cục bộ sau khi cấu hình đủ biến môi trường và Integration đã sẵn sàng:

```bash
docker compose --profile kafka --profile integration-service up -d --build core-service core-worker core-consumer
```

Entrypoint của `core-service` tự chạy migration trước khi mở cổng API; `core-consumer` đợi `core-service` healthy. Trên staging dùng quy trình triển khai image đã ghim trong `staging-images.json`:

```bash
docker compose -f docker-compose.staging.yml -f staging-images.json --profile integration-service up -d --no-build --no-deps core-consumer
```

Sau khi đổi biến môi trường, cần recreate các container Core để nạp cấu hình mới (không chỉ `restart`). `core-consumer` đặt `stop_grace_period: 15s` khi nhận SIGTERM/SIGINT; healthcheck chỉ kiểm tra tiến trình `manage.py consume_integration` đang chạy, không khẳng định kết nối Kafka hay luồng nghiệp vụ đã hoạt động.

Khi rollback tính năng, tắt nhận lệnh kết nối mới trước (`WORK_GITHUB_CONNECTION_ENABLED=false`) nhưng **giữ `RemoteIntegration`, service keys và `core-worker`/`core-consumer` chạy cho tới khi đối chiếu xong toàn bộ backlog đã commit**. Không xóa projection hoặc sửa trạng thái thủ công bằng SQL.

## Kiểm thử và giới hạn

Bộ kiểm thử nằm trong `apps/core-service/tests/` và `scripts/tests/`:

- Kiểm thử tích hợp kết nối repository, liên kết Task–GitHub và hoạt động dự án: [`tests/integration/work/test_work_flows.py`](../../../apps/core-service/tests/integration/work/test_work_flows.py) (dùng fixture tại [`tests/fixtures/integration.py`](../../../apps/core-service/tests/fixtures/integration.py)).
- Kiểm thử hợp đồng S2S, consumer `utask.integration.events` và biên nhận kết nối: [`tests/contract/test_external_team_contracts.py`](../../../apps/core-service/tests/contract/test_external_team_contracts.py).
- Kiểm thử cấu hình Compose/env: [`scripts/tests/test_work_integration_configuration.py`](../../../scripts/tests/test_work_integration_configuration.py).

Chạy kiểm thử từ thư mục `apps/core-service` trên PostgreSQL 16 test:

```bash
uv run pytest -v tests/integration/work/test_work_flows.py tests/contract/test_external_team_contracts.py
```

Không trỏ broker runtime hoặc database có dữ liệu người dùng vào bộ kiểm thử; kết quả test dùng adapter giả/stub không thay thế nghiệm thu với GitHub App và `integration-service` thật trên môi trường đích.

Biên nhận nội bộ đặt `Cache-Control: no-store`. Hợp đồng OpenAPI 1.5 tại [`contracts/api/work-service.yaml`](../../../contracts/api/work-service.yaml) giữ nguyên schema `WorkGitHubOperationReceipt`/`WorkGitHubOperationReceiptEnvelope` cho mạng nội bộ và không công bố qua Nginx gateway.
