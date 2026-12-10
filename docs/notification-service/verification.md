# Kiểm chứng Notification

Các kết quả role riêng dưới đây là lịch sử lượt triển khai ban đầu. Sau yêu
cầu đổi sang credential PostgreSQL chung, cấu hình hiện hành được ghi tại
[operations](operations.md); không suy ra credential riêng vẫn còn được dùng.

## Kiểm tra sau khi dùng credential chung

- 61 test backend chạy qua trên PostgreSQL riêng cho kiểm thử, gồm cấu hình
  `DATABASE_NAME`/`POSTGRES_*` và trường hợp biến credential Notification cũ
  còn tồn tại nhưng không được dùng.
- 182 test hạ tầng qua; Compose local/staging cấp cùng credential PostgreSQL
  cho toàn bộ process Notification, vẫn chọn database Notification riêng.
- Bootstrap đã chạy trên PostgreSQL thật với username legacy trùng tài khoản
  chung; không còn lỗi khác username và không tạo role/ACL Notification.
- Smoke runtime Kafka/PostgreSQL/Redis/Celery/API/SMTP STARTTLS đã chạy lại
  thành công với credential chung; Identity/Work HTTP vẫn là stub. Image
  `utask/notification-service:shared-credentials-check` build thành công.

## Đã xác minh trong lượt triển khai ban đầu

- Docker image build được; migration chạy thành công trong container bằng role
  Notification riêng trên PostgreSQL kiểm thử.
- Bootstrap database chạy lặp an toàn. Role không có superuser/createdb/
  createrole/replication/bypassrls và bị từ chối kết nối Work DB.
- Test backend chạy PostgreSQL thật: dedupe, collision, savepoint rollback,
  tranh lease/quota, expiry, template, SMTP classification, API và quyền.
- Test producer validate đủ 8 schema bằng envelope thực từ outbox Identity/Work;
  đường manual/AI, transition đơn/lô, deadline, mention và teacher feedback có
  kiểm tra tương ứng.
- Web qua TypeScript/production build; test danh sách, badge, mark read/all,
  preferences, phân trang, polling/visibility/unmount và đổi tài khoản qua.
- Bộ hạ tầng gồm 182 test: 181 qua, một test cần fixture PostgreSQL riêng bị
  skip khi chạy mặc định; test fixture này được chạy riêng và qua PostgreSQL thật.
- Hai OpenAPI mới validate được; schema runtime so khớp schema chuẩn. Link nội
  bộ và file rỗng trong tài liệu thay đổi được kiểm tra.

## Smoke runtime local

Chạy [script](../../scripts/smoke_notification_service.py) với Kafka,
PostgreSQL, Redis, Celery worker/Beat, API Gunicorn và SMTP STARTTLS thật.
Chứng chỉ SMTP fixture được xác minh qua CA tạm; không tắt kiểm tra TLS.

Kết quả: Identity mail accepted; duplicate không gửi thêm; mail hết hạn không
gửi; mất phản hồi sau DATA chuyển `delivery_unknown` và không tự retry; Work
assignment tạo in-app/email; mark-read hoạt động; Work thu hồi eligibility thì
feed ẩn nội dung; event lỗi được cách ly trước commit Kafka.

**Giới hạn:** Identity/Work HTTP trong phép thử này là stub. Quyền và producer
thật được kiểm riêng qua integration test PostgreSQL, chưa có smoke ghép tất
cả container domain service. Không coi SMTP fixture là kết quả Gmail.

## Gmail thật

Người dùng cho phép gửi ba thư riêng có tiêu đề và nội dung `đi ngủ đi`.
Sau khi cập nhật username thành Gmail đầy đủ, SMTP Gmail trả ACK nhận thành
công cho cả ba người nhận. Credential đọc từ môi trường, không đưa vào source
hoặc log. Thử này gọi SMTP trực tiếp với cùng cấu hình STARTTLS để kiểm chứng
kết nối/quyền gửi; không phải toàn tuyến Kafka → Gmail và không tạo notification
nghiệp vụ trong database.

**Chưa xác minh:** thư đã tới Inbox/Spam phía người nhận; link kích hoạt/reset
Identity qua Gmail; staging/VPS; throughput/quota thực tế dài hạn. Không gửi
thêm thư để kiểm tra lại khi chưa có yêu cầu mới.

