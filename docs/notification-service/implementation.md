# Hướng dẫn tích hợp Notification Service

Tài liệu này hướng dẫn các service phát sự kiện, Notification xử lý và Web đọc thông báo. Contract máy đọc được là nguồn chuẩn về cấu trúc: [API public và schema Notification](../../contracts/api/notification-service-v1.yaml), [API nội bộ](../../contracts/api/notification-internal-v1.yaml), [danh mục schema event](../../contracts/events/README.md). Tài liệu vận hành về biến môi trường, lệnh và rollout nằm tại [operations.md](operations.md); không lặp cấu hình triển khai ở đây.

## Hiện trạng và phạm vi

| Phần | Trạng thái | Bằng chứng / giới hạn |
| --- | --- | --- |
| Consumer Identity và Work, kiểm schema, inbox chống trùng và quarantine | Đã triển khai | `notifications/services.py`, `management/commands/consume_notifications.py`; smoke local được ghi tại [verification.md](verification.md). |
| Resolve quyền hiện tại qua Identity/Work, in-app, preference email, API public | Đã triển khai | Client và API trong `notifications/`; endpoint domain trong Identity và Work. |
| Producer outbox cho ba event mail Identity và năm event Work | Đã triển khai | Schema chuẩn tại `contracts/events/`; contract tests producer trong từng service. |
| Web Notification với API thật | Đã triển khai | Bật bằng `notifications` trong `VITE_REAL_SERVICES`; polling khi tab hiển thị. |
| Identity/Work thật → Kafka → Notification → SMTP TLS kiểm thử | Đã triển khai và kiểm chứng local | [Smoke domain](../../scripts/smoke_notification_domains.py) đạt; reset/kích hoạt dùng link từ thư thực tế, giữ chính sách tạm đăng ký/import. |
| Gmail và staging | Một phần | Bản kiểm chứng ghi nhận Gmail toàn tuyến ngày 28/11/2026; Inbox/Spam và VPS staging chưa xác minh. Các khả năng email mới cần kiểm chứng riêng. |
| Yêu cầu mail chung và cảnh báo lỗi cuối | Đã triển khai trong source | Nguồn `requests` trong consumer chung (giữ `--source requests` cho thao tác riêng); Core phát email đăng nhập/cảnh báo DLQ, Integration phát cảnh báo job lỗi cuối, AI phát cảnh báo khi `PROVIDER_UNAVAILABLE`. Runtime xem verification. |

Quy trình xử lý hiện tại: producer ghi outbox cùng transaction nghiệp vụ; publisher chuyển event lên topic; consumer validate và lưu inbox/quarantine rồi commit Kafka offset. Beat mỗi 5 giây gọi dispatcher không kèm tham số; dispatcher đọc các inbox/delivery ID từ PostgreSQL và xử lý trực tiếp trong task. Redis/Celery là cơ chế job nội bộ, không phải nơi giữ payload event hay token.

## Chính sách tạm cần giữ

Khi `IDENTITY_REQUIRE_EMAIL_ACTIVATION=false`, đăng ký/import tiếp tục dùng
chính sách ACTIVE/verified tạm; import dùng email chuẩn hóa làm mật khẩu ban đầu.
Khi cờ bật, tài khoản pending và thư kích hoạt được xử lý theo Core. Bộ template
không thay đổi chính sách tài khoản hoặc sinh/kiểm tra token. `identity.activation.requested` tiếp tục phục vụ tài khoản
pending cũ; yêu cầu quên mật khẩu vẫn phát `identity.password_reset.requested`.
Nguồn hành vi tại [đăng ký](../../apps/core-service/apps/authentication/serializers/registration.py)
và [cấp sinh viên](../../apps/core-service/apps/accounts/services/provisioning.py) (trong `apps/core-service` theo [ADR-006](../system/adr/006-consolidate-core-monolith.md)).

API Notification chia theo trách nhiệm: [views](../../apps/notification-service/notifications/views.py)
 nhận HTTP, [serializers](../../apps/notification-service/notifications/serializers.py)
 kiểm tra đầu vào, [queries](../../apps/notification-service/notifications/queries.py)
 đọc theo quyền hiện tại và [urls](../../apps/notification-service/notifications/urls.py)
 đăng ký route. Lỗi framework trả tiếng Việt qua
