# Kế hoạch Kiểm thử Phần mềm (Test Plan) — Dự án UTask (User Story 2: `G15-6` .. `G15-10`)

> **Trạng thái hiện tại (Đã thực thi GĐ 1–5):** Đã hoàn thiện kế hoạch, bộ thiết kế và thực thi đầy đủ **72/72 ca kiểm thử** trên **34/34 tiêu chí chấp nhận (AC — Acceptance Criteria)** trong [utask_user_story_2_test_cases.xlsx](utask_user_story_2_test_cases.xlsx): **72 Pass (100,00%)**, **0 Failed (0,00%)**, **0 NA**, **0 Not Executed**. Code Coverage (độ phủ nhánh — *Branch Coverage*) trên **23 module lõi** của 5 User Story đạt **94,00%** gộp Unit + Integration Test (`1.582` statements / `61` miss, `302` branches / `42` partial; **15/23 file đạt 100%**; tách tầng: Unit 10 file thuần logic đạt **80,54%** và 23 module đạt **59,98%**; IT 74 tests đạt **91,61%** với **8 Views đạt 98,06%** và **6/8 Views đạt 100%**). Toàn bộ **301** test Core Service đều pass (`119` Unit + `74` Integration + `42` Contract + bộ nền tảng), Newman API **102/102** (`458/458` assertions, `0` lỗi `5xx`, `p95 = 164,0 ms`), Playwright E2E **6/6 passed** (`34,78s`, `0` failed, `0` xfailed, 6 ảnh PNG), k6 Performance Load 3 lần TB **`p95 = 69,09 ms` / `0%` lỗi** (Spike `p95 = 1.113,59 ms`, Stress `p95 = 500,39 ms`, đều `0%` lỗi), ghi nhận **2 lỗi thực tế lịch sử (`BUG-US2-01`, `BUG-US2-02`)** đều đã được sửa và kiểm thử lại (*Re-test*) đạt trạng thái **`Closed`** (**0 lỗi `Open` mức Critical/High**).

---

## 1. Thông tin chung & Giới thiệu (Test Plan Identifier & Introduction)

- **Mã kế hoạch:** `TP-UTASK-02`
- **Dự án kiểm thử:** **UTask** — Hệ thống quản lý công việc dự án môn học và đồ án sinh viên.
- **Kiến trúc hiện tại trong phạm vi kiểm thử:**
  - **Core Service (`apps/core-service`):** Django + DRF (*Modular Monolith* trên PostgreSQL `core_db`), phục vụ trực tiếp 3 miền của bộ User Story 2:
    - **Identity (`accounts`, `authentication`):** Xác thực tài khoản, phát hành/xoay vòng JWT (*JSON Web Token*), quản lý phiên thiết bị (`UserSession`), kiểm soát quyền vai trò toàn cục (`RBAC` — *Role-Based Access Control*) và nhật ký kiểm toán (`AuditLog`).
    - **Classroom (`courses`):** Tạo lớp học phần (`ClassSection`), phân công giảng viên quản lý (`ClassInstructor`), phát hành/xoay vòng mã tham gia lớp (`join_code`) và ghi danh sinh viên (`Enrollment`).
    - **Work (`projects`, `tasks`, `activities`):** Tạo công việc dự án, gán người phụ trách, danh sách công việc cá nhân (`/me/tasks/`), chuyển đổi trạng thái trên bảng Kanban (`/transition/`), nhật ký hoạt động (`ActivityLog`) và thống kê tiến độ dự án (`/dashboard/`).
  - **Frontend Web (`apps/web`):** React + TypeScript + Vite (chạy thực tế qua trình duyệt tại `http://127.0.0.1:5174` kết nối tới API Gateway).
  - **Gateway:** Nginx (`http://localhost:8080`) điều hướng request đến các dịch vụ backend.
