# Miền Work — Bộ sơ đồ thiết kế và kiến trúc

Bộ sơ đồ dưới đây mô tả phân rã chức năng, trường hợp sử dụng, trình tự xử lý và mô hình dữ liệu của miền Work (`apps/projects`, `apps/sprints`, `apps/tasks`, `apps/collaboration`, `apps/integrations`) trong [`apps/core-service`](../../../../apps/core-service/README.md) trên `core_db`. Tổng quan hiện trạng triển khai xem tại [Miền Work](../README.md).

Nguồn chuẩn:
- [Kiến trúc hệ thống](../../../system/architecture.md), [quyền sở hữu dữ liệu](../../../system/data-ownership.md), [giao tiếp hệ thống](../../../system/communication.md).
- [Đặc tả API Work](../api-specification.md) và [Tích hợp AI](../ai-integration.md).
- [Baseline kỹ thuật](../../../system/architecture-baseline.md) (khi có khác biệt, tài liệu trong `docs/system/` và mã nguồn `apps/core-service` là nguồn chuẩn).

## Các nguồn sơ đồ

| File | Nội dung |
| --- | --- |
| [bfd.md](bfd.md) | 7 nhóm chức năng; quyền sở hữu miền và ma trận RACI |
| [usecase.md](usecase.md) | Tác nhân, 6 phân hệ và quy tắc phân quyền |
| [sequence.md](sequence.md) | 12 luồng command/event, giao dịch và khóa đồng thời |
| [erd.md](erd.md) | Lược đồ thực thể, quan hệ và các ràng buộc bất biến |

## Nguyên tắc ranh giới

- Classroom sở hữu `StudyGroup` / `GroupMember`; Work sở hữu `Project`, `ProjectMember` và thực thi công việc.
- `ai-service` kiểm tra quyền và lấy ngữ cảnh có giới hạn qua internal REST API của Core (`/api/v1/internal/ai/...`) và chỉ đề xuất thay đổi; Work xác thực và áp dụng sau khi người dùng duyệt.
- Work tính các chỉ số tiến độ tất định (`work-metrics-v1`); `integration-service` gọi GitHub API và phát sự kiện về Core; liên kết GitHub mới cần người dùng xác nhận.
- Mã nguồn Plane chỉ đóng vai trò tham khảo kỹ thuật ban đầu, không thay thế thiết kế và quy tắc của UTask.

## Ghi chú đối chiếu

Các bảng hạ tầng trong lược đồ ERD thiết kế ánh xạ sang tầng Platform dùng chung của `apps/core-service`: `Activity` → `work_activities` (`WorkActivity`), `OutboxEvent` → `core_outbox_events`, `IdempotencyRecord` → `core_idempotency_records`, `ConsumedEvent` → `core_consumed_events`; hồ sơ người dùng được đọc trực tiếp trong tiến trình qua `apps/accounts/interface.py` thay vì duy trì bảng `UserProjection` tách rời.
