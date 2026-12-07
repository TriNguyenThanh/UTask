# Liên kết Nhóm học tập & Nhiều Dự án — Miền Work

Tài liệu đặc tả quy tắc nghiệp vụ cho phép một nhóm học tập (`StudyGroup`) sở hữu nhiều dự án (`Project`) hoạt động đồng thời, cùng cơ chế đồng bộ thành viên trong tiến trình giữa miền Classroom và miền Work bên trong [`apps/core-service`](../../../apps/core-service/README.md).

- **Giao diện liên miền:** [`apps/groups/interface.py`](../../../apps/core-service/apps/groups/interface.py) và [`apps/projects/interface.py`](../../../apps/core-service/apps/projects/interface.py)
- **Tài liệu liên quan:** [Miền Work](README.md) · [Miền Classroom](../classroom/README.md) · [Kiến trúc Core](../architecture.md)

## 1. Quy tắc nghiệp vụ

Trưởng nhóm tự nhập tên đề tài, mô tả, mục tiêu và tạo dự án ở Work.
**Đã chốt: một nhóm được có nhiều dự án đang hoạt động đồng thời.**

- Work sở hữu dự án, đề tài cụ thể, thành viên dự án và công việc.
- Mỗi dự án gắn một nhóm đã được Classroom xác minh; nhiều dự án có thể cùng
  tham chiếu một `classroom_group_id` và cùng `class_id`.
- Không bổ sung quy trình giảng viên duyệt đề tài trong phạm vi đã chốt.