- **Mục tiêu kế hoạch:** Xác định phạm vi, phân tích rủi ro, chiến lược thiết kế ca kiểm thử, tiêu chí nghiệm thu và môi trường thực thi cho bộ yêu cầu **User Story 2 (`G15-6` đến `G15-10`)**, bảo đảm bao phủ đủ 5 loại kiểm thử bắt buộc (Unit, Integration, API, Automation UI/E2E, Performance) và đạt mục tiêu **Branch Coverage > 90%**.
- **Tài liệu tham chiếu:**
  - Đặc tả User Story & Tiêu chí chấp nhận: [tests/user_story_2.md](user_story_2.md)
  - Bộ Test Case, Ma trận truy vết (RTM — *Requirements Traceability Matrix*) & Defect Log: [tests/utask_user_story_2_test_cases.xlsx](utask_user_story_2_test_cases.xlsx)
  - Kiến trúc hệ thống & Quy tắc nghiệp vụ phân quyền: [docs/system/architecture.md](../docs/system/architecture.md), [docs/system/business-and-permissions.md](../docs/system/business-and-permissions.md)
  - Tài liệu chuẩn đối sánh Giai đoạn 1 (`TP-UTASK-01`): [tests/test_plan.md](test_plan.md)

---

## 2. Đối tượng & Phạm vi kiểm thử (Test Items & Features Scope)

Bộ kiểm thử tập trung vào **5 User Story cốt lõi (`G15-6` .. `G15-10`, tổng cộng 34 Acceptance Criteria)** trong [user_story_2.md](user_story_2.md), bao phủ khép kín luồng từ đăng nhập phân quyền -> giảng viên tạo lớp & cấp mã -> sinh viên tham gia lớp -> tạo công việc dự án -> cập nhật trạng thái và theo dõi tiến độ.

### 2.1. Trong phạm vi (In-Scope)

| Mã US | Tên chức năng (User Story) | Số AC | Thành phần Backend (`apps/core-service/*`) | API Endpoint chính | Giao diện Web (`apps/web`) |
| --- | --- | :---: | --- | --- | --- |
| **G15-6** | Tạo công việc cho dự án (kiểm tra thành viên/Leader, hạn chót, phân công và hiển thị danh sách) | 7 | `apps/tasks/` (`serializers/tasks.py`, `services/creation.py`, `permissions.py`, `views/tasks.py`) | `POST /api/work/projects/{project_id}/tasks/`<br>`GET /api/work/projects/{project_id}/tasks/` | `/projects/:projectId/board` (`CreateIssueDialog`, `IssueFormFields`) |
| **G15-7** | Đăng nhập, xác định vai trò (`STUDENT`, `TEACHER`, `SYSTEM_ADMIN`), phân quyền và đăng xuất | 6 | `apps/accounts/permissions.py`<br>`apps/authentication/` (`serializers/auth.py`, `services/password_authentication.py`, `services/session_service.py`, `views/auth.py`, `views/devices.py`) | `POST /api/auth/login/`<br>`GET /api/auth/me`<br>`POST /api/auth/token/refresh/`<br>`POST /api/auth/logout/`, `/logout-all/` | `/login` (`LoginPage`)<br>`/my-work`, `/teacher/courses` |
| **G15-8** | Giảng viên tạo lớp học phần và cấp mã tham gia lớp học | 7 | `apps/courses/` (`permissions.py`, `serializers/classes.py`, `services/classes.py`, `views/classes.py`) | `GET/POST /api/classroom/classes/`<br>`GET /api/classroom/classes/{id}/`<br>`POST /api/classroom/classes/{id}/join-code/` | `/teacher/courses`<br>`/teacher/courses/:classId/settings` |
| **G15-9** | Sinh viên tham gia lớp học bằng mã lớp & cô lập nội dung lớp học | 7 | `apps/courses/` (`permissions.py`, `serializers/enrollments.py`, `services/enrollments.py`, `views/enrollments.py`) | `POST /api/classroom/classes/join/`<br>`GET /api/classroom/classes/`<br>`GET /api/classroom/classes/{id}/groups/` | `/courses` (`JoinClassDialog`)<br>`/courses/:classId/team` |
| **G15-10** | Sinh viên cập nhật trạng thái công việc được giao, ghi lịch sử & cập nhật tiến độ dự án | 7 | `apps/tasks/` (`permissions.py`, `serializers/my_work.py`, `serializers/tasks.py`, `services/workflow.py`, `views/actions.py`, `views/my_work.py`, `views/tasks.py`)<br>`apps/projects/` (`metrics.py`, `views/dashboard.py`) | `GET /api/work/me/tasks/`<br>`PATCH /api/work/tasks/{id}/transition/`<br>`GET /api/work/tasks/{id}/activities/`<br>`GET /api/work/projects/{id}/dashboard/` | `/my-work`<br>`/projects/:projectId/board` (`IssuePanel`)<br>`/projects/:projectId/info` |

