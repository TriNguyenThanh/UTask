# Kafka và transactional outbox

**Trạng thái: Một phần; đã có broker Compose, publisher/consumer `apps/core-service` (`core-worker`, `core-consumer`), `notification-service` và `integration-service` trong source.** Theo
[baseline](../architecture-baseline.md)
mục 9–11 và [ADR-006](../adr/006-consolidate-core-monolith.md), Kafka truyền domain/integration event giữa Core Modular Monolith và các dịch vụ vệ tinh (`notification-service`, `integration-service`, `ai-service`). REST vẫn dùng
cho command/query cần phản hồi trực tiếp; giao tiếp nội bộ giữa Identity, Classroom và Work chạy trực tiếp trong tiến trình `apps/core-service`; job nội bộ dùng
[Celery + Redis](background-jobs.md).

## Client và hợp đồng

Python service ưu tiên `confluent-kafka` theo baseline. Client có thể đổi nếu
có quyết định phù hợp, nhưng không làm thay đổi event contract. Đây là lựa
chọn đã có trong manifest và client của `core-service`, `notification-service`,
`integration-service` và `ai-service` (cho producer outbox dead-letter).

Danh mục sự kiện nằm trong [tài liệu hệ thống](../kafka-events.md).
Schema máy đọc được thuộc [`contracts/events/`](../../../contracts/events);
không publish JSON tùy ý hoặc tạo schema từ wildcard trong danh mục.

Broker Docker chuẩn bị các topic nghiệp vụ và DLQ cần thiết trước khi báo healthy qua mapping
`infra/env/kafka-startup.env`. Đây chỉ là khởi tạo broker local;
Kafka bên ngoài vẫn cần chuẩn bị topic riêng trước khi chạy consumer.

## Transactional outbox

Outbox là bản ghi thông điệp chờ gửi, được lưu cùng thay đổi nghiệp vụ trong
một transaction của database service sở hữu:

```text
Transaction: cập nhật dữ liệu + ghi outbox → COMMIT
    → Celery publisher worker → Kafka → consumer service khác
```

Publisher retry khi Kafka tạm ngừng. Có thể gửi trùng nếu process dừng sau
khi publish nhưng trước khi đánh dấu đã gửi; consumer phải xử lý lặp theo
`event_id` và cập nhật dữ liệu nhất quán. Không cam kết xử lý đúng một lần chỉ
vì có outbox. Django service dùng `transaction.atomic()`; AI dùng transaction
của lớp persistence đã chọn khi được triển khai.

Giai đoạn đầu dùng outbox + Celery publisher; Debezium CDC là lựa chọn mở
rộng khi có nhu cầu, không phải dependency bắt buộc của MVP.
Trong `apps/core-service`, toàn bộ sự kiện chờ phát của ba miền lõi (Identity, Classroom, Work) được lưu trong bảng `core_outbox_events` (`apps/messaging`) và phát lên Kafka bằng worker **`core-worker`** qua tác vụ Celery Beat `apps.messaging.tasks.drain_outbox` mỗi 2 giây. Broker dùng chung cho toàn hệ thống.

Với AI, event kết quả chỉ được phát khi đã có contract: application lưu kết
quả và outbox trong cùng transaction, publisher gửi Kafka sau commit. API
đọc kết quả từ persistence AI; không chờ event để cập nhật database. Publisher
gửi lại event không được chạy lại workflow/LLM.

## Consumer, bàn giao job và dead-letter

AI consumer chạy ngoài agent loop. Khi có use case/contract, consumer có thể
cập nhật projection hoặc gọi application tạo job; job đi qua bản ghi chờ giao
job → dispatcher → Redis → Celery worker của AI. Cần lưu dấu chống trùng
`event_id` cùng cập nhật/job một cách nhất quán trước khi commit offset.
Thông điệp giao lại không được tạo thêm job hoặc kết quả trùng. Xem
[giao job bền vững](background-jobs.md).

