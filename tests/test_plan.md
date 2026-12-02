# Kế hoạch Kiểm thử Phần mềm (Test Plan) — Dự án UTask

> **Trạng thái hiện tại (Đã thực thi GĐ 1–5):** Đã hoàn thiện kế hoạch, bộ thiết kế và thực thi đầy đủ **70/70 ca kiểm thử** trên **44/44 tiêu chí chấp nhận** trong [utask_test_cases.xlsx](utask_test_cases.xlsx): **68 Pass (97,14%)**, **2 Failed (2,86%)**, **0 NA**, **0 Not Executed**. Code Coverage 15 module lõi 5 US đạt **97,87%** gộp Unit + IT — tách tầng: Unit 7 file thuần logic 5 US đạt **93,85%**, IT đạt **92,35%** với 5 `views/` đạt **100%** (`113` Unit/Integration test Core + `100` test AI Service), Newman API **67/67** (`288/288` assertions, `0` lỗi `5xx`), Playwright E2E **5 passed + 1 xfailed** (`44,61s`), k6 Load 3 lần TB **`p95 = 368,32 ms` / `0%` lỗi** (Spike `p95 = 2.940,19 ms`), ghi nhận **4 lỗi thực tế (`BUG-01..BUG-04`)** trong `Defect_Log`. GĐ 6 (Báo cáo 6 chương & Slide) đang chuẩn bị.

---

## 1. Thông tin chung & Giới thiệu (Test Plan Identifier & Introduction)

- **Mã kế hoạch:** `TP-UTASK-01`
- **Dự án kiểm thử:** **UTask** — Hệ thống quản lý công việc dự án môn học và đồ án sinh viên.
- **Kiến trúc hiện tại của hệ thống:**
  - **Core Service (`apps/core-service`):** Django + DRF (Modular Monolith trên `core_db`), gồm 3 miền: Identity (`/api/auth/*`), Classroom (`/api/classroom/*`) và Work (`/api/work/*`).
  - **AI Service (`apps/ai-service`):** FastAPI + Celery + Redis + Google ADK (`/api/ai/v1/*`).
  - **Integration Service (`apps/integration-service`):** Kết nối kỹ thuật GitHub (`/api/integrations/*`).
  - **Notification Service (`apps/notification-service`):** Xử lý thông báo (`/api/notifications/*`).
  - **Frontend Web (`apps/web`):** React + TypeScript + Vite (chạy qua trình duyệt tại `http://localhost:5173`).
  - **Gateway:** Nginx (`http://localhost:8080`) điều hướng request đến các service tương ứng.
- **Mục tiêu kế hoạch:** Xác định phạm vi, phân tích rủi ro, cách tiếp cận kiểm thử, tiêu chí đánh giá và lịch trình thực hiện kiểm thử cho Bài tập lớn (BTL) môn Kiểm thử Phần mềm, bảo đảm đáp ứng đủ 5 loại kiểm thử bắt buộc và mục tiêu **Code Coverage > 90%** trong phạm vi đăng ký.
- **Tài liệu tham chiếu:**
  - Yêu cầu & Tiêu chí chấp nhận: [tests/user_story.md](user_story.md)
  - Bộ Test Case, Ma trận truy vết (RTM) & Defect Log: [tests/utask_test_cases.xlsx](utask_test_cases.xlsx)
  - Kiến trúc & Hợp đồng API: [docs/system/architecture.md](../docs/system/architecture.md), `contracts/api/`

---

## 2. Đối tượng & Phạm vi kiểm thử (Test Items & Features Scope)

Do hệ thống UTask có nhiều microservice và hàng trăm màn hình/endpoint, BTL khoanh phạm vi tập trung vào **5 User Story cốt lõi (44 Acceptance Criteria)** trong [user_story.md](user_story.md) nhằm kiểm thử sâu và đạt độ bao phủ mã nguồn > 90%.

### 2.1. Trong phạm vi (In-Scope)

