# Đặc tả kiểm thử — Miền Identity (Core Service)

Tài liệu mô tả phạm vi, cấu trúc kiểm thử và cách thực thi kiểm thử cho miền Identity (`apps/accounts`, `apps/authentication`) trong [`apps/core-service`](../../../apps/core-service/README.md).

- **Tài liệu liên quan:** [Miền Identity](README.md) · [Đặc tả API](api-specification.md) · [ERD Identity](diagram/erd.md) · [Vận hành Core Service](../operations.md)
- **Hợp đồng OpenAPI chuẩn:** [`contracts/api/identity-service.yaml`](../../../contracts/api/identity-service.yaml) (41 thao tác mặc định + 9 thao tác mở theo cờ OAuth/Avatar)

## 1. Phạm vi và nguyên tắc kiểm thử

- **Unit (`tests/unit/`):** kiểm tra tầng `common/` (envelope 5 trường, thông báo tiếng Việt, mã lỗi, xử lý ngoại lệ, heartbeat) và `apps/messaging/` (mã hóa AES-256-GCM cho sự kiện mail, outbox, publisher) mà không phụ thuộc database khi không cần thiết.
- **Integration (`tests/integration/identity/`, `tests/integration/cross_domain/`):** chạy trên PostgreSQL 16 thật theo `config.settings.test` để xác minh ràng buộc cơ sở dữ liệu, `transaction.atomic()`/rollback, khóa hàng, xoay vòng/chống phát lại JWT, `django-axes` lockout, cấp phát sinh viên và giao tiếp in-process với Classroom/Work.
- **Contract (`tests/contract/`):** kiểm tra sự khớp nối giữa URLconf/serializer thật với hợp đồng OpenAPI (`contracts/api/identity-service.yaml`) và các endpoint nội bộ S2S (`session-status`, `notification-contacts`, `provision-students`).
- **Kiến trúc (`tests/test_architecture_boundaries.py`):** kiểm tra AST đảm bảo miền `identity` không bị import model nội bộ từ `classroom`/`work` và `common/` không khai báo Django model.
- **Tích hợp ngoài:** kiểm thử OAuth Google/GitHub và lưu trữ Cloudflare R2 dùng adapter giả tại `tests/fixtures/storage.py` cho nhánh logic và rollback; kết quả test dùng adapter giả không thay thế nghiệm thu provider thật hoặc môi trường staging.

## 2. Nhóm hành vi được kiểm chứng

| Nhóm nghiệp vụ | Tệp kiểm thử chính (`apps/core-service/`) | Nội dung kiểm chứng |
| --- | --- | --- |
| Đăng ký, đăng nhập & JWT | [`tests/integration/identity/test_identity_flows.py`](../../../apps/core-service/tests/integration/identity/test_identity_flows.py) | Đăng ký theo cờ `IDENTITY_REQUIRE_EMAIL_ACTIVATION`, kích hoạt tài khoản pending, đăng nhập bằng email/username, RS256 JWKS, xoay vòng refresh token, thu hồi family khi phát lại (replay), `logout`/`logout-all`, quản lý phiên thiết bị. |
| Mật khẩu & Chống brute-force | [`tests/integration/identity/test_identity_flows.py`](../../../apps/core-service/tests/integration/identity/test_identity_flows.py) | `django-axes` khóa sau 5 lần sai/15 phút (`429 RATE_LIMIT_EXCEEDED`), quên/đặt lại mật khẩu, đổi mật khẩu và đặt mật khẩu lần đầu (`/password-set`) thu hồi toàn bộ phiên. |
| Hồ sơ, MSSV & Tự phục vụ | [`tests/integration/identity/test_identity_flows.py`](../../../apps/core-service/tests/integration/identity/test_identity_flows.py) | `GET/PATCH/DELETE /users/me`, chuẩn hóa và duy nhất `student_id`, quy trình đổi email xác minh (`email-change/{request,confirm}`), tra cứu `/users/{id}`, `/users/batch`, `/users/search` và thông báo lỗi tiếng Việt. |
| Quản trị (`SYSTEM_ADMIN`) | [`tests/integration/identity/test_identity_flows.py`](../../../apps/core-service/tests/integration/identity/test_identity_flows.py) | Tạo/xem/sửa/xóa mềm/khôi phục user, đổi trạng thái, gán/gỡ vai trò toàn cục, mở khóa `django-axes`, nhật ký `AuditLog`, quản lý phiên người dùng và các guard chống tự xóa/tự đình chỉ/tự gỡ quyền admin. |
| Cấp phát sinh viên & Xuyên miền | [`tests/integration/cross_domain/test_end_to_end_core_flows.py`](../../../apps/core-service/tests/integration/cross_domain/test_end_to_end_core_flows.py) | `apps.accounts.interface.provision_students`, idempotency theo `Idempotency-Key`, xử lý từng dòng và luồng liên miền Identity → Classroom → Work. |
| Hợp đồng S2S & Outbox Mail | [`tests/contract/test_external_team_contracts.py`](../../../apps/core-service/tests/contract/test_external_team_contracts.py) · [`tests/unit/messaging/test_messaging_core.py`](../../../apps/core-service/tests/unit/messaging/test_messaging_core.py) | `POST /api/v1/internal/auth/session-status`, `POST /api/v1/internal/users/notification-contacts`, mã hóa/giải mã AES-256-GCM cho sự kiện mail và ghi/đọc `core_outbox_events`. |
| Khung phản hồi & Ranh giới | [`tests/unit/common/test_common_layer.py`](../../../apps/core-service/tests/unit/common/test_common_layer.py) · [`tests/test_architecture_boundaries.py`](../../../apps/core-service/tests/test_architecture_boundaries.py) | Unified Response Envelope 5 trường, giữ header `WWW-Authenticate`/`Retry-After`, thông báo lỗi validation tiếng Việt và ranh giới import miền. |