[exception handler](../../apps/notification-service/notifications/exception_handler.py),
 giữ HTTP status, header và cấu trúc phản hồi. Resolver Work nằm tại
[truy vấn thông báo Task](../../apps/core-service/apps/tasks/queries/notifications.py), view chỉ tiếp nhận
 yêu cầu và trả kết quả.

Template text giữ nguyên URL và dấu `&` trong query string; không dùng HTML
escaping cho thư `text/plain`. Template HTML vẫn escape nội dung và thuộc
tính link. Hai phần MIME phải dẫn đến cùng thao tác reset/kích hoạt; không
chỉ kiểm URL trước render mà bỏ qua nội dung thư thực tế.

## Trách nhiệm theo service

| Thành phần | Trách nhiệm |
| --- | --- |
| Identity | Sở hữu tài khoản, trạng thái và địa chỉ liên hệ; phát event mail qua outbox. Cung cấp danh bạ notification và endpoint kiểm phiên. Không giao Notification quyền đọc database Identity. |
| Work | Sở hữu Project, Task, Comment và quyền thành viên; phát event nghiệp vụ qua outbox và trả kết quả resolve theo quyền/trạng thái hiện tại. Không giao Notification quyền đọc database Work. |
| Notification | Sở hữu inbox, notification, preference email và delivery; validate event theo schema, chống trùng, gọi resolver trước khi hiển thị/gửi, quản lý API và gửi mail. Không trở thành nguồn sự thật cho domain. |
| Web | Gọi API public bằng phiên người dùng; hiển thị danh sách/badge, đánh dấu đọc và cập nhật preference. Không gọi API nội bộ bằng service token. |
| Service tương lai | Chỉ phát dữ liệu nghiệp vụ do service sở hữu. Cần đăng ký topic/consumer và hợp đồng cụ thể; không giả định Notification tự consume mọi topic. |

Integration Service là service duy nhất gọi GitHub API. Notification không gọi GitHub, không suy ra event GitHub/AI từ schema hiện có.

## Kafka và envelope

