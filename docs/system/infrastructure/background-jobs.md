# Job nền, Celery và Redis

**Trạng thái: Đã triển khai trong source (local); staging xem báo cáo phát hành riêng.** Theo baseline, mục 10–11 (cập nhật theo [ADR-006](../adr/006-consolidate-core-monolith.md)), job nội bộ dùng
Celery + Redis; sự kiện giữa service độc lập dùng Kafka. Xem
[baseline](../architecture-baseline.md).
Compose root local/staging khai báo `core-worker` (Celery worker + Beat nhúng cho `apps/core-service`), cùng các worker độc lập của `integration-service`, `notification-service` còn AI chat chạy trong process API, có migration Alembic trước startup. Có broker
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

Service độc lập sở hữu nghiệp vụ cũng sở hữu mã task, trạng thái và kết quả job (Integration xử lý đồng bộ GitHub, Notification gửi email). Không tạo service worker dùng chung để truy cập chéo database giữa các service độc lập.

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

Baseline mục 17 minh họa `config/celery.py` trong Django service. AI hiện
không có Celery; lượt chat chạy tạm trong API. Nếu cần hàng đợi chat bền vững
sau này, phải chốt contract và kiểm thử riêng trước khi đưa vào vận hành.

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

### Lượt chat tạm của AI Service

Pipeline request/dispatcher/Celery/completion cũ đã gỡ. Chat dùng tác vụ
`asyncio` trong API; trạng thái, idempotency và kết quả lượt ở RAM theo TTL,
mất khi process dừng. PostgreSQL chỉ giữ kế hoạch cấu trúc. Không suy ra khả
năng phục hồi job, giao lại hoặc dead-letter từ pipeline trước đây. Xem
[vòng đời chat](../../ai-service/request-lifecycle.md).

### Phân loại retry và dead-letter

- Retry lỗi tạm thời như timeout mạng, rate limit hoặc provider chưa sẵn sàng
  theo backoff tăng dần, jitter và số lần giới hạn. Lỗi quyền/input không
  được retry như lỗi hạ tầng.
- Phân biệt retry giao task, retry thực thi và revise output. Workflow AI hiện có budget riêng; không suy ra có retry Celery cho chat.
- Job hết retry phải lưu lỗi cuối và trạng thái `failed`. Worker chết hoặc
  request bị kẹt cần cơ chế phát hiện/phục hồi và thời hạn chờ queue riêng.
- Dead-letter lưu thông điệp không xử lý được cùng thông tin lỗi để điều tra
  và replay có kiểm soát. Không giả định Celery + Redis tự tạo DLQ; nơi lưu,
  retention và quy tắc replay phải được đặc tả/test. Kafka event lỗi có quy
  tắc cách ly riêng trong [Kafka](kafka.md).

## Trả kết quả cho client

Job dài có thể dùng `202` kèm ID và endpoint xem trạng thái. Nếu chọn polling,
client gửi GET mới để lấy kết quả; nếu cần chủ động thông báo, phải thiết kế
SSE/WebSocket riêng. Kafka không tự gửi response HTTP thứ hai cho request
đã kết thúc. Chat AI hiện có GET trạng thái lượt và SSE; lượt chạy tạm trong
API, không dựa vào queue hoặc Kafka để trả kết quả. Contract hiện hành ở
[AI Chat](../../../contracts/api/ai-chat-v1.yaml).

## Kiểm thử khi triển khai

Kiểm tra thành công, lỗi có thể retry/không thể retry, thông điệp trùng,
timeout, worker dừng giữa chừng và broker tạm ngừng. Kiểm tra quyền trên API
tạo/xem job và xác nhận job chỉ truy cập dữ liệu của service sở hữu.

Với chat AI, kiểm tra phân quyền, timeout/ngân sách, hủy lượt, process dừng,
TTL, stream và kế hoạch cấu trúc; không coi test job Celery cũ là nghiệm thu
chat hiện hành.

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
