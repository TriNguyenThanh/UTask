# Kế hoạch Kiểm thử Bảo mật (Security Test Plan) — Dự án UTask (`SEC-01` .. `SEC-05`)

> **Trạng thái hiện tại (Đã thực thi phạm vi kiểm thử tự động & kiểm chứng cục bộ):** Đã hoàn thiện kế hoạch, bộ thiết kế và thực thi đủ **70/70 ca kiểm thử bảo mật** ánh xạ tới **34/34 tiêu chí chấp nhận (AC)** trong [utask_security_test_cases.xlsx](utask_security_test_cases.xlsx): **70 Pass (100,00%)**, **0 Failed**, **0 NA**, **0 Not Executed**. Độ phủ nhánh (*Branch Coverage*) trên **5 module bảo mật trọng tâm** (`session_service.py` `94,48%`, `attachments.py` `81,55%`, `exception_handler.py` `98,80%`, `ai-service/src/infrastructure/security.py` `95%`, `notification-service/notifications/mail.py` `84%`) đạt **91,12%** gộp (`677` statements / `47` miss, `258` branches / `36` partial; nhóm 7 module Core đạt **93,32%**; tổng hợp 9 module đạt **91,90%**). Bộ kiểm thử thực tế đạt xanh trên mọi tầng chạy tự động: `core-service` (`402/402` passed), `ai-service` (`481/481` passed, gồm `31/31` security), `notification-service` (`262/262` passed, gồm `28/28` TLS/boundaries), `apps/web` (`1.644/1.644` passed, gồm `ChatMarkdown.test.tsx` `4/4`), `scripts/tests/test_gateway_security.py` (`4/4` passed), probe Gateway trực tiếp tại `http://localhost:8080` (`9/9` passed, `0` lỗi `5xx`), và Playwright Security E2E (`5/5` passed trong `21,23s`, `5` ảnh PNG). Kết quả SCA cục bộ (`pnpm audit --prod` và `uvx pip-audit`) ghi nhận advisories phụ thuộc bên thứ ba tại `tests/reports/security/sca/`; các công cụ **OWASP ZAP, Gitleaks, Trivy và SonarQube Cloud live** hiện ở trạng thái **Chưa xác minh**.

---

## 1. Thông tin chung & Giới thiệu (Test Plan Identifier & Introduction)

- **Mã kế hoạch:** `TP-UTASK-SEC-01`
- **Dự án kiểm thử:** **UTask** — Hệ thống quản lý công việc dự án môn học và đồ án sinh viên.
- **Kiến trúc trong phạm vi kiểm thử bảo mật:**
  - **Core Service (`apps/core-service`):** Django + DRF (*Modular Monolith* trên PostgreSQL `core_db`) gồm 3 miền **Identity** (`/api/auth/*`), **Classroom** (`/api/classroom/*`) và **Work** (`/api/work/*`).
  - **AI Service (`apps/ai-service`):** FastAPI + Google ADK (`/api/ai/v1/*`), xác thực JWT `RS256` qua JWKS và lấy ngữ cảnh phân quyền từ dịch vụ sở hữu.
  - **Notification Service (`apps/notification-service`):** Xử lý thông báo và gửi email qua SMTP STARTTLS xác minh chứng chỉ CA/hostname (`/api/notifications/*`).
  - **Frontend Web (`apps/web`):** React + TypeScript + Vite — cô lập phiên trình duyệt, CSRF cookie warmup và render Markdown an toàn.
  - **Gateway (`infra/nginx/nginx.conf`):** Nginx (`http://localhost:8080`) định tuyến, chặn đường dẫn `/internal/*`, cấu hình CORS và giới hạn tin cậy `CF-Connecting-IP`.
