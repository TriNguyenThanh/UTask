# Miền Identity — Core Service

Miền **Identity** là nguồn dữ liệu gốc về tài khoản người dùng, hồ sơ cá nhân, vai trò toàn hệ thống (global RBAC), xác thực JWT và quản lý phiên thiết bị của UTask. Mã nguồn nằm tại `apps/accounts` và `apps/authentication` trong [`apps/core-service`](../../../apps/core-service/README.md).

- **Tài liệu cùng miền:** [Đặc tả API](api-specification.md) · [Đặc tả kiểm thử](testing-specification.md) · [Sơ đồ kiến trúc & ERD](diagram/README.md)
- **Hợp đồng OpenAPI:** [`contracts/api/identity-service.yaml`](../../../contracts/api/identity-service.yaml) (schema động tại `/api/auth/openapi/`, Swagger UI tại `/api/auth/docs/`)
- **Tổng quan Core Service:** [Core Service README](../README.md) · [Kiến trúc](../architecture.md) · [Vận hành](../operations.md)

<a id="trach-nhiem-va-du-lieu"></a>

## 1. Phạm vi phụ trách & Dữ liệu sở hữu

Identity sở hữu nhóm bảng tài khoản trong `core_db` (mô hình chi tiết tại [ERD Identity](diagram/erd.md)):

| Mô-đun | Thành phần sở hữu | Trách nhiệm chính |
| --- | --- | --- |
| `apps/accounts` | `User`, `UserProfile`, `GlobalRole`, `UserGlobalRole`, `UserSession`, `AuditLog`, `EmailChangeRequest`, `interface.py` | Vòng đời tài khoản, hồ sơ người dùng, MSSV (`student_id`), phân quyền toàn cục, phiên thiết bị, yêu cầu đổi email, cấp phát sinh viên, nhật ký kiểm toán bất biến và giao diện đọc cho Classroom/Work. |
| `apps/authentication` | Views, serializers, services và adapters (`allauth`, `dj-rest-auth`, `SimpleJWT`, `django-axes`; không khai báo Django model) | Đăng nhập, cấp/xoay vòng/thu hồi JWT RS256, phát khóa công khai JWKS, chống dò mật khẩu, đổi/đặt lại mật khẩu, OAuth Google và kiểm tra trạng thái phiên. |

### Quy tắc sở hữu & ranh giới

- **Vai trò toàn cục (`GlobalRole`):** gồm `STUDENT`, `TEACHER` và `SYSTEM_ADMIN`. Vai trò toàn cục không tự động cấp quyền truy cập lớp học hay dự án; quyền trên tài nguyên thuộc miền Classroom và Work.
- **Vòng đời tài khoản:** ba trạng thái `PENDING_ACTIVATION`, `ACTIVE` và `SUSPENDED`. Xóa mềm dùng `deleted_at`; email, username và MSSV gắn với tài khoản đã xóa mềm vẫn được giữ chỗ để tránh tái cấp trùng danh tính.
- **Mã số sinh viên (`student_id`):** tùy chọn (nullable), chuẩn hóa chữ hoa không khoảng trắng đầu/cuối và duy nhất trên toàn hệ thống. Lớp học và dự án luôn liên kết bằng UUID `user_id`, không dùng MSSV làm khóa tham chiếu hay quyền truy cập.
- **Tách biệt phạm vi:** Identity không sở hữu ghi danh lớp học, thành viên dự án hay liên kết tài khoản GitHub hiện hành (thuộc `integration-service` theo [ADR-004](../../system/adr/004-integration-github-account-ownership.md)).

<a id="cach-hoat-dong"></a>

## 2. Cơ chế xác thực, Phiên & Bảo mật

