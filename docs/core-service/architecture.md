# Kiến trúc mô-đun — UTask Core Service

Tài liệu này mô tả cấu trúc mã nguồn, quy tắc phân tầng và cơ chế kiểm soát ranh giới bên trong [`apps/core-service`](../../apps/core-service/README.md).

## 1. Cấu trúc thư mục mã nguồn

```text
apps/core-service/
├── config/                    # Cấu hình Django, định tuyến URL, Celery, OpenAPI
│   ├── settings/              # base.py, development.py, production.py, test.py
│   ├── urls.py                # Entry URLconf: healthz, OpenAPI/Swagger, /api/{auth,classroom,work}/ và internal
│   ├── urls_domains/          # URLconf riêng cho từng miền để xuất OpenAPI độc lập (identity, classroom, work)
│   ├── urls_internal.py       # Tuyến S2S nội bộ mount tại root cho bí danh DNS Docker
│   ├── celery.py              # Khởi tạo Celery app & tín hiệu heartbeat của worker
│   └── api_documentation.py   # Tiện ích cấu hình drf-spectacular
├── common/                    # Thư viện dùng chung thuần túy (0 Django model, 0 migration)
│   ├── authentication.py      # Xác thực JWT RS256 & trạng thái phiên
│   ├── permissions.py         # Lớp kiểm tra quyền DRF & xác thực X-Service-Key / X-Service-Token
│   ├── responses.py           # Khung phản hồi thống nhất 5 trường (Unified Response Envelope)
│   ├── renderers.py           # UnifiedJSONRenderer
│   ├── errors.py              # CoreAPIError và mã lỗi chuẩn hóa
│   ├── exception_handler.py   # Chuẩn hóa lỗi DRF/Django sang tiếng Việt theo envelope
│   ├── middleware.py          # TrustedProxyClientIPMiddleware xác định IP client tin cậy
│   ├── pagination.py          # Phân trang trang (page) và con trỏ ký (cursor)
│   └── content.py             # Làm sạch nội dung đầu vào (strip HTML)
├── infrastructure/            # Adapter tích hợp hạ tầng và dịch vụ bên ngoài
│   ├── storage.py             # Cloudflare R2 (presigned URL, HEAD, delete) cho Avatar & Attachment
│   ├── kafka.py               # Cấu hình producer/consumer confluent-kafka
│   ├── integration.py         # HTTP client gọi integration-service (mặc định UnavailableIntegration)
│   └── ai.py                  # HTTP client gọi ai-service xác thực proposal (mặc định UnavailableProposals)
├── apps/                      # 11 Django app phẳng theo 4 tầng phụ thuộc
│   ├── messaging/             # Tầng 0 — Outbox, IdempotencyRecord, ConsumedEvent, mail crypto, lệnh quản trị
│   ├── accounts/              # Tầng 0 — User, Profile, GlobalRole, UserSession, AuditLog, EmailChangeRequest, interface.py
│   ├── authentication/        # Tầng 0 — Login/JWT/Session views & services, allauth/Axes adapters, JWKS (0 model)
│   ├── courses/               # Tầng 1 — Course, ClassSection, ClassTeacher, Enrollment
│   ├── projects/              # Tầng 1 — Project, ProjectMember, State, Board/Dashboard/Oversight, interface.py
│   ├── groups/                # Tầng 2 — StudyGroup, GroupMember, JoinRequest, TopicProposal, interface.py
│   ├── sprints/               # Tầng 2 — Sprint lifecycle, scope, burndown/velocity
│   ├── tasks/                 # Tầng 2 — Task, Subtask, Epic, Label, Relation, AI apply, notification resolver
│   ├── collaboration/         # Tầng 2 — Comment, CommentMention, Attachment
│   ├── integrations/          # Tầng 2 — GitHubConnectionOperation, TaskGitHubLink, consumer Integration
│   └── activities/            # Tầng 3 — ClassroomActivity & WorkActivity dùng chung toàn Core
└── tests/                     # Unit, Integration (identity/classroom/work/cross_domain), Contract, Architecture
```