> **Ghi chú đối chiếu quy tắc nghiệp vụ UTask:**
> 1. **G15-6 AC1 (Quyền tạo công việc):** Theo [business-and-permissions.md](../docs/system/business-and-permissions.md) §3 và `apps/tasks/views/tasks.py`, trong một dự án chỉ thành viên giữ vai trò **Trưởng nhóm (`LEADER`)** mới được tạo công việc chung (`MEMBER` thường bị từ chối `403 LEADER_PERMISSION_REQUIRED`, người ngoài dự án nhận `404`). Bộ test xác minh cả chiều cho phép `LEADER` (`201`) lẫn ranh giới chặn `MEMBER` (`403`) và người ngoài (`404`).
> 2. **G15-8 AC5 (Quy trình cấp mã lớp 2 bước):** UTask tách lệnh tạo lớp (`POST /api/classroom/classes/`) và lệnh cấp/xoay vòng/tắt mã tham gia (`POST /api/classroom/classes/{id}/join-code/`) nhằm hỗ trợ khóa lạc quan (*optimistic locking* qua trường `version`) và băm mật mã `join_code_hash`.
> 3. **G15-9 AC6 (Thông báo khi sinh viên đã thuộc lớp):** Khi sinh viên đã `ACTIVE` trong lớp tiếp tục gửi cùng mã lớp với `Idempotency-Key` mới, hệ thống trả `200 OK` (thay vì `201 Created` ở lần đầu) cùng thông điệp `"Bạn đã tham gia lớp học."` và giữ nguyên duy nhất 1 bản ghi `Enrollment`.

### 2.2. Ngoài phạm vi (Out-of-Scope)

Các hạng mục sau không nằm trong phạm vi chấm phủ mã nguồn hoặc thực thi tự động của `TP-UTASK-02`:
- Gửi email SMTP thật ở môi trường bên ngoài.
- Kết nối GitHub API / OAuth thật (đã kiểm thử riêng trong `TP-UTASK-01` cho `US-01`).
- Dịch vụ AI (`apps/ai-service`) và đề xuất backlog thông minh (`US-02` ngoài phạm vi bộ US2 này).
- Lưu trữ tệp trên Cloudflare R2 production (sử dụng cấu hình local).
- Tiêu thụ sự kiện Kafka bất đồng bộ của `notification-service`.

---

## 3. Phân tích rủi ro sản phẩm (Product Risks)

Nguồn lực kiểm thử được phân bổ trọng tâm theo mức độ rủi ro nghiệp vụ từ **Cao** (`R1–R3`) đến **Trung bình** (`R4–R6`):

