# Miền Classroom — Core Service

Miền **Classroom** quản lý toàn bộ cấu trúc tổ chức học tập của UTask: môn học, lớp học phần theo học kỳ, phân công giảng viên, ghi danh sinh viên, nhóm học tập, ghép nhóm mở, đề xuất đề tài nhóm và liên kết giữa nhóm học tập với dự án thực thi tại miền Work. Mã nguồn nằm tại `apps/courses` và `apps/groups` trong [`apps/core-service`](../../../apps/core-service/README.md).

- **Tài liệu cùng miền:** [Sơ đồ kiến trúc, Use Case, Sequence & ERD](diagram/README.md) · [Liên kết nhóm–dự án (miền Work)](../work/group-project-linking.md)
- **Hợp đồng OpenAPI:** [`contracts/api/classroom-service.yaml`](../../../contracts/api/classroom-service.yaml) (schema động tại `/api/classroom/openapi/`, Swagger UI tại `/api/classroom/docs/`)
- **Tổng quan Core Service:** [Core Service README](../README.md) · [Kiến trúc](../architecture.md) · [Vận hành](../operations.md)

## 1. Phạm vi phụ trách & Dữ liệu sở hữu

Classroom sở hữu 9 bảng nghiệp vụ trong `core_db` (4 bảng thuộc `apps/courses`, 5 bảng thuộc `apps/groups`; nhật ký hoạt động `classroom_activities`, outbox `core_outbox_events` và chống lặp `core_idempotency_records` dùng chung tầng Platform — lược đồ chi tiết tại [ERD Classroom](diagram/erd.md)):

| Mô-đun | Thực thể sở hữu | Trách nhiệm chính |
| --- | --- | --- |
| `apps/courses` | `Course`, `ClassSection`, `ClassTeacher`, `Enrollment` | Danh mục môn học, vòng đời lớp học phần (`OPEN`/`CLOSED`/`ARCHIVED`), phân công giảng viên chính/đồng giảng viên, mã tham gia lớp (băm HMAC-SHA-256), ghi danh và khôi phục sinh viên. |
| `apps/groups` | `StudyGroup`, `GroupMember`, `GroupJoinRequest`, `GroupTopicProposal`, `GroupProjectLink`, `interface.py` | Thành lập/chốt/lưu trữ nhóm, mã mời nhóm, ghép nhóm mở & tuyển thành viên theo kỹ năng, phê duyệt yêu cầu gia nhập, quy trình nộp/duyệt đề tài nhóm, liên kết nhóm–dự án và giao diện cung cấp phạm vi cho miền Work. |

### Quy tắc ranh giới

- Classroom sở hữu quan hệ `ClassSection → StudyGroup → GroupMember` và `GroupProjectLink`; miền Work sở hữu `Project` và `ProjectMember`.
- `user_id` là tham chiếu logic tới miền Identity; `project_id` là tham chiếu logic tới miền Work. Mọi khóa ngoại đều giới hạn nội bộ cùng lớp học phần (sử dụng khóa ngoại ghép cùng `class_id` để ngăn ghép nhầm dữ liệu giữa các lớp).
- Học vụ mở rộng (điểm danh, bảng điểm) nằm ngoài phạm vi MVP và chưa có bảng dữ liệu trong schema hiện hành.

## 2. Quy tắc nghiệp vụ & Phân quyền cốt lõi

- **Quyền giảng viên & sinh viên trên lớp:**
  - Giảng viên yêu cầu đồng thời vai trò toàn cục `TEACHER` và bản ghi `ClassTeacher` đang `ACTIVE` trên đúng lớp đó. `PRIMARY` và `CO_TEACHER` có quyền điều hành lớp ngang nhau (hủy phân công làm mất quyền tức thì, gồm giám sát và nhận xét bên Work), nhưng chỉ `PRIMARY` đang `ACTIVE` hoặc `SYSTEM_ADMIN` mới được sửa/gỡ phân công `PRIMARY` và lớp phải luôn duy trì ít nhất một giảng viên chính `ACTIVE`.
  - Sinh viên truy cập lớp/nhóm và khôi phục ghi danh (`reactivate`) yêu cầu đồng thời vai trò toàn cục `STUDENT` và trạng thái tài khoản hợp lệ; thu hồi vai trò `STUDENT` làm mất quyền đọc lớp/nhóm ngay lập tức.