Mỗi app nghiệp vụ tổ chức nội bộ nhất quán theo trách nhiệm: `models.py` (lược đồ dữ liệu), `serializers/` (xác thực & biểu diễn), `queries/` (truy vấn đọc), `services/` (lệnh ghi & giao dịch), `views/` (tầng HTTP), `permissions.py` (guard quyền) và `urls.py` (định tuyến).

## 2. Phân tầng phụ thuộc & Ranh giới miền

Core Service duy trì đồ thị phụ thuộc một chiều (không vòng lặp) giữa 3 miền nghiệp vụ và tầng nền tảng:

```mermaid
flowchart TD
    subgraph Platform["Tầng nền tảng (common / infrastructure / apps.messaging / apps.activities)"]
        Common["common/ & infrastructure/"]
        Msg["apps.messaging"]
        Act["apps.activities"]
    end

    subgraph Identity["Miền Identity"]
        Acc["apps.accounts (interface.py)"]
        Auth["apps.authentication"]
    end

    subgraph Classroom["Miền Classroom"]
        Crs["apps.courses"]
        Grp["apps.groups (interface.py)"]
    end

    subgraph Work["Miền Work"]
        Prj["apps.projects (interface.py)"]
        WSub["apps.sprints · tasks · collaboration · integrations"]
    end

    Classroom -->|"chỉ qua apps.accounts.interface"| Identity
    Work -->|"chỉ qua apps.accounts.interface"| Identity
    Work -->|"chỉ qua apps.groups.interface"| Classroom
    Classroom -->|"chỉ qua apps.projects.interface"| Work
```

### Quy tắc ranh giới được cưỡng chế tự động

Tệp [`tests/test_architecture_boundaries.py`](../../apps/core-service/tests/test_architecture_boundaries.py) phân tích AST toàn bộ mã nguồn Python (trừ `migrations/`) trong mỗi lần chạy kiểm thử để đảm bảo hai bất biến:

1. **Cô lập miền nghiệp vụ (`test_no_cross_domain_model_or_internal_imports`):**
   - Miền `identity` (`accounts`, `authentication`), `classroom` (`courses`, `groups`) và `work` (`projects`, `sprints`, `tasks`, `collaboration`, `integrations`) **không được import trực tiếp model, query hoặc service nội bộ của miền khác**.
   - Giao tiếp xuyên miền chỉ được phép đi qua ba điểm vào công khai:
     - `apps.accounts.interface`
     - `apps.groups.interface`
     - `apps.projects.interface`
2. **Tầng dùng chung không sở hữu dữ liệu (`test_common_layer_defines_no_django_models`):**
   - Thư mục `common/` không được khai báo bất kỳ `models.Model` hoặc migration nào.

## 3. Giao diện liên miền trong tiến trình (`interface.py`)

Nhờ dùng chung một tiến trình và một cơ sở dữ liệu `core_db`, các thao tác xác minh và đồng bộ giữa 3 miền lõi chạy trực tiếp trong giao dịch ACID thay vì qua HTTP hoặc Kafka nội bộ:

| Giao diện | Hàm công khai chính | Mục đích |
| --- | --- | --- |
| [`apps/accounts/interface.py`](../../apps/core-service/apps/accounts/interface.py) | `get_user_roles`, `has_global_role`, `get_user_profiles`, `get_users_batch`, `provision_students` | Tra cứu vai trò toàn cục, lấy hồ sơ hiển thị hàng loạt cho Classroom/Work và cấp tài khoản sinh viên khi nhập danh sách lớp. |
| [`apps/groups/interface.py`](../../apps/core-service/apps/groups/interface.py) | `get_group_snapshot`, `get_teacher_group_ids`, `verify_feedback_scope`, `get_teacher_mention_ids`, `link_project` | Xác minh nhóm/trưởng nhóm khi tạo dự án, lấy phạm vi lớp giảng viên phụ trách cho giám sát Work, xác minh quyền phản hồi/nhắc tên và ghi liên kết `GroupProjectLink`. |
| [`apps/projects/interface.py`](../../apps/core-service/apps/projects/interface.py) | `sync_group_membership` | Đồng bộ tức thì thay đổi thành viên nhóm sang toàn bộ dự án đang hoạt động (chưa lưu trữ/xóa) gắn với nhóm đó trong cùng giao dịch. |

## 4. Định tuyến công khai & Giao tiếp với dịch vụ vệ tinh