Retry consumer phải phân loại lỗi tạm thời và lỗi không thể xử lý, có backoff
và giới hạn. Event sai schema/version hoặc hết giới hạn xử lý phải được lưu
bền vững vào nơi dead-letter (thông điệp lỗi chờ điều tra), cùng thông tin nguồn
và lỗi cần thiết trước khi bỏ qua/commit offset. Cần chốt nơi lưu/topic,
retention và thao tác replay; không có topic DLQ mặc định được xác minh.
Replay phải qua validation và chống trùng, không bypass quyền hoặc budget.

Kafka thông báo thay đổi đã xảy ra; không dùng request/reply topic để kiểm
tra quyền hoặc lấy context đồng bộ. Các bước này dùng internal REST API của
service sở hữu. Event đổi quyền có thể làm mất hiệu lực cache, nhưng bản sao
context không thay quyết định quyền hiện hành. Pipeline chuẩn nằm tại
[kiến trúc AI](../../ai-service/architecture.md).

## Hiện trạng và vận hành

Giao tiếp giữa ba miền lõi Identity, Classroom và Work chạy trực tiếp trong tiến trình `apps/core-service` trên `core_db`. Kafka kết nối giữa Core Service và các dịch vụ vệ tinh theo các luồng sau:

| Luồng | Topic mặc định | Partition key | Consumer / DLQ hiện hành |
| --- | --- | --- | --- |
| Identity (mail & sự kiện tài khoản) | `utask.identity.events` | User UUID | `notification-service` (`notification-identity-v1`) |
| Work (giao việc, nhắc tên, hạn chót, phản hồi, chuyển trạng thái, tạo dự án) | `utask.work.events` | Project UUID | `notification-service` (`notification-work-v1`) |
| Classroom (thay đổi nhóm/thành viên) | `utask.classroom.events` | Class UUID | Dự phòng cho dịch vụ vệ tinh khi có hợp đồng (chưa đăng ký consumer Notification) |
| Integration (kết nối repo, tài khoản GitHub, tham chiếu commit/PR) | `utask.integration.events` | Project / User UUID | `core-consumer` (`python manage.py consume_integration`, profile `integration-service`) / `utask.work.integration.dlq` |

`core-consumer` chạy một tiến trình chuyên biệt (`consume_integration`) với group, offset và retry/DLQ riêng.

Luồng Integration → Core dùng envelope `payload` theo contract Integration,
khác `data` của Identity/Classroom/Work. Đã kiểm hai backend với Kafka test
riêng; GitHub/Identity trong phép thử là stub, không xác nhận staging/cloud.
Xem [cấu hình và kiểm chứng Work](../../core-service/work/github-integration.md).

Publisher (`core-worker`) chỉ ghi `published_at` sau delivery callback thành công, lỗi thử
lại tăng dần tối đa 300 giây và không gửi vượt đầu hàng lỗi cùng aggregate.
Consumer tắt auto commit/offset store; sự kiện không áp dụng được vào DLQ
và phải ACK trước commit offset. Lỗi dữ liệu/quyền không được đổi thành thành
công. Chưa có công cụ tự động replay DLQ cho Core; khi xử
lý lại, sửa nguyên nhân, giữ event ID/nội dung nghiệp vụ và đưa qua cùng
validation/chống lặp; không ghi thẳng database hoặc bỏ qua quyền.

Broker mặc định retention 7 ngày qua `KAFKA_LOG_RETENTION_MS`; áp dụng cả
topic nghiệp vụ/DLQ không có override. Topic có cấu hình riêng phải kiểm tra
thực tế. JSON Schema nằm trong `contracts/events/`; envelope Identity/Classroom/Work
dùng `data`, riêng Integration dùng `payload`.