| Mã US | Tên chức năng (User Story) | Số AC | Thành phần Backend (`apps/*`) | API Endpoint chính | Giao diện Web (`apps/web`) |
| --- | --- | :---: | --- | --- | --- |
| **US-01** | Thành viên liên kết công việc với nhánh, commit, PR trên GitHub | 10 | `apps/core-service/apps/integrations/` (`services/links.py`, `serializers/links.py`, `views/links.py`) | `POST/GET /api/work/tasks/{task_id}/github-links/`<br>`POST .../github-links/{link_id}/confirm/`<br>`DELETE .../github-links/{link_id}/` | `/projects/:projectId/code`<br>Chi tiết công việc (`IssuePanel`) |
| **US-02** | Trưởng nhóm dùng AI đề xuất danh sách công việc từ mô tả dự án & xác nhận tạo việc | 10 | `apps/ai-service/` (`backlog_generation`)<br>`apps/core-service/apps/tasks/` (`services/ai_apply.py`, `serializers/ai.py`, `views/ai.py`) | `POST /api/ai/v1/requests`<br>`GET /api/ai/v1/requests/{request_id}`<br>`POST /api/work/projects/{project_id}/tasks/bulk-apply-ai/` | `AiBacklogDialog`<br>`AiProposalDialog`<br>`AiProposalList` |
| **US-03** | Thành viên / Trưởng nhóm đánh dấu & bỏ đánh dấu công việc gặp trở ngại (`blocked`) | 8 | `apps/core-service/apps/tasks/` (`services/workflow.py`, `permissions.py`, `serializers/tasks.py`, `views/actions.py`) | `PATCH /api/work/tasks/{task_id}/block/`<br>`PATCH /api/work/tasks/{task_id}/unblock/` | `/projects/:projectId/board` (`IssueCard`, `IssueActionsMenu`) |
| **US-04** | Trưởng nhóm tạo và phân công công việc cho thành viên đang hoạt động | 9 | `apps/core-service/apps/tasks/` (`services/creation.py`, `permissions.py`, `serializers/tasks.py`, `views/tasks.py`) | `POST /api/work/projects/{project_id}/tasks/` | `/projects/:projectId/backlog` (`CreateIssueDialog`, `IssueFormFields`) |
| **US-05** | Sinh viên tham gia nhóm đồ án bằng mã mời cùng lớp | 7 | `apps/core-service/apps/groups/` (`services/members.py`, `views/members.py`) & `apps/courses/serializers/enrollments.py` | `POST /api/classroom/groups/join/` | `/courses/:courseId/team` (`JoinGroupDialog`) |

### 2.2. Ngoài phạm vi (Out-of-Scope)

Các hạng mục sau không nằm trong phạm vi chấm phủ code và thực thi tự động của BTL này:
- Gửi email SMTP thật ở môi trường bên ngoài.
- Gọi GitHub API thật ở môi trường production (trong Unit/Integration test sử dụng mock/fake adapter thay cho `integration_client`).
- Gọi mô hình ngôn ngữ lớn (LLM) trả phí trực tiếp trong CI tự động (sử dụng stub/fake model của `ai-service` cho Unit/IT/CI để đảm bảo tốc độ và tính tất định).
- Lưu trữ tệp trên Cloudflare R2 production (sử dụng lưu trữ local).
- Luồng tiêu thụ sự kiện Kafka bất đồng bộ của `notification-service`.

---

## 3. Phân tích rủi ro sản phẩm (Product Risks)

Ưu tiên nguồn lực kiểm thử tập trung dày nhất vào các rủi ro mức **Cao** (R1–R3) trước khi đến mức **Trung bình** (R4–R6):