| Mã rủi ro | Mức độ | Mô tả rủi ro & Hậu quả nghiệp vụ | Biện pháp kiểm thử giảm thiểu |
| --- | :---: | --- | --- |
| **R1 — Leo thang đặc quyền & Lỗ hổng IDOR (OWASP A01)** | **Cao** | Sinh viên truy cập khu vực giảng viên (`/teacher`) hoặc tạo lớp học; Member thường tạo task hoặc đổi trạng thái công việc của người khác; Giảng viên B đọc/cấp mã lớp của Giảng viên A; người ngoài xem nhóm/dự án lớp chưa tham gia. | Kiểm thử ma trận `Role × Chức năng` (`401`, `403`, `404`) và cô lập đa người thuê (*multi-tenant isolation*) trên cả Unit, Integration (Postgres 16), Postman API và E2E UI. |
| **R2 — Truy cập trái phép sau đăng xuất & Replay Refresh Token (OWASP A07)** | **Cao** | Access token hoặc refresh token cũ vẫn dùng được sau khi bấm đăng xuất; kẻ tấn công dùng lại refresh token đã xoay vòng (*Refresh Token Replay*) mà hệ thống không thu hồi cả họ phiên. | Kiểm thử hộp trắng `SessionService` (`require_current_session`, `logout_current`, `rotate_refresh`), xác minh `401 TOKEN_REVOKED`, `401 TOKEN_REPLAY_ATTACK_DETECTED` và `AuditLog`. |
| **R3 — Tạo trùng lặp dữ liệu & Xung đột vị trí Kanban** | **Cao** | Gửi lặp yêu cầu mạng tạo đúp lớp học, ghi danh đúp một sinh viên nhiều lần trong cùng lớp, tạo đúp task, hoặc kéo thả đồng thời làm sai thứ tự cột / ghi đè `expected_version`. | Kiểm thử header `Idempotency-Key` (cùng payload replay vs khác payload conflict), ràng buộc `UniqueConstraint` trên PostgreSQL 16 và `409 VERSION_CONFLICT` trong `rank_for_position` / `issue_class_code`. |
| **R4 — Lỗi kiểm tra hiệu lực mã lớp & vòng đời ghi danh** | **Trung bình** | Chấp nhận mã lớp hết hạn, mã bị giảng viên tắt (`enabled=false`), lớp đã đóng, hoặc cho sinh viên đã bị loại (`ENROLLMENT_INACTIVE`) tự dùng mã quay lại lớp. | Kiểm thử bảng quyết định & hộp trắng hàm `join_class` phủ mọi biên hạn mã, trạng thái lớp và trạng thái ghi danh. |
| **R5 — Cho phép thời hạn quá khứ & Sai lệch tiến độ dự án** | **Trung bình** | Cho phép tạo công việc thiếu `due_date` hoặc `due_date < today` (từng xảy ra ở `BUG-US2-01`), hoặc mở lại công việc từ `Done` về `To Do` nhưng quên xóa `completed_at` khiến `%` tiến độ sai. | Kiểm thử biên ngày (`yesterday` vs `today`), chuyển đổi trạng thái khứ hồi `To Do -> Done -> To Do` và xác minh `completion_percent` / `completed_story_points`. |
| **R6 — Mã độc XSS trong mô tả công việc & Suy giảm hiệu năng dưới tải cao** | **Trung bình** | Chèn thẻ `<script>` vào `description` khi tạo công việc (OWASP A03) hoặc độ trễ truy vấn tăng vọt vượt SLA khi nhiều giảng viên/sinh viên tải danh sách lớp, Kanban board và `My Work` cùng lúc. | Kiểm thử làm sạch XSS ở tầng Unit & Integration; chạy k6 Load (20 VU x3), Spike (60 VU) và Stress (70 VU) qua Nginx Gateway. |

---

## 4. Chiến lược & Phương pháp tiếp cận (Test Approach)

### 4.1. Phân bổ theo Kim tự tháp kiểm thử (Testing Pyramid) & Công cụ

Tuân thủ mô hình tháp kiểm thử nhằm phát hiện lỗi sớm ở tầng logic, bảo đảm toàn vẹn giao dịch trên CSDL thật và xác minh luồng người dùng cuối:

| Tầng / Loại kiểm thử | Quy mô & Mục tiêu | Công cụ dùng trên UTask | Phạm vi & Cách thực hiện |
| --- | --- | --- | --- |
| **1. Unit Test** | Các hàm validation, quyền, ordering và vòng đời phiên (`pytest -m unit`) | `pytest` + `unittest.mock` (`apps/core-service/tests/unit/`) | Kiểm thử cô lập 6 file unit phủ `G15-6..G15-10` (gồm 17 hàm unit mới + cập nhật `test_task_creation.py`, `test_task_permissions_and_blocking.py`) không cần Docker/DB. |
| **2. Integration Test (IT)** | Luồng dịch vụ trọn vẹn kết hợp CSDL thật & **Branch Coverage > 90%** | `pytest-django` + PostgreSQL 16 thật (`127.0.0.1:55432`) | Kiểm thử 3 file IT mới đa luồng (`test_login_rbac_and_logout_flows.py`, `test_class_creation_and_join_by_code.py`, `test_task_creation_and_status_progress.py`) xác minh `transaction.atomic`, `select_for_update`, `Idempotency-Key`, `AuditLog` và `ActivityLog`. |
| **3. API Test** | Tự động hóa toàn bộ endpoint & ma trận quyền US2 | **Postman + Newman** (`tests/api/utask_user_story_2.postman_collection.json`) | Chạy qua Nginx Gateway (`http://localhost:8080`) gồm 6 thư mục (`102` requests, `458` assertions): `200/201`, kiểm tra biên `400/422`, xung đột `409`, phân quyền `401/403/404`, khẳng định `0` lỗi `5xx`. |
| **4. Automation UI / E2E** | Kiểm chứng trải nghiệm người dùng trên trình duyệt thật | **Playwright (Chromium)** + **Page Object Model (POM)** (`tests/e2e/user_story_2/`) | Chạy 6 luồng E2E trên Vite (`http://127.0.0.1:5174`) kết nối Docker backend (`localhost:8080`): form login/RBAC/logout, tạo lớp & cấp mã, tham gia lớp & idempotent re-join, tạo task & chặn `due_date`, chuyển trạng thái Kanban & kiểm tra `50%` tiến độ. |
| **5. Performance Test** | Đo độ ổn định, chịu tải đột biến & ngưỡng bão hòa | **k6 v2.4.0** (`tests/performance/user_story_2/`) | Thực thi Load Test (`20 VU`, 3x40s), Spike Test (`5->60->5 VU`, 40s) và Stress Test (`15->35->70->0 VU`, 50s) vào `http://localhost:8080`, thu thập `p95`, thông lượng (`req/s`) và `Error %`. |