## Nghiệm thu tích hợp sau bàn giao ngày 22/10/2026

**Đã triển khai và kiểm chứng toàn tuyến local với Identity/Work thật.**
Kiểm trên `dev` nền `bb9c258`, gồm thay đổi worktree chưa commit. Giữ nguyên
chính sách tạm đăng ký/import và `.env`/`.env.staging`. Notification tiếp tục
dùng `DATABASE_NAME`/`POSTGRES_*` theo PR #76, không thêm credential riêng.

[Smoke domain](../../scripts/smoke_notification_domains.py) đã qua ở project
`utask-notification-smoke-6c71843308`: API Identity/Work thật → outbox → Kafka
→ inbox Notification → Celery/Redis → SMTP STARTTLS và API public qua Nginx.
Không dùng HTTP stub cho Identity hoặc Work. SMTP là mailbox kiểm thử cô lập,
có xác minh TLS, không gửi người nhận thật.

- Đăng ký vẫn ACTIVE/verified và không gửi mail kích hoạt; import vẫn ACTIVE,
  dùng email chuẩn hóa làm mật khẩu ban đầu và không phát mail kích hoạt.
- Giao việc tạo in-app/email; nhắc tên, nhắc hạn, chuyển trạng thái và tùy
  chọn email hoạt động. Mark-read/read-all và unread count đạt.
- Giao lại event không tạo thêm notification/email. Thu hồi membership khiến
  feed ẩn thông báo qua resolver Work thật.
- Đọc link reset từ nội dung thư text thực tế, confirm thành công, đăng nhập
  bằng mật khẩu mới được và phiên cũ trả 401. Link kích hoạt tài khoản pending
  cũ đọc từ thư cũng confirm và đăng nhập được.
- API gateway chặn đường nội bộ, kiểm auth/validation đạt.

Hai lỗi phát hiện và đã sửa: template text escape `&` thành `&amp;` làm hỏng
query link reset; consumer chạy trước khi Kafka local chuẩn bị topic xong.
Text template giữ URL nguyên vẹn, HTML vẫn escape. Consumer chờ Kafka healthy
khi profile local bật; Kafka ngoài không phụ thuộc container broker local.

Kiểm tra bổ sung:

- Notification: 66 test PostgreSQL qua sau pull; sau bổ sung regression link
  text, 66 test SQLite qua và một test khóa PostgreSQL bỏ qua. Smoke thật xác
  minh bản sửa template với thư nhận thực tế.
- Identity: 83 test PostgreSQL qua cho contacts, OpenAPI, provisioning và
  registration; thêm 15 test unit mail qua. Có một cảnh báo deprecated của
  allauth/dj-rest-auth, không có test lỗi.
- Work: 61 test PostgreSQL qua cho resolver, collaboration, deadline và
  project collaboration; bao gồm producer/AI apply, feedback và rollback.
- Web: 14 test Notification API, badge và service configuration qua;
  TypeScript qua. Chưa nghiệm thu tương tác trình duyệt với backend thật.
- Compose/smoke helpers/local startup/Kafka profile: 23 test, 20 qua và ba
  trường hợp Kafka cần môi trường riêng bỏ qua. Service discovery qua.
  Windows cần UTF-8 và
  shim `python3` tạm cho shell fixture; không sửa cấu hình máy.

Người dùng cho phép tạm dừng cụm `utask-staging-local-20261021` để kiểm thử.
Đã khởi động lại đúng 20 container sau lượt thử. Project smoke và các project
thử lỗi trước đó đã được dọn; không xóa volume/cấu hình của cụm phát triển.

**Chưa xác minh:** gửi Gmail toàn tuyến, Inbox/Spam, staging/VPS và tải lớn.
Project/membership có sẵn và tài khoản pending cũ là fixture của service sở
hữu. Teacher feedback/AI apply và event import lịch sử có test producer/provider
riêng, không khẳng định đã smoke toàn tuyến các đường đó. Phạm vi hiện tại
không thêm thông báo Integration/AI, Web Push hoặc thay chính sách tạm.