| Mã rủi ro | Mức độ | Mô tả rủi ro & Hậu quả nghiệp vụ | Biện pháp kiểm thử giảm thiểu |
| --- | :---: | --- | --- |
| **R1 — Phân quyền & Cô lập dữ liệu (OWASP A01)** | **Cao** | Thành viên thường tự tạo task chung, tự phê duyệt đề xuất AI, đánh dấu trở ngại cho task không phải của mình, hoặc người ngoài dự án xem/gắn link GitHub (lỗ hổng IDOR). | Kiểm thử ma trận `Role × Chức năng` (`401`, `403`, `404`) trên cả Unit, Integration và Postman API. |
| **R2 — Dữ liệu trùng lặp khi gửi lại yêu cầu** | **Cao** | Nhấn gửi lặp hoặc retry mạng làm tạo đúp công việc (US-04, US-02), tạo đúp thành viên nhóm (US-05) hoặc đúp bản ghi liên kết GitHub (US-01). | Kiểm thử header `Idempotency-Key`, ràng buộc DB (`UniqueConstraint`) và phát hiện xung đột hash payload (`AI_ITEM_PAYLOAD_CONFLICT`). |
| **R3 — Sai lệch logic liên kết GitHub** | **Cao** | Gắn nhầm commit/PR thuộc kho GitHub ngoài dự án, PR hợp nhất tự động đổi nhầm trạng thái task sang hoàn thành, hoặc hủy link trong UTask làm mất dữ liệu. | Kiểm thử `require_connection`, `ingest_reference`, `unlink` (xác minh soft-delete, state task giữ nguyên, ghi `ActivityLog`). |
| **R4 — Vi phạm quy tắc sĩ số & ràng buộc lớp học** | **Trung bình** | Sinh viên vào nhầm nhóm khác lớp, vào cùng lúc 2 nhóm trong 1 lớp, dùng mã hết hạn hoặc vượt quá `group_max_size`. | Kiểm thử giá trị biên sĩ số (`max - 1` vs `max`), biên hạn mã mời, kiểm tra `enrollment` cùng lớp. |
| **R5 — Trạng thái & dữ liệu đầu vào không hợp lệ** | **Trung bình** | Cho phép đánh dấu `blocked` khi thiếu lý do/chỉ nhập khoảng trắng, hoặc chặn công việc đã `COMPLETED`/`CANCELLED`; thiếu kiểm tra biên độ dài/điểm ước lượng. | Kiểm thử biên (`""`, `"   "`, `1`, `10000`, `10001`, `story_points`) và chuyển đổi trạng thái (`State Transition`). |
| **R6 — Đầu ra AI sai cấu trúc / Prompt Injection** | **Trung bình** | Đề xuất AI tự đẩy thẳng vào backlog chính thức khi chưa duyệt, trả JSON sai schema, hoặc bị chèn lệnh (Prompt Injection) làm lộ chỉ dẫn hệ thống. | Kiểm thử cô lập bản nháp (draft), stub schema validation và bộ câu tấn công Prompt Injection cơ bản. |

---

## 4. Chiến lược & Phương pháp tiếp cận (Test Approach)

### 4.1. Phân bổ theo Kim tự tháp kiểm thử (Testing Pyramid) & Công cụ UTask

Tuân thủ tỷ trọng **70% Unit / 20% Integration / 10% E2E-UI** để bộ test chạy nhanh, ổn định và tránh phản mẫu tháp ngược (*Ice-Cream Cone*):

| Tầng / Loại kiểm thử | Tỷ trọng / Mục tiêu | Công cụ dùng trên UTask | Phạm vi & Cách thực hiện |
| --- | --- | --- | --- |
| **1. Unit Test** | **$\ge 70\%$** số lượng ca test | `pytest` + `unittest.mock` (`apps/core-service/tests/unit/`, `apps/ai-service/tests/`) | Kiểm thử cô lập các hàm quyền, serializer, hashing, validation và luồng rẽ nhánh nghiệp vụ không cần DB/Docker. |
| **2. Integration Test (IT)** | **$\approx 20\%$** số lượng ca test | `pytest-django` + PostgreSQL 16 thật | Kiểm thử luồng service kết hợp database thật (`transaction.atomic`, `select_for_update`, ràng buộc khóa duy nhất, idempotency, outbox, activity log). |
| **3. API Test** | Tự động hóa toàn bộ endpoint trong phạm vi | **Postman + Newman** (`tests/api/`) | Chạy qua Nginx Gateway (`http://localhost:8080`): luồng chuẩn (`200/201`), test tiêu cực biên (`400/422`), xung đột (`409`), phân quyền (`401/403/404`), khẳng định không phát sinh `5xx`. |
| **4. Automation UI / E2E** | **$\approx 10\%$** số lượng ca test | **Playwright** (hoặc **Selenium WebDriver**) theo mô hình **Page Object Model (POM)** (`tests/e2e/`) | Tự động hóa các luồng người dùng chính trên giao diện Web (`http://localhost:5173`), kiểm tra cảnh báo đỏ task bị chặn, dialog tham gia nhóm, tạo task, liên kết GitHub, xác nhận AI. |
| **5. Performance Test** | Đánh giá tải & độ ổn định | **k6** (hoặc **JMeter** non-GUI) (`tests/performance/`) | Giả lập người dùng ảo (Load test & Spike test) vào môi trường local `localhost:8080`, thu thập **p95**, **Throughput (req/s)** và **Error %**. |

### 4.2. Kỹ thuật thiết kế ca kiểm thử (Hộp đen + Hộp trắng + Bảo mật/AI)