### 4.2. Kỹ thuật thiết kế ca kiểm thử (Hộp đen + Hộp trắng + Bảo mật)

- **Kiểm thử Hộp đen (*Black-box*):**
  - *Phân hoạch tương đương (EP — Equivalence Partitioning) & Giá trị biên (BVA — Boundary Value Analysis):* Áp dụng cho `title` (`0/1/255/256` ký tự), `story_points` (`-1/0/100/101`), `due_date` (hôm qua vs hôm nay, sai định dạng), `assignee_ids` (`20` phần tử trùng vs `21` phần tử), độ dài email/mật khẩu đăng nhập, biên `class_code`/`group_max_size`/`expires_in_hours`, và biên `expected_version`/`limit` trong `MyTasksQuerySerializer`.
  - *Bảng quyết định (Decision Table):* Tổ hợp điều kiện trong `require_task_writer` (dự án chỉ đọc, thành viên thường vs Leader, người được giao vs không được giao) và ma trận phân quyền 3 vai trò `STUDENT` / `TEACHER` / `SYSTEM_ADMIN`.
  - *Chuyển đổi trạng thái (State Transition):* Vòng đời `UserSession` (`Active -> Rotated -> Revoked`), vòng đời `Enrollment` (`None -> ACTIVE -> Inactive/Removed`), và vòng đời `Task` (`Backlog / To Do -> In Progress -> Code Review -> Done -> Reopened`).
- **Kiểm thử Hộp trắng (*White-box*):**
  - Vẽ đồ thị luồng điều khiển (**CFG** — *Control Flow Graph*), tính độ phức tạp Cyclomatic $V(G)$ (*Cyclomatic Complexity*) và liệt kê tập đường cơ sở (*Basis Paths*) để đạt phủ nhánh tối đa cho 3 hàm trọng tâm của US2:
    1. `SessionService.logout_current(...)` trong [session_service.py](../apps/core-service/apps/authentication/services/session_service.py) — gồm 6 điều kiện quyết định nguyên tử ($V(G) = 7$), kết hợp với `require_current_session(...)` ($V(G) = 3$).
    2. `join_class(...)` trong [enrollments.py](../apps/core-service/apps/courses/services/enrollments.py) — gồm 7 điều kiện quyết định nguyên tử ($V(G) = 8$) bảo vệ idempotency replay, hạn mã lớp, trạng thái mở của lớp và ghi danh `ACTIVE`.
    3. `transition_task(...)` ($V(G) = 5$) & `rank_for_position(...)` trong [workflow.py](../apps/core-service/apps/tasks/services/workflow.py) — kiểm chứng đầy đủ 10 tình huống vị trí liền kề Kanban, tính trung điểm, tràn độ chính xác phải *rebalance* toàn cột và vòng đời `completed_at`.
