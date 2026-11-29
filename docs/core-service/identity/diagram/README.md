# Miền Identity — Bộ sơ đồ kiến trúc và dữ liệu

Bộ sơ đồ dưới đây mô tả các luồng nghiệp vụ, trình tự xử lý và lược đồ dữ liệu của miền Identity (`apps/accounts`, `apps/authentication`) trong [`apps/core-service`](../../../../apps/core-service/README.md) trên `core_db`. Các mã định danh `UC-ID-*` và `SQ-ID-*` được giữ ổn định để tra cứu chéo giữa đặc tả và kiểm thử. Tổng quan kiến trúc và tích hợp xem tại [Miền Identity](../README.md).

| Tài liệu | Nội dung |
| --- | --- |
| [Use case](usecase.md) | 29 use cases, 7 bản đồ tác nhân; API, điều kiện, mã lỗi và nguồn kiểm thử |
| [Sequence](sequence.md) | 23 luồng xử lý; hooks thư viện, transaction/lock và ranh giới tích hợp |
| [ERD](erd.md) | Lược đồ bảng nghiệp vụ miền Identity cùng các bảng thư viện auth/JWT |
| [API](../api-specification.md) | Hợp đồng API chi tiết; OpenAPI sinh từ URLconf/serializers |
| [Kiểm thử](../testing-specification.md) | Phạm vi và cách chạy bộ kiểm thử miền Identity |

## Nguồn thực thi và quy ước

- **Routes:** [authentication.urls](../../../../apps/core-service/apps/authentication/urls.py),
  [accounts.urls](../../../../apps/core-service/apps/accounts/urls.py),
  [config.urls](../../../../apps/core-service/config/urls.py) (cùng `config/urls_domains/identity.py` và `config/urls_internal.py`).
- **Hooks & settings:** [settings/base.py](../../../../apps/core-service/config/settings/base.py).
  Django Auth, dj-rest-auth, allauth, SimpleJWT, Axes và Argon2 thực thi xác thực;
  các service/adapter nội bộ bổ sung vòng đời tài khoản, phiên thiết bị, kiểm toán, outbox và tích hợp.
- **Models & migrations:** [models.py](../../../../apps/core-service/apps/accounts/models.py)
  và [migrations](../../../../apps/core-service/apps/accounts/migrations).
- **Response:** renderer và exception handler thống nhất theo envelope `{success, message, data, meta, error}`;
  `details` là mảng, giữ các header `WWW-Authenticate` và `Retry-After`. JWKS trả `keys` ở root.
- **Phạm vi đối chiếu:** Mã nguồn và kiểm thử là nguồn đối chiếu hành vi thực tế; các luồng phụ thuộc provider OAuth, email hoặc consumer bên ngoài được nghiệm thu riêng theo môi trường.

Hợp đồng OpenAPI tại `contracts/api/identity-service.yaml` công bố 41 thao tác mặc định (và 9 thao tác mở theo cờ OAuth/avatar). `GET /api/auth/activate` trả `405`, không thuộc hợp đồng. `healthz`, `openapi` và `docs` là các tuyến hỗ trợ. Mã `UC-ID-01..27` / `SQ-ID-01..21` cùng `UC-ID-28` / `SQ-ID-22` (resend public) và `UC-ID-29` / `SQ-ID-23` (GitHub mapping nội bộ) là khóa tra cứu liên tài liệu.

## Ma trận luồng