- **Kiểm thử Hộp đen (Black-box):**
  - *Phân hoạch tương đương (EP) & Giá trị biên (BVA):* Áp dụng cho `blocked_reason`, `title`, `story_points`, `assignee_ids`, độ dài mã `COMMIT` (`7–40` ký tự hex), số `PULL_REQUEST`, sĩ số nhóm (`group_max_size - 1` / `group_max_size`), hạn mã mời.
  - *Bảng quyết định (Decision Table):* Áp dụng cho tổ hợp điều kiện của `require_task_writer` + `block_task` (US-03), `require_connection` + `ingest_reference` (US-01), và `apply_tasks` (US-02).
  - *Chuyển đổi trạng thái (State Transition):* Vòng đời `Task` (`OPEN` ↔ `BLOCKED`, cấm chặn khi `COMPLETED`/`CANCELLED`), vòng đời `TaskGitHubLink` (`CANDIDATE` → `CONFIRMED` → `UNLINKED`), và vòng đời đề xuất AI (`draft` → `applied` / `cancelled`).
- **Kiểm thử Hộp trắng (White-box):**
  - Thực hiện vẽ **Control Flow Graph (CFG)**, tính độ phức tạp **Cyclomatic $V(G)$**, liệt kê tập **Basis Path** và thiết kế bộ test đạt **100% phủ nhánh (Branch Coverage)** cho 3 hàm trọng tâm:
    1. `require_task_writer(...)` trong `apps/core-service/apps/tasks/permissions.py`
    2. `require_connection(...)` trong `apps/core-service/apps/integrations/services/links.py`
    3. `block_task(...)` trong `apps/core-service/apps/tasks/services/workflow.py`
- **Kiểm thử Bảo mật & AI:**
  - *Bảo mật (OWASP Top 10):* Ma trận `Role × Chức năng` (`401/403/404` chống Broken Access Control / IDOR - A01), kiểm tra XSS cơ bản với chuỗi `<script>` trong mô tả/lý do (A03).
  - *Hệ thống có AI:* Cô lập bằng stub trong Unit/IT, kiểm tra schema JSON bắt buộc của đề xuất AI, và kiểm tra khả năng chống Prompt Injection trên `backlog_generation`.

---

## 5. Tiêu chí Đạt/Không đạt & Tạm dừng/Tiếp tục

### 5.1. Tiêu chí chấp nhận hoàn thành (Exit / Pass Criteria)
- **100%** tiêu chí chấp nhận (44/44 AC trong `user_story.md`) được phủ trong bảng RTM và ánh xạ tới ca kiểm thử cụ thể.
- **100%** các ca kiểm thử trong kế hoạch được thực thi; tỷ lệ **Pass $\ge 95\%$**.
- **Độ bao phủ mã nguồn (Code Coverage):** Đạt **$> 90\%$** (cả Statement và Branch Coverage đo bằng `coverage.py` / `pytest-cov`) đối với các module trong phạm vi BTL.
- **Lỗi (Defects):** Không còn lỗi mức **Critical** hoặc **High** ở trạng thái mở (Open); mọi lỗi đã sửa đều phải được **Re-test** xác nhận (`Verified/Closed`) và chạy **Regression**.
- **Hiệu năng:** Tại mức tải kỳ vọng trên môi trường local (20 VU), độ trễ phân vị 95 (**p95**) **$< 500\text{ ms}$** và tỷ lệ lỗi (**Error %**) **$< 1\%$**.

#### Đối chiếu thực tế với tiêu chí chấp nhận (Verified Actual vs. Exit Criteria)

