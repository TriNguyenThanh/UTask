# Miền Work — Core Service

Miền **Work** quản lý không gian làm việc dự án đồ án của nhóm sinh viên: dự án, thành viên và công suất dự án, cấu hình cột trạng thái Kanban, backlog, Epic, nhãn, Sprint, Task/Subtask, quan hệ phụ thuộc, bình luận, tệp đính kèm, giám sát tiến độ và tích hợp dữ kiện GitHub/AI. Mã nguồn nằm tại 5 app nghiệp vụ (`apps/projects`, `apps/sprints`, `apps/tasks`, `apps/collaboration`, `apps/integrations`) trong [`apps/core-service`](../../../apps/core-service/README.md).

- **Tài liệu cùng miền:** [Đặc tả API](api-specification.md) · [Liên kết nhóm–dự án](group-project-linking.md) · [Tích hợp GitHub](github-integration.md) · [Tích hợp AI](ai-integration.md) · [Sơ đồ kiến trúc & ERD](diagram/README.md)
- **Hợp đồng OpenAPI:** [`contracts/api/work-service.yaml`](../../../contracts/api/work-service.yaml) · [`contracts/api/work-ai-context-v1.yaml`](../../../contracts/api/work-ai-context-v1.yaml) (schema động tại `/api/work/openapi/`, Swagger UI tại `/api/work/docs/`)
- **Tổng quan Core Service:** [Core Service README](../README.md) · [Kiến trúc](../architecture.md) · [Vận hành](../operations.md)

## 1. Phạm vi phụ trách & Dữ liệu sở hữu

Work sở hữu các bảng dự án và thực thi công việc trong `core_db` (mô hình chi tiết tại [ERD Work](diagram/erd.md)):

| Mô-đun | Thực thể sở hữu | Trách nhiệm chính |
| --- | --- | --- |
| `apps/projects` | `Project`, `ProjectMember`, `State`, `interface.py` | Vòng đời dự án (tạo từ nhóm, lưu trữ/mở lại), cấu hình trạng thái Kanban theo 6 nhóm chuẩn, truy vấn Board/Dashboard/My Work/Giám sát giảng viên, công thức tiến độ tất định (`metrics.py`), đồng bộ thành viên từ Classroom, cấp ngữ cảnh AI và xác minh/áp dụng nguyên tử kế hoạch chat AI (`chat-plans/apply/`, `chat-plans/{plan_id}/receipt/`). |
| `apps/sprints` | `Sprint`, `SprintTask` | Vòng đời Sprint (`DRAFT` → `ACTIVE` → `COMPLETED`), quản lý phạm vi (bắt buộc lý do khi đổi phạm vi Sprint đang chạy), báo cáo tiến độ, burndown và snapshot lịch sử khi đóng Sprint. |
| `apps/tasks` | `Epic`, `Label`, `Task`, `TaskLabel`, `TaskAssignment`, `TaskRelation` | Quản lý Task/Subtask, mã định danh `<IDENTIFIER>-<SEQ>`, thứ tự ưu tiên phân số (`sort_order`), chuyển trạng thái, cờ bị chặn (`blocked`), nhắc hạn định kỳ và resolver nội dung thông báo. |
| `apps/collaboration` | `Comment`, `CommentMention`, `Attachment` | Trao đổi trên Task/Project, phản hồi giảng viên (`is_teacher_feedback`), nhắc tên có kiểm soát phạm vi và tệp đính kèm qua Cloudflare R2 (presign/confirm/download/cleanup). |
| `apps/integrations` | `GitHubConnectionOperation`, `TaskGitHubLink`, `consumer.py` | Kết nối repository chính của dự án với `integration-service`, theo dõi trạng thái xác minh GitHub thành viên, liên kết/xác nhận branch/commit/PR vào Task và BFF đọc hoạt động GitHub của dự án. |

## 2. Quy tắc nghiệp vụ & Phân quyền cốt lõi

