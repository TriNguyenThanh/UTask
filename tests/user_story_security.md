# Đặc tả User Story Kiểm thử Bảo mật — Dự án UTask (`SEC-01` .. `SEC-05`)

Tài liệu này mô tả **5 User Story kiểm thử bảo mật (`SEC-01` .. `SEC-05`, tổng cộng 34 Acceptance Criteria)** dành cho kiểm thử tự động trên hệ thống **UTask** (phạm vi gồm Core Service, AI Service, Notification Service, Frontend Web và Nginx Gateway; không bao gồm Integration Service).

---

## SEC-01: Bảo vệ phiên đăng nhập, JWT, chống Brute-force và thu hồi phiên

**Tiêu đề:**
> Là một người dùng UTask, tôi muốn tài khoản và phiên đăng nhập của mình được bảo vệ chặt chẽ khi xác thực, làm mới phiên và đăng xuất, để ngăn chặn tấn công dò mật khẩu và chiếm đoạt phiên làm việc.

**Tiêu chí chấp nhận (Acceptance Criteria):**
1. Hệ thống chỉ chấp nhận access token JWT ký bằng `RS256` có chữ ký hợp lệ, còn hạn và khớp `iss`, `aud`, `sub`; mọi token sai chữ ký, hết hạn, thiếu trường bắt buộc hoặc dùng thuật toán khác (`HS256`, `ES256`, `none`) đều bị từ chối với mã `401`.
2. Cookie chứa `refresh_token` phải được gắn đầy đủ thuộc tính bảo mật `HttpOnly`, `Secure`, `SameSite=Lax` và giới hạn phạm vi `Path=/api/auth`.
3. Khi làm mới phiên thành công, hệ thống xoay vòng (`rotate`) `refresh_token` và vô hiệu hóa token cũ; nếu phát hiện `refresh_token` cũ bị dùng lại (*replay*), hệ thống tự động thu hồi toàn bộ chuỗi phiên liên quan.
4. Khi đăng nhập sai mật khẩu liên tiếp vượt ngưỡng quy định, hệ thống tạm khóa đăng nhập và trả mã `429`; quản trị viên có thể mở khóa lại tài khoản hợp lệ.
5. Khi người dùng đổi mật khẩu, đăng xuất tất cả thiết bị, bị đình chỉ tài khoản hoặc bị quản trị viên thu hồi phiên, các phiên đang hoạt động phải lập tức mất hiệu lực ở lần gọi API hoặc điều hướng tiếp theo.
6. Khi đăng xuất và đăng nhập sang một tài khoản khác trên cùng trình duyệt, dữ liệu của tài khoản trước đó không còn tồn tại trong `localStorage`, `sessionStorage` hoặc giao diện hiển thị.
7. Endpoint cấp CSRF token (`/api/auth/csrf`) phải trả header `Cache-Control: no-store` để tránh lưu đệm trung gian.

*Căn cứ mã nguồn:* [settings/base.py](../apps/core-service/config/settings/base.py), [session_service.py](../apps/core-service/apps/authentication/services/session_service.py), [test_identity_flows.py](../apps/core-service/tests/integration/identity/test_identity_flows.py), [test_security.py](../apps/ai-service/tests/test_security.py), [test_user_story_2_e2e.py](e2e/user_story_2/test_user_story_2_e2e.py).

---

## SEC-02: Kiểm soát phân quyền theo vai trò, chống IDOR/BOLA và chặn lộ API nội bộ

**Tiêu đề:**
> Là một người dùng UTask (sinh viên, giảng viên hoặc quản trị viên), tôi muốn hệ thống kiểm tra chặt chẽ quyền truy cập theo đúng vai trò và quan hệ thực tế với lớp học, nhóm và dự án, để không ai có thể truy cập hoặc thao tác trái phép trên tài nguyên của người khác.

**Tiêu chí chấp nhận (Acceptance Criteria):**
1. Người dùng chưa đăng nhập khi truy cập trực tiếp đường dẫn nội bộ hoặc API yêu cầu xác thực đều bị từ chối (`401`) hoặc chuyển về trang đăng nhập và không làm lộ bất kỳ thông tin tài nguyên nào.
2. Thành viên của dự án B khi truy cập trực tiếp URL hoặc gọi API tới dự án A (chống IDOR/BOLA) bị từ chối (`404`/`403`) và phản hồi hoặc giao diện không được rò rỉ tên hay dữ liệu của dự án A.
3. Thành viên thường trong dự án không được truy cập trang cài đặt dự án hoặc gọi các API điều phối chỉ dành cho trưởng nhóm (`403`).
4. Giảng viên chỉ được xem và thao tác trên các lớp và dự án thuộc lớp mình được phân công phụ trách; giảng viên lớp khác hoặc người đã mất vai trò `TEACHER` bị từ chối truy cập.
5. Quản trị viên hệ thống (`SYSTEM_ADMIN`) không được tự gỡ vai trò quản trị của chính mình và không tự động có quyền đọc hoặc sửa mọi dự án Work khi chưa đủ điều kiện ủy quyền.
6. Tất cả các đường dẫn API nội bộ (`/api/auth/api/v1/internal/*`, `/api/work/api/v1/internal/*`, `/api/classroom/internal/*`, `/api/ai/v1/internal/*`) khi gọi từ bên ngoài qua Nginx Gateway phải trả về `404`.
7. Các yêu cầu gọi trực tiếp endpoint nội bộ trong mạng backend thiếu hoặc sai `X-Service-Key` phải bị từ chối.