- **Mục tiêu kế hoạch:** Xác định phạm vi, phân tích rủi ro theo chuẩn OWASP (Web / API / LLM Top 10), chiến lược tự động hóa kiểm thử bảo mật đa tầng và tiêu chí nghiệm thu an toàn cho 5 User Story `SEC-01`..`SEC-05`.
- **Tài liệu tham chiếu:**
  - Đặc tả User Story & Tiêu chí chấp nhận: [tests/user_story_security.md](user_story_security.md)
  - Bộ Test Case, Ma trận truy vết (RTM) & Defect Log: [tests/utask_security_test_cases.xlsx](utask_security_test_cases.xlsx)
  - Kiến trúc & Quy tắc phân quyền: [docs/system/README.md](../docs/system/README.md), [docs/system/business-and-permissions.md](../docs/system/business-and-permissions.md)
  - Đối chiếu phân tích bảo mật SonarQube: [docs/system/infrastructure/security-analysis.md](../docs/system/infrastructure/security-analysis.md)
  - Kế hoạch chuẩn đối sánh: [tests/test_plan.md](test_plan.md), [tests/test_plan_user_story_2.md](test_plan_user_story_2.md)

---

## 2. Đối tượng & Phạm vi kiểm thử (Test Items & Features Scope)

### 2.1. Trong phạm vi (In-Scope)

| Mã US | Phạm vi bảo mật (User Story) | Số AC | Thành phần mã nguồn trọng tâm | Endpoint / Bề mặt tấn công chính |
| --- | --- | :---: | --- | --- |
| **SEC-01** | Bảo vệ phiên đăng nhập, JWT `RS256`, chống Brute-force, Cookie/CSRF và thu hồi phiên | 7 | `apps/core-service/config/settings/base.py`<br>`apps/core-service/apps/authentication/services/session_service.py`<br>`apps/ai-service/src/infrastructure/security.py`<br>`apps/web/src/lib/api/csrf.ts` | `GET /api/auth/csrf`<br>`POST /api/auth/login/`<br>`POST /api/auth/token/refresh/`<br>`POST /api/auth/logout/`, `/logout-all/`<br>`POST /api/auth/admin/users/{id}/sessions/revoke-all` |
| **SEC-02** | Phân quyền theo vai trò & quan hệ thực tế (RBAC/ABAC), chống IDOR/BOLA, BFLA và chặn API nội bộ | 7 | `apps/core-service/apps/tasks/permissions.py`<br>`apps/core-service/apps/courses/permissions.py`<br>`apps/core-service/apps/projects/permissions.py`<br>`infra/nginx/nginx.conf` | `/api/work/projects/{id}/*`, `/api/classroom/classes/{id}/*`<br>`/api/auth/api/v1/internal/*`, `/api/work/api/v1/internal/*`, `/api/classroom/internal/*`, `/api/ai/v1/internal/*`<br>Route Web: `/projects/:id/settings`, `/teacher/courses/:id`, `/admin/users` |
| **SEC-03** | Kiểm soát an toàn tải lên và xác nhận tệp đính kèm (MIME, kích thước, tên tệp, quyền sở hữu) | 7 | `apps/core-service/apps/collaboration/serializers/attachments.py`<br>`apps/core-service/apps/collaboration/services/attachments.py`<br>`apps/core-service/infrastructure/storage.py` | `POST /api/work/.../attachments/presign/`<br>`POST /api/work/.../attachments/{id}/confirm/` |
| **SEC-04** | Chống XSS trên nội dung hiển thị, chống SQLi/Mass Assignment và giữ ranh giới bảo mật Trợ lý AI | 6 | `apps/web/src/features/agent-chat/ChatMarkdown.tsx`<br>`apps/core-service/common/serializers.py`<br>`apps/ai-service/src/infrastructure/security.py`<br>`apps/ai-service/src/config.py` | `POST /api/ai/v1/chat/*`<br>Các API tạo/cập nhật/tìm kiếm Work & Classroom<br>Component `ChatMarkdown` trên Web |
| **SEC-05** | Bảo mật Gateway (CORS, Proxy IP, Rate Limit), che giấu lỗi, SMTP STARTTLS và bất biến Audit Log | 7 | `infra/nginx/nginx.conf`<br>`apps/core-service/config/settings/base.py`<br>`apps/core-service/common/exception_handler.py`<br>`apps/notification-service/notifications/mail.py`<br>Trigger PostgreSQL `audit_logs` | Mọi endpoint qua `http://localhost:8080`<br>Các endpoint gắn `ScopedRateThrottle`<br>Kết nối SMTP STARTTLS loopback<br>Bảng `audit_logs` trong `core_db` |