1. **Đăng ký & Kích hoạt:** Điều khiển bởi cờ `IDENTITY_REQUIRE_EMAIL_ACTIVATION` (mặc định `false`).
   - Khi `false`: tạo tài khoản `ACTIVE` với vai trò `STUDENT` và đánh dấu email đã xác minh ngay.
   - Khi `true`: tạo tài khoản `PENDING_ACTIVATION` và ghi sự kiện mã hóa (`identity.activation.requested` / `identity.student.imported`) vào outbox để `notification-service` gửi liên kết kích hoạt qua `/api/auth/activate`.
   - Tài khoản chưa kích hoạt hoặc email chưa xác minh bị từ chối đăng nhập với `403 ACCOUNT_PENDING_ACTIVATION`.
   - Khi giảng viên cấp tài khoản sinh viên mới và cờ kích hoạt là `false`, mật khẩu ban đầu bằng email đã chuẩn hóa (trên môi trường production bắt buộc bật kích hoạt email, trừ khi đặt tường minh `IDENTITY_ALLOW_EMAIL_DEFAULT_PASSWORD=true`). Nếu `NOTIFICATION_REQUESTS_ENABLED=true`, Identity ghi yêu cầu thư `student_account_created` cùng giao dịch tạo tài khoản; Notification gửi email đăng nhập, mật khẩu ban đầu, liên kết `/login` và hướng dẫn đổi mật khẩu. Tài khoản đã tồn tại và yêu cầu được xử lý lại không phát thêm thư này. Khi cờ kích hoạt là `true`, dùng thư kích hoạt `identity.student.imported` để sinh viên tự đặt mật khẩu, không gửi đồng thời thư thông tin tài khoản. Với lệnh gửi lại kích hoạt nội bộ, giảng viên chỉ được gửi cho tài khoản có vai trò sinh viên (`STUDENT`).
2. **Mật khẩu & Chống brute-force:** Sử dụng Django password hashing (Argon2). `django-axes` kiểm soát khóa tạm thời sau 5 lần sai liên tiếp trong cửa sổ 15 phút (`429 RATE_LIMIT_EXCEEDED` kèm `Retry-After`); trạng thái khóa tạm không thay đổi `account_status`.
3. **JWT RS256 & Xoay vòng Refresh Token:**
   - Access token ký RS256 (`iss=https://identity.utask.internal`, `aud=utask-platform`, mặc định 9.000 giây) mang các claim định danh `sub`, `session_id`, `token_family`, `family_exp` và không nhúng vai trò nghiệp vụ.
   - Refresh token (hạn tuyệt đối tối đa 7 ngày theo family) được cấp qua cookie `HttpOnly`/`Secure`/`SameSite=Lax` (path `/api/auth`) cho trình duyệt hoặc body JSON cho API client.
   - Xoay vòng cập nhật trên cùng một bản ghi `UserSession`; tái sử dụng refresh token đã xoay vòng còn hạn sẽ thu hồi toàn bộ token family (`401 TOKEN_REPLAY_ATTACK_DETECTED`).
4. **Thu hồi phiên & xác thực bổ sung:** `POST /logout` thu hồi phiên hiện tại; `POST /logout-all` thu hồi mọi thiết bị. Đổi mật khẩu, đặt mật khẩu lần đầu (`/password-set`, yêu cầu đăng nhập trong vòng 15 phút gần đây), đặt lại mật khẩu, thay đổi vai trò toàn cục hoặc đình chỉ/xóa mềm tài khoản đều thu hồi toàn bộ phiên liên quan; xác nhận đổi email hoặc hủy liên kết Google thu hồi các phiên trên thiết bị khác. Đăng nhập Google OAuth bắt buộc `id_token` hợp lệ với `email_verified=true` và khớp nonce, chặn các luồng tự liên kết chéo ngoài Google, xoay vòng CSRF token kèm header `Cache-Control: no-store` trên phản hồi đăng nhập; liên kết tự động chỉ áp dụng cho tài khoản sinh viên đã xác minh email cục bộ, không áp dụng cho `TEACHER` hay `SYSTEM_ADMIN`.
5. **IP client tin cậy, CSRF & Giới hạn tần suất:** `TrustedProxyClientIPMiddleware` chỉ đọc header IP từ dải mạng proxy tin cậy (`IDENTITY_TRUSTED_PROXY_CIDRS`). API công khai chỉ nhận thân yêu cầu JSON (`StrictJSONParser`, chặn `application/x-www-form-urlencoded` và `multipart/form-data`); các thao tác dùng cookie refresh bắt buộc kiểm tra CSRF/Origin của Django (`GET /api/auth/csrf`). Tra cứu `/users/search` của giảng viên, cùng `/users/{user_id}` và `/users/batch` đối với người gọi không phải `SYSTEM_ADMIN`, chỉ trả tài khoản đang `ACTIVE` và loại trừ vai trò `SYSTEM_ADMIN`. Toàn bộ API công khai áp dụng giới hạn tần suất theo `anon` (60/phút), `user` (300/phút) và các scope nhạy cảm (`dj_rest_auth` 120/phút, `oauth` 30/phút, `registration`/`recovery` 20/phút, `avatar_upload` 20/phút; bao gồm `DELETE /users/me` và `POST /activate` dùng `recovery`); riêng các tuyến S2S `/api/v1/internal/` nội bộ miễn giới hạn này. Trao đổi OAuth GitHub qua `GitHubIdentityProofClient` xác thực URL đích, tắt chuyển hướng tự động và giới hạn đọc luồng tối đa 1 MiB.