- **Cô lập theo dự án:** Mọi truy vấn tài nguyên con đều lọc theo phạm vi dự án hợp lệ của người gọi; ngoài phạm vi trả `404 RESOURCE_NOT_FOUND` để không làm lộ sự tồn tại tài nguyên.
- **Phân quyền vai trò dự án & Trạng thái lớp/nhóm:**
  - `LEADER` (`ProjectMember` trạng thái `ACTIVE`): quản lý dự án, cột trạng thái, Epic, nhãn (`Label`), quan hệ phụ thuộc công việc (`TaskRelation`), vòng đời/phạm vi Sprint, tạo/xóa/lưu trữ Task, xem danh sách công việc đã xóa (`?status=deleted`), sắp xếp lại thứ tự thẻ trong cột Kanban, cập nhật công suất thành viên, gỡ khai báo GitHub chưa xác minh của thành viên, kết nối repository GitHub và phê duyệt áp dụng đề xuất AI. Trưởng nhóm được xóa bình luận của thành viên dự án, nhưng **không được xóa nhận xét giảng viên hoặc bình luận của quản trị viên**. Mở lại dự án (`unarchive`) xác minh lại snapshot trạng thái nhóm và quyền trưởng nhóm hiện hành từ Classroom ngay trong giao dịch khóa dự án; thành viên nhóm luôn được đồng bộ sang dự án kể cả khi dự án đang lưu trữ.
  - `MEMBER` (`ACTIVE`): đọc toàn dự án (trừ danh sách công việc đã xóa), cập nhật các trường nội dung/chuyển cột trạng thái/chặn/liên kết GitHub/đính kèm tệp trên **các Task được phân công**, bình luận và đính kèm tệp cấp dự án. Không được tạo Subtask lồng dưới Subtask (`depth=1`), không được sửa nhãn, quan hệ phụ thuộc, hay sắp xếp vị trí trong cột Kanban; khi `MEMBER` chuyển Task sang cột mới, hệ thống tự động nối thẻ vào cuối cột đích thay vì nhận thứ tự tùy ý từ client.
  - Giảng viên phụ trách lớp (xác minh qua `apps.groups.interface`): quyền chỉ đọc toàn bộ dự án/Board/Backlog/Dashboard (trừ công việc đã xóa), xem giám sát lớp và gửi phản hồi giảng viên (`is_teacher_feedback=true`).
  - Ràng buộc vòng đời lớp/nhóm (trừ dự án độc lập không gắn lớp): khi `ClassSection=CLOSED`, toàn bộ lệnh ghi miền Work của sinh viên (gồm tạo/sửa Task, metadata, đính kèm, bình luận, khai báo GitHub và áp dụng kế hoạch chat AI) đều bị chặn, trong khi giảng viên phụ trách vẫn gửi được phản hồi chấm điểm nếu `StudyGroup=ACTIVE`; khi `ClassSection=ARCHIVED` hoặc `StudyGroup=ARCHIVED`, cả ghi dữ liệu Work lẫn phản hồi giảng viên đều bị chặn.
  - `SYSTEM_ADMIN`: không tự động có quyền đọc nội dung dự án hay danh sách thành viên; chỉ được gửi/sửa/xóa bình luận thuần (không gắn `@mention`) của chính mình trên dự án đang gắn với lớp `OPEN` và nhóm `ACTIVE` (không gắn cờ phản hồi giảng viên).
