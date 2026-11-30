# Miền Identity — Lược đồ dữ liệu (ERD)

Các bảng miền Identity nằm trong cơ sở dữ liệu dùng chung **`core_db`** của [`apps/core-service`](../../../../apps/core-service/README.md), dùng chung hạ tầng outbox (`core_outbox_events`) và chống lặp (`core_idempotency_records`) tại `apps/messaging`.

- **Nguồn thực thi:** [accounts/models.py](../../../../apps/core-service/apps/accounts/models.py), [accounts/migrations](../../../../apps/core-service/apps/accounts/migrations) và [messaging/models.py](../../../../apps/core-service/apps/messaging/models.py).
- **Tham chiếu:** [Identity API](../api-specification.md) · [Quyền sở hữu dữ liệu](../../../system/data-ownership.md) · [Miền Identity](../README.md#trach-nhiem-va-du-lieu).

## 1. Quyền sở hữu và tên bảng

Miền Identity sở hữu nhóm bảng tài khoản trong `core_db`. Các khóa ngoại (FK) trong lược đồ chỉ giới hạn nội bộ trong phạm vi miền tài khoản. Classroom và Work chỉ tham chiếu UUID `user_id` hoặc gọi giao diện miền `apps/accounts/interface.py` (dịch vụ vệ tinh dùng API nội bộ hoặc sự kiện Kafka), không tạo FK xuyên miền. Vai trò toàn cục `STUDENT`/`TEACHER`/`SYSTEM_ADMIN` không thay thế quyền trên lớp học hay dự án. Chỉ `integration-service` gọi GitHub API.

Model Python dùng `PascalCase`; bảng nghiệp vụ dùng `snake_case` số nhiều qua `db_table`. Các bảng thư viện giữ tên mặc định `<app_label>_<model>` để tương thích migration.

| Model | Bảng trong `core_db` | Trách nhiệm |
| --- | --- | --- |
| `User` | `users` | Tài khoản và vòng đời (`apps/accounts`) |
| `UserProfile` | `user_profiles` | Hồ sơ cá nhân 1-1 (`apps/accounts`) |
| `GlobalRole` | `global_roles` | Danh mục vai trò toàn cục (`apps/accounts`) |
| `UserGlobalRole` | `user_global_roles` | Gán vai trò, người gán và thời điểm (`apps/accounts`) |
| `UserSession` | `user_sessions` | Thiết bị, refresh token family và thu hồi (`apps/accounts`) |
| `AuditLog` | `audit_logs` | Nhật ký kiểm toán chỉ ghi nối tiếp (`apps/accounts`) |
| `EmailChangeRequest` | `email_change_requests` | Yêu cầu và xác minh đổi địa chỉ email (`apps/accounts`) |
| `OutboxEvent` | `core_outbox_events` | Sự kiện outbox dùng chung tầng Platform (`apps/messaging`) |
| `IdempotencyRecord` | `core_idempotency_records` | Biên nhận chống lặp dùng chung tầng Platform (`apps/messaging`) |

## 2. Quan hệ hiện hành

Sơ đồ dưới đây thể hiện nhóm bảng danh tính cốt lõi cùng 5 bảng thư viện liên quan trực tiếp đến xác thực/JWT (riêng `email_change_requests` là bảng phụ gắn FK tới `users`, còn `outbox_events`/`idempotency_records` trong sơ đồ tương ứng với bảng dùng chung `core_outbox_events`/`core_idempotency_records`). Các bảng framework còn lại liệt kê ở mục 4; trường trong hình chỉ minh họa khóa và dữ liệu chính, không thay thế định nghĩa model.

Quan hệ dữ liệu Identity

<details>
<summary>Nguồn PlantUML</summary>

```plantuml
@startuml ERD-ID-01
!pragma layout smetana
skinparam defaultFontName Arial
skinparam shadowing false
hide circle
title Identity — Quan hệ trong identity_db
entity "User\nusers" as User {
 id : uuid <<PK>>
 email : varchar <<UK>>
 username : varchar <<UK>>
 student_id : varchar <<UK>>
 password_hash : varchar
 account_status : varchar
 deleted_at : timestamptz
}
entity "UserProfile\nuser_profiles" as UserProfile {
 id : uuid <<PK>>
 user_id : uuid <<FK,UK>>
 display_name : varchar
 preferences : jsonb
}
entity "GlobalRole\nglobal_roles" as GlobalRole {
 id : uuid <<PK>>
 code : varchar <<UK>>
}
entity "UserGlobalRole\nuser_global_roles" as UserGlobalRole {
 id : uuid <<PK>>
 user_id : uuid <<FK>>
 role_id : uuid <<FK>>
 assigned_by_user_id : uuid <<FK>>
 assigned_at : timestamptz
}
entity "UserSession\nuser_sessions" as UserSession {
 id : uuid <<PK>>
 user_id : uuid <<FK>>
 token_family : uuid
 refresh_token_hash : varchar <<UK>>
 refresh_jti : varchar
 is_revoked : boolean
 expires_at : timestamptz
}
entity "AuditLog\naudit_logs" as AuditLog {
 id : uuid <<PK>>
 actor_id : varchar
 target_user_id : varchar
 action : varchar
 details : jsonb
}
entity "OutboxEvent\noutbox_events" as OutboxEvent {
 id : uuid <<PK>>
 aggregate_id : uuid
 event_type : varchar
 event_version : integer
 data : jsonb
 published_at : timestamptz
}
entity "IdempotencyRecord\nidempotency_records" as IdempotencyRecord {
 id : uuid <<PK>>
 user_id : varchar
 endpoint_path : varchar
 idempotency_key : varchar
 payload_hash : varchar
 response_status : smallint
 response_body : jsonb
}
entity "EmailAddress\naccount_emailaddress" as EmailAddress {
 id : integer <<PK>>
 user_id : uuid <<FK>>
 email : varchar
 verified : boolean
 primary : boolean
}
entity "EmailConfirmation\naccount_emailconfirmation" as EmailConfirmation {
 id : integer <<PK>>
 email_address_id : integer <<FK>>
 key : varchar <<UK hashed>>
 sent : timestamptz
}
entity "SocialAccount\nsocialaccount_socialaccount" as SocialAccount {
 id : integer <<PK>>
 user_id : uuid <<FK>>
 provider : varchar
 uid : varchar
 extra_data : jsonb
}
entity "OutstandingToken\ntoken_blacklist_outstandingtoken" as OutstandingToken {
 id : bigint <<PK>>
 user_id : uuid <<FK nullable>>
 jti : varchar <<UK>>
 token : text <<library raw JWT>>
 expires_at : timestamptz
}
entity "BlacklistedToken\ntoken_blacklist_blacklistedtoken" as BlacklistedToken {
 id : bigint <<PK>>
 token_id : bigint <<FK UK>>
 blacklisted_at : timestamptz
}
User ||--o| UserProfile : profile
User ||--o{ UserGlobalRole : assignments
GlobalRole ||--o{ UserGlobalRole : roles
User |o--o{ UserGlobalRole : assigned_by
User ||--o{ UserSession : devices
User ||--o{ EmailAddress : allauth
EmailAddress ||--o{ EmailConfirmation : verification
User ||--o{ SocialAccount : provider_identity
User |o--o{ OutstandingToken : simplejwt
OutstandingToken ||--o| BlacklistedToken : blacklist
note bottom of UserSession
Rotation UPDATE hash/JTI trên cùng session_id/family.
UNIQUE family khi is_revoked=false.
refresh_jti không phải FK tới OutstandingToken.
end note
note bottom of IdempotencyRecord
UNIQUE(actor user_id, endpoint_path, idempotency_key).
Chỉ provisioning dùng receipt, không anonymous register.
end note
note bottom of SocialAccount
UNIQUE(provider, uid) do thư viện sở hữu.
GitHub proof từ Integration; không lưu provider token.
end note
@enduml
```

</details>

Audit actor/target và outbox aggregate là ID logic, không phải FK. `IdempotencyRecord.user_id`
là ID actor gọi provisioning. UserProfile có UNIQUE user_id; manager/registration tạo hồ sơ
cùng giao dịch, nhưng riêng FK không buộc mọi user phải có profile.

## 3. Dữ liệu và ràng buộc nghiệp vụ

| Bảng | Trường và quy tắc chính |
| --- | --- |
| users | UUID id; email/username unique và lower(trim); student_id nullable, unique khi non-null và upper(trim). Trạng thái chỉ PENDING_ACTIVATION/ACTIVE/SUSPENDED. password Python ánh xạ password_hash DB; last_login ánh xạ last_login_at. last_login_ip, created_at, updated_at, deleted_at được giữ. is_active tính từ ACTIVE và chưa xóa. |
| user_profiles | UUID id, UNIQUE user_id; first_name, last_name, display_name; avatar_url, phone_number, bio, github_username, academic_year, faculty, timezone, preferences JSONB, created_at/updated_at. Trigger cập nhật display_name khi tên đổi. Index lower(github_username) khi non-null. |
| global_roles | UUID id; code unique, CHECK SYSTEM_ADMIN/TEACHER/STUDENT; name, description, created_at. Seed bằng migration/command, không tự nâng quyền bằng Django staff. |
| user_global_roles | UUID id; FK user CASCADE, role RESTRICT, assigned_by_user nullable SET NULL; assigned_at. UNIQUE(user_id, role_id), index role_id. |
| user_sessions | UUID id; FK user CASCADE; family UUID ổn định, refresh hash SHA-256 unique, refresh_jti nullable trỏ logic tới SimpleJWT. is_revoked/revoked_at/revoked_reason nhất quán; ip_address, user_agent, device_name, expires_at, created_at. UNIQUE family khi chưa revoked; expires_at > created_at; index user/is_revoked/expires_at và family. |
| audit_logs | UUID id; actor_id/target_user_id nullable VARCHAR(100), action VARCHAR(60), ip_address, user_agent, details JSONB, created_at. Trigger cấm UPDATE/DELETE. Index thời gian, actor, target và action. |
| email_change_requests | UUID id; FK user CASCADE; `new_email`, token hash, `expires_at`, `consumed_at`, `created_at`. Đảm bảo xác minh đổi địa chỉ email an toàn trước khi cập nhật `users.email`. |
| core_outbox_events | Bảng dùng chung tầng Platform (`apps/messaging`): UUID `id`/`aggregate_id`; `event_type`, `event_version`, `data` JSONB chứa event envelope, `created_at`, `published_at`, `retry_count`, `last_error`, `next_attempt_at`. Chỉ đánh dấu `published_at` sau khi nhận Kafka ACK từ `core-worker`. |
| core_idempotency_records | Bảng dùng chung tầng Platform (`apps/messaging`): UUID `id`; `actor_id`, `endpoint_path`, `idempotency_key`, `payload_hash`, `response_status`, `response_body` JSONB, `created_at`. Ràng buộc duy nhất theo `(actor_id, endpoint_path, idempotency_key)`; không lưu secret trong biên nhận. |

MVP xóa mềm; email/username/MSSV vẫn được reserved. Admin restore không phục hồi phiên cũ.
Không có SQL DDL thay thế migrations trong tài liệu này. Trigger thật duy nhất của nghiệp vụ
là tạo display_name (0001) và bảo vệ audit (0002).

## 4. Bảng do thư viện sở hữu

| Thư viện | Bảng | Chính sách |
| --- | --- | --- |
| allauth account | account_emailaddress, account_emailconfirmation | EmailAddress.verified của email hiện tại là nguồn chuẩn. Response is_email_verified là property, không còn cột lặp. Confirmation key được hash qua adapter; expire 7 ngày, consume bằng xóa key. |
| allauth social | socialaccount_socialaccount, socialaccount_socialapp, socialaccount_socialapp_sites, socialaccount_socialtoken | SocialAccount giữ provider/uid/extra_data; Google qua allauth, GitHub chỉ nhận proof Integration. STORE_TOKENS=False: SocialToken không được dùng lưu provider token dù bảng tồn tại. |
| Axes | axes_accessattempt, axes_accessattemptexpiration, axes_accessfailurelog, axes_accesslog | Library handler quản lý 5 lần sai/15 phút. Email/username quy về UUID; lockout user/IP riêng, không đổi account_status, không thu hồi phiên đang hoạt động. |
| SimpleJWT | token_blacklist_outstandingtoken, token_blacklist_blacklistedtoken | Thư viện tạo/rotate/blacklist refresh. OutstandingToken lưu raw refresh theo thư viện; chỉ user_sessions giữ hash. |
| Django | auth_group, auth_group_permissions, auth_permission, django_content_type, django_migrations, django_session, django_site | Metadata/quyền/session/site framework. User là accounts.User/users, không có auth_user thứ hai. Django Group không thay GlobalRole. |

Không có bảng oauth_accounts, password_reset_tokens hay account_activation_tokens riêng.
Reset dùng generator allauth/Django, timeout 900s; thay password vô hiệu token cũ.

## 5. Phiên và giới hạn bảo mật

Một thiết bị giữ một UserSession; rotation cập nhật hash/jti dưới user lock, không tạo row
session mới. SimpleJWT quản lý rotation/blacklist. Family có hạn tuyệt đối 7 ngày.
Replay refresh còn hạn thu hồi family và ghi audit trước khi trả lỗi; concurrent refresh
cùng token có một success, một replay và family bị thu hồi theo API.

Identity kiểm live session khi xác thực access nên thu hồi có hiệu lực tại Identity.
Consumer chỉ kiểm chữ ký JWT chưa tự có revocation tức thì; cần session-status và acceptance
liên dịch vụ. Không coi blacklist refresh là thu hồi access ở mọi service.
Mail secret được mã hóa bằng key cấu hình riêng; không log password/token/cookie.

## 6. Trạng thái schema và giới hạn

Migrations là nguồn thực thi, không sửa migration đã áp dụng hoặc chạy DDL từ tài liệu.
Trạng thái DB cụ thể cần kiểm bằng `manage.py showmigrations`; ERD không chứng minh
migration đã được áp dụng trên máy đó. Data migration không đảo ngược tự động cần được
xem xét trước vận hành.

Reset dùng uid/token của generator, không token row/used_at; confirmation do allauth
quản lý. User không có trạng thái LOCKED hoặc counter lockout tự viết. JWT một khóa
RS256 không kid; chưa có key rotation overlap. Outbox có publisher command với ACK,
retry và trường `next_attempt_at` theo migration0006; cleanup là lệnh thủ công.
Publisher và Work consumer đã có kiểm chứng Kafka local, avatar đã chạy R2 thật.
Google/GitHub, email và staging vẫn cần nghiệm thu riêng; quan hệ trong hình không
chứng minh những phần đó đã hoạt động.
