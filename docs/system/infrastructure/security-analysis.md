# Đối chiếu cảnh báo bảo mật SonarQube

**Trạng thái: Một phần.** Phạm vi này là 13 issue loại `VULNERABILITY` đang mở
trên SonarCloud ở nhánh `main`, commit `adb057e5`, đối chiếu ngày 07/12/2026.
Bản sửa được chuẩn bị trên nhánh `feat/notification-service`, nền `1944266`.
Chưa merge hoặc phát hành bản sửa; số issue trên `main` không tự thay đổi khi
chỉ sửa worktree cục bộ. Tám issue nhận diện nhầm, gồm cảnh báo HTTP loopback,
đã được chuyển sang `FALSE_POSITIVE` trên Cloud. Cảnh báo AI→Work dùng HTTP
được chuyển sang `ACCEPTED` theo lựa chọn rõ ràng của người dùng ngày 07/12/2026:
giữ kết nối nội bộ hiện tại và chấp nhận rủi ro chưa mã hóa. Các issue chờ mã
nguồn mới được phân tích lại vẫn mở.

Các kết luận dưới đây phân biệt thay đổi mã, nhận diện nhầm (false positive)
và rủi ro cần đánh giá theo môi trường. Không coi việc analyzer ngừng cảnh báo
là bằng chứng hệ thống không còn lỗ hổng.

## Danh sách đối chiếu

Số dòng là vị trí trong commit `adb057e5`; đường dẫn dẫn đến nguồn hiện tại.