- **Tính toán tiến độ tất định (`work-metrics-v1`):** Tỷ lệ hoàn thành, khối lượng công việc (workload), công việc quá hạn/bị chặn và tín hiệu rủi ro giám sát được tính bằng công thức rõ ràng từ dữ liệu `core_db`, không phụ thuộc LLM.
- **Toàn vẹn & Chống lặp:** Các lệnh tạo dự án/task/subtask, áp dụng AI, đổi phạm vi/đóng Sprint và xác nhận upload/liên kết GitHub bắt buộc `Idempotency-Key`. Các lệnh sửa trạng thái/phiên bản dùng khóa lạc quan (`expected_version`) và ghi đồng thời thay đổi nghiệp vụ, `WorkActivity` (`work_activities`), `OutboxEvent` (`core_outbox_events`) trong một `transaction.atomic()`. Dự án đã lưu trữ chỉ cho phép đọc.
- **Nguyên tắc an toàn AI, Tài khoản GitHub, Tệp đính kèm & Hiệu năng khóa:**
  - Merge Pull Request không tự động đóng Task. AI chỉ tạo đề xuất; chỉ Work áp dụng thay đổi trong một transaction nguyên tử sau khi xác nhận từ người dùng, kiểm quyền hiện hành (`LEADER` hoặc `MEMBER` đúng phạm vi được phân công, kiểm trạng thái lớp/nhóm) và xác thực lại toàn vẹn kế hoạch (`plan_id`, `version`, `digest`) qua `RemoteChatPlans`.
  - Khai báo tài khoản GitHub (`github_username`) chuẩn hóa theo định dạng hợp lệ của GitHub (tối đa 39 ký tự) và duy nhất (không phân biệt hoa/thường) giữa các thành viên hoạt động trong cùng dự án; khi đồng bộ xác minh OAuth (`apply_account_fact`) hoặc kích hoạt lại thành viên trong `synchronize_membership`, handle chưa xác minh trùng lặp bị thu hồi an toàn mà không làm sập giao dịch hay ghi đè tài khoản đã xác minh.
  - Xác nhận tệp đính kèm kiểm quyền/trạng thái dự án trước khi gọi `R2Storage.inspect`; `inspect` đọc luồng UTF-8 tuần tự cho `text/plain`, giới hạn 5 MB trước `json.loads` cho `application/json` và dùng `Range` 64 KB cho tệp nhị phân. Endpoints `presigned-url` và `POST attachments/` giới hạn theo scope `attachment_upload` (60 req/phút). Truy vấn báo cáo Sprint (`scope_read`) dùng read snapshot không giữ khóa hàng `Project`.

## 3. Bề mặt API

### API công khai (tiền tố `/api/work/`)

| Nhóm | Đường dẫn tiêu biểu | Chức năng |
| --- | --- | --- |
| Dự án & Cấu hình | `/projects/`, `/projects/{id}/`, `/projects/{id}/{archive,unarchive}/`, `/projects/{id}/members/`, `/projects/{id}/states/` | Quản lý dự án, thành viên, công suất và cột trạng thái Kanban. |
| Tổng quan & Giám sát | `/projects/{id}/kanban/`, `/projects/{id}/dashboard/`, `/projects/{id}/activities/`, `/me/tasks/`, `/me/overview/`, `/teacher/oversight/projects/` | Bảng Kanban, thống kê dự án, tổng hợp công việc cá nhân và bảng giám sát rủi ro cho giảng viên. |
| Sprint | `/projects/{id}/sprints/`, `/sprints/{id}/{start,close,tasks,progress,burndown}/` | Quản lý vòng đời Sprint, phạm vi công việc và biểu đồ tiến độ. |
| Công việc | `/projects/{id}/{epics,labels,tasks}/`, `/tasks/{id}/`, `/tasks/{id}/{transition,block,subtasks,relations}/` | CRUD công việc, chuyển cột/thứ tự và quan hệ phụ thuộc. |
| AI Context & Plan Apply | `/projects/{id}/chat-plans/apply/`, `/projects/{id}/chat-plans/{plan_id}/receipt/` (và nội bộ `/api/v1/internal/ai/...`) | Xác minh `plan_id`/`version`/`digest` với AI Service qua `RemoteChatPlans`, thực thi nguyên tử kế hoạch (Task/Subtask/Sprint/Comment) và trả biên nhận chống gửi trùng (`Idempotency-Key`). |
| Cộng tác | `/projects/{id}/comments/`, `/tasks/{id}/comments/`, `/comments/{id}/`, `/projects/{id}/attachments/`, `/tasks/{id}/attachments/` | Bình luận, phản hồi giảng viên và tệp đính kèm R2. |
| GitHub | `/projects/{id}/github/{repository,activity}/`, `/tasks/{id}/github-links/`, `/tasks/{id}/github-links/{link_id}/confirm/` | Gắn repository, xem hoạt động GitHub (có cache Redis ngắn và gộp `linked_task_ids`) và xác nhận liên kết PR/commit/branch. |