| Tiêu chí Exit | Ngưỡng đặt ra | Kết quả đo thực tế | Đánh giá |
| --- | --- | --- | --- |
| **Bao phủ RTM** | `100%` AC (`44/44`) có TC ánh xạ | `44/44` AC (`41 Pass`, `1 Failed` [`REQ-US01-04`], `2 Partial (UI Bug)` [`REQ-US01-08`, `REQ-US02-09`]) | **Đạt** độ phủ yêu cầu |
| **Thực thi & Tỷ lệ Pass** | Thực thi `100%`, `Pass >= 95%` | `70/70` đã thực thi (`0 Not Executed`); **`68 Pass (97,14%)`**, `2 Failed` (`TC_US01_015`, `TC_US02_015`) | **Đạt** |
| **Code Coverage** | `> 90%` Statement & Branch | **`97,87%`** gộp Unit + IT trên 15 module lõi 5 US (`1.175` statements / `12` miss, `236` branches / `18` partial; `11/15` file `100%`; `10` file Logic `97,34%`, `5` Views `100%`). Tách tầng: Unit `7` file thuần logic 5 US (`32` test BTL) = **`93,85%`** (`10` file Logic = `66,46%`); IT (`69` test) = **`92,35%`** (`5` Views **`100%`**; riêng `2` file IT BTL = `83,42%`). (`113` Core + `100` AI tests pass) | **Đạt** |
| **Lỗi mức Critical / High** | `0` lỗi Critical/High trạng thái `Open` | Còn **1 lỗi High đang `Open` (`BUG-01`)** trên `IssuePanel` chế độ Work thật (cùng `BUG-02` Medium, `BUG-03` Medium, `BUG-04` Low); giữ nguyên để phản ánh trung thực kết quả kiểm thử mà không sửa mã nguồn sản phẩm | **Chưa đạt điều kiện phát hành production** (do còn `BUG-01` High) |
| **Hiệu năng (Local 20 VU)** | `p95 < 500 ms`, `Error < 1%` | Load 3 lần TB: **`67,65 req/s`**, **`p95 = 368,32 ms`**, **`Error = 0,0%`** (`PASS 3/3`); Spike `60 VU`: `p95 = 2.940,19 ms`, `Error = 0,0%` (`BUG-03`) | **Đạt** SLA tải kỳ vọng |

### 5.2. Tiêu chí tạm dừng & tiếp tục (Suspension & Resumption Criteria)
- **Tạm dừng (Suspension):** Dừng thực thi kiểm thử API/E2E/Performance ngay nếu container Docker (`postgres`, `redis`, `core-service`, `nginx`) sập không phản hồi, hoặc có **$> 30\%$** ca kiểm thử bị trạng thái `Blocked` do lỗi hạ tầng/dữ liệu nền.
- **Tiếp tục (Resumption):** Khởi động lại sạch dịch vụ, nạp lại dữ liệu seed, và các endpoint kiểm tra sức khỏe (`/api/auth/healthz`, `/api/classroom/healthz`, `/api/work/healthz`) cùng màn hình `/login` đều đạt **Smoke Test** (`200 OK`).

---

## 6. Môi trường kiểm thử (Test Environment)

| Môi trường | Thành phần & Cấu hình | Mục đích sử dụng |
| --- | --- | --- |
| **Môi trường Unit Test** | Python 3.11–3.13 + `uv` + `pytest` + `coverage` (không cần Docker) | Chạy Unit Test nhanh trên máy cá nhân và trên CI. |
| **Môi trường Integration Test** | PostgreSQL 16 (`127.0.0.1:55432`, cấu hình `CORE_TEST_DB_PORT=55432` theo `config/settings/test.py`) + `pytest-django` | Chạy Integration Test kiểm chứng giao dịch CSDL, khóa bản ghi và ràng buộc toàn vẹn. |
| **Môi trường API / E2E / Performance** | Docker Compose root (`docker compose up --build -d` cùng `ai-service`, `integration-service`, `notification-service`): Nginx tại `http://localhost:8080`, PostgreSQL 16, Redis 7.<br>Frontend Vite (`apps/web`) chạy thực tế ở cổng `127.0.0.1:5174` (`VITE_ENABLE_MOCKS=false`, `VITE_REAL_SERVICES=auth,classroom,work,ai`, `VITE_API_PROXY_TARGET=http://localhost:8080`).<br>Máy chạy kiểm thử: **Windows 11 Home 64-bit**, **13th Gen Intel Core i5-13420H** (12 luồng CPU), **15,7 GB RAM**, Playwright Python 3.11 + Chromium, **k6 v2.2.0**. | Chạy Postman/Newman, Playwright UI E2E (POM) và đo tải k6 Load/Spike (chỉ bắn tải vào `http://localhost:8080`, tuyệt đối không bắn vào môi trường staging/production). |

---

## 7. Sản phẩm bàn giao, Phân công & Lịch trình