Thiết kế bảng, bộ nhận sự kiện và kế hoạch sửa sơ đồ Classroom nằm riêng tại
[ghi chú Classroom](../classroom/README.md#rest-nội-bộ-và-kafka).

Ranh giới theo [kiến trúc](../../system/architecture.md) và
[quyền sở hữu dữ liệu](../../system/data-ownership.md).

## 2. Work hiện đã có gì?

| Phần | Bằng chứng mã nguồn | Kết luận |
| --- | --- | --- |
| Nhận đề tài nhóm tự nhập | [CreateProjectSerializer](../../../apps/core-service/apps/projects/serializers/projects.py) nhận tên, mô tả, mục tiêu, công nghệ, thời gian và `classroom_group_id` | Đã triển khai trong mã nguồn; không cần mã đề bài chung |
| Xác minh nhóm | [API tạo](../../../apps/core-service/apps/projects/views/projects.py) lấy thông tin nhóm; [hàm tạo](../../../apps/core-service/apps/projects/services/projects.py) kiểm đúng nhóm và Trưởng nhóm qua [apps/groups/interface.py](../../../apps/core-service/apps/groups/interface.py) | Đã triển khai: gọi trực tiếp giao diện domain Classroom trong `apps/core-service` (thay cho REST nội bộ trước ADR-006) |
| Xác định lớp | Hàm tạo lấy `class_id` từ thông tin nhóm đã xác minh | Không tin mã lớp do trình duyệt tự khai |
| Lưu dự án | Hàm tạo lưu Project, ProjectMember, State, lịch sử, Outbox và kết quả chống lặp trong cùng giao dịch | Đã triển khai trong mã nguồn |
| Thông báo tạo dự án | Hàm tạo lưu `project.created` với [ProjectSerializer](../../../apps/core-service/apps/projects/serializers/projects.py); [Outbox](../../../apps/core-service/apps/messaging/services/outbox.py) giữ sự kiện bền vững và liên kết nhóm–dự án được ghi trực tiếp qua giao diện nội bộ | Đã triển khai trong `apps/core-service`; đồng bộ liên kết trong cùng giao dịch `core_db` |
| Nhiều dự án | [Model](../../../apps/core-service/apps/projects/models.py) và [migration khởi tạo Core](../../../apps/core-service/apps/projects/migrations/0001_initial.py) (đã hợp nhất từ `0002_multiple_group_projects.py` cũ) bỏ ràng buộc một dự án hoạt động mỗi nhóm; giữ `identifier` duy nhất | Nhiều dự án khác mã cùng nhóm được hoạt động; gửi lại cùng khóa/nội dung vẫn trả dự án cũ |

**Không cần thêm `class_work_item_id` vào Work theo nghiệp vụ này.** Yêu cầu
thêm trường đó trong bản thiết kế trước đã được thay thế bởi mục 1.

**Đã triển khai trong source hiện tại — quyền Admin trên nhận xét:** Admin hệ
thống hiện hành có thể tạo nhận xét hoặc sửa/xóa nhận xét của chính mình trên
Project có liên kết lớp/nhóm đã được Work xác minh khi tạo. Thao tác có thể gắn
với Project hoặc Task thuộc Project đó. Quyền này không mở quyền đọc Project,
Task hay danh sách nhận xét. Nhận xét Admin không được gắn cờ phản hồi giảng
viên và không phát sự kiện `teacher.feedback.added`; điều kiện trạng thái và
kiểm soát người được nhắc tên vẫn áp dụng. Không có quyền Classroom Admin bổ
sung nào được tạo cho mục đích này; thao tác thuộc Work.

Nguồn đối chiếu: [guard nội dung](../../../apps/core-service/apps/collaboration/permissions.py),
[lọc/scope comment](../../../apps/core-service/apps/collaboration/queries.py),
[lệnh lưu](../../../apps/core-service/apps/collaboration/services/comments.py) và
[API comment](../../../apps/core-service/apps/collaboration/views/comments.py).
Kiểm thử Work được tổng hợp tại `apps/core-service/tests/integration/work/test_work_flows.py` và `apps/core-service/tests/integration/cross_domain/test_end_to_end_core_flows.py`.

## 3. Cơ chế đã triển khai

Các cơ chế sau nằm trong mã Work:

1. Bỏ ràng buộc `uq_one_primary_project_per_group` bằng migration; dùng chỉ mục
   nhóm trên dự án hoạt động để tìm các dự án cần đồng bộ, giữ duy nhất `identifier`.
2. Phân biệt yêu cầu tạo dự án mới với yêu cầu gửi lại: khác khóa chống lặp và
   khác mã dự án được tạo cho cùng nhóm; cùng khóa/nội dung trả kết quả cũ.
   Không còn trả `GROUP_PROJECT_ALREADY_EXISTS` chỉ vì nhóm có dự án hoạt động.
3. Rà xử lý tạo, lưu trữ và mở lại dự án để nhiều dự án của cùng nhóm cùng hoạt
   động được; không tự chuyển trạng thái dự án khác của nhóm.
4. Khi nhận thay đổi thành viên nhóm, tìm các dự án liên quan theo mã nhóm và
   áp dụng theo phiên bản riêng của từng dự án **đang hoạt động**. Không đồng
   bộ dự án đã lưu trữ/xóa, không tự mở lại dự án và không làm mất phân công,
   giờ khả dụng hoặc lịch sử đóng góp.
5. Kiểm tra lại danh sách và quyền xem theo từng dự án; không dùng việc cùng
   nhóm để bỏ qua kiểm tra thành viên/trạng thái hiện hành.

## 4. Cơ chế giao tiếp trong tiến trình giữa Work và Classroom

Trong `apps/core-service`, Work và Classroom chia sẻ cơ sở dữ liệu `core_db` nhưng giữ ranh giới cô lập ở tầng ứng dụng và chỉ giao tiếp qua hai giao diện `interface.py`:

- **Xác minh nhóm khi tạo dự án:** Work gọi `apps.groups.interface.get_group_snapshot(classroom_group_id, actor)` để kiểm tra nhóm hợp lệ, quyền Trưởng nhóm `ACTIVE` và lấy `class_id` cùng danh sách thành viên nguồn (không tin `class_id` do client gửi).
- **Ghi nguyên tử dự án và liên kết:** Trong cùng một `transaction.atomic()`, Work lưu `Project`, khởi tạo `ProjectMember` và 5 `State` mặc định, ghi `WorkActivity`, `core_outbox_events` (`project.created`), `core_idempotency_records`, đồng thời gọi `apps.groups.interface.link_project(project_id, class_id, group_id)` để tạo `GroupProjectLink`.
- **Đồng bộ thành viên nhóm → dự án:** Khi thành viên hoặc trạng thái nhóm học tập thay đổi tại Classroom, Classroom gọi trực tiếp `apps.projects.interface.sync_group_membership(group_id, snapshot)` trong cùng giao dịch để cập nhật `ProjectMember` trên tất cả các dự án đang hoạt động gắn với nhóm đó (không đồng bộ dự án đã lưu trữ/xóa).
- **Xác minh quyền phản hồi giảng viên:** Work gọi `apps.groups.interface.verify_feedback_scope(project, actor)` và `get_teacher_mention_ids(...)` để xác minh phân công giảng viên `ACTIVE` hiện hành trước khi cho phép bình luận hoặc nhắc tên.

## 5. Kiểm thử và hợp đồng

Các bất biến được kiểm chứng trong bộ kiểm thử tích hợp tại [`tests/integration/work/test_work_flows.py`](../../../apps/core-service/tests/integration/work/test_work_flows.py) và [`tests/integration/cross_domain/test_end_to_end_core_flows.py`](../../../apps/core-service/tests/integration/cross_domain/test_end_to_end_core_flows.py):

- Hai dự án khác mã được tạo và cùng hoạt động trên một nhóm, kể cả khi tạo đồng thời.
- Gửi lại cùng khóa chống lặp và nội dung trả về đúng dự án và kết quả đã lưu; cùng khóa khác nội dung hoặc trùng `identifier` bị từ chối.
- Người không là Trưởng nhóm hoặc nhóm không hợp lệ bị từ chối.
- Mở lại dự án không xung đột khi cùng nhóm đang có dự án hoạt động khác.
- Thay đổi thành viên nhóm được đồng bộ nguyên tử vào mọi dự án đang hoạt động cùng nhóm; dự án đã lưu trữ/xóa không bị thay đổi thành viên và không tự mở lại.

Hợp đồng API được xuất tại [OpenAPI Work](../../../contracts/api/work-service.yaml) bằng lệnh `python manage.py export_api_contracts` trong `apps/core-service`. Sự kiện `project.created` tuân thủ schema [`contracts/events/work.project.created.v1.json`](../../../contracts/events/work.project.created.v1.json) phát lên topic `utask.work.events` từ `core_outbox_events` qua `core-worker`. Xem thêm [Kafka và Outbox](../../system/infrastructure/kafka.md) và [Vận hành Core Service](../operations.md).