GitNexus đã chạy impact và detect-changes. Báo cáo toàn worktree trả CRITICAL
và 634 flow vì chứa cạnh tài liệu/quy tắc dùng chung cùng thay đổi AGENTS có
sẵn; không coi đó là bản đồ chính xác phạm vi nghiệp vụ hoặc kết quả an toàn.
Một số symbol mới không phân giải được và đã đối chiếu source/callers trực
tiếp. Bằng chứng nghiệp vụ ở trên đến từ test và smoke thật, không từ graph.

## Gmail gửi tới người nhận được xác nhận

Ngày 22/10/2026, người dùng xác nhận gửi tới địa chỉ Gmail người nhận thử
nghiệm (đã ẩn khỏi tài liệu theo quy tắc bảo mật). Dùng cụm thử riêng
`utask-notification-smoke-52a449fafc`, giữ nguyên `.env.staging`; đọc SMTP
credential hiện có nhưng không đưa vào log hoặc báo cáo.

Gmail SMTP chấp nhận bảy thư: giao việc, nhắc tên, hai thư nhắc hạn cho hai
task khác nhau, nhận xét giảng viên, reset mật khẩu và kích hoạt tài khoản
pending cũ. Bản ghi trạng thái, Message-ID và thời điểm lưu cục bộ tại
`gmail-delivery-evidence-20261022.json` (đã loại khỏi Git theo `.gitignore`).

Luồng qua Work/Identity → outbox → Kafka → Notification → Gmail STARTTLS.
Nhận xét giảng viên dùng Work domain command thật với proof Classroom fixture;
không coi là nghiệm thu Classroom HTTP. Đăng ký/import mới giữ chính sách tạm.
Một bản ghi SMTP fixture trước bước Gmail đã được loại khỏi báo cáo bảy thư.

Assertion cuối runner dự kiến sáu thư đã lỗi vì quét hạn có hai task hợp lệ,
thực tế bảy thư đều `accepted_by_smtp`. Không chạy lại để tránh gửi thêm.
Kafka redelivery không tạo thêm delivery cho event giao việc đã xử lý; không
khẳng định toàn bộ runner đạt do assertion đếm thư nói trên.

Chưa xác nhận Inbox/Spam; người nhận cần kiểm tra mailbox. Link trong thư trỏ
frontend/tài khoản kiểm thử cô lập và không dùng được sau khi dọn cụm thử,
không phải link của tài khoản thật hoặc bằng chứng deployment staging.

## Nghiệm thu toàn tuyến Core Modular Monolith & Gmail SMTP (28/11/2026)

Sau khi hợp nhất Identity, Classroom và Work thành `apps/core-service` ([ADR-006](../system/adr/006-consolidate-core-monolith.md)) và cập nhật Google App Password đang hoạt động (`235 2.7.0 Accepted` trên `smtp.gmail.com:587`), toàn tuyến thật `Nginx :8080 → core-service → core_db Outbox → Aiven Cloud Kafka (SASL_SSL) → notification-{identity,work}-consumer → notification-worker → smtp.gmail.com:587 STARTTLS` đã được xác minh trên stack local `utask` (dùng alias `+tag` của chính hộp thư `NOTIFICATION_FROM_EMAIL`, không ghi địa chỉ/secret vào log hay tài liệu):

- **7 / 7 loại email v1 đạt `EmailDelivery.status = accepted_by_smtp` ngay ở lần thử đầu (`attempts = 1`, `last_error = ""`):**
  - Identity (3/3): `identity.password_reset.requested`, `identity.activation.requested` (khi bật tạm `IDENTITY_REQUIRE_EMAIL_ACTIVATION=true`, đăng nhập chưa kích hoạt bị chặn `403 ACCOUNT_PENDING_ACTIVATION`), `identity.student.imported` (DG8: tài khoản `PENDING_ACTIVATION`, `has_usable_password = false`); cả 3 đều tự động xóa ciphertext (`secret_redacted = true`).
  - Work (4/4): `task.assigned`, `comment.mentions.added`, `teacher.feedback.added`, `task.deadline.reminder` (`scan_deadlines` quét task đến hạn trong 24 giờ).
