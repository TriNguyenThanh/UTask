# Công việc tiếp theo cho email và cảnh báo lỗi cuối

Ngày đối chiếu: **07/12/2026**. Phạm vi: Notification và các điểm tích hợp email/
cảnh báo trong Core, Integration; AI chỉ khảo sát vòng đời chat để ghi phần đã
hoãn. Source được đối chiếu trên nền `0e92090` cùng thay đổi worktree chưa commit;
đây không phải bản phát hành đã triển khai lên staging.

Tài liệu này quản lý **việc còn lại**, không thay thế [hướng dẫn tích hợp](implementation.md),
[runbook vận hành](operations.md) hoặc [bằng chứng kiểm chứng](verification.md#template-yêu-cầu-mail-chung-và-cảnh-báo-lỗi-cuối-07122026).
Khi hoàn thành một mục, cập nhật trạng thái tại đây và bổ sung kết quả thật vào
verification; không sao chép toàn bộ kiến trúc hoặc log kiểm thử vào backlog.

## Điểm xuất phát

**Đã triển khai:** 10 template HTML/text, consumer yêu cầu email chung, email đăng
nhập từ Core, gửi OTP do bên nghiệp vụ cung cấp, và tổng hợp cảnh báo Core/
Integration/Notification theo khoảng 5 phút. Source và giới hạn producer tại
[tích hợp Notification](implementation.md#template-và-yêu-cầu-email-dùng-chung).

**Một phần:** Notification đã được kiểm chứng với Kafka/PostgreSQL/Redis/Celery/
SMTP TLS cô lập; Identity/Work HTTP trong lượt này là stub. Producer Core/
Integration có test PostgreSQL riêng. Không suy các kết quả đó thành nghiệm thu
toàn tuyến các service thật hoặc Gmail/staging cho khả năng mới. Số lượng test,
build và giới hạn nằm tại [verification](verification.md#template-yêu-cầu-mail-chung-và-cảnh-báo-lỗi-cuối-07122026).

Hai điểm review về incident đến chậm qua biên 5 phút và reference rỗng đã được
sửa, có kiểm thử; không đưa lại vào danh sách lỗi đang mở. Xem
[kiểm thử yêu cầu mail/cảnh báo](../../apps/notification-service/tests/test_email_requests.py).

## Thứ tự đề xuất

P1 là việc cần xử lý trong đợt kế tiếp hoặc trước khi nghiệm thu chức năng liên
quan. P2 là hoàn thiện vận hành/mở rộng sau khi luồng cơ bản được nghiệm thu.
Ưu tiên là **Đề xuất**, không tự cấp quyền bật cờ hoặc thay chính sách nghiệp vụ.

| Mục | Ưu tiên | Trạng thái hiện tại | Phần chịu trách nhiệm |
| --- | --- | --- | --- |
| Kiểm chứng toàn tuyến service thật, chuẩn bị phát hành | P1 | Chưa xác minh cho khả năng mới | Core, Integration, Notification, vận hành |
| Gửi thư xác nhận đổi email | P1 | Một phần: producer có, Notification chưa xử lý | Core Identity và Notification |
| Nghiệp vụ cấp/xác minh OTP | P1 nếu đưa OTP vào sản phẩm | Một phần: có template/consumer, chưa có nghiệp vụ OTP mới | Service sở hữu thao tác và Notification |
| Dọn Outbox cảnh báo đã phát của Integration | P2 | Chưa triển khai trong phạm vi khảo sát | Integration |
| Cảnh báo khi một job lỗi lại sau replay | P2 | Một phần; cần chốt chính sách chống trùng | Integration và Notification |
| Theo dõi tồn đọng, tải và hạn mức gửi | P2 | Một phần; chưa nghiệm thu tải lớn | Notification, Integration, vận hành |
| Mở yêu cầu mail chung cho nghiệp vụ/service khác | P2 khi có nhu cầu cụ thể | Một phần; schema hiện giới hạn mail tài khoản Identity | Service nguồn và Notification |
| AI phát dead-letter khi lỗi kết nối provider (`PROVIDER_UNAVAILABLE`) | P1 | Một phần: đã triển khai trong source qua `ai_notification_outbox`; runtime thật với Kafka/LLM chưa xác minh | AI và Notification |

## Các mục cần triển khai hoặc sửa

### Kiểm chứng toàn tuyến và chuẩn bị phát hành

**Bằng chứng:** [smoke Notification](../../scripts/smoke_notification_service.py)
dùng HTTP stub. [Smoke domain](../../scripts/smoke_notification_domains.py#L32)
vẫn liệt kê các process `identity-service`, `work-service`, publisher/Beat cũ;
[runbook](operations.md#nghiệm-thu-với-identity-và-work-thật) đã ghi giới hạn này.
Các cờ mới mặc định tắt trong [mẫu môi trường](../../.env.example#L142).

**Việc cần làm:** cập nhật smoke domain theo Core Modular Monolith và Compose
hiện hành; thêm Integration để tạo lỗi job thật trong môi trường thử riêng.
Chạy đăng nhập → Outbox Core → Kafka → Notification và job lỗi cuối → Outbox
Integration → Kafka → thư tổng hợp. Chuẩn bị migrations, topic/quyền Kafka,
người nhận vận hành và key ring theo runbook; nghiệm thu staging riêng.

**Tiêu chí hoàn thành:** có bằng chứng service nguồn thật, không HTTP stub,
chống trùng/rollback/khôi phục khi broker gián đoạn đạt; kiểm đúng khoảng gộp
5 phút và quyền người nhận hiện hành. Gmail chỉ nghiệm thu với tài khoản/người
nhận thử được xác định cho lượt đó; ghi riêng SMTP ACK, Inbox/Spam và thao tác
trên link. Không dùng thành công Gmail lịch sử để kết luận template mới đã đạt.

### Gửi thư xác nhận đổi email

**Bằng chứng:** [request_email_change](../../apps/core-service/apps/accounts/services/self_service.py#L111)
đã phát `identity.email_change.requested` đến địa chỉ mới; nhưng
[IDENTITY_EVENTS](../../apps/notification-service/notifications/services.py#L22)
chưa nhận loại này. Hợp đồng có tại
[schema đổi email](../../contracts/events/identity.email_change.requested.v1.json).
Hiện event này bị bỏ qua, không tạo thư xác nhận.

**Việc cần làm:** bổ sung handler và template đổi email; chốt cách Core xác
nhận yêu cầu còn hiệu lực và địa chỉ mới được phép nhận thư. Không tái sử dụng
nguyên kiểm tra địa chỉ hiện tại trong
[send](../../apps/notification-service/notifications/mail.py#L150), vì địa chỉ mới
chưa trở thành email hiện hành trước khi xác nhận. Nếu cần endpoint nội bộ mới,
phải cập nhật hợp đồng và kiểm quyền tại Core.

**Tiêu chí hoàn thành:** thư đến đúng địa chỉ mới của yêu cầu còn hiệu lực,
link xác nhận dùng được; hết hạn, yêu cầu bị thay thế, token sai và event trùng
được xử lý đúng. Không gửi lại event cũ đã bị bỏ qua bằng cách tự đổi event ID;
Core phải phát yêu cầu/token mới theo nghiệp vụ.

### Nghiệp vụ cấp và xác minh OTP

**Bằng chứng:** [hợp đồng email chung](../../contracts/events/notification.email.requested.v1.json)
và [xử lý yêu cầu](../../apps/notification-service/notifications/email_requests.py)
đã hỗ trợ mã được mã hóa. [Routes auth Core](../../apps/core-service/apps/authentication/urls.py)
chưa có thao tác cấp/xác minh OTP mới; mã trong smoke là fixture kiểm thử.

**Việc cần làm:** service sở hữu thao tác xác minh phải chốt mục đích, người
nhận, hạn dùng, số lần thử, giới hạn gửi lại, cách vô hiệu mã cũ và tính dùng
một lần; sau đó triển khai nghiệp vụ, hợp đồng và Outbox của chính service.
Notification chỉ nhận yêu cầu đúng schema và dựng thư, không quyết định OTP
đúng hay thao tác đã được xác minh. OTP mặc định theo phạm vi đã chốt là xác
minh thao tác; không tự mở rộng thành đăng nhập không mật khẩu hoặc hai bước.

**Tiêu chí hoàn thành:** kiểm thử cấp → gửi → xác minh → tiêu thụ mã; sai/hết
hạn/gửi lại/dùng lại đồng thời đều có kết quả xác định. Dữ liệu mã hóa đúng AAD,
không lộ mã trong log/broker job, không gửi thư đã hết hạn. Không đánh dấu đã
triển khai OTP chỉ từ việc template render thành công.

### Dọn Outbox cảnh báo của Integration

**Bằng chứng:** [NotificationOutboxEvent](../../apps/integration-service/apps/github_jobs/models.py#L44)
có trạng thái PUBLISHED và thời điểm phát. Module
[notification_outbox](../../apps/integration-service/apps/github_jobs/notification_outbox.py)
chưa có hàm dọn; task
[cleanup_connection_events](../../apps/integration-service/apps/github_connections/tasks.py#L23)
chỉ dọn Outbox kết nối repository, không bao gồm bảng cảnh báo mới.

**Việc cần làm:** chốt thời hạn lưu bản ghi đã phát và cửa sổ chống trùng, bổ
sung dọn theo lô vào lịch bảo trì Integration. Không xóa PENDING hoặc PUBLISHING
để làm sạch số liệu; không dùng thời hạn 90 ngày ở Notification như bằng chứng
Integration đã có cùng chính sách.

**Tiêu chí hoàn thành:** chỉ dọn bản ghi đủ điều kiện, giữ pending/lease và
khả năng đối soát; kiểm thử thời hạn, chạy lặp và tranh chấp với publisher.
Quyết định chống trùng sau khi xóa phải được ghi rõ trước khi triển khai.

### Job lỗi lại sau khi replay

**Bằng chứng:** [record_job_failure](../../apps/integration-service/apps/github_jobs/notification_outbox.py#L19)
dùng `failure_id=github-job:<id>` và `get_or_create`; trong khi
[replay_job](../../apps/integration-service/apps/github_jobs/services.py#L174)
giữ ID job, đặt lại attempts và tăng version. Theo luồng source hiện tại, lần
FAILED tiếp theo sẽ gặp cùng bản ghi cảnh báo; chưa nghiệm thu cảnh báo riêng
cho mỗi lần thất bại sau replay.

**Việc cần làm:** chốt gửi một lần suốt vòng đời job hay một lần cho mỗi đợt
thực thi sau replay. Nếu chọn từng đợt, bổ sung danh tính đợt thực thi ổn định
trong failure ID; không dùng mỗi lần retry làm một cảnh báo mới.

**Tiêu chí hoàn thành:** FAILED → cảnh báo → replay → FAILED có hành vi đúng
chính sách; giao lại cùng sự kiện vẫn không tạo thư trùng, không mất audit cũ.

### Theo dõi tồn đọng, tải và hạn mức gửi

**Bằng chứng:** [notification_status](../../apps/notification-service/notifications/management/commands/notification_status.py)
có số lượng/trạng thái và tuổi pending; chưa trả số liệu tồn đọng Outbox
Integration. [dispatch](../../apps/notification-service/notifications/tasks.py#L20)
dùng cùng luồng xử lý/gửi; [runbook](operations.md#bật-yêu-cầu-email-chung-và-cảnh-báo-vận-hành)
ghi quota chung cho thư nghiệp vụ và cảnh báo. Chưa có kết quả benchmark tải lớn.

**Đề xuất:** bổ sung theo dõi độ trễ Outbox/Kafka/Inbox/delivery và digest,
cảnh báo tồn đọng, kiểm thử SMTP lỗi kéo dài, phục hồi broker và quota. Đo xem
email đăng nhập/cảnh báo có làm OTP/reset chờ quá hạn không trước khi quyết
định ưu tiên hàng đợi hoặc tách hạn mức. Chốt cách vận hành nhận biết lỗi khi
chính kênh SMTP cảnh báo ngừng hoạt động; không tạo vòng lặp email báo lỗi.

**Tiêu chí hoàn thành:** có ngưỡng và mục tiêu độ trễ được xác nhận, phép đo
có thể chạy lại, kiểm tra tăng backlog và hết quota; dữ liệu theo dõi không
chứa secret. Không kết luận SLA hoặc throughput từ số lượng unit test.

### Mở rộng yêu cầu mail chung

**Bằng chứng:** [schema yêu cầu](../../contracts/events/notification.email.requested.v1.json#L25)
hiện chỉ cho `identity-service` và năm mẫu tài khoản; email Work vẫn đi qua
event domain/resolver cũ. Đây không phải API gửi thư tùy ý cho mọi service.

**Đề xuất:** khi có nghiệp vụ mới, chốt producer, template/version, dữ liệu tối
thiểu, quyền/người nhận và cách lấy dữ liệu hiện hành. Mở rộng schema cùng
consumer/producer và test tương ứng; không thêm wildcard hoặc bỏ kiểm quyền
Work chỉ để dùng chung đường gửi.

**Tiêu chí hoàn thành:** service mới chỉ gửi được loại thư thuộc phạm vi của
mình; event/schema cũ vẫn hoạt động, không phát hai yêu cầu cho cùng email.

## AI: outbox cảnh báo provider và phần còn lại

**Đã triển khai trong source cho nhánh chat `PROVIDER_UNAVAILABLE` (mặc định tắt
qua `NOTIFICATION_REQUESTS_ENABLED`); runtime thật với Kafka/LLM/Notification chưa
xác minh.** Khi lượt chat tại [application/chat.py](../../apps/ai-service/src/application/chat.py)
thất bại do không kết nối được hoặc không sẵn sàng AI provider (`PROVIDER_UNAVAILABLE`,
loại trừ `disallowed_tool_call`), adapter outbox ghi bản ghi an toàn vào bảng
`ai_notification_outbox` (không chứa prompt/transcript/context/secret) và
publisher nền trong API process phát `notification.deadletter.reported` lên
Kafka theo hợp đồng chuẩn. Agent/domain tool vẫn không gọi Kafka hay DB; không
khôi phục Celery/pipeline cũ.

Nếu về sau mở rộng AI sang mô hình job bất đồng bộ ngoài lượt chat RAM, cần
chốt riêng thiết kế job, retry/backoff, hủy và tiêu chí lỗi cuối trong tài liệu
AI trước khi triển khai.

Khi được giao triển khai, kiểm thử lỗi tạm thời, lỗi cuối, hủy, process chết,
Kafka gián đoạn và chống trùng; Notification nhận một incident cho một lỗi cuối
và gộp theo cơ chế chung. Phải phân biệt phát lại **sự kiện cảnh báo** với chạy
lại **nghiệp vụ AI**, tránh tự áp dụng đề xuất hoặc tác động dữ liệu nguồn.

## Cách cập nhật và đóng công việc

Mỗi mục hoàn tất cần dẫn đến source/contract, kiểm tra thực tế và giới hạn chưa
nghiệm thu. Sửa source phải đọc quy tắc thư mục, kiểm tra ảnh hưởng GitNexus,
chạy test phù hợp và cập nhật tài liệu chuẩn; không chỉ đổi trạng thái backlog.

Trước khi bật môi trường thật, đối chiếu runbook và nguồn trạng thái hiện hành;
không dùng checkpoint lịch sử hoặc worktree chưa phát hành làm bằng chứng deploy.
Lượt viết backlog này chỉ khảo sát và sửa tài liệu, không sửa code/config, không
chạy lại 330 test hay runtime, không bật cờ, gửi thư hoặc triển khai.