### 2.2. Ngoài phạm vi (Out-of-Scope)

- **Integration Service (`apps/integration-service`)** và toàn bộ luồng kết nối GitHub OAuth, GitHub App Webhook, mã hóa credential GitHub.
- Kiểm thử xâm nhập (*Penetration Testing*) hoặc quét DAST vào môi trường staging/production hay tên miền công khai (`utask.u-code.dev`).
- Tấn công từ chối dịch vụ tầng mạng (L3/L4 DDoS) hoặc kiểm thử trực tiếp trên hạ tầng bên thứ ba (Google OAuth, Cloudflare R2, nhà cung cấp LLM, máy chủ SMTP công cộng).
- Kênh HTTP nội bộ AI -> Work đã được ghi nhận trạng thái `ACCEPTED` theo quyết định hiện hành trong [security-analysis.md](../docs/system/infrastructure/security-analysis.md) (không xem là lỗi mới trong phạm vi kế hoạch này, nhưng cần đánh giá lại nếu lưu lượng đi qua mạng không tin cậy).

---

## 3. Phân tích rủi ro bảo mật (Security Risks)

Ưu tiên nguồn lực kiểm thử tập trung sâu nhất vào các rủi ro mức **Nghiêm trọng / Cao** (`R1–R4`) trước nhóm **Trung bình** (`R5–R6`):

| Mã rủi ro | Tham chiếu OWASP | Mức độ | Mô tả rủi ro & Tác động | Biện pháp kiểm thử giảm thiểu |
| --- | --- | :---: | --- | --- |
| **R1 — Vượt quyền, IDOR/BOLA & lộ API nội bộ** | OWASP A01 / API1 / API5 | **Nghiêm trọng** | Người dùng xem/sửa dự án, lớp học, tệp đính kèm của nhóm khác; thành viên thường thực hiện thao tác trưởng nhóm; hoặc `/internal/*` bị truy cập từ ngoài Gateway. | Ma trận kiểm thử tự động `Role × Resource × Action` (`401/403/404`), kiểm tra không rò rỉ tên tài nguyên, và test chặn `/api/*/internal/*` qua Nginx. |
| **R2 — Chiếm đoạt phiên, giả mạo JWT & Replay Token** | OWASP A07 / API2 | **Nghiêm trọng** | Token giả chữ ký/thuật toán yếu (`HS256`/`none`) được chấp nhận; token sau đăng xuất/đổi mật khẩu/thu hồi vẫn dùng được; refresh token dùng lại không thu hồi chuỗi phiên. | Kiểm thử hộp trắng `SessionService` & `JwtAuthenticator`, khóa đăng nhập `429`, kiểm tra cờ cookie và cô lập phiên trên Playwright. |
| **R3 — Tải lên tệp độc hại & chiếm quyền xác nhận tệp** | OWASP A04 / A08 | **Cao** | Cho phép tải lên HTML/SVG/script, path traversal (`../`), tệp vượt `25 MiB`, nội dung thực tế không khớp khai báo, hoặc thành viên khác xác nhận hộ tệp. | Kiểm thử biên MIME/size/filename, kiểm thử sai lệch `valid_content` và quyền sở hữu người tải lên tại `confirm_attachment`. |
| **R4 — XSS, Injection & Prompt Injection trên AI** | OWASP A03 / LLM01 / LLM06 | **Cao** | Chèn `<script>`/`javascript:` vào Markdown hoặc mô tả công việc gây thực thi mã độc; Mass Assignment ghi đè trường nhạy cảm; Prompt Injection ép AI vượt quyền hoặc lộ bearer token. | Kiểm thử `ChatMarkdown` trên Vitest, kiểm thử XSS/SQLi/extra-field ở API, kiểm thử ẩn token trong `repr`/log và cô lập quyền Context Layer AI. |
| **R5 — Cấu hình Gateway sai (CORS/IP), lạm dụng tần suất & lộ lỗi nội bộ** | OWASP A05 / API4 / A09 | **Trung bình** | Phản chiếu `Origin` độc hại kèm credentials; giả mạo `X-Forwarded-For` để né khóa brute-force/rate limit; response `4xx`/`5xx` lộ stack trace/SQL. | Kiểm thử CORS negative, giả mạo proxy header qua Nginx, test ngưỡng `ScopedRateThrottle` (`429`) và kiểm thử `core_exception_handler`. |
| **R6 — Kết nối SMTP TLS không an toàn, xóa Audit Log & CVE phụ thuộc** | OWASP A02 / A06 / A09 | **Trung bình** | Bỏ qua xác minh chứng chỉ SMTP TLS (MITM); xóa sửa bằng chứng trong `audit_logs`; hoặc thư viện Python/Node chứa CVE nghiêm trọng. | Kiểm thử STARTTLS thật trên loopback (CA sai/hostname sai), kiểm thử trigger Postgres chặn `UPDATE`/`DELETE` trên `audit_logs`, kết hợp SonarQube/SCA/Gitleaks/Trivy. |