### Tuyến công khai (qua Nginx Gateway)

[`config/urls.py`](../../apps/core-service/config/urls.py) gắn trực tiếp các tiền tố công khai theo miền — Nginx chuyển tiếp nguyên đường dẫn mà không cần viết lại tiền tố:

- `/api/auth/` → `apps.authentication.urls`, `apps.accounts.urls` (OpenAPI: `/api/auth/openapi/`, Swagger UI: `/api/auth/docs/`)
- `/api/classroom/` → `apps.courses.urls`, `apps.groups.urls`, hoạt động lớp từ `apps.activities.urls` (OpenAPI: `/api/classroom/openapi/`, Swagger UI: `/api/classroom/docs/`)
- `/api/work/` → `apps.projects.urls`, `apps.sprints.urls`, `apps.tasks.urls`, `apps.collaboration.urls`, `apps.integrations.urls` (OpenAPI: `/api/work/openapi/`, Swagger UI: `/api/work/docs/`)
- Hợp nhất Core: `/healthz`, `/openapi/`, `/docs/`

### Tuyến nội bộ (chỉ mạng Docker riêng tư)

Container `core-service` đăng ký ba bí danh mạng Docker (`identity-service`, `classroom-service`, `work-service`) trên cổng nội bộ `8000` (xem [`infra/compose/core.yml`](../../infra/compose/core.yml)). [`config/urls_internal.py`](../../apps/core-service/config/urls_internal.py) mount các tuyến nội bộ tại root (Nginx chặn toàn bộ `/api/v1/internal/` từ bên ngoài):

- `GET /.well-known/jwks.json` — Khóa công khai RS256 xác minh JWT cho Gateway và các dịch vụ vệ tinh.
- `GET /users/me` — Xác minh danh tính người dùng từ Bearer JWT cho `integration-service`.
- `POST /api/v1/internal/auth/session-status` — Kiểm tra phiên hoạt động thời gian thực (header `X-Service-Key` + Actor Bearer).
- `POST /api/v1/internal/users/notification-contacts` — Tra cứu danh bạ email/tên hiển thị cho `notification-service` (header `X-Service-Token`).
- `POST /api/v1/internal/users/provision-students`, `POST /api/v1/internal/users/{user_id}/resend-activation`, `GET /api/v1/internal/users/{user_id}/oauth/GITHUB` — Các tuyến nội bộ miền Identity.
- `POST /api/v1/internal/notifications/resolve` — Kiểm tra quyền hiện hành và dựng nội dung/ngữ cảnh thông báo Work cho `notification-service` (header `X-Service-Token`; hỗ trợ cả yêu cầu đơn và yêu cầu lô qua trường `"items"`).
- `POST /api/v1/internal/ai/targets/{target_type}/{target_id}/authorize`, `GET /api/v1/internal/ai/targets/{target_type}/{target_id}/contexts/{domain}` — Cấp phép và cung cấp ngữ cảnh giới hạn cho `ai-service` (header `X-Service-Key` + Actor Bearer).
- `POST /api/v1/internal/integration/projects/{project_id}/authorize`, `GET /api/v1/internal/integration/projects/{project_id}/github/operations/{operation_id}` — Cấp phép đọc và đối soát biên nhận kết nối GitHub cho `integration-service`.

## 5. Chuẩn phản hồi & Xử lý lỗi

Mọi endpoint nghiệp vụ của Core Service sử dụng chung một khung JSON 5 trường (`Unified Response Envelope`):

```json
{
  "success": true,
  "message": "Thông báo tiếng Việt rõ ràng cho người dùng.",
  "data": {},
  "meta": null,
  "error": null
}
```

Khi xảy ra lỗi (`4xx`/`5xx`), `success` là `false`, `data` và `meta` là `null`, và `error` có cấu trúc `{"code": "<UPPER_SNAKE_CASE>", "details": [{"field": "...", "issue": "..."}]}`. Ngoại lệ theo giao thức chuẩn hoặc hợp đồng đối tác nội bộ gồm: `/.well-known/jwks.json` (`{"keys": [...]}`), `GET /api/v1/internal/ai/.../contexts/{domain}` (`ContextDocument` phẳng), và các endpoint nội bộ của `notification-service`.