- **Quyền riêng tư, hoạt động lớp & anti-enumeration:**
  - Nhật ký `groups/{id}/activities/` ẩn các mục `GroupJoinRequest` đối với thành viên thường (`MEMBER`) và chỉ hiển thị cho `LEADER`, giảng viên phụ trách hoặc `SYSTEM_ADMIN` (`classes/{id}/activities/` dành cho giảng viên phụ trách hoặc `SYSTEM_ADMIN`).
  - Trên các endpoint thành viên nhóm (`my-group/`, `groups/{id}/members/`, `members/me/`, `members/{user_id}/`), người gọi là sinh viên chỉ nhận hồ sơ tối giản (`user_id`, `display_name`, `student_id`, `avatar_url`) và luôn bị khóa lọc ở trạng thái `status=ACTIVE`; chỉ giảng viên phụ trách hoặc `SYSTEM_ADMIN` mới xem được lịch sử trạng thái khác và thông tin mở rộng.
  - Tham gia nhóm qua mã mời khác lớp chuẩn hóa về `404 RESOURCE_NOT_FOUND` (tránh dò mã mời liên lớp). Hai endpoint nhập mã lớp/mã nhóm áp dụng giới hạn tần suất `classroom_join_code` (15 req/phút).
- **Bảo vệ vòng đời lớp & nhóm:**
  - Các lệnh sửa thông tin lớp, phân công giảng viên, cấp mã lớp, chốt chia nhóm và tạo/liên kết dự án từ nhóm (`link_project`, xác thực đồng thời `expected_source_version` và vai trò `LEADER` đang hoạt động) yêu cầu lớp đang ở trạng thái `OPEN` và nhóm `ACTIVE`. Thao tác kết thúc ghi danh (`exit`) chỉ áp dụng cho ghi danh đang `ACTIVE`.
  - Khi lớp chuyển sang `CLOSED`, toàn bộ thao tác ghi dự án của sinh viên bên miền Work bị chặn trong khi giảng viên vẫn có thể gửi nhận xét chấm điểm nếu nhóm còn `ACTIVE`; khi lớp hoặc nhóm ở trạng thái `ARCHIVED`, cả ghi dự án lẫn nhận xét giảng viên đều bị chặn.
  - Khi lớp đã chuyển sang `grouping_phase=LOCKED`, sinh viên (kể cả trưởng nhóm) không được rời nhóm, loại thành viên hoặc lưu trữ/giải tán nhóm; chỉ giảng viên phụ trách hoặc `SYSTEM_ADMIN` mới được điều chỉnh/loại thành viên hoặc đóng nhóm. Sinh viên trưởng nhóm cũng không được tự dùng lệnh loại thành viên lên chính mình.
  - Mã tham gia lớp và mã mời nhóm là chuỗi ngẫu nhiên, chỉ lưu bản băm HMAC-SHA-256 và không bao giờ trả lại giá trị thô sau lần cấp. Khi một thành viên bị loại khỏi nhóm (`status=REMOVED`), hệ thống tự động vô hiệu hóa mã mời nhóm hiện hành (`invite_code_hash` và `invite_expires_at` bị xóa).
  - Mỗi sinh viên tham gia tối đa một nhóm đang hoạt động trong cùng lớp. Khi trưởng nhóm là thành viên duy nhất rời hoặc bị loại, thao tác yêu cầu xác nhận giải thể nhóm (`dissolve_if_sole_member=true`). Lưu trữ nhóm (`ARCHIVED`) bắt buộc có `reason`, giải phóng toàn bộ thành viên và tự hủy các yêu cầu gia nhập `PENDING`.
- **Nhiều dự án mỗi nhóm:** Một `StudyGroup` có thể liên kết với nhiều `Project` đang hoạt động đồng thời thông qua `GroupProjectLink` (duy nhất theo `project_id`).
- **Nhập danh sách sinh viên hàng loạt:** Trình duyệt đọc CSV/Excel thành mảng JSON tối đa 100 sinh viên/request; backend không nhận tệp thô. Classroom kiểm tra quyền lớp, khử trùng theo email/MSSV, gọi `apps.accounts.interface.provision_students` để tạo/tìm tài khoản rồi lưu ghi danh kèm báo cáo từng dòng và `Idempotency-Key`.

<a id="api-backend-và-quyền"></a>

## 3. Bề mặt API công khai

Các đường dẫn được gắn trực tiếp dưới tiền tố `/api/classroom/`. Các lệnh tạo/thay đổi không tự idempotent bắt buộc header `Idempotency-Key` (UUID); các lệnh cập nhật kiểm tra khóa lạc quan `version`.

