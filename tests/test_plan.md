# Kế hoạch Kiểm thử Phần mềm (Test Plan) — Dự án UTask (`TP-UTASK`)

> **Tóm tắt trạng thái nghiệm thu:** Bộ tài liệu và mã kiểm thử bao phủ toàn bộ **11 User Story (`95` Acceptance Criteria)** của Nhóm 15 tại [user_story.md](user_story.md) và [utask_test_cases.xlsx](utask_test_cases.xlsx) (`16` sheet, **`183/183` ca kiểm thử chức năng `Pass` (`100%`)**, **`95/95` AC trong `RTM` `Pass` (`100%`)**, **`7/7` lỗi trong `Defect_Log` đã `Closed` (`0 Open`)**). Trên môi trường Docker + PostgreSQL 16: `core-service` **`499 passed`** (`206` unit ngoại tuyến), branch coverage **`93,53%`** trên toàn bộ **`36` module lõi** (**vượt ngưỡng bắt buộc `> 90%`**); `ai-service` **`480 passed, 11 skipped, 0 failed`** (`BUG-04` đã đóng); `apps/web` Vitest (`agent-chat`) **`51 passed`** (`BUG-07` đã đóng); Postman/Newman **`73/73`** (`313` assertions), **`102/102`** (`458` assertions), **`86/120` Core-only** (`371` assertions, `0` lỗi `5xx`); Playwright E2E full-stack **`6 passed`**, **`6 passed`**, **`14 passed, 0 skipped, 0 xfailed`** (`52.53s`); Grafana k6 đạt **`8/8` kịch bản (`100%`, `0,00%` lỗi)** trên cả 3 bộ.

---

## 1. Thông tin chung & Giới thiệu (Test Plan Identifier & Introduction)

- **Mã kế hoạch:** `TP-UTASK` (chuẩn rút gọn **IEEE 829**).
- **Đề tài:** *Kiểm thử UTask - Nền tảng quản lý dự án công nghệ thông tin áp dụng AI hỗ trợ phân chia task và quản lý tiến độ*.
- **Thông tin học phần:** Lớp `CQ.64.CNTT` · Khóa `K64` · **Nhóm 15** · GVHD: **ThS. Nguyễn Vũ Thái**.
- **Mục tiêu:** Đảm bảo chất lượng toàn diện cho hệ thống **UTask** (kiến trúc Modular Monolith `apps/core-service` gồm 3 miền Identity/Classroom/Work + dịch vụ AI `apps/ai-service` `UAssistant` + Frontend React/Vite `apps/web` đi qua Nginx Gateway) theo đủ **5 loại kiểm thử bắt buộc**: **Unit Test**, **Integration Test (IT)**, **API Test (Postman/Newman)**, **Automation UI / E2E (Playwright + POM)** và **Performance Test (Grafana k6)**, đồng thời giữ độ bao phủ nhánh (**Branch Coverage**) **`> 90%`** trên toàn bộ **36 module lõi**.
- **Tài liệu đầu vào (Test Basis):**
  - Đặc tả User Story & 95 AC: [user_story.md](user_story.md)
  - Kiến trúc, phân quyền & hợp đồng hệ thống: [architecture.md](../docs/system/architecture.md), [business-and-permissions.md](../docs/system/business-and-permissions.md), [ai-chat-v1.yaml](../contracts/api/ai-chat-v1.yaml)
  - Sổ quản lý Test Case, RTM & Defect Log: [utask_test_cases.xlsx](utask_test_cases.xlsx)

---

## 2. Đối tượng & Phạm vi kiểm thử (Test Items & Features Scope)

### 2.1. Trong phạm vi — 11 User Story nghiệp vụ (`95` AC)