*Căn cứ mã nguồn:* [business-and-permissions.md](../docs/system/business-and-permissions.md), [nginx.conf](../infra/nginx/nginx.conf), [test_user_story_2_e2e.py](e2e/user_story_2/test_user_story_2_e2e.py), [test_ai_service_key.py](../apps/core-service/tests/unit/common/test_ai_service_key.py).

---

## SEC-03: Kiểm soát an toàn tải lên và xác nhận tệp đính kèm

**Tiêu đề:**
> Là một thành viên dự án, tôi muốn hệ thống kiểm tra nghiêm ngặt định dạng, dung lượng, tên tệp và quyền sở hữu trong suốt quy trình tải lên tệp đính kèm, để ngăn chặn tệp độc hại, giả mạo nội dung và hành vi lạm dụng lưu trữ.

**Tiêu chí chấp nhận (Acceptance Criteria):**
1. Chỉ thành viên đang hoạt động của dự án mới được tạo đường dẫn tải lên (`presign`) cho dự án hoặc công việc còn mở; người ngoài dự án hoặc mục tiêu đã lưu trữ (chỉ đọc) phải bị từ chối.
2. Hệ thống chỉ chấp nhận các định dạng MIME nằm trong danh sách cho phép (`image/jpeg`, `image/png`, `image/webp`, `application/pdf`, `application/zip`, `text/plain`, `application/json`) và từ chối các định dạng nguy hiểm (như `text/html`, `image/svg+xml`, `application/javascript`, tệp thực thi).
3. Hệ thống từ chối yêu cầu có dung lượng `<= 0` hoặc vượt giới hạn tối đa `25 MiB` (`26.214.400 bytes`).
4. Tên tệp chứa chuỗi vượt thư mục (`../`, `..\`), rỗng, chỉ là `.` hoặc `..`, hoặc chứa ký tự điều khiển (`ASCII < 32`) phải bị làm sạch hoặc từ chối với lỗi xác thực.
5. Chỉ đúng người đã tạo phiên tải lên mới được gọi xác nhận hoàn tất (`confirm`); thành viên khác trong cùng dự án gọi xác nhận hộ phải bị từ chối với mã `403`.
6. Khi phiên tải lên đã quá thời hạn (`15 phút`), yêu cầu xác nhận phải bị từ chối.
7. Tại bước xác nhận, nếu kích thước, `Content-Type` hoặc nội dung thực tế trên kho lưu trữ không khớp với thông tin đã đăng ký (`valid_content` không hợp lệ), hệ thống từ chối xác nhận với mã `422` và không hiển thị tệp ra dự án.

*Căn cứ mã nguồn:* [serializers/attachments.py](../apps/core-service/apps/collaboration/serializers/attachments.py), [services/attachments.py](../apps/core-service/apps/collaboration/services/attachments.py), [storage.py](../apps/core-service/infrastructure/storage.py).

---

## SEC-04: Chống XSS, bảo vệ dữ liệu đầu vào và giữ ranh giới bảo mật cho Trợ lý AI

**Tiêu đề:**
> Là một thành viên nhóm sử dụng bảng công việc và trợ lý AI, tôi muốn nội dung do người dùng hoặc AI sinh ra luôn được hiển thị an toàn và trợ lý AI không thể vượt quyền của tôi, để ngăn tấn công XSS trên trình duyệt và tránh rò rỉ hay thay đổi dữ liệu trái phép.

**Tiêu chí chấp nhận (Acceptance Criteria):**
1. Khi nội dung Markdown từ trợ lý AI chứa thẻ HTML thô (`<script>`, `<img src=x onerror=...>`) hoặc ảnh nhúng ngoài chính sách, giao diện phải chặn thực thi/không tạo phần tử nguy hiểm và chỉ hiển thị như văn bản thuần.
2. Các liên kết trong nội dung hiển thị chỉ cho phép giao thức an toàn (`http://`, `https://`, `mailto:`) kèm thuộc tính `rel="noopener noreferrer"`; mọi liên kết dùng `javascript:` hoặc `data:` đều bị vô hiệu hóa.
3. Khi gửi payload chứa trường thừa không khai báo (*Mass Assignment*) hoặc chuỗi kiểm thử tiêm mã SQL vào các API tìm kiếm/tạo/cập nhật, hệ thống từ chối dữ liệu không hợp lệ và không làm phát sinh lỗi `500` hay lộ câu lệnh SQL/stack trace.
4. Khi người dùng chèn chỉ thị đánh lừa (*Prompt Injection*) yêu cầu trợ lý AI đọc dữ liệu dự án khác hoặc tự động ghi dữ liệu, lớp ngữ cảnh AI chỉ lấy dữ liệu theo đúng quyền người gọi và AI không thể tự tạo/sửa công việc nếu không qua bước xác nhận và kiểm quyền lại ở Core Service.
5. Cấu hình URL dịch vụ nội bộ trong AI Service phải từ chối các giao thức/định dạng nguy hiểm (như `file:///etc/passwd` hoặc template injection) để phòng chống SSRF.
6. Bearer token của người dùng và các bí mật cấu hình không bao giờ được ghi ra log ứng dụng, thông báo lỗi trả về client hoặc biểu diễn chuỗi (`repr`) của đối tượng phiên.

*Căn cứ mã nguồn:* [ChatMarkdown.tsx](../apps/web/src/features/agent-chat/ChatMarkdown.tsx), [ChatMarkdown.test.tsx](../apps/web/src/features/agent-chat/ChatMarkdown.test.tsx), [common/serializers.py](../apps/core-service/common/serializers.py), [security.py](../apps/ai-service/src/infrastructure/security.py), [test_security.py](../apps/ai-service/tests/test_security.py), [business-and-permissions.md](../docs/system/business-and-permissions.md).

---

## SEC-05: Bảo mật Gateway, che giấu lỗi, SMTP STARTTLS và tính toàn vẹn Audit Log

**Tiêu đề:**
> Là một quản trị viên hệ thống, tôi muốn lưu lượng qua Gateway được kiểm soát CORS và giới hạn tần suất chặt chẽ, kết nối gửi email xác minh chứng chỉ TLS, phản hồi lỗi không rò rỉ thông tin nội bộ và nhật ký kiểm toán không thể bị sửa xóa, để ngăn lạm dụng API, chống nghe lén/giả mạo và bảo toàn bằng chứng truy vết.

**Tiêu chí chấp nhận (Acceptance Criteria):**
1. Nginx Gateway chỉ trả `Access-Control-Allow-Origin` cho các nguồn được phép trong cấu hình; mọi `Origin` lạ hoặc giả mạo (ví dụ `https://evil.example`, `https://utask.u-code.dev.evil.com`) đều không được phản chiếu.
2. Nginx chỉ tin header `CF-Connecting-IP` khi kết nối TCP đến từ dải IP Cloudflare đã khai báo; các yêu cầu trực tiếp mang `X-Forwarded-For` giả phải bị ghi đè bằng `$remote_addr`.
3. Khi gửi yêu cầu vượt ngưỡng `ScopedRateThrottle` (`user_search`, `registration`, `recovery`, `dj_rest_auth`), hệ thống trả mã `429` với `error.code = "RATE_LIMIT_EXCEEDED"` thay vì tiếp tục xử lý.
4. Khi phát sinh lỗi `4xx` hoặc `5xx` (kể cả lỗi CSDL hay ngoại lệ chưa xử lý), hệ thống trả envelope JSON chuẩn hóa bằng tiếng Việt, không rò rỉ stack trace, câu lệnh SQL, đường dẫn tệp máy chủ hay thẻ HTML thô (`<` / `>`) ra client.
5. Khi gửi email qua SMTP STARTTLS, Notification Service bắt buộc xác minh chứng chỉ CA và hostname; mọi kết nối tới máy chủ dùng CA không tin cậy hoặc sai hostname phải bị từ chối trước bước `AUTH`/`DATA`.
6. Mọi thao tác cố tình `UPDATE` hoặc `DELETE` bản ghi trong bảng nhật ký kiểm toán (`audit_logs`) phải bị trigger PostgreSQL chặn lại để đảm bảo tính bất biến.
7. Cấu hình Gateway (`nginx -t`), Docker Compose (`docker compose config --quiet`) và quét tĩnh (SonarQube) phải chạy tự động để phát hiện sớm sai cấu hình hoặc rò rỉ bí mật trước khi phát hành.

*Căn cứ mã nguồn:* [nginx.conf](../infra/nginx/nginx.conf), [settings/base.py](../apps/core-service/config/settings/base.py), [exception_handler.py](../apps/core-service/common/exception_handler.py), [mail.py](../apps/notification-service/notifications/mail.py), [test_smtp_tls.py](../apps/notification-service/tests/test_smtp_tls.py), [test_identity_flows.py](../apps/core-service/tests/integration/identity/test_identity_flows.py), [ci.yml](../.github/workflows/ci.yml), [security-analysis.md](../docs/system/infrastructure/security-analysis.md).