### API nội bộ S2S (tại root qua `http://work-service:8000`)

- **Cho `ai-service` (`X-Service-Key` + Actor Bearer):**
  - `POST /api/v1/internal/ai/targets/{target_type}/{target_id}/authorize`
  - `GET /api/v1/internal/ai/targets/{target_type}/{target_id}/contexts/{domain}` (trả `ContextDocument` phẳng <= 64 KiB, không PII; chi tiết tại [Tích hợp AI](ai-integration.md))
- **Cho `integration-service`:**
  - `POST /api/v1/internal/integration/projects/{project_id}/authorize` (`X-Service-Key` + Actor Bearer)
  - `GET /api/v1/internal/integration/projects/{project_id}/github/operations/{operation_id}` (`X-Service-Key` đối soát biên nhận kết nối)
- **Cho `notification-service` (`X-Service-Token`):**
  - `POST /api/v1/internal/notifications/resolve` (hỗ trợ cả yêu cầu đơn lẫn yêu cầu lô qua trường `"items"`; kiểm tra quyền hiện hành và dựng `title`, `body`, `target` kèm `context` có cấu trúc)

## 4. Giao tiếp, Outbox & Tác vụ nền

- **Nội bộ Core (in-process):** Dùng [`apps/accounts/interface.py`](../../../apps/core-service/apps/accounts/interface.py) để làm giàu hồ sơ hiển thị và [`apps/groups/interface.py`](../../../apps/core-service/apps/groups/interface.py) để xác minh nhóm, phạm vi giảng viên, quyền phản hồi/nhắc tên và ghi `GroupProjectLink`.
- **Phát sự kiện Kafka (`utask.work.events`):** `core-worker` phát các sự kiện nghiệp vụ từ bảng `core_outbox_events` (partition key = `project_id`, envelope v1 dùng trường `data`), bao gồm `project.created`, `task.assigned`, `task.transitioned`, `task.deadline.reminder`, `comment.mentions.added`, `teacher.feedback.added`, `project.repository.requested` và `project.repository.updated`.
- **Tiêu thụ sự kiện Kafka (`utask.integration.events`):** Container `core-consumer` (`python manage.py consume_integration`, DLQ `utask.work.integration.dlq`) định tuyến 3 sự kiện từ `integration-service`: `integration.project.connection.changed`, `integration.github.account.changed` và `integration.github.reference.detected`.
- **Tác vụ nền trong `core-worker`:** `recover_connections` (10 giây), `scan_deadlines` (300 giây) và `cleanup_attachments` (300 giây).

## 5. Cấu hình & Kiểm thử

- **Adapter tích hợp ngoài:** `WORK_INTEGRATION_ADAPTER` (mặc định `infrastructure.integration.UnavailableIntegration`, bật thật bằng `RemoteIntegration` cùng `WORK_GITHUB_CONNECTION_ENABLED=true`). Xem danh mục biến đầy đủ tại [Vận hành Core Service](../operations.md).
- **Kiểm thử tích hợp & hợp đồng:** [`apps/core-service/tests/integration/work/test_work_flows.py`](../../../apps/core-service/tests/integration/work/test_work_flows.py), [`apps/core-service/tests/integration/cross_domain/test_end_to_end_core_flows.py`](../../../apps/core-service/tests/integration/cross_domain/test_end_to_end_core_flows.py) và [`apps/core-service/tests/contract/test_external_team_contracts.py`](../../../apps/core-service/tests/contract/test_external_team_contracts.py).
