# Job nền, Celery và Redis

**Trạng thái: Đã triển khai trong source (local); staging xem báo cáo phát hành riêng.** Theo baseline, mục 10–11 (cập nhật theo [ADR-006](../adr/006-consolidate-core-monolith.md)), job nội bộ dùng
Celery + Redis; sự kiện giữa service độc lập dùng Kafka. Xem
[baseline](../architecture-baseline.md).
Compose root local/staging khai báo `core-worker` (Celery worker + Beat nhúng cho `apps/core-service`), cùng các worker độc lập của `integration-service`, `notification-service` và `ai-service` (kèm dispatcher và migration Alembic trước startup). Có broker
trong hạ tầng không chứng minh job của mọi
service đã được nghiệm thu trên staging. Xem [cách chạy local](local-development.md#chạy-riêng-pipeline-ai-từ-root).

## Quyền sở hữu job và lịch chạy Core Worker (`apps/core-service`)

Ba miền Identity, Classroom và Work trong `apps/core-service` dùng chung cơ sở dữ liệu `core_db` và một tiến trình worker hợp nhất **`core-worker`** (dùng chung image với `core-service`, chạy `celery -A config worker -B -Q core-worker --concurrency=1 --schedule=/home/django/core-celerybeat` với tệp heartbeat tại `/home/django/core-worker.heartbeat` qua [config/celery.py](../../../apps/core-service/config/celery.py)). Giao tiếp giữa ba miền lõi chạy trực tiếp trong tiến trình trên `core_db`, không cần worker hay consumer trung gian riêng cho từng miền.

Lịch `CELERY_BEAT_SCHEDULE` hiện hành trong [config/settings/base.py](../../../apps/core-service/config/settings/base.py) gồm 5 tác vụ trên queue `core-worker`:

- `apps.messaging.tasks.drain_outbox` (mỗi 2 giây — [messaging/tasks.py](../../../apps/core-service/apps/messaging/tasks.py)): đọc bảng `core_outbox_events` và đẩy sự kiện Identity (`utask.identity.events`) cùng Work (`utask.work.events`) lên Kafka.
- `apps.integrations.tasks.recover_connections` (mỗi 10 giây — [integrations/tasks.py](../../../apps/core-service/apps/integrations/tasks.py)): đối soát và phục hồi các `GitHubConnectionOperation` dở dang với `integration-service`; xem [giới hạn retry và vận hành](../../core-service/work/github-integration.md#ghi-dữ-liệu-và-phục-hồi).
- `apps.tasks.tasks.scan_deadlines` (mỗi 300 giây — [tasks/tasks.py](../../../apps/core-service/apps/tasks/tasks.py)): quét công việc sắp đến hạn và phát sự kiện `task.deadline.reminder`.
- `apps.collaboration.tasks.cleanup_attachments` (mỗi 300 giây — [collaboration/tasks.py](../../../apps/core-service/apps/collaboration/tasks.py)): dọn các bản ghi đính kèm hết hạn/chưa xác nhận.
- `apps.messaging.tasks.cleanup_core_data` (mỗi 3600 giây — [messaging/tasks.py](../../../apps/core-service/apps/messaging/tasks.py)): dọn định kỳ bản ghi hết hạn/retention trong `core_db` (bao gồm redact ciphertext mật đã hết hạn).

Service độc lập sở hữu nghiệp vụ cũng sở hữu mã task, trạng thái và kết quả job (Integration xử lý đồng bộ GitHub, Notification gửi email, AI chạy pipeline LLM). Không tạo service worker dùng chung để truy cập chéo database giữa các service độc lập.

### Integration GitHub jobs

**Đã triển khai trong source; smoke Docker local đạt, staging chưa xác minh.** Integration lưu webhook
inbox và ý định revoke token trong bảng `GitHubJob` của chính service. Beat
dispatch hàng đợi mỗi 5 giây qua Redis; Celery worker xử lý queue
`integration`. Broker message chỉ mang row ID, không mang raw webhook hoặc
credential. Job dùng claim/version/lease 60 giây, retry tối đa 5 lần; delivery
đã hoàn tất/ignored được dọn payload sau 30 ngày, còn fingerprint để dedupe.
Token revoke đã hết hạn cũng được dọn payload. Source tại
[`github_jobs`](../../../apps/integration-service/apps/github_jobs), cấu hình
Celery tại [`base.py`](../../../apps/integration-service/config/settings/base.py)
và service topology trong [Compose](../../../docker-compose.yml).

Compose root và staging khai báo `integration-migrate`; API, worker và Beat
chờ migration thành công, PostgreSQL và Redis khỏe trước start. Đây là
**Đã triển khai trong cấu hình**, chưa chứng minh staging/production đã chạy.
Lệnh `python manage.py replay_github_job <id>` replay một job thất bại còn
payload; credential không được truyền qua CLI. Webhook authorization revoke
thu hồi credential local đồng bộ ngay khi delivery durable được ghi; các
provider revoke khác chạy job nền.

```text
API / scheduler / consumer của service
    → Redis broker → Celery worker của cùng service
                       → application/domain logic
                       → database của service / hệ thống ngoài được phép
```

Broker là nơi chuyển lệnh thực thi tới worker; PostgreSQL vẫn là nơi lưu dữ
liệu gốc. Task không được gọi trực tiếp database service khác.

## Process và source code

Worker là process thực thi job, không đồng nghĩa với một microservice mới.
API và worker có thể dùng chung package/image nhưng chạy bằng entry point
khác nhau, có thể tách container để vận hành độc lập. Đây là hướng triển khai;
baseline chưa ấn định topology hoặc worker singleton.

Baseline mục 17 minh họa `config/celery.py` trong Django service. AI Service
có thể đặt cấu hình Celery và task trong package của `apps/ai-service/`, gọi
application/workflow dùng chung. Tên file và lệnh chạy chỉ được ghi vào code
map sau khi triển khai, không tạo đường dẫn giả như thể đã có source.

## Tin cậy và retry

Job cần định danh, trạng thái, giới hạn thời gian, số lần retry và xử lý lặp
(idempotency): chạy lại không làm sai dữ liệu hay tạo thêm tác động nghiệp vụ.
Giới hạn concurrency phải phù hợp kết nối database và quota hệ thống ngoài.
Các giá trị cụ thể thuộc cấu hình từng service, chưa được baseline chốt.

Không giả định thao tác ghi PostgreSQL và gửi Redis/Kafka là một transaction.
Job quan trọng cần cơ chế phục hồi khi đã ghi dữ liệu nhưng chưa gửi được
thông điệp. Với domain event, dùng transactional outbox theo
[Kafka và outbox](kafka.md). Cơ chế bảo đảm giao job tới Redis cần được thiết
kế và kiểm thử trước khi công bố SLA.

### Giao job bền vững của AI Service

[Pipeline AI](../../ai-service/architecture.md) đã chọn lưu request `queued`
cùng bản ghi chờ giao job trong một transaction của PostgreSQL AI. Dispatcher
đọc bản ghi đó và gửi Celery task qua Redis sau commit; khi Redis lỗi hoặc
process dừng giữa chừng, bản ghi bền vững cho phép giao lại. Không xác nhận
đã nhận job trước khi lưu thành công.

Task có thể được giao nhiều lần. Application kiểm soát quyền xử lý, phục hồi
khi worker chết, bỏ qua request đã kết thúc và ngăn worker cũ ghi đè kết quả.
Kiểm tra idempotency ở API không thay thế kiểm tra ở worker. Worker bàn giao
kết quả vào completion inbox; API tiếp nhận và cập nhật trạng thái cuối trong
cùng AI database.

Khi Kafka consumer tạo job, cần lưu dấu chống trùng event cùng job/ý định giao
job một cách nhất quán trước khi commit offset. Chỉ commit offset sau khi
bàn giao bền vững; không coi gửi Redis thành công là bằng chứng đã có kết quả.
Tên bảng, cơ chế claim và phục hồi completion được mô tả trong
[vòng đời request AI](../../ai-service/request-lifecycle.md).

### Phân loại retry và dead-letter

- Retry lỗi tạm thời như timeout mạng, rate limit hoặc provider chưa sẵn sàng
  theo backoff tăng dần, jitter và số lần giới hạn. Lỗi quyền/input không
  được retry như lỗi hạ tầng.
- Phân biệt retry giao task, retry thực thi và revise output. Với AI, phối hợp
  retry Celery và workflow trong cùng budget/hard timeout; không tự đặt lại
  budget khi task được giao lại.
- Job hết retry phải lưu lỗi cuối và trạng thái `failed`. Worker chết hoặc
  request bị kẹt cần cơ chế phát hiện/phục hồi và thời hạn chờ queue riêng.
- Dead-letter lưu thông điệp không xử lý được cùng thông tin lỗi để điều tra
  và replay có kiểm soát. Không giả định Celery + Redis tự tạo DLQ; nơi lưu,
  retention và quy tắc replay phải được đặc tả/test. Kafka event lỗi có quy
  tắc cách ly riêng trong [Kafka](kafka.md).
- Nếu đã lưu kết quả AI nhưng gửi event thất bại, chỉ retry outbox publisher,
  không chạy lại workflow/LLM.

## Trả kết quả cho client

Job dài có thể dùng `202` kèm ID và endpoint xem trạng thái. Nếu chọn polling,
client gửi GET mới để lấy kết quả; nếu cần chủ động thông báo, phải thiết kế
SSE/WebSocket riêng. Kafka không tự gửi response HTTP thứ hai cho request
đã kết thúc. Hành vi cụ thể của AI v1 nằm trong [API AI](../../ai-service/request-lifecycle.md).

AI MVP dùng polling; POST vẫn chờ tối đa 10 giây và trả `200` khi thành công
hoặc `202` nếu chưa hoàn tất. API chờ kết quả từ persistence, không chờ Kafka
event. Hết ngưỡng HTTP không hủy job; hard timeout workflow là 30 giây.

## Kiểm thử khi triển khai

Kiểm tra thành công, lỗi có thể retry/không thể retry, thông điệp trùng,
timeout, worker dừng giữa chừng và broker tạm ngừng. Kiểm tra quyền trên API
tạo/xem job và xác nhận job chỉ truy cập dữ liệu của service sở hữu.

Với pipeline AI, kiểm tra thêm POST đồng thời cùng key, quyền bị thu hồi khi
job đang chờ, lỗi giữa commit database và gửi Redis, gửi trùng task, worker
chết trước/sau khi lưu kết quả, worker cũ ghi muộn, retry không vượt budget,
dead-letter/replay và lỗi publisher không gây gọi LLM lại. Kiểm tra client
vẫn lấy kết quả bằng GET sau khi POST đã trả `202`.

Job thu hồi token của Integration tiếp tục chạy khi tắt feature GitHub App;
giữ client secret và key ring cho tới khi xử lý xong. Smoke Docker local đã
xác minh luồng inbox → Beat → Redis → worker; GitHub thật và staging chưa
xác minh, xem [foundation Integration](../../integration-service/foundation.md).

## Notification email và in-app

**Đã triển khai trong source.** Hai consumer Identity/Work lưu inbox trước
commit Kafka. Beat Notification giao task dispatcher mỗi 5 giây trên queue
`notification`; worker xử lý PostgreSQL durable và SMTP. API, worker, Beat và
consumer dùng chung image; migration chạy trước startup. Chi tiết lease,
quota, expiry, SMTP unknown và replay tại
[Notification](../../notification-service/README.md) và
[runbook](../../notification-service/operations.md). SMTP Gmail thật đã ACK thư thử; staging và Inbox người nhận chưa xác minh.