Compose chạy một `notification-consumer` bằng lệnh không `--source` cho cả
Identity, Work và requests. Đây là một process với vòng đọc luân phiên và ba
Kafka client độc lập khi cả ba nguồn bật, không gộp consumer group. Cờ nguồn
vẫn được kiểm riêng, nguồn tắt không tạo client; tất cả tắt thì process chờ.
Lỗi một nguồn làm process lỗi và Docker khởi động lại chung; SIGINT/SIGTERM
đóng mọi client. Offset vẫn commit đồng bộ sau lưu inbox/cách ly của từng
message. **Runtime local cô lập đã kiểm chứng** theo
[snapshot 09/12/2026](verification.md#consumer-chung-cho-ba-nguồn-09122026); phạm vi còn thiếu gồm staging/Gmail,
Compose dưới `256M` và domain HTTP thật. Thao tác chuyển đổi ở
[runbook](operations.md#chuyển-từ-ba-consumer-cũ-sang-consumer-chung).

Cấu hình hiện tại dùng topic `utask.identity.events` và `utask.work.events`; consumer group mặc định lần lượt là `notification-identity-v1` và `notification-work-v1`. Đây là tên mặc định, không phải danh sách topic tự khám phá. Trong container,
settings đọc `KAFKA_IDENTITY_TOPIC`, `KAFKA_WORK_TOPIC`,
`NOTIFICATION_IDENTITY_KAFKA_GROUP`, `NOTIFICATION_WORK_KAFKA_GROUP`. Khi dùng
Compose, root `.env` đặt `IDENTITY_KAFKA_TOPIC` và `WORK_KAFKA_TOPIC`; mapping
`infra/env/notification-service.env` chuyển sang hai tên topic runtime trên. Offset chỉ commit sau khi event được bàn giao bền vững; lỗi gửi mail không giữ
Kafka offset lại. Event hợp lệ ngoài allowlist hiện được bỏ qua, không tạo
notification; event sai schema/version được cách ly bằng metadata/fingerprint,
không lưu raw payload không tin cậy.

Envelope Work có các trường chuẩn như `event_id`, `event_type`, `event_version`, `aggregate_id`, `occurred_at`, `trace_id`, `producer`, `project_id`, `entity_version`, `project_sequence`, `data`. Ví dụ hợp lệ theo schema `task.assigned` (mọi UUID dưới đây là giá trị giả cố định):

```json
{
  "event_id": "11111111-1111-4111-8111-111111111111",
  "event_type": "task.assigned",
  "event_version": 1,
  "aggregate_id": "22222222-2222-4222-8222-222222222222",
  "occurred_at": "2026-10-20T09:30:00Z",
  "trace_id": "33333333-3333-4333-8333-333333333333",
  "producer": "work-service",
  "project_id": "44444444-4444-4444-8444-444444444444",
  "entity_version": 7,
  "project_sequence": 18,
  "data": {
    "task_id": "22222222-2222-4222-8222-222222222222",
    "actor_user_id": "55555555-5555-4555-8555-555555555555",
    "recipient_ids": ["66666666-6666-4666-8666-666666666666"]
  }
}
```

Đây là event domain; nó không phải request kiểm phiên. Identity mail cũng dùng envelope Kafka riêng, còn `data.secret` là ciphertext có hạn dùng, không phải bearer/session token. Ví dụ rút gọn dưới đây thể hiện hình dạng; giá trị base64 giả không dùng được để giải mã:

```json
{
  "event_id": "77777777-7777-4777-8777-777777777777",
  "event_type": "identity.activation.requested",
  "event_version": 1,
  "aggregate_id": "66666666-6666-4666-8666-666666666666",
  "occurred_at": "2026-10-20T09:30:00Z",
  "trace_id": "88888888-8888-4888-8888-888888888888",
  "producer": "identity-service",
  "aggregate_type": "user",
  "data": {
    "user_id": "66666666-6666-4666-8666-666666666666",
    "email": "user@example.test",
    "expires_at": "2026-10-20T10:30:00Z",
    "secret": {
      "key_id": "mail-key-v1",
      "expires_at": "2026-10-20T10:30:00Z",
      "nonce": "AAAAAAAAAAAAAAAA",
      "ciphertext": "AAAAAAAAAAAAAAAAAAAAAA=="
    }
  }
}
```

`contracts/events/README.md` liên kết schema chuẩn cho tám event domain cũ và hai event yêu cầu chung. Không sửa bản schema đóng gói trong Notification thay cho contract chuẩn, và không thêm schema giả cho event chưa được chốt.

## API nội bộ Identity và Work

Cả hai API nội bộ chỉ dành cho mạng backend. Request Notification gọi chúng bằng `X-Service-Token: <NOTIFICATION_SERVICE_TOKEN>`; Identity và Work cùng kiểm token này qua `NOTIFICATION_SERVICE_TOKEN`. Giới hạn danh sách user và batch là 100 phần tử. User không tồn tại/đã xóa có thể bị lược khỏi kết quả contacts; resolver Work trả `eligible: false` nếu không còn quyền hoặc event không còn đúng. Lỗi phụ thuộc khiến Notification fail closed và API public không trả nội dung chưa xác minh.

Lấy liên hệ hiện hành từ Identity:

```http
POST /api/v1/internal/users/notification-contacts
X-Service-Token: <NOTIFICATION_SERVICE_TOKEN>
Content-Type: application/json
```

```json
{"user_ids":["66666666-6666-4666-8666-666666666666"]}
```

```json
{"users":[{"user_id":"66666666-6666-4666-8666-666666666666","email":"user@example.test","display_name":"Nguyen An","account_status":"ACTIVE"}]}
```

Resolve một thông báo Work:

```http
POST /api/v1/internal/notifications/resolve
X-Service-Token: <NOTIFICATION_SERVICE_TOKEN>
Content-Type: application/json
```

```json
{"user_id":"66666666-6666-4666-8666-666666666666","event_type":"task.assigned","project_id":"44444444-4444-4444-8444-444444444444","data":{"task_id":"22222222-2222-4222-8222-222222222222","actor_user_id":"55555555-5555-4555-8555-555555555555","recipient_ids":["66666666-6666-4666-8666-666666666666"]}}
```

```json
{"eligible":true,"title":"Bạn được giao công việc","body":"UT-18: Chuẩn bị bản phát hành","target":{"kind":"board-issue","projectId":"44444444-4444-4444-8444-444444444444","issueKey":"UT-18"}}
```

Resolve batch giữ nguyên thứ tự từng item, tối đa 100:

```json
{"items":[{"user_id":"66666666-6666-4666-8666-666666666666","event_type":"task.assigned","project_id":"44444444-4444-4444-8444-444444444444","data":{"task_id":"22222222-2222-4222-8222-222222222222","actor_user_id":"55555555-5555-4555-8555-555555555555","recipient_ids":["66666666-6666-4666-8666-666666666666"]}}]}
```

```json
{"results":[{"eligible":true,"title":"Bạn được giao công việc","body":"UT-18: Chuẩn bị bản phát hành","target":{"kind":"board-issue","projectId":"44444444-4444-4444-8444-444444444444","issueKey":"UT-18"}}]}
```

Header `X-Service-Key` phục vụ endpoint Identity kiểm phiên ở `/api/v1/internal/auth/session-status`; request đó dùng Bearer JWT người dùng và `IDENTITY_NOTIFICATION_SERVICE_KEY`. Giá trị dedicated này không lấy từ `IDENTITY_SERVICE_KEYS` cho caller Notification. Không tráo `X-Service-Key` với `X-Service-Token`.

## API public và Web

Web dùng prefix `/api/notifications/`, Bearer phiên người dùng: `GET /` trả 25 mục/trang và nhận `page`, `read=true|false`; `GET /unread-count`, `POST /{notification_id}/read`, `POST /read-all`, `GET/PATCH /preferences` là các thao tác còn lại. Chi tiết request/response và schema theo [OpenAPI public](../../contracts/api/notification-service-v1.yaml). API xác minh phiên với Identity và kiểm quyền Work trước khi trả nội dung; khi không gọi được dependency thì trả lỗi thay vì nội dung cũ.

Để Web dùng API thật, thêm `notifications` vào danh sách phân tách dấu phẩy `VITE_REAL_SERVICES` rồi build lại ứng dụng. Danh sách và unread count polling mỗi 30 giây khi tab hiển thị; dừng polling nền. UI hỗ trợ badge, danh sách, đánh dấu đọc và preference. Không có WebSocket/SSE.

## Thêm service hoặc event mới

Trước khi triển khai, chốt chủ sở hữu dữ liệu, ý nghĩa người nhận, quyền hiện hành, retention và schema/version. Với mỗi event mới cần hoàn tất đồng bộ:

1. Producer ghi outbox cùng transaction thay đổi nghiệp vụ, phát envelope theo quy ước service và có test producer/outbox.
2. Đặt schema chuẩn trong `contracts/events/` sau khi contract được chốt; cập nhật kiểm tra schema Notification và adapter xử lý event.
3. Cung cấp resolver/domain endpoint để xác minh quyền và dữ liệu hiện tại; không để Notification đọc database service khác. Bổ sung contract, integration và failure tests.
4. Thêm cấu hình topic, ACL, consumer source/group riêng và cờ bật/tắt rõ ràng; sửa lệnh/điểm khởi chạy consumer có chủ đích. Hiện `consume_notifications` chọn các nguồn được bật; `--source` vẫn giới hạn riêng một trong `identity`, `work`, `requests`. Lệnh không tự khám phá topic.
5. Cập nhật runbook, tài liệu trạng thái, Web nếu contract public thay đổi; rollout producer và resolver đã deploy/kiểm tra trước khi bật consumer tương ứng.

Nếu event mới cần đổi ranh giới service, quyền dữ liệu hoặc luồng đồng bộ/bất đồng bộ, phải có quyết định kiến trúc trong tài liệu/ADR hiện hành trước khi coi là mục tiêu triển khai.

## Credential database hiện hành

Notification dùng `POSTGRES_USER`/`POSTGRES_PASSWORD` chung từ `database.env`,
như Identity/Work/Classroom; database nghiệp vụ vẫn tách bằng
`NOTIFICATION_DB_NAME` → `DATABASE_NAME`. Không cung cấp hoặc kiểm tra
`NOTIFICATION_DB_USER`/`NOTIFICATION_DB_PASSWORD` riêng. Cấu hình này theo yêu
cầu đơn giản hóa hiện tại; không suy ra đã tách quyền PostgreSQL theo service.
Chạy Python ngoài Compose dùng `DATABASE_NAME` và `POSTGRES_*` tương tự Work.

## Triển khai theo thứ tự

1. Chuẩn bị contract/schema, outbox và resolver; kiểm tra ACL/topic, network backend và cấu hình secrets theo [runbook](operations.md).
2. Deploy provider Identity/Work có endpoint tương thích trước, rồi migration và các process Notification theo runbook. Giữ các cờ nhận event tắt.
3. Kiểm tra health, dependency và producer/outbox. Bật cờ consumer Identity hoặc Work tương ứng sau khi producer, topic và resolver đã sẵn sàng; bật email riêng theo kế hoạch vận hành.
4. Thêm `notifications` vào `VITE_REAL_SERVICES` sau khi API public sẵn sàng, giữ các service đang bật, ví dụ `auth,classroom,work,notifications`; build/deploy lại Web.
5. Theo dõi lag, inbox/delivery status và lỗi resolver. Nghiệm thu Gmail hoặc staging riêng theo [verification.md](verification.md); SMTP ACK riêng không chứng minh thư tới inbox hay toàn tuyến đã đạt.

Lệnh khởi động, migrations, biến môi trường đầy đủ, cấu hình broker/SMTP và replay được duy trì duy nhất trong [operations.md](operations.md).


## Template và yêu cầu email dùng chung

**Đã triển khai trong source; việc bật và bằng chứng runtime theo verification/runbook.**
Tất cả mẫu thư nằm tại `notifications/templates/mail/v1/`, dựng qua
`notifications/mail_templates.py`; mỗi loại có tiêu đề, HTML và text riêng.
Các mẫu: `password_reset`, `activation`, `student_activation`, `student_account_created`, `login_alert`,
`otp`, `deadline`, `assignment`, `mention`, `feedback`, `deadletter_digest`.
HTML escape dữ liệu đầu vào; bản text giữ nguyên URL. Không nhận HTML/đường dẫn
mẫu từ service phát. Hạn dùng và quyền phải được kiểm trước khi render/gửi.

Các email Identity/Work hiện có giữ event và resolver cũ, chỉ đổi mẫu; không
phát đồng thời yêu cầu chung cho cùng nghiệp vụ. Work vẫn sở hữu nội dung/ngữ
cảnh nghiệp vụ hiện hành; Notification sở hữu bố cục và cách trình bày email.

Topic mới mặc định `utask.notification.requests`, group
`notification-requests-v1`. Hai schema chuẩn:
[notification.email.requested](../../contracts/events/notification.email.requested.v1.json)
và [notification.deadletter.reported](../../contracts/events/notification.deadletter.reported.v1.json).
Envelope chung gồm `event_id`, `event_type`, `event_version=1`, `producer`,
`occurred_at`, `trace_id`, `data`; không bắt producer thêm `aggregate_id` legacy.
Consumer lưu Inbox/quarantine trước commit offset; producer cần Outbox.

`notification.email.requested` hiện chỉ cho producer `identity-service` và các
mẫu tài khoản `password_reset`, `activation`, `student_activation`, `student_account_created`, `login_alert`,
`otp`. `data` gồm `template_key`, `template_version=1`, `user_id`, `email`,
`expires_at`, `context`, `secret`. Địa chỉ hiện tại phải còn khớp `data.email`.
Không dùng yêu cầu chung để bỏ qua resolver/quyền Work.

- Đăng nhập: `context` có `logged_in_at`, `ip_address`, `device_name`; `secret=null`.
  Core ghi yêu cầu cùng transaction tạo phiên, hết hạn sau 24 giờ; refresh và
  đăng nhập thất bại không phát email. SMTP/Kafka không nằm trong transaction login.
- Tài khoản sinh viên mới không yêu cầu kích hoạt: Core phát `student_account_created` khi tạo tài khoản ACTIVE, cùng giao dịch tạo tài khoản và khi `NOTIFICATION_REQUESTS_ENABLED=true`. `context={}`, `secret=null`, hạn gửi 24 giờ. Mẫu thư hiển thị email đăng nhập, mật khẩu ban đầu bằng email chuẩn hóa, URL `/login` từ `NOTIFICATION_FRONTEND_URL` và hướng dẫn đổi mật khẩu. Không nhận mật khẩu hoặc URL tùy ý từ producer. Tài khoản đã tồn tại, dòng lỗi và lần xử lý lại không phát thêm thư. Khi gửi, Notification kiểm tra tài khoản vẫn ACTIVE và email hiện hành còn khớp; thư nhắc dùng mật khẩu hiện tại nếu sinh viên đã đổi. Nhánh yêu cầu kích hoạt giữ `identity.student.imported` hiện có và không gửi đồng thời thư này. Cờ `NOTIFICATION_EMAIL_ENABLED` phải bật và consumer `requests`/worker phải chạy để gửi thật; trạng thái SMTP chấp nhận không chứng minh thư đã vào hộp thư.
- OTP: `context` có `purpose`; `secret` mã hóa JSON `{code}`.
  Notification chỉ gửi mã, không cấp/kiểm tra mã, không quyết định thao tác đã xác minh.
  Chưa thêm API OTP tại Core trong đợt này; kiểm thử consumer dùng fixture mã hóa.
- Reset: context rỗng; secret chứa `{uid, token}`. Kích hoạt/import: context rỗng,
  secret chứa `{key}`. URL dựng từ frontend origin cấu hình, không lấy URL tùy ý.

Secret có `key_id`, `expires_at`, `nonce` base64 12 byte và `ciphertext` AES-256-GCM.
AAD cho **yêu cầu chung** là JSON compact theo đúng thứ tự:
`[event_id,event_type,user_id,expires_at,template_key,template_version]`.
AAD event Identity legacy vẫn gồm bốn phần cũ, không đổi. Khóa lấy từ key ring;
secret chỉ giải mã trước gửi và bị xóa khi hết hạn hoặc delivery kết thúc.
Replay thư hết hạn/đã xóa secret phải yêu cầu service nghiệp vụ phát event mới.

## Cảnh báo dead letter liên service

`notification.deadletter.reported.data` chỉ chứa `failure_id`, `error_code`,
`reference`, `attempts`. Không gửi nội dung lỗi thô, payload gốc, token hoặc SQL.
Consumer chống trùng cả event ID và `(producer,failure_id)`.

- Core ghi cảnh báo sau Kafka DLQ ACK và trước commit offset nguồn; ID ổn định
  theo topic/partition/offset, giữ Outbox hiện có.
- Integration ghi `NotificationOutboxEvent` cùng transaction chuyển GitHubJob
  sang FAILED. Publisher có lease, backoff và chỉ hoàn thành sau Kafka ACK;
  không dùng Outbox repository gắn thứ tự project cho cảnh báo vận hành.
- Notification lưu incident khi cách ly hoặc Inbox hết retry; các lỗi gửi
  email (`EmailDelivery` lỗi cuối, hết retry hoặc `delivery_unknown`) không tạo
  dead-letter incident và không gửi email cảnh báo cho vận hành. Bỏ qua kết quả
  nghiệp vụ như người nhận mất quyền, đổi email, tắt tùy chọn hoặc thư hết hạn.
- AI ghi `ai_notification_outbox` (`apps/ai-service`) qua cổng ứng dụng khi lượt
  chat thất bại do lỗi kết nối/không sẵn sàng AI provider (`PROVIDER_UNAVAILABLE`,
  không bao gồm `disallowed_tool_call`) và `NOTIFICATION_REQUESTS_ENABLED=true`,
  sau đó publisher nền trong API process phát `notification.deadletter.reported`
  lên Kafka (không lưu prompt/context/secret và không thêm Celery/worker).
  Runtime thật với Kafka/LLM/Notification chưa xác minh.

Notification gộp theo service + mã lỗi + khoảng nhận 5 phút (UTC). Event đến muộn
vào khoảng nhận mới, không sửa email đã tổng hợp. Digest ghi bền vững, khóa duy
nhất chống nhiều worker gửi trùng, giữ bản chụp nội dung khi thử lại. Thư gồm số
lỗi, thời gian và tối đa 20 mã tham chiếu; người nhận do cấu hình vận hành quyết
định, không do event. Không có lỗi mới thì không gửi. Lỗi gửi email (bao gồm
cả digest) không sinh cảnh báo email tiếp theo; `delivery_unknown` tiếp tục cần
đối soát thủ công.