| Issue key | Quy tắc, vị trí | Kết luận và xử lý |
| --- | --- | --- |
| `AaJPvzzO0TcRibo9qrxI` | `githubactions:S8544`, [ci.yml](../../../.github/workflows/ci.yml):164 | Nhận diện nhầm dependency chưa cố định phiên bản: lệnh đã ghim `PyYAML==6.0.3`, dùng `--no-build`, và gói này không có dependency runtime gián tiếp. Không đổi workflow. |
| `AaJPvzzG0TcRibo9qrxH` | `githubactions:S8544`, [release-staging.yml](../../../.github/workflows/release-staging.yml):122 | Cùng bằng chứng ghim phiên bản và giới hạn build như trên. Không đổi workflow. |
| `AaJPvzyo0TcRibo9qrxA` | `python:S2068`, [mail_templates.py](../../../apps/notification-service/notifications/mail_templates.py):10 | Nhận diện nhầm: giá trị là tiêu đề email tiếng Việt, không phải mật khẩu; `render_email` dùng làm `subject`. Giữ nguyên template key và nội dung. |
| `AaJPvzzX0TcRibo9qrxJ` | `python:S2068`, [seed_core.py](../../../mock-data/seed_core.py):20 | Bỏ mật khẩu mẫu cố định, sinh giá trị mới mỗi lần nạp module và bảo đảm chính sách mật khẩu. Giữ giới hạn development/test và giao diện truyền mật khẩu rõ ràng. Xem [dữ liệu phát triển](../../core-service/development-data.md). |
| `AaJPvzub0TcRibo9qrwd` | `python:S5332`, [config.py](../../../apps/ai-service/src/config.py):17 | `ACCEPTED` theo lựa chọn của người dùng: giữ HTTP nội bộ theo [kết nối AI](../../ai-service/service-integration.md#cấu-hình) và [quy tắc môi trường](environment.md). Đường truyền vẫn chưa mã hóa; đây không phải sửa bằng TLS hoặc nhận diện nhầm. Nếu lưu lượng đi qua mạng không tin cậy, cần đánh giá lại và triển khai bảo vệ đường truyền. |
| `AaJPvzuL0TcRibo9qrwc` | `docker:S8541`, [Dockerfile Core](../../../apps/core-service/Dockerfile):16 | Thêm `--no-build` và ngoại lệ theo tên cho `dj-rest-auth` chỉ có sdist trong lockfile. Giảm phạm vi thực thi build backend; ngoại lệ vẫn còn rủi ro, xem [giới hạn build](ci-cd.md#giới-hạn-build-dependency-python). |
| `AaJPvznF0TcRibo9qrvb` | `python:S2068`, [passwords.py](../../../apps/core-service/apps/authentication/serializers/passwords.py):69 | Nhận diện nhầm: giá trị là thông báo lỗi khi mật khẩu mới giống mật khẩu hiện tại. `check_password` kiểm tra dữ liệu người dùng gửi; không có credential cố định tại đây. Giữ nguyên field và thông báo tiếng Việt. |
| `AaJPvzWb0TcRibo9qrtm` | `python:S2068`, [smoke_notification_domains.py](../../../scripts/smoke_notification_domains.py):129 | Thay mật khẩu SMTP fixture cố định bằng bí mật ngẫu nhiên cho từng stack kiểm thử. Mật khẩu tài khoản và mật khẩu sau reset trong cùng script cũng được sinh và dùng nhất quán. |
| `AaJPvzWb0TcRibo9qrtq` | `python:S5332`, [smoke_notification_domains.py](../../../scripts/smoke_notification_domains.py):361 | `FALSE_POSITIVE`: cả commit đã quét lẫn hiện tại chỉ publish cổng fixture trên `127.0.0.1`. Bản sửa còn kiểm tra IP loopback và cổng hợp lệ trước khi tạo URL, từ chối wildcard/hostname/IP ngoài máy. Giữ HTTP cho kiểm thử cục bộ; không suy ra script legacy đã chạy được sau hợp nhất Core. |
| `AaJPvzWb0TcRibo9qrtr` | `python:S2068`, [smoke_notification_domains.py](../../../scripts/smoke_notification_domains.py):605 | Nhận diện nhầm: giá trị `smtp_link_confirmed_old_session_revoked` là nhãn kết quả kiểm thử trong báo cáo, không phải mật khẩu. Giữ nguyên trường `password_reset`. |
| `AaFglRSr46DznnCzfjrn` | `python:S4830`, [mail.py](../../../apps/notification-service/notifications/mail.py):208 | `create_default_context()` trước sửa đã xác minh chứng chỉ và hostname. Biểu đạt rõ bằng `SSLContext(PROTOCOL_TLS_CLIENT)` cùng kho CA mặc định; kiểm thử STARTTLS thật xác nhận từ chối chứng chỉ không tin cậy/sai hostname trước AUTH/DATA. Không diễn giải đây là phát hiện một kết nối vốn tắt xác minh TLS. |
| `AaFNiodd8MHJz7DdIxON` | `githubactions:S8544`, [python-service.yml](../../../.github/workflows/python-service.yml):77 | Nhận diện nhầm: lệnh đã ghim `PyYAML==6.0.3` và dùng `--no-build`; bước cài dependency service riêng có `--locked`. Không đổi workflow. |
| `AaE9jaxrRV6bndX4iiRF` | `githubactions:S8544`, [ci.yml](../../../.github/workflows/ci.yml):90 | Cùng bằng chứng ghim phiên bản và giới hạn build như ba issue CI còn lại. Không đổi workflow. |

## Phạm vi xác minh

- Core: kiểm thử PostgreSQL cô lập, gồm seed, quyền truy cập dữ liệu mẫu và
  luồng thay đổi/reset mật khẩu hiện có.
- Notification: bộ kiểm thử service và [kiểm thử SMTP TLS](../../../apps/notification-service/tests/test_smtp_tls.py)
  gồm kết nối loopback thật với CA tin cậy, CA không tin cậy và sai hostname.
  Đây không phải nghiệm thu Gmail hoặc staging.
- Script: kiểm thử helper và orchestration được mô phỏng trước khi khởi động
  Docker; không chạy lại stack domain legacy. Tình trạng script legacy theo
  [runbook Notification](../../notification-service/operations.md).
- Docker: build image Core với cache rỗng và kiểm tra import dependency dưới
  user runtime; không phát hành image. Kiểm tra sdist ngoài ngoại lệ bị từ chối
  trước khi chạy build backend.

Kiểm tra ngày 07/12/2026 trên bản sửa:

- Core: **275 passed**, PostgreSQL mới trong container riêng; có một cảnh báo
  deprecation từ `dj-rest-auth`.
- Notification: **229 passed, 2 skipped**, settings SQLite; hai ca PostgreSQL
  riêng bị bỏ qua. Bốn ca SMTP TLS đều đạt, gồm handshake loopback thật.
- Script: **210 tests OK** bằng môi trường phát triển Core có đủ dependency
  kiểm thử. Đây không phải bằng chứng job GitHub Actions đã đạt: lệnh bootstrap
  hiện chỉ cấp PyYAML, thiếu các dependency kiểm thử script như `cryptography`
  và `jsonschema` trong môi trường mới.
- Ruff lint/format các file Python sửa đạt khi chạy trong cấu hình service
  tương ứng; `git diff --check` đạt. Docker Core build `--no-cache` đạt.

Lần quét local theo `sonar-project.properties` không bao gồm toàn bộ script,
workflow và Dockerfile của 13 issue này. Muốn đối chiếu phải đưa đủ các tệp đó
vào phạm vi quét. Không dùng số finding local thay cho số issue đang mở trên
`main`; trạng thái, lịch sử issue và Quality Gate phải đọc từ đúng nhánh Cloud.

## Kết quả quét bản sửa

**Đã triển khai và kiểm tra cục bộ:** quét lại bằng SonarScanner với phạm vi mở
rộng gồm `scripts`, `mock-data`, `.github/workflows` và Dockerfile Core; upload
thành công, tác vụ Cloud `AaJP1SBO41ThnBdV9mRz` xử lý `SUCCESS`.
Automatic Analysis được bật lại sau lượt quét. Lượt này không thu thập coverage.

Đầu ra analyzer không còn bốn finding ban đầu: mật khẩu seed, mật khẩu SMTP
fixture, `python:S4830` của SMTP và `docker:S8541` của Docker Core. Đây là bằng
chứng analyzer trên worktree; rủi ro build ngoại lệ nêu trong bảng vẫn còn.

Bảy issue nhận diện nhầm ban đầu đã được chuyển trạng thái trên Cloud và đọc
lại xác nhận đủ **7/7 `FALSE_POSITIVE`**. Sau khi người dùng chọn giữ HTTP,
đã chuyển riêng AI→Work sang `ACCEPTED` và cảnh báo loopback sang
`FALSE_POSITIVE`, đọc lại xác nhận đúng cả hai trạng thái, không gửi thông báo.
Hai finding HTTP vẫn có thể được analyzer phát hiện trong đầu ra protobuf thô;
trạng thái review trên Cloud không đồng nghĩa mã nguồn đã dùng HTTPS. Ngoại lệ
`NOSONAR` cũng không phải bằng chứng đã mã hóa đường truyền.

Sau phân loại, API nhánh `main` còn **4 vulnerability đang mở**, đều đã có bản
sửa trong commit `b9f6ec8` chờ merge/phân tích lại. Kết quả `main` được API xác
nhận vẫn ở commit `adb057e5`; không đánh dấu bốn issue này là đóng khi `main`
chưa chứa mã mới. Quyết định giữ HTTP chỉ áp dụng cho trường hợp nội bộ nêu
trong bảng; không mở rộng thành cho phép HTTP với API công khai hoặc nhà cung cấp.

Token hiện tại không đọc được issue/Quality Gate nhánh phụ: Cloud trả HTTP 403
với lý do tổ chức không được truy cập dữ liệu nhánh ngoài `main`. Vì vậy,
Quality Gate của nhánh sửa và kết quả sau merge: **Chưa xác minh**. Phân tích
TypeScript architecture cũng không chạy vì thiếu UDG; không suy ra kiến trúc
toàn hệ thống đã được xác minh từ lượt quét này.

## Đối chiếu lại ngày 09/12/2026

Đọc API công khai của dự án `TriNguyenThanh_UTask-project-manager-for-education`
(`api/qualitygates/project_status`, `api/issues/search`): Quality Gate ở trạng
thái `ERROR`, chỉ do điều kiện `new_security_rating` bằng `2` (B); bốn điều kiện
còn lại đều `OK`. Trên mã mới chỉ còn **một** issue thuộc nhóm bảo mật:

| Issue key | Quy tắc, vị trí | Kết luận và xử lý |
| --- | --- | --- |
| `AaJQf8p1FnB3ifd74dEh` | `python:S5332`, [smoke_notification_domains.py](../../../scripts/smoke_notification_domains.py):112 | Cùng bản chất với `AaJPvzWb0TcRibo9qrtq` đã được chuyển `FALSE_POSITIVE`: `loopback_endpoint` chỉ dựng URL sau khi đã từ chối username/password/path/query/fragment, cổng ngoài `1..65535` và mọi địa chỉ không phải loopback. Ngoại lệ được khai báo lại bằng cú pháp `# NOSONAR(S5332)`. |
| `AaJQf8p1FnB3ifd74dEi` | `python:S7632`, cùng dòng | Chú thích cũ `# NOSONAR: ...` sai cú pháp nên không có hiệu lực và chính nó bị báo lỗi; thay bằng dạng có mã quy tắc trong ngoặc. |

**Chưa xác minh:** việc Quality Gate chuyển sang `OK` chỉ có thể khẳng định sau
lượt phân tích mới trên nhánh đích. Ngoại lệ `NOSONAR` chỉ tắt cảnh báo; đường
truyền smoke test cục bộ vẫn là HTTP, như đã nêu ở các mục trên.