## 3. Lệnh chạy kiểm tra

Chạy từ thư mục `apps/core-service` với dependency đã khóa trong `uv.lock` (cần PostgreSQL 16 test theo `config.settings.test`, không trỏ vào cơ sở dữ liệu runtime):

```bash
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run python manage.py check --settings=config.settings.test
uv run python manage.py makemigrations --check --dry-run --settings=config.settings.test
uv run python manage.py export_api_contracts --domain identity --validate
uv run pytest -v tests/integration/identity/test_identity_flows.py
uv run pytest -v tests/integration/cross_domain/test_end_to_end_core_flows.py tests/contract/test_external_team_contracts.py
uv run pytest -v tests/unit/ tests/test_architecture_boundaries.py
```

Để chạy toàn bộ bộ kiểm thử Core Service kèm đo độ phủ mã nguồn:

```bash
uv run pytest -v
```

## 4. Nhóm tuyến API thuộc phạm vi kiểm thử

Danh sách đầy đủ và schema chi tiết được quản lý tập trung tại [`contracts/api/identity-service.yaml`](../../../contracts/api/identity-service.yaml) (mọi đường dẫn công khai gắn dưới tiền tố `/api/auth/`; tuyến nội bộ gắn tại root `/api/v1/internal/`):

- **Công khai mặc định (41 thao tác):** xác thực & phiên (`/csrf`, `/.well-known/jwks.json`, `/register`, `/activate`, `/activation/resend`, `/login`, `/refresh`, `/logout`, `/logout-all`, `/sessions`, `/sessions/{session_id}`), mật khẩu (`/password-reset/{request,confirm}`, `/password-change`, `/password-set`), hồ sơ & tra cứu (`/users/me`, `/users/me/email-change/{request,confirm}`, `/users/{user_id}`, `/users/batch`, `/users/search`), quản trị `SYSTEM_ADMIN` (`/admin/users`, `/admin/users/{user_id}`, `.../status`, `.../roles`, `.../unlock-login`, `.../sessions`, `.../sessions/{session_id}`, `.../sessions/revoke-all`, `/admin/audit-logs`), và các tuyến nội bộ S2S (`/api/v1/internal/auth/session-status`, `/api/v1/internal/users/notification-contacts`, `/api/v1/internal/users/provision-students`, `/api/v1/internal/users/{user_id}/resend-activation`, `/api/v1/internal/users/{user_id}/oauth/GITHUB`).
- **Mở theo cờ tính năng (9 thao tác):** Avatar R2 (`POST /users/me/avatar/{presigned-url,confirm}`, `DELETE /users/me/avatar` khi `IDENTITY_AVATAR_ENABLED=true`) và OAuth Google/GitHub (`POST /oauth/{provider}/start`, `POST/DELETE /oauth/{provider}` khi `IDENTITY_GOOGLE_ENABLED=true` hoặc `IDENTITY_GITHUB_ENABLED=true`).