---

## 4. Chiến lược & Phương pháp tiếp cận (Test Approach)

### 4.1. Phân tầng Automation kiểm thử bảo mật

| Tầng kiểm thử | Mục tiêu chính | Công cụ áp dụng | Phạm vi thực thi |
| --- | --- | --- | --- |
| **1. Static / Supply Chain (CI)** | Phát hiện lỗi bảo mật mã nguồn, CVE thư viện, lộ secret và cấu hình Docker/Nginx | **SonarQube Cloud** ([security-analysis.md](../docs/system/infrastructure/security-analysis.md)), `nginx -t` ([ci.yml](../.github/workflows/ci.yml)) + **Đề xuất:** `pip-audit`, `pnpm audit`, `Gitleaks`, `Trivy` | Quét tự động cho `apps/core-service`, `apps/ai-service`, `apps/notification-service`, `apps/web`, `infra/`. |
| **2. Security Unit & Component Test** | Kiểm tra cô lập JWT, phân quyền, validator tệp, sanitize lỗi và XSS giao diện | `pytest` (`core-service`, `ai-service`, `notification-service`), `Vitest` (`apps/web`) | Chạy nhanh không cần Docker: `JwtAuthenticator`, `PresignInputSerializer`, `core_exception_handler`, `ChatMarkdown`, `Settings` SSRF guard. |
| **3. Security Integration Test** | Kiểm chứng cơ chế bảo mật có trạng thái với PostgreSQL 16 thật & TLS loopback thật | `pytest-django` + PostgreSQL 16 (`55432`) + Loopback TLS Server | Refresh replay family revocation, Axes lockout `429`, trigger bất biến `audit_logs`, `confirm_attachment`, SMTP STARTTLS thật. |
| **4. API & Gateway Security Test** | Kiểm thử toàn tuyến qua Nginx Gateway (`http://localhost:8080`) | **Postman + Newman** hoặc `pytest` + `httpx` (`tests/api/`), kết hợp `k6` cho rate-limit | Ma trận IDOR/BOLA & BFLA, chặn `/api/*/internal/*` (`404`), CORS negative, giả mạo IP header, cờ cookie, Mass Assignment, không lộ stack trace (`0` lỗi `5xx`), ngưỡng `429`. |
| **5. Browser E2E Security & DAST** | Xác minh bảo mật trên trình duyệt thật và quét động tự động từ OpenAPI | **Playwright (Chromium)** ([test_user_story_2_e2e.py](e2e/user_story_2/test_user_story_2_e2e.py)) + **Đề xuất:** **OWASP ZAP** (local Docker) | Cô lập phiên khi đổi tài khoản, chuyển hướng guest, thu hồi phiên tức thì, kiểm chứng XSS không thực thi trên DOM, và ZAP API Scan vào `http://localhost:8080`. |

