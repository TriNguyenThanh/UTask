# Vận hành Notification

## Cấu hình và khởi động

Dùng các biến mẫu trong [`.env.example`](../../.env.example); không commit secret.
Đặt `NOTIFICATION_DB_NAME` và `NOTIFICATION_DJANGO_SECRET_KEY`. Notification
nhận `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_USER`, `POSTGRES_PASSWORD`
từ `infra/env/database.env`, giống Identity/Work/Classroom; tên database được
mapping thành `DATABASE_NAME` trong container. Không dùng
`NOTIFICATION_DB_USER`/`NOTIFICATION_DB_PASSWORD`; các dòng cũ trong `.env`
có thể xóa vì không còn được đọc.

Bootstrap chỉ tạo database còn thiếu, không tạo role riêng, đổi owner hoặc
thu hồi quyền theo Notification. Không còn điều kiện bắt username Notification
khác tài khoản PostgreSQL chung, kể cả khi các biến legacy vẫn tồn tại.
Volume đã từng tạo role/ACL theo cấu hình trước được giữ nguyên; thay đổi này
không xóa dữ liệu, role hoặc tự phục hồi grant. Không cần xóa volume để cập nhật.

`NOTIFICATION_SERVICE_TOKEN` khớp giữa Notification, Work và Identity.
`IDENTITY_NOTIFICATION_SERVICE_KEY` khớp giữa Notification và Identity, dùng
riêng cho kiểm phiên qua `X-Service-Key`. Caller `notification` đọc setting
riêng này, không lấy key từ mapping `IDENTITY_SERVICE_KEYS`.
Hai key trên là credential dịch vụ, không dùng làm Bearer hoặc chuyển cho Web.
Production yêu cầu Django secret và cả hai key có ít nhất 32 ký tự ASCII,
không có khoảng trắng đầu/cuối, kể cả khi consumer/email đang tắt. Hai API nội bộ chỉ gọi trên
mạng backend; gateway đã chặn đường `/api/v1/internal` của Work và Identity.

Điền `NOTIFICATION_MAIL_KEYS` là JSON mapping `key_id` → base64 khóa AES-256,
khớp `IDENTITY_MAIL_KEY_ID`/`IDENTITY_MAIL_KEY`. `NOTIFICATION_FRONTEND_URL` phải
là frontend thật, cùng origin đã cấu hình cho luồng kích hoạt/reset Identity.