- **Biên bảo vệ (2/2):** tắt `Preference(mention=False)` tạo thông báo in-app và **không** tạo `EmailDelivery`; `task.transitioned` tạo thông báo in-app và **không** tạo `EmailDelivery`.
- **Hợp đồng đổi email mới:** đã bổ sung schema [identity.email_change.requested.v1.json](../../contracts/events/identity.email_change.requested.v1.json) + contract test producer phía `core-service` (`25/25` contract tests đạt); chờ Team Notification bổ sung consumer/handler.
- **Phạm vi chưa xác minh:** xác nhận trực quan thư vào Inbox (thay vì Spam) và bấm link trên Gmail người nhận; triển khai thực tế trên VPS staging với `NOTIFICATION_EMAIL_ENABLED=true` và `IDENTITY_REQUIRE_EMAIL_ACTIVATION=true`.


## Template, yêu cầu mail chung và cảnh báo lỗi cuối (07/12/2026)

**Đã triển khai và kiểm chứng runtime cô lập cho Notification; chưa nghiệm thu
Gmail/staging cho khả năng mới.** PostgreSQL 16, Kafka 3.9, Redis và SMTP fixture
STARTTLS riêng, không dùng dữ liệu hoặc credential nghiệp vụ. Identity/Work HTTP
trong smoke là stub; không xem đây là nghiệm thu Core/Integration HTTP toàn tuyến.

- Notification: 207 test PostgreSQL qua, gồm constraint người nhận, schema,
  mã hóa OTP/AAD, expiry/redaction, render 10 mẫu, hồi quy event cũ, chống trùng,
  nhóm 5 phút và tranh chấp worker tổng hợp digest.
- Smoke `scripts/smoke_notification_service.py` qua: event legacy Identity/Work,
  login_alert gửi/chống trùng, OTP đúng mã trong SMTP và secret đã xóa, digest
  được SMTP nhận đúng một lần, in-app/read/revoke, quarantine và SMTP unknown.
- Hai lỗi phát hiện qua review đã sửa: incident bị trì hoãn qua biên 5 phút phải
  khóa chung với bước đóng digest/chuyển vào cửa sổ mở; reference rỗng được từ
  chối ở schema để không làm hỏng cả thư tổng hợp.

Cửa sổ fixture được chủ động đóng trong DB kiểm thử để không phải đợi 5 phút;
SMTP fixture không chứng minh Gmail hay Inbox/Spam. Core/Integration producer
kiểm bằng test PostgreSQL với publisher/broker được thay thế trong test; AI
job/retry/phát dead letter được triển khai sau. OTP mới chỉ có consumer/template,
chưa có API nghiệp vụ cấp/xác minh OTP tại Core. Các cờ rollout giữ false.


Kiểm tra hoàn tất cùng lượt:

- Core: 30 test PostgreSQL qua (đăng nhập/refresh/reset, outbox, hai đường DLQ,
  rollback và ranh giới kiến trúc); một cảnh báo allauth deprecated đã có.
- Integration: 59 test PostgreSQL qua (job/webhook, lease/outbox cũ và cảnh báo mới).
- 34 test cấu hình Compose/smoke helper qua; Compose local/staging render quiet,
  lint/format, schema JSON, migration drift và liên kết nội bộ tài liệu qua.
- Docker image `utask/notification-service:mail-templates-check` build thành công.
- GitNexus refresh chỉ mục và detect_changes đã chạy; diff tracked có 106 symbol,
  41 file, risk medium. File mới được kiểm riêng bằng source/test/build; graph
  không thay thế kiểm chứng runtime hoặc đảm bảo phạm vi toàn bộ untracked.

Không commit/deploy, không đổi `.env` thật hoặc phần AI. Các dependency kiểm thử
được tạo riêng và dọn sau nghiệm thu; cluster phát triển vẫn giữ nguyên.

## Thư thông tin tài khoản sinh viên mới (07/12/2026)

**Đã triển khai và kiểm chứng bằng test trên PostgreSQL 16 cô lập; SMTP giả lập.
Chưa xác minh Kafka/SMTP thật hoặc Inbox/Spam cho mẫu `student_account_created`.**