- **Kiểm thử Bảo mật (*OWASP Top 10*):**
  - **A01 (Broken Access Control / IDOR):** Kiểm tra quyền chéo giữa Teacher1 vs Teacher2, Member1 vs Member2 vs Leader, Outsider vs Enrolled Student trên toàn bộ API và route UI.
  - **A03 (Injection / XSS):** Kiểm tra làm sạch payload `<script>alert(1)</script>` trong mô tả công việc tại `CreateTaskSerializer` và PostgreSQL persistence.
  - **A07 (Identification and Authentication Failures):** Kiểm tra chặn tài khoản chưa xác thực/bị khóa, vô hiệu hóa token sau logout và phát hiện *Refresh Token Replay Attack* thu hồi toàn bộ token family.

---

## 5. Tiêu chí Đạt/Không đạt & Tạm dừng/Tiếp tục

### 5.1. Tiêu chí chấp nhận hoàn thành (Exit / Pass Criteria)

- **100%** tiêu chí chấp nhận (`34/34` AC trong [user_story_2.md](user_story_2.md)) được ánh xạ hai chiều trong bảng `RTM` tới các ca kiểm thử cụ thể.
- **100%** các ca kiểm thử trong kế hoạch (`72/72` TC) được thực thi; tỷ lệ **Pass $\ge 95\%$**.
- **Độ bao phủ mã nguồn (*Code Coverage*):** Đạt **$> 90\%$** (gộp Unit + Integration Test đo bằng `coverage.py --branch`) trên **23 module lõi** thuộc phạm vi `G15-6..G15-10`.
- **Lỗi (*Defects*):** Không còn lỗi mức **Critical** hoặc **High** ở trạng thái mở (`Open`); mọi lỗi phát hiện phải được sửa, kiểm thử lại (*Re-test*) và chạy kiểm thử hồi quy (*Regression*) xác nhận `Closed`.
- **Hiệu năng:** Trên môi trường local Docker: Load Test (20 VU) có **p95 $< 500\text{ ms}$**, Error **$< 1\%$**; Spike Test (60 VU) có **p95 $< 1.500\text{ ms}$**, Error **$< 5\%$**; Stress Test (70 VU) có **p95 $< 2.000\text{ ms}$**, Error **$< 5\%$**.

#### Đối chiếu thực tế với tiêu chí chấp nhận (Verified Actual vs. Exit Criteria)

| Tiêu chí Exit | Ngưỡng đặt ra | Kết quả đo thực tế | Đánh giá |
| --- | --- | --- | --- |
| **Bao phủ RTM** | `100%` AC (`34/34`) có TC ánh xạ | `34/34` AC (`100%` `Pass`) ánh xạ hai chiều tới đủ `72/72` TC trong `utask_user_story_2_test_cases.xlsx` | **Đạt** |
| **Thực thi & Tỷ lệ Pass** | Thực thi `100%`, `Pass >= 95%` | `72/72` đã thực thi (`0 Not Executed`); **`72 Pass (100,00%)`**, `0 Failed` (`119` Unit + `74` IT + `102` API + `6` E2E + `3` kịch bản k6 đều pass) | **Đạt** |
| **Code Coverage** | `> 90%` Branch Coverage | **`94,00%`** gộp Unit + IT trên 23 module lõi US2 (`1.582` statements / `61` miss, `302` branches / `42` partial; **15/23 file đạt 100%**; `7/8` Views `100%`). Tách tầng: Unit 10 file logic = **`80,54%`** (23 module = `59,98%`); IT (`74` tests) = **`91,61%`** (8 Views = **`98,06%`**, `6/8` file `100%`). Cổng CI US1 (`15` module) đồng thời đạt **`97,74%`** (`301/301` Core tests pass) | **Đạt** |
| **Lỗi mức Critical / High** | `0` lỗi Critical/High trạng thái `Open` | **0 lỗi `Open`**. Có **2 lỗi lịch sử (`BUG-US2-01` High/P1, `BUG-US2-02` Low/P3)** đã được sửa tại commit `4a7ac0c`, `46cf6be` và Re-test đạt trạng thái **`Closed`** | **Đạt** |
| **Hiệu năng (Local Docker)** | Load `p95 < 500 ms` (`<1%` err); Spike `< 1.500 ms`; Stress `< 2.000 ms` | Load 20 VU x3 TB: **`243,78 req/s`**, **`p95 = 69,09 ms`**, **`0,0%` err** (`PASS 3/3`); Spike 60 VU: **`250,03 req/s`**, **`p95 = 1.113,59 ms`**, **`0,0%` err**; Stress 70 VU: **`217,71 req/s`**, **`p95 = 500,39 ms`**, **`0,0%` err** | **Đạt 3/3** |