### 7.1. Danh sách sản phẩm bàn giao (Deliverables)
1. Hướng dẫn chạy toàn bộ 5 loại kiểm thử từ máy sạch ([tests/README.md](README.md)).
2. Kế hoạch kiểm thử rút gọn ([tests/test_plan.md](test_plan.md)).
3. File Excel quản lý ca kiểm thử, RTM, tổng hợp kết quả và Defect Log ([tests/utask_test_cases.xlsx](utask_test_cases.xlsx)).
4. Bộ mã nguồn & báo cáo kiểm thử tự động trong repo:
   - Unit + Integration Test (Core Service & AI Service) kèm báo cáo HTML Coverage **`97,87%`** (local): `tests/reports/htmlcov/index.html`
   - API Test (Postman + Newman): [tests/api/README.md](api/README.md) & báo cáo (local) `tests/reports/api/newman-summary.html`
   - Automation UI / E2E (Playwright + POM): [tests/e2e/README.md](e2e/README.md) & báo cáo (local) `tests/reports/e2e/e2e-summary.html`
   - Performance Test (k6 Load + Spike): [tests/performance/README.md](performance/README.md) & báo cáo (local) `tests/reports/performance/k6-summary.html`
5. Tài liệu báo cáo tổng kết 6 chương (kèm Test Summary Report, CFG/$V(G)$) và Slide bảo vệ ($\le 12$ trang, có trang Demo Plan).

*(Lưu ý: Thư mục `tests/reports/` được loại trừ khỏi Git theo quy tắc `reports/` trong `.gitignore`, chỉ giữ tại local và tự sinh lại khi chạy các script kiểm thử.)*

### 7.2. Bảng phân công thành viên *(Điền thông tin thực tế của nhóm)*

| STT | Họ và tên | MSSV | Vai trò chính | Hạng mục phụ trách |
| :---: | --- | --- | --- | --- |
| 1 | `<Điền họ tên>` | `<MSSV>` | Nhóm trưởng / Test Lead | Test Plan, RTM, Tổng hợp báo cáo PDF/Slide, CI/CD GitHub Actions |
| 2 | `<Điền họ tên>` | `<MSSV>` | Test Designer / Unit Test | Thiết kế Test Case (Hộp đen + CFG), viết Unit Test |
| 3 | `<Điền họ tên>` | `<MSSV>` | Integration & Coverage | Viết Integration Test (PostgreSQL thật), kéo Coverage > 90% |
| 4 | `<Điền họ tên>` | `<MSSV>` | API & Security Tester | Xây bộ Postman/Newman (2xx/4xx/5xx, phân quyền), săn Defect Log |
| 5 | `<Điền họ tên>` | `<MSSV>` | Auto UI & Performance | Viết E2E Playwright/Selenium (POM) + đo tải k6/JMeter |

*(Ghi chú: Nếu làm cá nhân hoặc nhóm ít thành viên hơn, phân bổ lại các hạng mục cho phù hợp sao cho mọi thành viên đều trực tiếp viết và demo được test.)*

### 7.3. Lịch trình & Tiến độ thực hiện (Thực tế 5 bước)

| Giai đoạn | Nội dung công việc | Trạng thái & Kết quả xác thực |
| --- | --- | --- |
| **GĐ 1–2: Phân tích & Lập kế hoạch** | Chốt phạm vi 5 US, soạn `test_plan.md`, khởi tạo `RTM` | **Hoàn thành** (`44/44` AC được ánh xạ `100%`) |
| **GĐ 3: Thiết kế Test Case** | Thiết kế 70 ca kiểm thử (Hộp đen + Hộp trắng + Bảo mật/AI) | **Hoàn thành** (`70` TC trong [utask_test_cases.xlsx](utask_test_cases.xlsx)) |
| **GĐ 4: Dựng môi trường & Unit/IT Baseline** | Chạy Postgres `55432` + Docker stack; cài đặt & chạy Unit/Integration Test Core + AI Service | **Hoàn thành** (`113` Core tests `97,87%` coverage; `100` AI tests pass) |
| **GĐ 5: Thực thi đủ 5 loại test & Chốt Defect Log** | Chạy Newman (`67/67`, `288/288`, `p95=187,0 ms`), Playwright E2E (`5 pass + 1 xfail`, `44,61s`, 6 ảnh PNG), k6 Load (TB `p95=368,32 ms`, `0%` err) & Spike (`p95=2.940,19 ms`); cập nhật Excel & `BUG-01..BUG-04` | **Hoàn thành** (`70/70` TC đã thực thi: `68 Pass = 97,14%`, `2 Failed`) |
| **GĐ 6: Đóng chu trình & Bảo vệ** | Soạn báo cáo 6 chương (PDF, CFG + $V(G)$), Slide ($\le 12$ trang) và Demo Plan | **Đang chuẩn bị** (Bước tiếp theo) |
