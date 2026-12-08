# Event contracts

Đặt schema Kafka máy đọc được tại đây khi service phát/nhận sự kiện và cấu trúc
sự kiện đã được chốt. Danh mục mục tiêu nằm trong
[docs/system/kafka-events.md](../../docs/system/kafka-events.md). Không lặp
schema trong tài liệu service và không tạo hợp đồng giả.

## Hợp đồng Integration đã chốt

- [`integration.project.connection.changed.v1.json`](integration.project.connection.changed.v1.json):
  **Đã triển khai phía producer outbox/publisher, flag mặc định tắt**;
  consumer Work thật chưa nghiệm thu. Topic `utask.integration.events`, key Project ID; Work là consumer
  đầu tiên. Event không cấp quyền hoặc tự xác nhận Task link. Quy tắc outbox,
  chống lặp, version và ACL tại [ADR-003](../../docs/system/adr/003-integration-auth-and-contracts.md);
  ranh giới Work/AI và thứ tự rollout tại
  [ADR-005](../../docs/system/adr/005-integration-work-ai-contracts.md).

## Hợp đồng thiết kế trước baseline mới

- [`ai-context-v1.yaml`](ai-context-v1.yaml): event context mà AI Service
  consume; đã chốt thiết kế, chưa có producer/consumer implementation được xác
  minh. Contract dùng producer Project/Progress và envelope cũ; cần đối chiếu
  baseline trước khi dùng với Work, không tạo Progress Service từ contract này.

Chuẩn event mục tiêu và những khác biệt nằm trong
[danh mục sự kiện](../../docs/system/kafka-events.md). Baseline nêu event kết
quả AI nhưng chưa chốt schema; không tự bổ sung tên/schema để lấp đầy thư mục.

## Notification: Identity và Work

Schema v1 theo producer hiện hành, envelope `data`; Notification validate trước lưu:

- [Kích hoạt](identity.activation.requested.v1.json),
  [nhập sinh viên](identity.student.imported.v1.json),
  [đặt lại mật khẩu](identity.password_reset.requested.v1.json),
  [đổi email](identity.email_change.requested.v1.json) *(producer Core đã phát; chờ Team Notification bổ sung consumer/handler)*.
- [Giao task](task.assigned.v1.json),
  [nhắc hạn](task.deadline.reminder.v1.json),
  [nhắc tên](comment.mentions.added.v1.json),
  [phản hồi giảng viên](teacher.feedback.added.v1.json),
  [chuyển trạng thái](task.transitioned.v1.json).

`task.assigned` chỉ chứa người mới được giao, trừ actor. `task.transitioned`
giữ dữ liệu Task hiện có và bổ sung actor/người nhận. Không suy ra schema
GitHub/AI từ các ví dụ mục tiêu. Quy tắc gửi và trạng thái nghiệm thu tại
[Notification Service](../../docs/notification-service/README.md).


## Yêu cầu email và cảnh báo vận hành dùng chung

- [notification.email.requested v1](notification.email.requested.v1.json):
  yêu cầu email tài khoản theo mã mẫu/phiên bản; producer Identity. Mã OTP/token
  mã hóa, service nghiệp vụ vẫn sở hữu cấp và xác minh.
  Mẫu `student_account_created` dành cho sinh viên mới ACTIVE không yêu cầu kích hoạt:
  `context={}`, `secret=null`; Notification dựng hướng dẫn đăng nhập theo chính sách
  mật khẩu ban đầu bằng email chuẩn hóa. Không dùng mẫu này cho tài khoản đang chờ kích hoạt.
- [notification.deadletter.reported v1](notification.deadletter.reported.v1.json):
  mã lỗi cuối và tham chiếu công việc; Core/Integration/Notification/AI tích hợp
  trong source (AI ghi outbox khi lỗi kết nối/không sẵn sàng provider
  `PROVIDER_UNAVAILABLE`, mặc định tắt qua `NOTIFICATION_REQUESTS_ENABLED`).

Topic `utask.notification.requests`, envelope `data`. Trường, AAD và danh sách
mẫu được mô tả tại [tích hợp Notification](../../docs/notification-service/implementation.md#template-và-yêu-cầu-email-dùng-chung).
Không đổi event Identity/Work cũ hoặc chuyển cùng nghiệp vụ sang phát hai lần.