### 5.2. Tiêu chí tạm dừng & tiếp tục (Suspension & Resumption Criteria)

- **Tạm dừng (*Suspension*):** Dừng thực thi kiểm thử API/E2E/Performance ngay nếu container Docker (`postgres`, `redis`, `core-service`, `nginx`) ngừng phản hồi, hoặc có **$> 30\%$** ca kiểm thử bị trạng thái `Blocked` do lỗi hạ tầng/dữ liệu nền.
- **Tiếp tục (*Resumption*):** Khởi động lại sạch các dịch vụ Docker Compose, chạy lại script seed dữ liệu cô lập cho US2 (`seed_user_story_2_fixtures.py` / `seed_us2_e2e_fixtures.py`), và xác nhận các endpoint kiểm tra sức khỏe (`/api/auth/healthz`, `/api/classroom/healthz`, `/api/work/healthz`) cùng màn hình `/login` đạt **Smoke Test (`200 OK`)**.

---

## 6. Môi trường kiểm thử (Test Environment)

| Môi trường | Thành phần & Cấu hình xác thực | Mục đích sử dụng |
| --- | --- | --- |
| **Môi trường Unit Test** | Python 3.12 + `uv` + `pytest` + `coverage` (không cần Docker) | Chạy nhanh 119 Unit Test cô lập (gồm 6 file US2) trên máy cá nhân và CI. |
| **Môi trường Integration Test** | PostgreSQL 16 (`127.0.0.1:55432`, cấu hình `CORE_TEST_DB_PORT=55432`) + Redis 7 + `pytest-django` | Chạy 74 Integration Test trong tổng bộ `301` tests Core Service, kiểm chứng `transaction.atomic`, khóa bản ghi, ràng buộc DB và đo Branch Coverage 23 module US2. |
| **Môi trường API / E2E / Performance** | Docker Compose stack: Nginx tại `http://localhost:8080`, `core-service`, PostgreSQL 16, Redis 7.<br>Frontend Vite (`apps/web`) chạy tại `http://127.0.0.1:5174` (`VITE_ENABLE_MOCKS=false`, `VITE_API_PROXY_TARGET=http://localhost:8080`).<br>Máy thực thi: **Linux Fedora 44** (`Linux-7.3.6-200.fc44.x86_64`), **AMD Ryzen 5 4600H** (12 luồng CPU), **15,0 GB RAM**, Playwright Python + Chromium, **k6 v2.4.0**. | Chạy Postman/Newman (`102` requests), Playwright UI E2E (6 luồng POM) và đo tải k6 Load/Spike/Stress (chỉ bắn tải vào `http://localhost:8080`). |

---

## 7. Sản phẩm bàn giao, Phân công & Lịch trình

### 7.1. Danh sách sản phẩm bàn giao (Deliverables)

1. Hướng dẫn tổng hợp và lệnh chạy 5 loại kiểm thử cho cả US1 và US2 ([tests/README.md](README.md)).
2. Kế hoạch kiểm thử User Story 2 theo chuẩn IEEE 829 ([tests/test_plan_user_story_2.md](test_plan_user_story_2.md)).
3. Bảng Excel quản lý 72 ca kiểm thử, RTM (`34/34` AC), chỉ số thực thi và Defect Log ([tests/utask_user_story_2_test_cases.xlsx](utask_user_story_2_test_cases.xlsx)).
4. Bộ mã nguồn & báo cáo kiểm thử tự động trong repo:
   - **Unit + Integration Test (Core Service):** `apps/core-service/tests/unit/` và `apps/core-service/tests/integration/` kèm báo cáo HTML Coverage **`94,00%`** (local): `tests/reports/htmlcov_user_story_2/index.html`.
   - **API Test (Postman + Newman):** [tests/api/README.md](api/README.md) & báo cáo (local): `tests/reports/api/newman-us2-summary.html`.
   - **Automation UI / E2E (Playwright + POM):** [tests/e2e/README.md](e2e/README.md) & báo cáo (local): `tests/reports/e2e/user_story_2/us2-e2e-summary.html`.
   - **Performance Test (k6 Load, Spike, Stress):** [tests/performance/README.md](performance/README.md) & báo cáo (local): `tests/reports/performance/user_story_2/k6-summary.html`.