<a id="api-de-tich-hop"></a>

## 3. Bề mặt API

Các đường dẫn công khai được gắn trực tiếp dưới tiền tố `/api/auth/`. Các tuyến `/api/v1/internal/` chỉ phục vụ mạng Docker nội bộ (qua bí danh `http://identity-service:8000`) và bị Nginx chặn từ bên ngoài.

| Nhóm | Endpoint (sau `/api/auth`) | Yêu cầu xác thực / Đặc điểm |
| --- | --- | --- |
| Xác thực & Phiên | `GET /csrf`, `GET /.well-known/jwks.json`, `POST /register`, `POST /activate`, `POST /activation/resend`, `POST /login`, `POST /refresh`, `POST /logout`, `POST /logout-all` | Công khai cho đăng ký/đăng nhập/kích hoạt/JWKS; Bearer cho đăng xuất; CSRF cho luồng dùng cookie. |
| Mật khẩu | `POST /password-reset/request`, `POST /password-reset/confirm`, `POST /password-change`, `POST /password-set` | `/password-set` dành cho tài khoản OAuth chưa đặt mật khẩu cục bộ. |
| Thiết bị | `GET /sessions`, `DELETE /sessions/{session_id}` | Bearer; thao tác trong phạm vi người dùng hiện tại. |
| Hồ sơ cá nhân | `GET/PATCH/DELETE /users/me`, `POST /users/me/email-change/{request,confirm}` | Bearer; hỗ trợ tự cập nhật hồ sơ/MSSV, xác minh đổi email và tự xóa mềm (chặn xóa `SYSTEM_ADMIN` cuối cùng). |
| Tra cứu hồ sơ | `GET /users/{user_id}`, `POST /users/batch`, `GET /users/search` | Bearer; batch tối đa 100 UUID; `/users/search` chỉ cho `TEACHER` và `SYSTEM_ADMIN` (30 req/phút). |
| Quản trị (`SYSTEM_ADMIN`) | `GET/POST /admin/users`, `GET/PATCH/DELETE /admin/users/{id}`, `PATCH .../status`, `POST/DELETE .../roles`, `POST .../unlock-login`, `GET /admin/audit-logs`, `GET/DELETE .../sessions`, `POST .../sessions/revoke-all` | Chỉ `SYSTEM_ADMIN`; chặn tự đình chỉ, tự xóa hoặc tự gỡ vai trò quản trị. |
| Tính năng mở theo cờ | `POST /users/me/avatar/{presigned-url,confirm}`, `DELETE /users/me/avatar`; `POST /oauth/{google,github}/start`, `POST/DELETE /oauth/{google,github}` | Mặc định tắt; mở qua `IDENTITY_AVATAR_ENABLED`, `IDENTITY_GOOGLE_ENABLED`, `IDENTITY_GITHUB_ENABLED`. |
| Nội bộ S2S (tại root) | `POST /api/v1/internal/auth/session-status`, `POST /api/v1/internal/users/notification-contacts`, `POST /api/v1/internal/users/provision-students`, `POST /api/v1/internal/users/{id}/resend-activation`, `GET /api/v1/internal/users/{id}/oauth/GITHUB` | Xác thực bằng `X-Service-Key` hoặc `X-Service-Token` riêng từng dịch vụ gọi. |

### Avatar qua Cloudflare R2