| Mã US | Phụ trách | Số AC | Chức năng cốt lõi | Module nguồn trọng tâm (`apps/core-service/`) | Endpoint / Giao diện trọng tâm |
| :---: | --- | :---: | --- | --- | --- |
| **US1-01** | Đặng Ngọc Hiếu | 13 | Liên kết công việc với nhánh, commit, PR trên GitHub | `integrations/{serializers,services,views}/links.py` | `GET/POST/DELETE /api/work/tasks/{id}/github-links/`; `IssuePanel` (`RealGitLinks`) |
| **US1-02** | Đặng Ngọc Hiếu | 12 | AI (`UAssistant`) đề xuất kế hoạch công việc & áp dụng nguyên tử | `projects/{serializers,services,views}/ai_plans.py`, `apps/ai-service/` | `/api/ai/v1/chat/turns`, `POST /api/work/projects/{id}/chat-plans/apply/`; `UAssistant` |
| **US1-03** | Đặng Ngọc Hiếu | 11 | Trưởng nhóm (`LEADER`) tạo & phân công công việc, kiểm tra `due_date` | `tasks/{permissions.py,services/creation.py,serializers/tasks.py,views/tasks.py}` | `POST/GET /api/work/projects/{id}/tasks/`; `CreateIssueDialog` |
| **US1-04** | Đặng Ngọc Hiếu | 7 | Sinh viên tham gia nhóm đồ án bằng mã mời cùng lớp | `groups/{services,views}/members.py`, `courses/serializers/enrollments.py` | `POST /api/classroom/groups/join/`; `JoinGroupDialog` |
| **US2-01** | Nguyễn Thành Trí | 6 | Đăng nhập, xác định vai trò RBAC, xoay vòng JWT & đăng xuất | `accounts/permissions.py`, `authentication/{serializers/auth,services/*,views/*}.py` | `/api/auth/{login,me,token/refresh,logout,logout-all}`; `LoginPage` |
| **US2-02** | Nguyễn Thành Trí | 7 | Giảng viên tạo lớp học phần và cấp mã tham gia lớp | `courses/{permissions,serializers/classes,services/classes,views/classes}.py` | `GET/POST /api/classroom/classes/`, `.../join-code/`; `/teacher/courses` |
| **US2-03** | Nguyễn Thành Trí | 7 | Sinh viên tham gia lớp học phần bằng mã lớp & cô lập nội dung | `courses/{permissions,serializers/enrollments,services/enrollments,views/enrollments}.py` | `POST /api/classroom/classes/join/`; `/courses` (`JoinClassDialog`) |
| **US2-04** | Nguyễn Thành Trí | 7 | Thành viên cập nhật trạng thái Kanban, ghi lịch sử & cập nhật tiến độ | `tasks/{serializers/my_work,views/my_work,services/workflow,views/actions}.py`, `projects/{metrics,views/dashboard}.py` | `GET /api/work/me/tasks/`, `PATCH .../transition/`, `/activities/`, `/dashboard/`; `/my-work`, `/board`, `/info` |
| **US3-01** | Lê Công Tài | 5 | AI hỗ trợ phân rã công việc phức tạp thành subtask & tạo subtask thủ công | `tasks/{permissions,services/hierarchy,serializers/tasks,views/tasks}.py`, `projects/services/ai_plans.py` | `POST /api/work/tasks/{id}/subtasks/`, `chat-plans/apply/`; `UAssistant` |
| **US3-02** | Lê Công Tài | 8 | Đánh dấu & bỏ đánh dấu công việc gặp trở ngại kèm lý do | `tasks/{permissions,services/workflow,serializers/tasks,views/actions}.py` | `PATCH /api/work/tasks/{id}/{block,unblock}/`; `BlockIssueDialog`, badge đỏ |
| **US3-03** | Lê Công Tài | 12 | Trưởng nhóm kết nối, đổi & ngắt kho GitHub chính của dự án | `integrations/{serializers,services,views}/repositories.py`, `services/operations.py` | `GET/POST/DELETE /api/work/projects/{id}/github/repository/`, `/github/activity/`; `/code`, `/settings` |