### 4.2. Kỹ thuật thiết kế ca kiểm thử bảo mật

- **Hộp đen (*Black-box*):**
  - *Phân hoạch tương đương & Giá trị biên (EP/BVA):* Dung lượng tệp (`0`, `1`, `26.214.400`, `26.214.401` bytes), hạn presign (`<= 15 phút` vs `> 15 phút`), ngưỡng khóa brute-force và `ScopedRateThrottle`.
  - *Bảng quyết định (Decision Table):* Ma trận `Vai trò × Quan hệ sở hữu × Hành động` (`SEC-02`); tổ hợp điều kiện xác nhận tệp (`SEC-03`); tổ hợp `Host × Origin` trên Nginx (`SEC-05`).
  - *Kiểm thử tiêu cực & Fuzzing đầu vào (Negative / Abuse Cases):* Chuỗi XSS (`<script>`, `<img onerror>`, `javascript:`, `data:`), SQLi, Path Traversal (`../`, `..\`, ký tự `< 32`), Mass Assignment, Prompt Injection và giả mạo `X-Forwarded-For`.
- **Hộp trắng (*White-box — CFG & Branch Coverage*):**
  - Tập trung đo phủ nhánh (**Branch Coverage**) cho **4 nhóm hàm bảo mật trọng yếu**:
    1. `SessionService.rotate_refresh(...)` & `require_current_session(...)` trong [session_service.py](../apps/core-service/apps/authentication/services/session_service.py)
    2. `confirm_attachment(...)` trong [attachments.py](../apps/core-service/apps/collaboration/services/attachments.py)
    3. `JwtAuthenticator.authenticate(...)` trong [security.py](../apps/ai-service/src/infrastructure/security.py)
    4. `core_exception_handler(...)` & `format_validation_issue(...)` trong [exception_handler.py](../apps/core-service/common/exception_handler.py) (kết hợp `_deliver_via_smtp(...)` trong [mail.py](../apps/notification-service/notifications/mail.py))

---

## 5. Tiêu chí Đạt/Không đạt & Tạm dừng/Tiếp tục

### 5.1. Tiêu chí chấp nhận hoàn thành (Exit / Pass Criteria)

| Tiêu chí Exit | Ngưỡng đặt ra | Trạng thái hiện tại |
| --- | --- | --- |
| **Bao phủ yêu cầu (RTM)** | `100%` AC (`34/34` AC thuộc `SEC-01..SEC-05`) ánh xạ hai chiều tới ca kiểm thử tự động | **Đạt** (`34/34` AC ánh xạ đủ `70/70` TC trong `utask_security_test_cases.xlsx`) |
| **Thực thi & Tỷ lệ Pass** | Thực thi `100%` số ca kiểm thử; **Pass = `100%`** với các ca **Nghiêm trọng/Cao** và **$\ge 95\%$** tổng thể | **Đạt** (`70/70` TC đã thực thi: **70 Pass = 100,00%**, `0` Failed) |
| **Độ phủ mã nguồn bảo mật** | **Branch Coverage $> 90\%$** trên các module bảo mật trọng tâm trong phạm vi `SEC-01..SEC-05` | **Đạt** (**`91,12%`** trên 5 module trọng tâm; **`93,32%`** trên 7 module Core; **`91,90%`** tổng hợp 9 module) |
| **Lỗ hổng & Defect Critical/High** | **`0` lỗ hổng/lỗi mức Critical hoặc High** trạng thái `Open` (trừ ngoại lệ có biên bản `ACCEPTED` hợp lệ) | **Đạt (Mã nguồn ứng dụng)** — `0` lỗi `Open` trong `Defect_Log`. *Lưu ý SCA bên thứ ba:* `pnpm audit --prod` (`5` High, `0` Critical), `pip-audit` ghi nhận advisories trong `tests/reports/security/sca/`; OWASP ZAP/Gitleaks/Trivy/SonarQube Cloud **Chưa xác minh** |
| **Không rò rỉ thông tin & lỗi 5xx** | **`0` phản hồi `5xx`** không kiểm soát và **`0` trường hợp lộ stack trace / SQL / bearer token / secret** | **Đạt** (`0` lỗi `5xx` qua probe Gateway `9/9`, `core_exception_handler` `98,80%`, `ChatMarkdown` `4/4` & Security E2E `5/5`) |

### 5.2. Tiêu chí tạm dừng & tiếp tục (Suspension & Resumption Criteria)

- **Tạm dừng (*Suspension*):** Dừng ngay bộ kiểm thử API/E2E/DAST nếu dịch vụ Docker (`postgres`, `redis`, `core-service`, `ai-service`, `notification-service`, `nginx`) sập không phản hồi, hoặc có **$> 25\%$** ca kiểm thử bị `Blocked` do lỗi hạ tầng/thiếu khóa ký JWT.
- **Tiếp tục (*Resumption*):** Khởi động lại sạch Docker Compose cục bộ, nạp lại dữ liệu seed cô lập cho kiểm thử bảo mật, và xác nhận các endpoint `/healthz` cùng smoke test đăng nhập đạt `200 OK`.

---

## 6. Môi trường kiểm thử & Quy tắc an toàn (Test Environment & Safety Rules)

| Môi trường | Thành phần & Cấu hình | Mục đích |
| --- | --- | --- |
| **Static / CI** | GitHub Actions (`ubuntu-latest`), SonarQube Cloud, `uv`, `pnpm` | Chạy SAST, SCA, Secret Scan, `docker compose config --quiet` và `nginx -t`. |
| **Unit / Component** | Python 3.12 + `uv` + `pytest` + `coverage`; Node 22 + `pnpm` + `Vitest` | Chạy Unit Test bảo mật (`core-service`, `ai-service`, `notification-service`) và Component Test XSS (`apps/web`). |
| **Integration** | PostgreSQL 16 cô lập (`127.0.0.1:55432`), Redis 7, Loopback TLS fixture (`127.0.0.1`) | Chạy Integration Test cho session/axes/trigger `audit_logs`, `confirm_attachment`, và SMTP STARTTLS thật. |
| **API / E2E / DAST** | Docker Compose cục bộ: Nginx `http://localhost:8080`, `core-service`, `ai-service`, `notification-service`; Web Vite `http://127.0.0.1:5174` (`VITE_ENABLE_MOCKS=false`); Playwright Chromium; Newman; OWASP ZAP (local) | Chạy toàn tuyến kiểm thử bảo mật qua Gateway, ma trận E2E trình duyệt và quét DAST cục bộ. |

**Quy tắc an toàn bắt buộc:**
1. Chỉ chạy kiểm thử tấn công (brute-force, throttling, fuzzing, OWASP ZAP) trên môi trường local (`localhost` / `127.0.0.1`); tuyệt đối không trỏ vào staging, production hay dịch vụ bên ngoài.
2. Không hardcode mật khẩu/bí mật thật trong fixture; toàn bộ secret kiểm thử sinh ngẫu nhiên theo phiên và loại bỏ khỏi báo cáo HTML trước khi nộp/lưu trữ.

---

## 7. Sản phẩm bàn giao, Phân công & Lịch trình dự kiến

### 7.1. Sản phẩm bàn giao (Deliverables)
1. Đặc tả 5 User Story bảo mật & 34 Acceptance Criteria ([tests/user_story_security.md](user_story_security.md)).
2. Kế hoạch kiểm thử bảo mật `TP-UTASK-SEC-01` ([tests/test_plan_security.md](test_plan_security.md)).
3. Bảng Excel quản lý Test Case bảo mật, `RTM` (`34/34` AC) và `Security Defect Log` ([tests/utask_security_test_cases.xlsx](utask_security_test_cases.xlsx)).
4. Bộ mã nguồn & báo cáo kiểm thử tự động (lưu cục bộ tại `tests/reports/security/` — *dự kiến*):
   - Unit/Integration (`pytest` + Branch Coverage HTML) & Component XSS (`Vitest`).
   - API & Gateway Security (`Postman/Newman` hoặc `pytest-httpx`, kèm `k6` cho rate-limit).
   - E2E Authorization & Session Isolation (`Playwright`).
   - Báo cáo quét SAST/SCA/Secret/Container & DAST (`SonarQube`, `pip-audit`/`pnpm audit`, `OWASP ZAP`).

### 7.2. Bảng phân công mẫu *(Điều chỉnh theo quy mô nhóm)*

| STT | Vai trò | Hạng mục phụ trách chính |
| :---: | --- | --- |
| 1 | **Security Test Lead** | Soạn `TP-UTASK-SEC-01`, quản lý `RTM`, tổng hợp báo cáo & phân loại Defect/OWASP |
| 2 | **Auth & Access Tester (`SEC-01`, `SEC-02`)** | Ma trận RBAC/ABAC/IDOR, test JWT/Session/Brute-force, chặn `/internal/*` & Playwright E2E |
| 3 | **Upload, XSS & AI Tester (`SEC-03`, `SEC-04`)** | Test Attachment presign/confirm, XSS (`Vitest` + E2E), Mass Assignment/SQLi, ranh giới AI |
| 4 | **Gateway, TLS, Audit & DevSecOps Tester (`SEC-05` + CI/DAST)** | Test CORS/IP/Rate Limit trên Nginx, `core_exception_handler`, SMTP STARTTLS, Audit Log trigger, SCA/Secret/Trivy & OWASP ZAP |

### 7.3. Lịch trình thực hiện dự kiến (6 giai đoạn)

| Giai đoạn | Nội dung công việc | Đầu ra chính | Trạng thái thực tế |
| --- | --- | --- | --- |
| **GĐ 1: Chốt phạm vi & Kế hoạch** | Chốt 5 US (`SEC-01..SEC-05`, 34 AC), hoàn thiện `TP-UTASK-SEC-01` và khung `RTM` | `TP-UTASK-SEC-01` ([tests/test_plan_security.md](test_plan_security.md)) | **Hoàn thành** |
| **GĐ 2: Thiết kế Test Case & Dữ liệu** | Thiết kế 70 ca kiểm thử bảo mật (EP/BVA, Decision Table, OWASP Abuse Cases, CFG) gắn `case_id` | 70 TC & RTM `34/34` AC ([tests/utask_security_test_cases.xlsx](utask_security_test_cases.xlsx)) | **Hoàn thành** (`70/70` TC ánh xạ đủ trong code) |
| **GĐ 3: Tự động hóa Unit/IT & Component** | Chạy test bảo mật trên `core-service`, `ai-service`, `notification-service` (`pytest`), `web` (`Vitest`) và đo Branch Coverage | Core `402/402`, AI `481/481`, Notif `262/262`, Web `1.644/1.644`; Coverage 5 module **`91,12%`** (`tests/reports/security/htmlcov/`) | **Hoàn thành** |
| **GĐ 4: Tự động hóa API/Gateway & E2E** | Kiểm tra Gateway `nginx` (`test_gateway_security.py` + live probe `localhost:8080`) và 5 ca Playwright Security E2E | Gateway probe `9/9`, Security E2E `5/5` (`tests/reports/security/e2e/security-e2e-summary.html`, 5 PNG) | **Hoàn thành** |
| **GĐ 5: Quét Static/Supply Chain & DAST** | Chạy `nginx -t`, `docker compose config`, `pnpm audit --prod`, `pip-audit`; đối chiếu OWASP ZAP / Gitleaks / Trivy / SonarQube Cloud | `tests/reports/security/sca/` (`web-pnpm-audit.json`, `*-pip-audit.json`); `nginx -t` & Compose pass | **Một phần** *(OWASP ZAP, Gitleaks, Trivy, SonarQube Cloud live: **Chưa xác minh**)* |
| **GĐ 6: Re-test, Regression & Tổng kết** | Cập nhật kết quả thực tế `70/70` Pass vào Workbook, RTM, Test Plan & kiểm tra toàn bộ cổng CI/tooling | Workbook `70/70 Pass`, Test Plan & GitNexus `detect-changes` | **Hoàn thành** |