Compose khai báo Kafka 3.9.0, cấu hình KRaft, volume và healthcheck. Ngoài
các luồng Core–Notification, Core–Integration và producer dead-letter của AI
nêu trên, chưa xác minh thêm consumer runtime khác. Production dùng Kafka bên ngoài theo baseline. Topic,
partition, consumer group, retention, replay và SLA cần quyết định/kiểm tra
riêng, không suy ra từ việc broker local khởi động được.

## Kafka bên ngoài

**Đã triển khai:** client Kafka của `core-service`, `notification-service`, `integration-service` và `ai-service` nhận địa chỉ cùng các
tùy chọn kết nối qua biến môi trường. Mọi client gửi sự kiện, nhận sự kiện và
gửi thông điệp lỗi (DLQ) trong mỗi service dùng cùng cấu hình kết nối của service đó.

Bỏ `kafka` khỏi `COMPOSE_PROFILES` trong `.env` của máy triển khai và điền
địa chỉ `KAFKA_BOOTSTRAP_SERVERS`. Khi đó Compose không khởi động broker Docker
và worker không bắt buộc chờ broker này. Chạy bằng lệnh Docker Compose thông
thường; deploy staging giữ cùng lựa chọn profile. Để dùng lại broker Docker,
thêm `kafka` vào `COMPOSE_PROFILES` và đặt địa chỉ `kafka:9092`.
Cách điền tài khoản/mật khẩu nếu cần nằm tại
[cấu hình môi trường](environment.md#chọn-kafka-docker-hoặc-kafka-bên-ngoài).

Trước khi chuyển, chuẩn bị các topic đang dùng trên broker bên ngoài:

- `utask.identity.events`, `utask.work.events`, `utask.classroom.events` cho các sự kiện phát từ `core-worker`.
- `utask.integration.events` và `utask.work.integration.dlq` khi bật `core-consumer` (`python manage.py consume_integration`); group mặc định `work-integration-connections-v1`.
- Quyền consumer group `notification-identity-v1` và `notification-work-v1` khi bật `notification-service`.

Danh sách trên theo client có trong checkout; cấu hình topic riêng phải khớp
giữa bên gửi và bên nhận. Thay đổi kết nối này không thêm consumer nghiệp vụ.

Cấp quyền gửi/nhận trên topic, ghi DLQ và sử dụng consumer group tương ứng.
Producer hiện bật gửi chống trùng (`enable.idempotence`), nên quyền phía
broker cũng phải cho phép cấu hình này. Cấu hình thời gian lưu trên nhà cung cấp;
`KAFKA_LOG_RETENTION_MS` chỉ cấu hình broker Docker, không thay được broker cloud.
Các địa chỉ broker trả về khi client lấy metadata cũng phải truy cập được từ VPS.

Chuyển địa chỉ không tự chuyển sự kiện cũ, consumer offset (vị trí đã đọc)
hoặc các tùy chọn topic. Nếu cần giữ lịch sử, lập kế hoạch chuyển dữ liệu riêng
trước khi đổi. Không xóa volume Kafka Docker để đổi sang cloud.


## Yêu cầu email và báo lỗi cuối cho Notification

**Đã triển khai trong source, mặc định tắt.** Topic bổ sung
`utask.notification.requests` nhận `notification.email.requested` (Identity)
và `notification.deadletter.reported` (Core/Integration/AI). Notification có
consumer group `notification-requests-v1`, lưu bền vững trước commit. Lỗi cục
bộ Notification (cách ly và Inbox hết retry) được lưu trực tiếp tại database của
Notification. AI ghi `ai_notification_outbox` và phát qua tác vụ nền khi lỗi
kết nối/không sẵn sàng AI provider (`PROVIDER_UNAVAILABLE`); runtime thật chưa xác minh.
[Hợp đồng và xử lý](../../notification-service/implementation.md) và
[cấu hình vận hành](../../notification-service/operations.md) là nguồn chuẩn; các topic/domain event cũ giữ nguyên.