| Nhóm | Use case | Sequence |
| --- | --- | --- |
| Register ACTIVE → login; import pending → activate | [UC01](usecase.md#uc-id-01), [UC12](usecase.md#uc-id-12), [UC02](usecase.md#uc-id-02) | [SQ01](sequence.md#sq-id-01), [SQ09](sequence.md#sq-id-09), [SQ02](sequence.md#sq-id-02) |
| Refresh/logout/devices | [UC03](usecase.md#uc-id-03), [UC06](usecase.md#uc-id-06), [UC07](usecase.md#uc-id-07), [UC08](usecase.md#uc-id-08), [UC09](usecase.md#uc-id-09) | [SQ03](sequence.md#sq-id-03), [SQ05](sequence.md#sq-id-05), [SQ21](sequence.md#sq-id-21) |
| Forgot/reset/change | [UC10](usecase.md#uc-id-10), [UC11](usecase.md#uc-id-11), [UC13](usecase.md#uc-id-13) | [SQ06](sequence.md#sq-id-06), [SQ07](sequence.md#sq-id-07), [SQ08](sequence.md#sq-id-08) |
| JWKS/session-status | [UC04](usecase.md#uc-id-04), [UC05](usecase.md#uc-id-05) | [SQ20](sequence.md#sq-id-20), [SQ04](sequence.md#sq-id-04) |
| Me/profile/batch/admin list | [UC17](usecase.md#uc-id-17), [UC18](usecase.md#uc-id-18), [UC20](usecase.md#uc-id-20), [UC21](usecase.md#uc-id-21), [UC25](usecase.md#uc-id-25) | [SQ15](sequence.md#sq-id-15), [SQ21](sequence.md#sq-id-21) |
| Status/global roles | [UC26](usecase.md#uc-id-26), [UC27](usecase.md#uc-id-27) | [SQ17](sequence.md#sq-id-17), [SQ18](sequence.md#sq-id-18) |
| Provisioning/internal resend | [UC23](usecase.md#uc-id-23), [UC24](usecase.md#uc-id-24) | [SQ11](sequence.md#sq-id-11), [SQ12](sequence.md#sq-id-12) |
| Public resend | [UC28](usecase.md#uc-id-28) | [SQ22](sequence.md#sq-id-22) |
| Google/GitHub/unlink | [UC14](usecase.md#uc-id-14), [UC15](usecase.md#uc-id-15), [UC16](usecase.md#uc-id-16) | [SQ13](sequence.md#sq-id-13), [SQ14](sequence.md#sq-id-14) |
| GitHub mapping | [UC29](usecase.md#uc-id-29) | [SQ23](sequence.md#sq-id-23) |
| Avatar | [UC19](usecase.md#uc-id-19) | [SQ16](sequence.md#sq-id-16) |
| Classroom import — boundary mục tiêu | [UC22](usecase.md#uc-id-22) | [SQ10](sequence.md#sq-id-10) |
| Outbox/handoff | Use cases ghi event | [SQ19](sequence.md#sq-id-19): ghi outbox, publisher và Work consumer đã kiểm chứng local |

## Chính sách cần giữ khi tích hợp

Register tạo ACTIVE/email verified; import vẫn pending. Activate không cấp JWT,
login riêng. Refresh là JWT SimpleJWT,
cập nhật cùng session ID/family, hạn family7 ngày tuyệt đối. Replay còn hạn thu hồi
family trước401. Password reset/change và mutation status/roles thu hồi credential liên
quan; change password gồm cả thiết bị hiện tại. Consumer chỉ kiểm chữ ký không tự có
revocation tức thì: cần session-status rồi kiểm quyền tài nguyên do chính service sở hữu.

Không có reset/activation/OAuth tables tự viết; allauth sở hữu email/social identity,
Axes sở hữu lockout, SimpleJWT sở hữu outstanding/blacklist. Email/username/MSSV xóa mềm
vẫn reserved. SYSTEM_ADMIN/Django metadata không là project/classroom permission bypass.

Google account/link và token issuance có transaction riêng; unlink không có link vẫn
200 và ghi audit/user.updated. JWKS một khóa không kid; chưa hỗ trợ overlap nhiều khóa.
Publisher/ACK Kafka và consumer hồ sơ Work đã có nghiệm thu local. Mail delivery,
Google/GitHub và staging nằm ngoài kết quả này. Chỉ Integration gọi GitHub API;
Identity không sở hữu repo/membership.

## Nguồn hình và tái sinh

Source chuẩn là các khối PlantUML và Mermaid trong Markdown; SQ-ID-01/SQ-ID-19 dùng
Mermaid để phản ánh luồng mới. Các sơ đồ khác giữ PlantUML và SVG tương ứng.
SVG tại assets/ là output, không sửa riêng khỏi nguồn. Renderer PlantUML1.2025.10 với
UTF-8; use case/ERD dùng Smetana để không cần Graphviz riêng.

Sau khi trích mỗi fence thành file .puml theo tên @startuml, chạy:

```text
java "-Djava.awt.headless=true" -jar <plantuml-1.2025.10.jar> -charset UTF-8 -checkonly <sources-dir>
java "-Djava.awt.headless=true" -jar <plantuml-1.2025.10.jar> -charset UTF-8 -tsvg <sources-dir>
```

Đưa SVG tương ứng vào assets/, kiểm số lượng/ID, link/anchor và đọc hình để phát hiện
cắt chữ/chồng nội dung. Render/link hợp lệ không thay regression PostgreSQL, test provider
hoặc nghiệm thu liên service. Không đưa secret/token/cookie thật vào source/hình.