| Nhóm API | Đường dẫn (sau `/api/classroom/`) | Quyền truy cập chính |
| --- | --- | --- |
| Môn học | `courses/`, `courses/{id}/`, `courses/{id}/{archive,unarchive}/` | Sinh viên xem môn thuộc lớp đang ghi danh `ACTIVE`; Giảng viên quản lý môn mình tạo; Admin quản lý toàn bộ danh mục. |
| Lớp học phần | `classes/`, `classes/{id}/`, `classes/{id}/summary/`, `teacher/classes/summary/`, `classes/{id}/{state,lock-grouping,unlock-grouping}/`, `classes/{id}/teachers/`, `classes/{id}/teachers/assign/` | Giảng viên phụ trách `ACTIVE` hoặc Admin; sinh viên đọc thông tin lớp và giảng viên đang hoạt động. |
| Ghi danh & Mã lớp | `classes/{id}/join-code/`, `classes/join/`, `classes/{id}/students/`, `classes/{id}/enrollments/`, `.../enrollments/{eid}/{exit,reactivate}/` | Sinh viên tham gia qua mã lớp hoặc tự rời lớp; Giảng viên lớp hoặc Admin thêm/nhập danh sách/loại/khôi phục sinh viên. |
| Nhóm học tập | `groups/`, `groups/{id}/`, `classes/{id}/groups/`, `classes/{id}/my-group/`, `groups/{id}/invite-code/`, `groups/join/` | Trưởng nhóm quản lý nhóm và cấp mã mời; Giảng viên/Admin xem và tạo nhóm thay cho Trưởng nhóm chỉ định. |
| Thành viên & Điều chỉnh | `groups/{id}/members/`, `.../members/me/`, `.../members/{user_id}/`, `groups/{id}/{leave,remove-member,transfer-leader}/`, `classes/{id}/adjust-member/` | Thành viên tự cập nhật `skills`/`responsibility`; Trưởng nhóm điều chỉnh thành viên; Giảng viên/Admin phân/chuyển/loại thành viên trong lớp. |
| Ghép nhóm mở | `classes/{id}/open-groups/`, `classes/{id}/unassigned-students/`, `groups/{id}/join-requests/`, `classes/{id}/my-join-requests/`, `.../join-requests/{req_id}/{approve,reject,cancel}/` | Sinh viên chưa có nhóm gửi/hủy tối đa 1 yêu cầu `PENDING`/lớp; Trưởng nhóm, Giảng viên lớp hoặc Admin phê duyệt/từ chối. |
| Đề tài nhóm | `groups/{id}/topic/`, `groups/{id}/topic/{submit,review}/` | Trưởng nhóm soạn và gửi duyệt; Giảng viên phụ trách `ACTIVE` phê duyệt hoặc yêu cầu chỉnh sửa kèm phản hồi. |
| Liên kết & Lịch sử | `groups/{id}/projects/`, `classes/{id}/activities/`, `groups/{id}/activities/` | Thành viên nhóm, Giảng viên phụ trách lớp hoặc Admin theo đúng phạm vi. |

<a id="rest-nội-bộ-và-kafka"></a>

## 4. Giao tiếp liên miền & Sự kiện

- **Với Identity (trong tiến trình):** Gọi [`apps/accounts/interface.py`](../../../apps/core-service/apps/accounts/interface.py) để xác minh vai trò `TEACHER`/`SYSTEM_ADMIN`, làm giàu hồ sơ theo trang (`get_users_batch`) và cấp tài khoản sinh viên (`provision_students`).
- **Với Work (trong tiến trình):**
  - Cung cấp [`apps/groups/interface.py`](../../../apps/core-service/apps/groups/interface.py) (`get_group_snapshot`, `get_teacher_group_ids`, `verify_feedback_scope`, `get_teacher_mention_ids`, `link_project`) cho Work xác minh nhóm, quyền giảng viên và ghi liên kết dự án.
  - Khi thành viên hoặc trạng thái nhóm thay đổi, Classroom gọi trực tiếp `apps.projects.interface.sync_group_membership` trong cùng giao dịch ACID để cập nhật `ProjectMember` trên các dự án đang hoạt động.
- **Sự kiện Kafka (`utask.classroom.events`):** Ghi bản ghi `classroom.group.membership.changed` (schema tại [`contracts/events/classroom.group.membership.changed.v1.json`](../../../contracts/events/classroom.group.membership.changed.v1.json)) vào bảng outbox dùng chung để `core-worker` phát sang Kafka (partition key = `class_id`) phục vụ các dịch vụ vệ tinh khi có hợp đồng.
- **Tích hợp Notification:** `notification-service` hiện chưa đăng ký consumer nguồn Classroom; khi bổ sung thông báo lớp học ở giai đoạn sau cần đăng ký hợp đồng sự kiện theo [hướng dẫn mở rộng Notification](../../notification-service/implementation.md#thêm-service-hoặc-event-mới).

## 5. Cấu hình & Kiểm thử

- **Cấu hình chính:** `CLASSROOM_ACCESS_CODE_HMAC_KEY` trong `infra/env/core-service.env` (xem [Vận hành Core Service](../operations.md)).
- **Kiểm thử tích hợp:** [`apps/core-service/tests/integration/classroom/test_classroom_flows.py`](../../../apps/core-service/tests/integration/classroom/test_classroom_flows.py) và luồng xuyên miền tại [`apps/core-service/tests/integration/cross_domain/test_end_to_end_core_flows.py`](../../../apps/core-service/tests/integration/cross_domain/test_end_to_end_core_flows.py).