- Core: 44 test qua trong các nhóm Identity, luồng Classroom, liên miền,
  messaging và ranh giới kiến trúc. Trong đó 6 ca mới kiểm tra thêm một/nhiều
  sinh viên qua API, hợp đồng yêu cầu thư, mật khẩu đăng nhập thực tế, chống
  gửi lặp, tài khoản có sẵn, dòng lỗi, cờ tắt, nhánh kích hoạt và rollback.
  Một cảnh báo allauth deprecated đã có trong luồng đặt lại mật khẩu.
- Notification: toàn bộ 227 test qua trên database kiểm thử riêng, bao gồm
  kiểm tra MIME HTML/text của mẫu mới qua SMTP giả lập, URL đăng nhập,
  chống trùng, hạn gửi, tài khoản bị đình chỉ/chờ kích hoạt, email đã đổi,
  schema chuẩn/bản đóng gói, dữ liệu HTML không tin cậy và gửi lại thư lỗi còn
  hạn (kết quả SMTP chưa rõ vẫn yêu cầu xác nhận đối soát).
- Không thay `.env`, không gửi thư thật, không cập nhật container ứng dụng.
  Cần build/cập nhật các process theo runbook để dùng mã mới: cập nhật
  Notification trước Core để consumer hiểu mẫu mới trước khi producer phát.
  Kết quả test không chứng minh stack hiện đang chạy đã nạp thay đổi.


## Consumer chung cho ba nguồn (09/12/2026)

**Đã triển khai và kiểm chứng runtime local cô lập bằng một command
`consume_notifications` không `--source`; Gmail và staging chưa xác minh cho
bố trí này.** Kết quả dưới đây thuộc worktree của lượt gộp consumer, không
khẳng định stack Compose đang chạy đã nạp thay đổi.

Kiểm tra tự động:

- Notification: `uv run --no-sync pytest -q` đạt 260 test, bỏ qua hai test
  concurrency chỉ dành PostgreSQL; lượt này dùng SQLite.
- `tests/test_kafka_consumer.py` và `tests/test_boundaries.py` đạt 54 test trên
  PostgreSQL 16 tạm, trong 2,34 giây.
- Nhóm unittest script liên quan đạt 87 test trong 22,95 giây, gồm cấu hình
  Compose, discovery, profile Kafka, triển khai giả lập và smoke helper.
  Các test signal/lỗi và vòng đời client Kafka dùng Kafka mock; không phải
  nghiệm thu restart Docker và đọc lại sự kiện toàn tuyến.

[Smoke runtime](../../scripts/smoke_notification_service.py) chạy bằng
`apps/notification-service/.venv/bin/python scripts/smoke_notification_service.py`
với một process consumer chung. PostgreSQL 16, Redis 7 và Kafka 3.9 tạm chạy
trên loopback; database `notification_consumer_smoke_test`, topic và consumer
group riêng cho kiểm thử. Kafka/PostgreSQL/Redis/Celery/API và SMTP STARTTLS
được chạy thật; Identity HTTP và Work HTTP dùng stub. Không dùng SMTP Gmail.

Kết quả smoke đạt:

- Mail Identity và Work được SMTP kiểm thử chấp nhận; sự kiện giao trùng không
  gửi thêm; thư hết hạn không gửi.
- Yêu cầu mail qua nguồn `requests` được chấp nhận và chống gửi trùng; OTP đúng
  trong thư SMTP kiểm thử; mã OTP không nằm trong envelope lưu trữ và ciphertext
  đã được xóa sau xử lý.
- Digest cảnh báo được SMTP nhận đúng một lần; thông báo in-app đọc được và
  bị ẩn sau thu hồi quyền qua stub; sự kiện sai định dạng được cách ly.
- Kết quả SMTP không rõ không tự thử lại.

Dependency và fixture tách biệt đã được dọn sau kiểm thử. Không build Docker
image, triển khai lại stack hoặc sửa môi trường staging trong lượt này.
**Chưa xác minh:** runtime container Compose mới dưới giới hạn `256M`, mức
RAM/CPU, lag và tải lớn, restart/replay toàn tuyến, Identity/Work HTTP thật
với consumer gộp, Gmail/Inbox/Spam và VPS staging. Các mốc Gmail/domain thật
trước đó là bằng chứng lịch sử riêng, không thay thế các kiểm tra còn thiếu này.