Gmail dùng `NOTIFICATION_SMTP_HOST=smtp.gmail.com`, port `587`, STARTTLS và
`NOTIFICATION_SMTP_USERNAME`, `NOTIFICATION_SMTP_PASSWORD` (App Password),
`NOTIFICATION_FROM_EMAIL`. Tài khoản phải bật xác minh hai bước và cho phép
App Password. `NOTIFICATION_SMTP_USERNAME` phải là địa chỉ Gmail đầy đủ, không
chỉ tên trước dấu `@`. Không dùng mật khẩu đăng nhập Google thông thường.
[Thiết lập Google](https://support.google.com/mail/answer/185833).
Với host `smtp.gmail.com`, service bỏ dấu cách ASCII giữa các nhóm App Password;
password SMTP host khác được giữ nguyên. Không cần ghi secret vào tài liệu.
Quota `NOTIFICATION_EMAILS_PER_DAY` mặc định 100 là giới hạn vận hành bảo thủ,
không phải quota Google; chọn theo loại tài khoản và lưu lượng thực tế.

**Đã triển khai:** SMTP dùng `SSLContext(PROTOCOL_TLS_CLIENT)` với kho chứng chỉ
CA mặc định để xác minh chuỗi chứng chỉ và tên máy chủ. Đăng nhập và gửi nội dung
chỉ diễn ra sau khi STARTTLS thành công; chứng chỉ không tin cậy hoặc sai tên
máy chủ khiến kết nối thất bại trước các bước này. Kiểm thử
`tests/test_smtp_tls.py` dùng SMTP STARTTLS thật trên loopback, không gửi Gmail.
Kho CA vẫn nhận `SSL_CERT_FILE` của process, như SMTP fixture trong smoke;
chứng chỉ tự ký chỉ được chấp nhận khi được thêm rõ vào kho tin cậy kiểm thử.

Kafka dùng `KAFKA_*` chung, `IDENTITY_KAFKA_TOPIC`, `WORK_KAFKA_TOPIC` và các
nhóm `NOTIFICATION_IDENTITY_KAFKA_GROUP`, `NOTIFICATION_WORK_KAFKA_GROUP`.
Chuẩn bị topic/ACL trên Kafka ngoài; broker local đã có topic Identity/Work.
Không đổi group tùy ý vì có thể đọc lại lịch sử còn trong retention.

```bash
docker compose --profile notification-service up -d --build
```

Local giữ `notification-migrate` chạy một lần trước API, worker và consumer.
Staging chạy migration tường minh qua quy trình deploy, không giữ container
migration. Cả hai môi trường có ba container Notification chạy thường trực:
`notification-service` (API), `notification-worker` (Celery kèm Beat) và
`notification-consumer`. CI/release discovery nhận chúng từ manifest.
`healthz` kiểm kết nối DB; healthcheck consumer chỉ kiểm process, không chứng
minh kết nối Kafka, xử lý sự kiện hoặc gửi thư. Consumer chờ Kafka local hoàn
tất chuẩn bị topic khi profile `kafka` được bật; dependency này không bắt buộc
khi dùng broker bên ngoài.

**Đã triển khai; runtime local cô lập đã kiểm chứng.** Phạm vi và giới hạn ở
[snapshot 09/12/2026](verification.md#consumer-chung-cho-ba-nguồn-09122026); chưa nghiệm thu runtime Compose dưới `256M`,
Gmail hoặc staging cho bố trí gộp.
`notification-consumer` chạy `python manage.py consume_notifications` không
có `--source`: một vòng lặp đọc luân phiên các nguồn được bật, mỗi nguồn giữ
một Kafka client, topic và consumer group riêng. Các cờ
`NOTIFICATION_IDENTITY_ENABLED`, `NOTIFICATION_WORK_ENABLED`,
`NOTIFICATION_REQUESTS_ENABLED` vẫn độc lập, mặc định false. Không nguồn nào
bật thì process chờ và không tạo Kafka client. Offset được commit đồng bộ sau
khi lưu inbox hoặc metadata cách ly bền vững; không chờ SMTP.

Lỗi một nguồn làm process thoát lỗi; `restart: unless-stopped` khởi động lại
cả consumer, do đó cả ba nguồn cùng gián đoạn. SIGINT/SIGTERM đóng tất cả Kafka
client đã tạo. Vòng lặp xử lý tuần tự nên nguồn xử lý chậm có thể làm các nguồn
khác chậm theo; cần theo dõi lag từng group và bộ nhớ thực tế. Giới hạn consumer
giữ `256M`, chưa có phép đo để khẳng định mức tiết kiệm RAM hoặc đủ cho tải thật.
Tùy chọn `--source identity|work|requests` vẫn dùng được khi thao tác riêng;
chỉ khởi chạy có chủ đích sau khi dừng consumer gộp để tránh thành viên group
ngoài dự kiến.

### Chuyển từ ba consumer cũ sang consumer chung

Đây là hướng dẫn rollout, không phải bằng chứng đã triển khai. Giữ nguyên
Compose project, volume, topic và cả ba group ID đang dùng; không reset offset,
không dùng `down -v` hoặc xóa orphan của cả project. Chuẩn bị image mới hỗ trợ
lệnh không `--source` trước khi đổi Compose.

Trên staging, dùng `.env` của staging và image ghim theo digest qua
`staging-images.json` theo [quy trình CI/CD](../system/infrastructure/ci-cd.md).
File ghi đè phải có `notification-consumer` dùng cùng digest với API/worker;
không dùng file image cũ chỉ có ba tên consumer đã bỏ. Giữ
`UTASK_IMAGE_PREFIX`/`UTASK_IMAGE_TAG` để nội suy manifest gốc. Migration phải
hoàn tất theo quy trình deploy trước khi khởi động runtime mới. Mọi lệnh Compose
staging bên dưới phải giữ cả hai `-f`; không dùng lệnh Compose local trên VPS.

1. Kiểm tra cấu hình và tải image trước khi dừng các consumer đang chạy:

   ```bash
   docker compose -f docker-compose.staging.yml -f staging-images.json --profile notification-service config --quiet
   docker compose -f docker-compose.staging.yml -f staging-images.json --profile notification-service pull notification-service notification-worker notification-consumer
   ```

2. Dừng rồi xóa đúng ba container cũ trước khi tạo consumer mới. Manifest mới
   không còn định nghĩa chúng, nên chọn bằng nhãn project/service của Docker.
   Đặt `notification_project` bằng đúng project đang triển khai (mặc định root
   Compose là `utask`); xác minh project trước thao tác. Không dùng `rm -v`:

   ```bash
   notification_project=utask
   for service in notification-identity-consumer notification-work-consumer notification-requests-consumer; do
     container_ids=$(docker ps -aq --filter "label=com.docker.compose.project=$notification_project" --filter "label=com.docker.compose.service=$service") || exit 1
     for container_id in $container_ids; do
       docker stop "$container_id" && docker rm "$container_id" || exit 1
     done
   done
   ```

3. Sau migration, tạo lại ba runtime bằng image đã ghim và kiểm trạng thái:

   ```bash
   docker compose -f docker-compose.staging.yml -f staging-images.json --profile notification-service up -d --no-deps notification-service notification-worker notification-consumer
   docker compose -f docker-compose.staging.yml -f staging-images.json --profile notification-service ps
   ```

   Xác nhận ba container cũ không còn; theo dõi lag từng group, lỗi commit,
   inbox và delivery. Dữ liệu đang nhận lại sau lần dừng đi qua chống trùng inbox.
   Với local, thực hiện cùng bước dừng/xóa theo nhãn đúng project, rồi dùng lệnh
   local `docker compose --profile notification-service up -d --build` để giữ
   thứ tự migration một lần. Không chạy hai bộ Compose local/staging trên cùng
   project chỉ để thử rollout.

Nếu cần quay về bản cũ, dừng/xóa `notification-consumer` trước, dùng manifest và
image cũ đã ghim để khởi động lại ba consumer riêng, giữ các group ID và volume.
Đây là thay đổi bố trí process; không cần đổi schema hoặc hợp đồng sự kiện.

Mặc định ba cờ đều tắt. Bật lần lượt và recreate các container chịu ảnh hưởng
sau đổi cấu hình; restart không nạp lại môi trường Compose:

1. `NOTIFICATION_IDENTITY_ENABLED=true`: nhận mail Identity, kiểm inbox/expiry.
2. `NOTIFICATION_EMAIL_ENABLED=true`: kiểm thư tới mailbox thử và kết quả SMTP.
3. `NOTIFICATION_WORK_ENABLED=true`: nghiệm thu assignment/mention/deadline/feedback.
4. Thêm `notifications` vào `VITE_REAL_SERVICES`, build/deploy Web, kiểm badge/list.

Tắt `NOTIFICATION_EMAIL_ENABLED` dừng gửi mới, vẫn nhận/lưu sự kiện và in-app;
SMTP đang thực hiện có thể hoàn tất. Khi bật lại, mail quá hạn vẫn bị bỏ qua.
Không bật nhận lịch sử Identity để gửi hàng loạt trước kiểm tra expiry/quota.

## Điều tra và replay

Chạy `docker compose exec notification-service python manage.py notification_status`
để xem số lượng theo trạng thái và thời điểm pending lâu nhất, không xuất payload.
Theo dõi Kafka consumer lag, tuổi inbox/job pending, `failed`, `expired`,
`delivery_unknown`, retry và quota. Dùng status/counter, không xuất envelope
hoặc nội dung mail ra log. Log lỗi chỉ giữ mã phân loại, không giữ SMTP password.

```bash
docker compose exec notification-service python manage.py replay_notifications <inbox-id>
docker compose exec notification-service python manage.py replay_notifications <delivery-id> --email
```

Replay đi qua validation, quyền hiện tại và quota; chỉ áp dụng bản ghi lỗi còn
payload và còn trong thời hạn lưu. Với `delivery_unknown`, xác minh provider/
mailbox trước; `--confirm-unknown` là thao tác thủ công chấp nhận rủi ro gửi trùng,
không phải bước phục hồi tự động. Mail Identity đã bị dọn ciphertext hoặc hết
hạn phải được yêu cầu phát lại từ Identity để có event/token mới; không phục hồi
secret bằng chỉnh DB. Không replay trạng thái đã SMTP accept.

Không sửa event ID hoặc ghi trực tiếp DB để bỏ qua chống trùng. Bản ghi sai
schema/quarantine không tự replay vì không lưu payload không tin cậy; sửa
producer và phát sự kiện hợp lệ theo nghiệp vụ.

## Nghiệm thu

Chạy formatter/lint, pytest và `makemigrations --check --dry-run` bằng uv trong
service. Chỉ dùng database test riêng. Smoke runtime cần Kafka, Redis và
PostgreSQL kiểm thử riêng; script từ chối tên DB không kết thúc `_smoke_test`:

```bash
NOTIFICATION_SMOKE_DB_NAME=notification_smoke_test \
NOTIFICATION_SMOKE_DB_PASSWORD='<test-only-password>' \
apps/notification-service/.venv/bin/python scripts/smoke_notification_service.py
```

Port mặc định: PostgreSQL 55447, Redis 56387, Kafka 55449; cấu hình lại qua
`NOTIFICATION_SMOKE_DB_*`, `NOTIFICATION_SMOKE_REDIS`, `NOTIFICATION_SMOKE_KAFKA`.
Script tạo topic ngẫu nhiên và process tạm, không gửi Gmail. Cần tạo DB rỗng
trước mỗi lần chạy. SMTP fixture cấp chứng chỉ TLS tạm, không tắt xác minh TLS.

Gmail thật: gửi một yêu cầu reset/kích hoạt tới user kiểm thử, xác nhận người
nhận, link đúng frontend, token dùng được và không gửi lại khi Kafka giao trùng.
Ghi kết quả Gmail/staging riêng; SMTP fixture không chứng minh khả năng gửi Gmail.

## Nghiệm thu với Identity và Work thật

> [!WARNING]
> **Lưu ý sau [ADR-006](../system/adr/006-consolidate-core-monolith.md):** Ba dịch vụ lõi cũ đã hợp nhất vào `apps/core-service` (`core-service` + `core-worker` trên `core_db`, với Docker DNS aliases `identity-service`, `classroom-service`, `work-service`). Tuy nhiên, script [`scripts/smoke_notification_domains.py`](../../scripts/smoke_notification_domains.py) hiện tại vẫn tham chiếu bộ dịch vụ cũ (`identity-service`, `identity-publisher`, `work-service`, `work-publisher`, `work-beat`) và **chưa được cập nhật** sang `apps/core-service`. Để chạy kiểm chứng thực tế trên kiến trúc hiện hành, khởi động `core-service`, `core-worker` cùng profile `kafka` và `notification-service`:
>
> ```bash
> docker compose --profile kafka --profile notification-service up -d --build core-service core-worker
> ```
>
> Các lệnh build 3 image cũ bên dưới chỉ áp dụng làm tham chiếu lịch sử cho tới khi `scripts/smoke_notification_domains.py` được chuyển đổi sang `core-service`.

[Smoke domain](../../scripts/smoke_notification_domains.py) dùng cấu hình root
Compose được render từ `.env.example` và credential ngẫu nhiên, qua đúng ánh
xạ `infra/env/`. Script không đọc `.env`/`.env.staging`, không gửi thư ra ngoài.
Mỗi lần chạy tạo project Docker, database/volume và mạng riêng; cổng được Docker
cấp trên loopback. Source worktree được mount chỉ đọc vào image kiểm thử.

```bash
# Lịch sử trước ADR-006 (chờ cập nhật scripts/smoke_notification_domains.py sang apps/core-service):
docker build -t utask/identity-service:notification-verification apps/identity-service
docker build -t utask/work-service:notification-verification apps/work-service
docker build -t utask/notification-service:notification-verification apps/notification-service
apps/notification-service/.venv/bin/python scripts/smoke_notification_domains.py
```

Trên Windows dùng `apps/notification-service/.venv/Scripts/python.exe`. Script
thử API đăng ký/import và giữ chính sách tạm, giao việc, nhắc tên, nhắc hạn, chuyển
trạng thái, preference, mark-read, chống lặp, thu hồi quyền, quên mật khẩu và
kích hoạt tài khoản pending cũ. Liên kết trong thư SMTP TLS kiểm thử được dùng
để gọi confirm thật; phiên cũ sau reset phải bị từ chối. Project/membership
có sẵn và tài khoản pending cũ là fixture thuộc database service sở hữu,
không phải nghiệm thu luồng tạo lớp/nhóm của Classroom. Phản hồi giảng viên,
AI apply và `identity.student.imported` lịch sử có test contract/provider
riêng; không suy chúng đã được smoke chỉ từ kết quả script này.

Script dọn đúng project ngẫu nhiên của lần chạy trong `finally`. Khi Docker
không phản hồi, dọn có thể chưa hoàn tất; giữ tên project in đầu lượt để kiểm
tra sau khi Docker phục hồi. Không chạy `down -v` trên project đang có dữ liệu
của người dùng để sửa lỗi kiểm thử. Kết quả script không thay nghiệm thu Gmail,
Inbox, giao diện trình duyệt hoặc VPS/staging.


## Bật yêu cầu email chung và cảnh báo vận hành

Đặt `NOTIFICATION_REQUESTS_ENABLED=true` để Core phát email đăng nhập/cảnh báo
DLQ, Integration ghi/phát cảnh báo job FAILED, và Notification bật nguồn
`requests` trong `notification-consumer`. Cờ dùng chung mặc định false. Topic lấy từ
`NOTIFICATION_REQUESTS_TOPIC` (mặc định `utask.notification.requests`), mapping
Notification thành `KAFKA_REQUESTS_TOPIC`; group là
`NOTIFICATION_REQUESTS_KAFKA_GROUP` (mặc định `notification-requests-v1`).

Đặt `NOTIFICATION_DEADLETTER_ENABLED=true` và `NOTIFICATION_OPERATIONS_EMAILS`
là danh sách địa chỉ vận hành phân tách dấu phẩy để ghi lỗi cục bộ (cách ly sự
kiện và Inbox hết retry; lỗi gửi email không gửi mail cảnh báo và được theo dõi
qua `notification_status`) rồi tổng hợp gửi định kỳ.
Production kiểm định địa chỉ và yêu cầu danh sách không rỗng khi bật. Cờ email
`NOTIFICATION_EMAIL_ENABLED` vẫn quyết định có thực sự gửi SMTP hay không.
Không có người nhận thì không tạo digest; incident đã nhận vẫn giữ để xử lý sau.
Quota ngày dùng chung cho email nghiệp vụ và cảnh báo, cần theo dõi khi bật.

Deploy migrations Core/Integration/Notification, chuẩn bị topic và quyền Kafka
cho các producer/consumer trước khi bật cờ. Recreate các process chịu ảnh hưởng
sau thay env; không restart đơn thuần. Cờ mới tắt không thay luồng email cũ.
Không tự replay sự kiện lịch sử đã bị bỏ qua trước khi consumer hỗ trợ.

Xem thêm các incident chưa tổng hợp mà không xuất nội dung:

```bash
docker compose exec notification-service python manage.py notification_status --include-deadletters
```

Theo dõi thêm NotificationOutboxEvent còn chờ ở Integration và Outbox Core chưa
publish. Lỗi phát cảnh báo chỉ thử lại, không sinh cảnh báo lặp. Không đưa payload
lỗi hoặc secret vào log. Incident/digest đã bàn giao và kết thúc delivery giữ 90
ngày; bản ghi còn chờ không tự xóa. AI không cần biến hay migration mới ở đợt này.
