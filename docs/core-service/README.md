# UTask Core Service

`apps/core-service` là dịch vụ lõi của UTask được xây dựng theo kiến trúc **Django Modular Monolith** (nguyên khối phân tách mô-đun) trên một cơ sở dữ liệu PostgreSQL thống nhất (`core_db`). Dịch vụ đảm nhiệm ba miền nghiệp vụ cốt lõi (**Identity**, **Classroom**, **Work**) cùng tầng nền tảng dùng chung (**Platform**), đồng thời cung cấp giao diện tích hợp chuẩn cho các dịch vụ vệ tinh (`ai-service`, `integration-service`, `notification-service`).

Quyết định kiến trúc nền tảng nằm tại [ADR-006](../system/adr/006-consolidate-core-monolith.md).

## Bản đồ trách nhiệm theo miền

| Miền phụ trách | Mô-đun mã nguồn (`apps/core-service/`) | Dữ liệu sở hữu (`core_db`) | Đường dẫn API công khai | Tài liệu chi tiết |
| --- | --- | --- | --- | --- |
| **Identity** | `apps/accounts`, `apps/authentication` | Tài khoản (`User`), hồ sơ (`UserProfile`), vai trò toàn cục (`GlobalRole`, `UserGlobalRole`), phiên thiết bị (`UserSession`), nhật ký kiểm toán (`AuditLog`), yêu cầu đổi email (`EmailChangeRequest`) | `/api/auth/` | [Identity README](identity/README.md) · [Đặc tả API](identity/api-specification.md) · [Hợp đồng OpenAPI](../../contracts/api/identity-service.yaml) |
| **Classroom** | `apps/courses`, `apps/groups` | Môn học (`Course`), lớp học phần (`ClassSection`), phân công giảng viên (`ClassTeacher`), ghi danh (`Enrollment`), nhóm học tập (`StudyGroup`, `GroupMember`), yêu cầu gia nhập (`GroupJoinRequest`), đề xuất đề tài (`GroupTopicProposal`), liên kết nhóm–dự án (`GroupProjectLink`) | `/api/classroom/` | [Classroom README](classroom/README.md) · [Sơ đồ & ERD](classroom/diagram/README.md) · [Hợp đồng OpenAPI](../../contracts/api/classroom-service.yaml) |
| **Work** | `apps/projects`, `apps/sprints`, `apps/tasks`, `apps/collaboration`, `apps/integrations` | Dự án (`Project`, `ProjectMember`, `State`), Sprint (`Sprint`, `SprintTask`), công việc (`Epic`, `Label`, `Task`, `TaskAssignment`, `TaskLabel`, `TaskRelation`), cộng tác (`Comment`, `CommentMention`, `Attachment`), kết nối & liên kết GitHub (`GitHubConnectionOperation`, `TaskGitHubLink`) | `/api/work/` | [Work README](work/README.md) · [Đặc tả API](work/api-specification.md) · [Hợp đồng OpenAPI](../../contracts/api/work-service.yaml) |
| **Platform (Nền tảng dùng chung)** | `apps/messaging`, `apps/activities`, `common/`, `infrastructure/`, `config/` | Hàng đợi sự kiện (`OutboxEvent` / `core_outbox_events`), chống lặp (`IdempotencyRecord` / `core_idempotency_records`), nhật ký tiêu thụ (`ConsumedEvent` / `core_consumed_events`), lịch sử hoạt động (`ClassroomActivity`, `WorkActivity`) | `/healthz`, `/openapi/`, `/docs/` và `/api/v1/internal/` (chỉ mạng nội bộ) | [Kiến trúc nội bộ](architecture.md) · [Vận hành & Cấu hình](operations.md) |

## Ranh giới hệ thống

- **Bên trong `core-service`:** Ba miền `identity`, `classroom` và `work` giao tiếp trực tiếp trong tiến trình thông qua các tệp giao diện công khai `interface.py` (`apps/accounts/interface.py`, `apps/groups/interface.py`, `apps/projects/interface.py`). Không import chéo model hay truy vấn trực tiếp bảng thuộc miền khác; ranh giới được kiểm tra tự động bằng AST test ([architecture.md](architecture.md)).
- **Với các dịch vụ vệ tinh:**
  - `notification-service`: nhận sự kiện từ Kafka (`utask.identity.events`, `utask.work.events`) và gọi ngược API nội bộ để lấy danh bạ liên hệ, xác minh phiên và phân giải ngữ cảnh/quyền thông báo.
  - `integration-service`: là dịch vụ duy nhất gọi GitHub API. Giao tiếp hai chiều với miền Work qua REST nội bộ (chuẩn bị/xác nhận kết nối repository, đối soát tham chiếu, đọc hoạt động GitHub) và Kafka (`utask.integration.events`).
  - `ai-service`: xác thực phiên qua Identity, kiểm tra quyền và đọc ngữ cảnh có giới hạn (context) từ Work qua REST nội bộ, không đọc trực tiếp `core_db` và không tự ghi dữ liệu nghiệp vụ.

## Mục lục tài liệu Core Service

- **Tổng quan & Vận hành:**
  - [Kiến trúc mô-đun & ranh giới miền](architecture.md)
  - [Cấu hình, triển khai & kiểm thử](operations.md)
  - [Dữ liệu mẫu Core cho phát triển](development-data.md).
- **Tài liệu từng miền phụ trách:**
  - [Miền Identity](identity/README.md) — [Đặc tả API](identity/api-specification.md) · [Kiểm thử](identity/testing-specification.md) · [Sơ đồ](identity/diagram/README.md)
  - [Miền Classroom](classroom/README.md) — [Sơ đồ & ERD](classroom/diagram/README.md) · [Hợp đồng OpenAPI](../../contracts/api/classroom-service.yaml)
  - [Miền Work](work/README.md) — [Đặc tả API](work/api-specification.md) · [Liên kết nhóm–dự án](work/group-project-linking.md) · [Tích hợp GitHub](work/github-integration.md) · [Tích hợp AI](work/ai-integration.md) · [Sơ đồ](work/diagram/README.md)
- **Tài liệu hệ thống liên quan:**
  - [Kiến trúc UTask](../system/architecture.md) · [Quyền sở hữu dữ liệu](../system/data-ownership.md) · [Giao tiếp REST & Kafka](../system/communication.md) · [Danh mục sự kiện Kafka](../system/kafka-events.md)