> **Lưu ý quy tắc nghiệp vụ trọng yếu:**
> - **Tạo công việc (`US1-03`):** Chỉ **Trưởng nhóm (`LEADER`)** mới được tạo công việc chung (`403 LEADER_PERMISSION_REQUIRED` với `MEMBER`); bắt buộc có `title` và `due_date >= today`.
> - **Chuyển trạng thái Kanban (`US2-04`):** Trong [workflow.py](../apps/core-service/apps/tasks/services/workflow.py#L118-L128), thành viên (`MEMBER`) chuyển công việc sang cột khác không truyền vị trí liền kề sẽ tự nối cuối cột (`200 OK`), còn trưởng nhóm (`LEADER`) hoặc sắp xếp trong cùng cột đi qua `rank_for_position(...)` và trả `409 VERSION_CONFLICT` khi vị trí liền kề không hợp lệ.

### 2.2. Ngoài phạm vi (Out-of-Scope)

- Gửi email SMTP thật và tiêu thụ sự kiện Kafka `notification-service` ngoài môi trường kiểm thử cục bộ.
- Gọi GitHub App OAuth / REST API thật của `GitHub.com` và gọi LLM trả phí thật trong CI tự động (Unit/IT dùng adapter giả lập; E2E bộ 3 chỉ stub đúng 2 ranh giới ngoài LLM SSE và GitHub OAuth picker; Postman bộ 3 có nhóm opt-in riêng `06` và `07`).
- Lưu trữ Cloudflare R2 production và bộ hồi quy giao diện Web mở rộng (`T0–T5`) tại [apps/web/e2e/README.md](../apps/web/e2e/README.md).

---

## 3. Phân tích rủi ro sản phẩm (Product Risks)

| Mã | Mức | Mô tả rủi ro & Hậu quả nghiệp vụ | Biện pháp kiểm thử giảm thiểu |
| --- | :---: | --- | --- |
| **R1 — Leo thang đặc quyền & IDOR (OWASP A01)** | **Cao** | `MEMBER` tự tạo task, tự duyệt kế hoạch AI hoặc sắp xếp lại cùng cột; `STUDENT` vào route `/teacher`; `TEACHER` A xem/cấp mã lớp `TEACHER` B; người ngoài dự án xem/gắn link GitHub hay nhận biên nhận AI. | Ma trận `Role × Chức năng` (`401`, `403`, `404`) trên cả Unit, Integration (PostgreSQL 16), Newman API và Playwright E2E; cô lập `/internal/` tại Nginx. |
| **R2 — Phiên JWT & Replay Refresh Token (OWASP A07)** | **Cao** | Token còn hiệu lực sau đăng xuất hoặc kẻ tấn công dùng lại refresh token đã xoay vòng mà hệ thống không thu hồi toàn bộ họ phiên. | Kiểm thử hộp trắng `SessionService` (`logout_current`, `rotate_refresh`), xác minh `401 TOKEN_REVOKED`, `TOKEN_REPLAY_ATTACK_DETECTED` và `AuditLog`. |
| **R3 — Trùng lặp & Xung đột phiên bản** | **Cao** | Retry mạng làm tạo đúp lớp, ghi danh đúp, tạo đúp task/subtask, áp dụng đúp kế hoạch AI, hoặc kéo thả Kanban sai thứ tự ghi đè dữ liệu. | Kiểm thử `Idempotency-Key` (replay `200/201` vs payload conflict `400/422`), `UniqueConstraint`, `select_for_update` và `409 VERSION_CONFLICT` (`expected_version`). |
| **R4 — Sai lệch dữ liệu GitHub & Vòng đời kết nối** | **Cao** | Gắn PR/commit ngoài kho dự án, gỡ liên kết làm mất lịch sử hoặc đổi trạng thái task, đổi kho khi thao tác đang chờ (`PENDING`), hoặc lộ dữ liệu hoạt động kho. | Kiểm thử `require_connection`, `ingest_reference`, `unlink` (xóa mềm, giữ nguyên `Task.state`), `operations.py` / `repositories.py` và kiểm chứng Redis cache trên E2E full-stack. |
| **R5 — Vi phạm sĩ số, hạn mã mời & dữ liệu `due_date`/trạng thái** | **Trung bình** | Tham gia lớp hết hạn/đóng/khác lớp, vượt `group_max_size`, cho phép `due_date < today`, chặn task khi lý do rỗng/khoảng trắng hoặc đã `COMPLETED`/`CANCELLED`, sai `%` tiến độ khi reopen. | BVA + EP (`""`, `"   "`, biên `1/255/300/301`, `story_points`, `yesterday/today`, `group_max_size - 1 / max`) và State Transition khứ hồi `To Do -> Done -> In Progress`. |
| **R6 — Đầu ra AI, Prompt Injection & Hiệu năng tải** | **Trung bình** | Kế hoạch AI tự ghi vào backlog khi chưa duyệt, vòng lặp phụ thuộc task, vượt giới hạn 64k ký tự, nút UI leader lộ với member (`BUG-07`), XSS `<script>` trong mô tả/`blocked_reason`, hoặc nghẽn tải khi `http.batch`. | Kiểm thử hợp đồng `ai_chat_plan` (`digest` SHA-256), lọc vòng lặp phụ thuộc, kiểm soát nút `Áp dụng` theo vai trò (`BUG-07` đã đóng), XSS render an toàn trong DOM thật, và đo tải Grafana k6 qua Gateway. |

---

## 4. Chiến lược & Phương pháp tiếp cận (Test Approach)

### 4.1. Tháp kiểm thử & Vị trí mã nguồn theo Domain

Toàn bộ tệp kiểm thử được tổ chức thống nhất **theo miền nghiệp vụ**:

| Tầng kiểm thử | Công cụ & Lệnh thực thi chính | Vị trí mã nguồn chính |
| --- | --- | --- |
| **1. Unit Test (Không cần Docker)** | `uv run pytest -m unit` (`apps/core-service`), `uv run pytest` (`apps/ai-service`) | `apps/core-service/tests/unit/{accounts,authentication,courses,groups,integrations,projects,tasks}/` và `apps/ai-service/tests/` |
| **2. Integration Test (PostgreSQL 16 + Redis)** | `CORE_TEST_DB_PORT=55432 uv run coverage run --branch -m pytest -q` | `apps/core-service/tests/integration/{identity,classroom,work,cross_domain}/` và `apps/core-service/tests/contract/` |
| **3. API Test (Gateway `localhost:8080`)** | **Postman + Newman** — xem [tests/api/README.md](api/README.md) | 3 collection theo nhóm chức năng: [utask.postman_collection.json](api/utask.postman_collection.json) (`73` req), [utask_user_story_2.postman_collection.json](api/utask_user_story_2.postman_collection.json) (`102` req), [utask_user_story_3.postman_collection.json](api/utask_user_story_3.postman_collection.json) (`120` req) |
| **4. Automation UI / E2E Full-Stack** | **Playwright (Chromium) + POM** — xem [tests/e2e/README.md](e2e/README.md) | POM dùng chung tại [tests/e2e/pages/](e2e/pages/); 3 bộ E2E chạy Vite thật qua `localhost:8080` trên cổng `5174`, `5175`, `5176` (**0 stub** cho `/api/auth/`, `/api/classroom/`, `/api/work/`) |
| **5. Performance Test (`localhost:8080`)** | **Grafana k6** — xem [tests/performance/README.md](performance/README.md) | 3 bộ kịch bản k6 Load / Spike / Stress tại `tests/performance/` |

### 4.2. Kỹ thuật thiết kế ca kiểm thử (Black-box + White-box + Security & AI)

- **Kiểm thử Hộp đen:** EP & BVA (`blocked_reason`, `title` `0/1/255/300/301`, `due_date`, `story_points`, `assignee_ids` `20/21`, `COMMIT` `7–40` hex, `group_max_size`, biên `64.000/64.001` ký tự chat AI), Decision Table (`require_task_writer`, `require_connection`, `join_class`, phân quyền `SYSTEM_ADMIN/TEACHER/STUDENT/LEADER/MEMBER/OUTSIDER`), State Transition (`Task`, `TaskGitHubLink` `PENDING -> CONFIRMED -> UNLINKED`, `UserSession`, `Enrollment`, `StoredChatPlan`).
- **Kiểm thử Hộp trắng (CFG, Cyclomatic Complexity $V(G)$ & Branch Coverage):** Phủ nhánh trọng tâm đại diện cả 3 nhóm thành viên:
  1. `require_task_writer(...)` ([permissions.py](../apps/core-service/apps/tasks/permissions.py)) — `US1-03`, `US2-04`, `US3-01`, `US3-02`
  2. `require_connection(...)` ([links.py](../apps/core-service/apps/integrations/services/links.py)) — `US1-01`
  3. `_ordered_actions(...)` ([ai_plans.py](../apps/core-service/apps/projects/services/ai_plans.py)) — `US1-02`, `US3-01` (sắp xếp topo & phát hiện chu trình phụ thuộc)
  4. `SessionService.logout_current(...)` ([session_service.py](../apps/core-service/apps/authentication/services/session_service.py)) — `US2-01`
  5. `join_class(...)` ([enrollments.py](../apps/core-service/apps/courses/services/enrollments.py)) — `US2-03`
  6. `block_task(...)` & `transition_task(...)` / `rank_for_position(...)` ([workflow.py](../apps/core-service/apps/tasks/services/workflow.py)) — `US2-04`, `US3-02`
  7. `create_subtask(...)` & `reparent_task(...)` ([hierarchy.py](../apps/core-service/apps/tasks/services/hierarchy.py)) — `US3-01`
  8. `start_operation(...)` & `recover_operation(...)` ([operations.py](../apps/core-service/apps/integrations/services/operations.py)) — `US3-03`
- **Kiểm thử Bảo mật & Hệ thống có AI (4 chiến lược cho LLM phi tất định):** OWASP A01/A03/A07 (IDOR, XSS `<script>`, refresh replay revocation, cô lập `/internal/` ở Nginx) kết hợp: (1) cô lập sau interface + stub tất định (Unit/IT & ranh giới SSE ở E2E), (2) kiểm tra cấu trúc hợp đồng JSON/schema & SHA-256 `digest` `ai_chat_plan` thay vì câu chữ tự do, (3) chặn áp dụng sai quyền/lệch `source_versions`/chu trình phụ thuộc, và (4) ghi nhận ranh giới đánh giá mô hình thật (Golden dataset & Red Teaming `OWASP LLM01` Prompt Injection khi có API key nhà cung cấp ngoài CI).

---

## 5. Tiêu chí Đạt/Không đạt & Tạm dừng/Tiếp tục

### 5.1. Đối chiếu Tiêu chí nghiệm thu vs. Kết quả đo thực tế

| Tiêu chí Exit | Ngưỡng mục tiêu | Kết quả đo thực tế | Đánh giá |
| --- | --- | --- | --- |
| **Bao phủ RTM** | `100%` AC (`95/95`) có ca ánh xạ và kiểm chứng | **`95/95` AC (`100%`)** đều có `Test Case IDs` ánh xạ hai chiều và trạng thái **`Pass`** trong sheet `RTM` | **Đạt (`100%`)** |
| **Thực thi bộ Test Case** | Pass `>= 95%` trên toàn bộ bộ Test Case | **`183/183` TC chức năng `Pass` (`100%`)** — `0 Partial`, `0 Failed`, `0 NA` | **Đạt (`100%`)** |
| **Unit + IT Backend & Web** | `0` lỗi trên toàn bộ bộ kiểm thử | **Core Service:** **`499 passed`** (`217.84s`, gồm `206` Unit ngoại tuyến)<br>**AI Service:** **`480 passed, 11 skipped, 0 failed`** (`BUG-04` đã đóng)<br>**Web (`agent-chat` Vitest):** **`51 passed`**, `tsc --noEmit` `0` lỗi, ESLint `0` lỗi (`BUG-07` đã đóng) | **Đạt** |
| **Code Coverage (Branch)** | Bắt buộc **`> 90%`** trên toàn bộ **36 module lõi** | **Toàn bộ `36` module lõi:** **`93,53%`** (`3.039` stmts / `128` miss; `856` br / `110` partial; `33/36` module `>= 90%`, `21/36` module đạt `100%`; `3` module dưới `90%` gồm `enrollments.py` `83,12%`, `ai_plans.py` `85,98%`, `operations.py` `88,77%`) | **Đạt (`93,53% > 90%`)** |
| **API Automated (Newman)** | `0` lỗi assertion thực chạy, `0` lỗi `5xx` | **Bộ 1 (`US1-01..04, US3-02`):** **`73/73`** (`313/313` assertions, `10.3s`)<br>**Bộ 2 (`US2-01..04, US1-03`):** **`102/102`** (`458/458` assertions, `13.6s`)<br>**Bộ 3 (`US3-01..03` Core-only):** **`86/120`** (`371/371` assertions, `14.1s`, `0` lỗi `5xx`; `34` req có điều kiện bỏ qua theo cờ) | **Đạt** trên toàn bộ request khả thi |
| **E2E Full-Stack (Playwright)** | Toàn bộ luồng chính pass qua Gateway thật | **Bộ 1:** **`6 passed`** (`32.77s`)<br>**Bộ 2:** **`6 passed`** (`31.87s`)<br>**Bộ 3 full-stack:** **`14 passed, 0 skipped, 0 xfailed`** (`52.53s`, Vite `5176` → Gateway `8080`) | **Đạt** (`BUG-01`, `BUG-02`, `BUG-07` đều đã đóng) |
| **Performance (Grafana k6)** | Load `p95 < 500 ms` (`Err < 1%`), Spike `p95 < 1.500 ms` (`Err < 5%`), Stress `p95 < 2.000 ms` (`Err < 5%`) | **Bộ 1:** Load TB `p95 = 149,85 ms`, Spike `683,26 ms` (`0%` lỗi)<br>**Bộ 2:** Load TB `p95 = 94,54 ms`, Spike `1.068,89 ms`, Stress `516,28 ms` (`0%` lỗi)<br>**Bộ 3:** Load TB `p95 = 131,37 ms`, Spike `1.097,69 ms`, Stress `306,24 ms` (`0%` lỗi) | **Đạt (`8/8` kịch bản — `100%`)** |
| **Lỗi tồn đọng (`Defect_Log`)** | `0` lỗi Critical / High đang `Open` | **`0` lỗi đang `Open` ở mọi mức độ** (**`7/7 Closed`**: `BUG-01..BUG-07`) | **Đạt** |

#### Chi tiết kết quả Hiệu năng Grafana k6

Cấu hình máy đo thống nhất: **Intel Core i5-13420H (12 luồng), 15,7 GB RAM, Windows 11 64-bit (Docker Desktop WSL2), `k6 v2.2.0`**, bật tạm `CORE_THROTTLE_RATE_OVERRIDE=100000/min` qua biến shell (không sửa `.env`, đã khôi phục về mặc định `""` ngay sau khi đo). Báo cáo HTML lưu cục bộ trong `tests/reports/performance/{,user_story_2/,user_story_3/}k6-summary.html`:

| Mã ca | Phạm vi US | Kịch bản | Tổng Request | Throughput (`req/s`) | Trung vị `med` | `p95` thực đo | Ngưỡng SLA | `Error %` | Kết quả |
| :---: | --- | --- | ---: | ---: | ---: | ---: | --- | ---: | :---: |
| `TC_PERF_001` | `US1-01..04, US3-02` | Load 20 VU × 40s (TB 3 lần) | `5.273` / lần | `131,18` | `49,10 ms` | **`149,85 ms`** *(132,50 / 152,52 / 164,53)* | `p95 < 500 ms`, `Err < 1%` | `0,00%` | **Đạt** |
| `TC_PERF_002` | `US1-01..04, US3-02` | Spike 5 → 60 → 5 VU | `6.894` | `171,80` | `267,33 ms` | **`683,26 ms`** | `p95 < 1.500 ms`, `Err < 5%` | `0,00%` | **Đạt** |
| `TC_PERF_003` | `US2-01..04, US1-03` | Load 20 VU × 40s (TB 3 lần) | `8.341` / lần | `205,99` | `35,07 ms` | **`94,54 ms`** *(110,04 / 87,08 / 86,51)* | `p95 < 500 ms`, `Err < 1%` | `0,00%` | **Đạt** |
| `TC_PERF_004` | `US2-01..04, US1-03` | Spike 5 → 60 → 5 VU | `9.660` | `239,72` | `488,70 ms` | **`1.068,89 ms`** | `p95 < 1.500 ms`, `Err < 5%` | `0,00%` | **Đạt** |
| `TC_PERF_005` | `US2-01..04, US1-03` | Stress 15 → 35 → 70 → 0 VU | `10.460` | `208,67` | `100,32 ms` | **`516,28 ms`** | `p95 < 2.000 ms`, `Err < 5%` | `0,00%` | **Đạt** |
| `TC_PERF_006` | `US3-01..03, US1-01..02` | Load 20 VU × 40s (TB 3 lần) | `7.059` / lần | `174,59` | `39,40 ms` | **`131,37 ms`** *(125,57 / 140,12 / 128,43)* | `p95 < 500 ms`, `Err < 1%` | `0,00%` | **Đạt** |
| `TC_PERF_007` | `US3-01..03, US1-01..02` | Spike 5 → 60 → 5 VU | `8.802` | `219,55` | `445,99 ms` | **`1.097,69 ms`** | `p95 < 1.500 ms`, `Err < 5%` | `0,00%` | **Đạt** |
| `TC_PERF_008` | `US3-01..03, US1-01..02` | Stress 15 → 35 → 70 → 0 VU | `10.589` | `210,43` | `94,52 ms` | **`306,24 ms`** | `p95 < 2.000 ms`, `Err < 5%` | `0,00%` | **Đạt** |

> **Cải thiện độ lặp lại dữ liệu đo ở bộ 3 (`TC_PERF_006..008`):** Runner [run_user_story_3_performance_tests.sh](performance/user_story_3/run_user_story_3_performance_tests.sh) đã được chuẩn hóa để khởi tạo lại tập dữ liệu cô lập (`seed_us3_fixtures`) trước mỗi lượt Load, Spike và Stress nhằm loại bỏ hiện tượng tích tụ subtask giữa các lượt đo liên tiếp (giúp `p95` Spike giảm từ `1.934,52 ms` xuống **`1.097,69 ms`**, Stress giảm từ `507,25 ms` xuống **`306,24 ms`** với `0,00%` lỗi).

### 5.2. Tiêu chí tạm dừng & tiếp tục (Suspension & Resumption Criteria)

- **Tạm dừng:** Dừng kiểm thử API/E2E/k6 ngay nếu container Docker (`postgres`, `redis`, `core-service`, `ai-service`, `nginx`) sập, `ai_chat_plan` seed lệch `digest`, hoặc tỷ lệ lỗi hạ tầng/rate-limit `429` vượt quá `30%`.
- **Tiếp tục:** Khởi động lại Compose, kiểm tra `/api/{auth,classroom,work}/healthz` trả `{"status":"ok"}`, nạp lại dữ liệu seed cô lập rồi chạy lại từng bộ suite tuần tự.

---

## 6. Môi trường kiểm thử (Test Environment)

- **Unit & Integration:** Windows 11 64-bit, Python 3.11.9 (`pytest 7.4.3`, Playwright, `openpyxl`) + `apps/core-service/.venv` & `apps/ai-service/.venv` (`uv`), PostgreSQL 16 tại `127.0.0.1:55432` (`CORE_TEST_DB_PORT=55432`), Redis 7.
- **API & E2E Full-Stack:** Docker Compose root (cùng profile `ai-service`) chạy `utask-nginx-1` (`localhost:8080`), `utask-core-service-1`, `utask-ai-service-1`, `utask-postgres-1`, `utask-redis-1`, kết hợp Frontend Vite (`apps/web`, `VITE_ENABLE_MOCKS=false`, `VITE_API_PROXY_TARGET=http://localhost:8080`) trên các cổng `5174`, `5175`, `5176`.
- **CI GitHub Actions ([system-verification.yml](../.github/workflows/system-verification.yml)):** Chạy trên `ubuntu-latest` với `test-tooling-lint` (AST Python 3.11, Ruff, liên kết Markdown, cổng truy vết đủ **11 mã US** `US1_01..US3_03`), `core-coverage` (cổng cứng **`>= 90%`** cho toàn bộ **36 module lõi**), `ai-deterministic-suite` và `gateway-api-and-e2e` (chạy tuần tự 3 bộ Newman + 3 bộ Playwright E2E BTL + bộ hồi quy giao diện Web `apps/web/e2e`).

---

## 7. Sản phẩm bàn giao, Phân công thành viên & Tiến độ

### 7.1. Danh sách sản phẩm bàn giao (Deliverables)

1. Đặc tả 11 User Story & 95 AC: [user_story.md](user_story.md).
2. Kế hoạch kiểm thử theo chuẩn IEEE 829 (`TP-UTASK`): [test_plan.md](test_plan.md).
3. Hướng dẫn chạy toàn bộ bộ kiểm thử từ máy sạch: [README.md](README.md).
4. Sổ Excel quản lý kiểm thử 16 sheet (`Summary`, `RTM` `95/95` Pass, 11 sheet TC `183/183` Pass, `TC_Performance` `8/8` Pass, `Coverage_36_Modules`, `Defect_Log` `7/7` Closed): [utask_test_cases.xlsx](utask_test_cases.xlsx).
5. Báo cáo HTML/JUnit/Coverage sinh cục bộ trong `tests/reports/` *(loại trừ khỏi Git theo `.gitignore`)*:
   - Coverage 36 module: `tests/reports/htmlcov_unified/index.html` (`tests/reports/coverage_36.json`)
   - API Newman: `tests/reports/api/newman-summary.html`, `newman-us2-summary.html`, `newman-us3-summary.html`
   - Playwright E2E: `tests/reports/e2e/e2e-summary.html`, `user_story_2/us2-e2e-summary.html`, `user_story_3/us3-e2e-summary.html`
   - Hiệu năng k6: `tests/reports/performance/k6-summary.html`, `user_story_2/k6-summary.html`, `user_story_3/k6-summary.html`

### 7.2. Phân công thành viên — Nhóm 15 (`CQ.64.CNTT` · `K64`)

| STT | MSSV | Họ và tên | Nhóm mã | Phạm vi phụ trách & Đóng góp chính |
| :---: | --- | --- | :---: | --- |
| 1 | `6451071024` | **Đặng Ngọc Hiếu** | `US1` | Nhóm trưởng · Phụ trách `US1-01..US1-04` (`4` US / `43` AC / `81` TC): Liên kết GitHub, AI đề xuất backlog, Tạo & phân công công việc, Tham gia nhóm đồ án; thiết lập nền tảng CI/CD GitHub Actions, Newman & k6. |
| 2 | `6451071079` | **Nguyễn Thành Trí** | `US2` | Phụ trách `US2-01..US2-04` (`4` US / `27` AC / `57` TC): Đăng nhập/RBAC/JWT, Tạo lớp học & cấp mã, Tham gia lớp học, Cập nhật trạng thái Kanban & tiến độ; phân tích CFG hộp trắng và kịch bản k6 Stress/Spike. |
| 3 | `6451071067` | **Lê Công Tài** | `US3` | Phụ trách `US3-01..US3-03` (`3` US / `25` AC / `45` TC): AI phân rã subtask, Đánh dấu công việc gặp trở ngại, Kết nối kho GitHub chính; xây dựng Unit/IT vòng đời kết nối & bộ Playwright E2E full-stack. |

### 7.3. Tiến độ thực hiện theo STLC

| Giai đoạn STLC | Nội dung chính | Trạng thái |
| --- | --- | --- |
| **GĐ 1–2: Phân tích yêu cầu & Lập kế hoạch** | Chốt 11 User Story (`95` AC), khởi tạo RTM, phân tích rủi ro & thiết lập `TP-UTASK` chuẩn IEEE 829 | **Hoàn thành** |
| **GĐ 3–4: Thiết kế Test Case & Môi trường** | Thiết kế `183` TC chức năng + `8` kịch bản k6 (hộp đen EP/BVA/Decision Table/State Transition + hộp trắng CFG), cấu hình Docker Compose + PostgreSQL 16 + Playwright POM | **Hoàn thành** |
| **GĐ 5: Thực thi & Tự động hóa CI/CD** | Thực thi đủ 5 tầng (Core `499 passed`, Coverage 36 module **`93,53% > 90%`**, AI `480 passed, 0 failed`, Web `51 passed`, 3 bộ Newman, 3 bộ E2E full-stack `0 skipped/xfailed`, `8/8` kịch bản k6 đạt SLA), đóng đủ **`7/7` defect (`0 Open`)** và đặt cổng CI `>= 90%` | **Hoàn thành cục bộ** (chờ đẩy PR xác minh CI GitHub Actions) |
| **GĐ 6: Đóng chu trình & Bảo vệ BTL** | Xuất báo cáo tổng kết PDF (6 chương), slide trình bày $\le 12$ trang kèm Demo Plan và bảo vệ vấn đáp | **Bước tiếp theo** |
