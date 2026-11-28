# Job nền, Celery và Redis

**Trạng thái: Một phần.** Theo baseline, mục 10–11, job nội bộ dùng
Celery + Redis; sự kiện giữa service dùng Kafka. Xem
[baseline](<../architecture-baseline.md>).
Compose root local/staging đã khai báo Celery worker và dispatcher của AI,
cùng migration Alembic trước startup. Work và Classroom cũng đã có publisher
worker/Beat/consumer trong Compose với cùng image API theo service. Có broker
trong hạ tầng không chứng minh job của mọi
service đã được triển khai. Xem [cách chạy AI local](local-development.md#chạy-riêng-pipeline-ai-từ-root).

Riêng Identity dùng command `publish_identity_outbox --watch` gửi outbox trực tiếp
lên Kafka dùng chung, không dùng Celery/Beat cho bước chuyển sự kiện này theo yêu cầu
đơn giản hóa hiện tại. Chi tiết tại [Identity](../../identity-service/README.md).
Publisher local dùng cùng `image`, `build` và `env_file` với API. Healthcheck local
và staging kiểm đúng process `publish_identity_outbox --watch` tại PID 1; đây chỉ là
kiểm tra process đang sống, không chứng minh Kafka nhận event hoặc backlog đã được xử lý.

## Quyền sở hữu job

Classroom `drain_outbox` gửi sự kiện theo lớp; Work gửi theo dự án. Beat gọi
publisher mỗi 5 giây. Sau tạo Project, Work giao `recover_project_membership`
với ID dự án, đọc ảnh chụp bằng credential dịch vụ; không lưu Bearer. Task
`recover_active_memberships` quét dự án hoạt động mỗi 300 giây để phục hồi khi
giao task sau commit bị lỗi hoặc process chết. Không thêm bảng job/dispatcher
cho đường phục hồi này. Xem [mã task](../../../apps/work-service/apps/projects/tasks.py),
[cấu hình Work](../../../apps/work-service/config/settings/base.py),
[cấu hình Classroom](../../../apps/classroom-service/config/settings/base.py).

Service sở hữu nghiệp vụ cũng sở hữu mã task, trạng thái và kết quả job.
Ví dụ: Integration xử lý đồng bộ GitHub, Notification gửi email, service
nghiệp vụ chạy deadline scan hoặc dọn dữ liệu. Không tạo service worker dùng
chung để truy cập database của tất cả service.

Phía Work có task `apps.integrations.tasks.recover_connections` trên queue
`work-publisher` sẵn có; Beat quét mỗi 10 giây. Operation trong PostgreSQL
là nguồn bền vững để confirm/abort sau lỗi giao task. Tắt nhận lệnh mới không
dừng recovery; xem [giới hạn retry và vận hành](../../project-service/github-integration.md#ghi-dữ-liệu-và-phục-hồi).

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

Sau tạo Project, Work giao `recover_project_membership`
với ID dự án, đọc ảnh chụp bằng credential dịch vụ; không lưu Bearer. Task
`recover_active_memberships` quét dự án hoạt động mỗi 300 giây để phục hồi khi
giao task sau commit bị lỗi hoặc process chết. Không thêm bảng job/dispatcher
cho đường phục hồi này. Xem [mã task](../../../apps/work-service/apps/projects/tasks.py),
[cấu hình Work](../../../apps/work-service/config/settings/base.py).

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