*(Lưu ý: Thư mục `tests/reports/` được loại trừ khỏi Git qua quy tắc `reports/` trong `.gitignore`, chỉ giữ tại local và tự động sinh lại khi chạy các script kiểm thử.)*

### 7.2. Bảng phân công thành viên *(Điền thông tin thực tế của nhóm)*

| STT | Họ và tên | MSSV | Vai trò chính | Hạng mục phụ trách |
| :---: | --- | --- | --- | --- |
| 1 | `<Điền họ tên>` | `<MSSV>` | Nhóm trưởng / Test Lead | Test Plan (`TP-UTASK-02`), RTM, Tổng hợp báo cáo & kiểm tra CI |
| 2 | `<Điền họ tên>` | `<MSSV>` | Test Designer / Unit Test | Thiết kế 72 Test Case (Hộp đen + CFG), viết 6 file Unit Test US2 |
| 3 | `<Điền họ tên>` | `<MSSV>` | Integration & Coverage | Viết 3 file Integration Test US2 (Postgres 16 thật), kéo Branch Coverage > 90% |
| 4 | `<Điền họ tên>` | `<MSSV>` | API & Security Tester | Xây bộ Postman/Newman US2 (`102` requests), săn & Re-test `BUG-US2-01` |
| 5 | `<Điền họ tên>` | `<MSSV>` | Auto UI & Performance | Viết E2E Playwright POM (`6` luồng US2) + đo tải k6 Load/Spike/Stress & sửa `BUG-US2-02` |

### 7.3. Lịch trình & Tiến độ thực hiện (Thực tế 5 bước)

| Giai đoạn | Nội dung công việc | Trạng thái & Kết quả xác thực |
| --- | --- | --- |
| **GĐ 1–2: Phân tích & Lập kế hoạch** | Chốt phạm vi 5 US (`G15-6..G15-10`), phân tích source code thực tế (`authentication`, `accounts`, `courses`, `tasks`, `projects`), soạn `test_plan_user_story_2.md` và khởi tạo `RTM` | **Hoàn thành** (`34/34` AC được ánh xạ `100%`) |
| **GĐ 3: Thiết kế Test Case & Truy vết `case_id`** | Thiết kế 72 ca kiểm thử (`TC_G15_06_001`..`TC_G15_10_014`), gắn `@pytest.mark.case_id(...)` đồng bộ xuyên suốt Unit, Integration, Postman và E2E | **Hoàn thành** (`72/72` TC trong [utask_user_story_2_test_cases.xlsx](utask_user_story_2_test_cases.xlsx)) |
| **GĐ 4: Xây dựng & Chạy Unit + Integration Coverage** | Chạy `119` Unit tests và `301` Core tests trên PostgreSQL 16 (`55432`); kiểm tra độ phủ nhánh trên 23 module lõi US2 | **Hoàn thành** (`301/301` Core tests pass; **`94,00%`** gộp Unit+IT trên 23 module US2) |
| **GĐ 5: Chạy API, E2E, Performance & Đóng Defect Log** | Chạy Newman (`102/102`, `458/458`, `p95=164,0 ms`), Playwright E2E (`6/6 passed`, `34,78s`, 6 PNG), k6 Load (`p95=69,09 ms`, `0%` err), Spike (`p95=1.113,59 ms`, `0%` err), Stress (`p95=500,39 ms`, `0%` err); Re-test & đóng `BUG-US2-01`, `BUG-US2-02` | **Hoàn thành** (`72/72` TC đã thực thi: **`72 Pass = 100,00%`**, `0 Failed`, `0 Open`) |
| **GĐ 6: Kiểm tra cổng CI & Bàn giao** | Kiểm tra `ruff`, AST Python 3.11, liên kết Markdown, audit `openpyxl` và GitNexus `detect-changes` | **Hoàn thành / Sẵn sàng bảo vệ** |