Khi bật `IDENTITY_AVATAR_ENABLED=true` và cấu hình đủ `CORE_R2_*`: client yêu cầu URL ký trước (`presigned-url`, hạn 300 giây, hỗ trợ JPEG/PNG/WebP tối đa 5 MB) kèm tập `headers` đã ký (bao gồm `If-None-Match: *` chống ghi đè trùng khóa). Client tải tệp trực tiếp lên R2 kèm các header này rồi gọi `confirm` với `file_key`. Backend xác minh cả metadata (`HEAD`) lẫn magic bytes nội dung ảnh (8 KB đầu bằng `filetype`) trên R2 trước khi cập nhật `avatar_url`, xóa tốt nhất tệp ảnh cũ thuộc sở hữu người dùng sau khi commit giao dịch, đồng thời ghi audit và sự kiện outbox. Ba endpoint avatar đều giới hạn tần suất theo scope `avatar_upload` (20 req/phút).

<a id="xac-thuc-va-quyen"></a>

## 4. Xác thực & Giao tiếp liên dịch vụ

- **Nội bộ Core (`Classroom`, `Work`):** Gọi trực tiếp qua [`apps/accounts/interface.py`](../../../apps/core-service/apps/accounts/interface.py) (`get_user_roles`, `has_global_role`, `get_user_profiles`, `get_users_batch`, `provision_students`).
- **Dịch vụ vệ tinh (`ai-service`, `integration-service`, `notification-service`):**
  1. Xác minh chữ ký JWT RS256 bằng khóa công khai tại `GET /.well-known/jwks.json`.
  2. Gọi `POST /api/v1/internal/auth/session-status` kèm Bearer của người dùng và `X-Service-Key` riêng để kiểm tra phiên chưa bị thu hồi. Khi Identity không khả dụng, dịch vụ gọi phải fail-closed (`503 IDENTITY_UNAVAILABLE`).
  3. `notification-service` lấy email và tên hiển thị hiện hành qua `POST /api/v1/internal/users/notification-contacts` (header `X-Service-Token`).

<a id="su-kien-va-dong-bo"></a>

## 5. Sự kiện Kafka (Transactional Outbox)

Mọi thay đổi tài khoản, hồ sơ, vai trò và yêu cầu gửi thư được ghi vào bảng `core_outbox_events` trong cùng giao dịch PostgreSQL, sau đó `core-worker` (`apps.messaging.tasks.drain_outbox`) phát lên topic `utask.identity.events` (partition key = `user_id`, envelope v1 dùng trường `data`):

| Nhóm sự kiện | Loại sự kiện | Mục đích & Bên nhận chính |
| --- | --- | --- |
| Danh tính & Hồ sơ | `identity.user.created`, `identity.user.updated`, `identity.user.activated`, `identity.user.status_changed`, `identity.user.role_assigned`, `identity.user.role_revoked` | Thông báo thay đổi trạng thái tài khoản, hồ sơ và vai trò toàn cục. |
| Email bảo mật | `identity.activation.requested`, `identity.student.imported`, `identity.password_reset.requested`, `identity.email_change.requested` | `notification-service` giải mã `data.secret` (AES-256-GCM với key ID tương ứng) và gửi email xác nhận/đặt lại mật khẩu. |
| OAuth legacy | `identity.oauth.github_linked`, `identity.oauth.github_unlinked` | Giữ tương thích với hợp đồng sự kiện tài khoản GitHub cũ. |

<a id="cau-hinh-va-kiem-thu"></a>

## 6. Cấu hình, Vận hành & Kiểm thử

- **Cấu hình & lệnh quản trị:** xem [Vận hành Core Service](../operations.md) (`seed_global_roles`, `bootstrap_identity_admin`, `cleanup_core`, `export_api_contracts`).
- **Phạm vi kiểm thử:** xem [Đặc tả kiểm thử Identity](testing-specification.md) và bộ kiểm thử tích hợp tại [`apps/core-service/tests/integration/identity/test_identity_flows.py`](../../../apps/core-service/tests/integration/identity/test_identity_flows.py).
- **Trạng thái tích hợp ngoài:** API lõi, outbox Kafka và giao tiếp với `notification-service` đã triển khai trong mã nguồn; OAuth Google thật và cấu hình CORS bucket R2 production phụ thuộc cấu hình từng môi trường triển khai.
