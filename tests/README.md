# Bộ Kiểm thử BTL — Dự án UTask (Nhóm 15 · `11` User Story)

Thư mục này quản lý đặc tả yêu cầu, kế hoạch kiểm thử, ma trận truy vết (`RTM`), sổ ca kiểm thử và các bộ kịch bản tự động phục vụ **Bài tập lớn Kiểm thử phần mềm** cho dự án **UTask** (Lớp **CQ.64.CNTT** · Khóa **K64** · GVHD: **ThS. Nguyễn Vũ Thái**).

## Tài liệu quản lý chính

- [user_story.md](user_story.md): Đặc tả **11 User Story / 95 AC** cùng bảng phân công 3 thành viên Nhóm 15 (`US1-01..04` Đặng Ngọc Hiếu, `US2-01..04` Nguyễn Thành Trí, `US3-01..03` Lê Công Tài).
- [test_plan.md](test_plan.md): Kế hoạch kiểm thử tổng hợp theo chuẩn IEEE 829 (`TP-UTASK`).
- [utask_test_cases.xlsx](utask_test_cases.xlsx): Sổ Excel quản lý kiểm thử **16 sheet** (`Summary`, `RTM` `95/95` AC `Pass`, **11 sheet TC** `183/183` ca chức năng `Pass` đánh số liên tục, `TC_Performance` `8/8` kịch bản k6 `Pass`, `Coverage_36_Modules` `93,53%` và `Defect_Log` `7/7 Closed`).

---

## Cấu trúc mã nguồn kiểm thử theo Domain

Toàn bộ các bài kiểm thử đơn vị và tích hợp được sắp xếp thống nhất theo miền nghiệp vụ trong `apps/core-service/tests/` và `apps/ai-service/tests/`:

- **Core Service Unit Tests** (`apps/core-service/tests/unit/`): `accounts/`, `authentication/`, `courses/`, `groups/`, `integrations/` (gồm [test_repository_connection_rules.py](../apps/core-service/tests/unit/integrations/test_repository_connection_rules.py), [test_repository_operations_recovery.py](../apps/core-service/tests/unit/integrations/test_repository_operations_recovery.py)), `projects/` (gồm [test_ai_backlog_plan_input.py](../apps/core-service/tests/unit/projects/test_ai_backlog_plan_input.py), [test_ai_plan_dependencies.py](../apps/core-service/tests/unit/projects/test_ai_plan_dependencies.py)), `tasks/` (gồm [test_ai_subtask_decomposition.py](../apps/core-service/tests/unit/tasks/test_ai_subtask_decomposition.py), [test_task_status_transition_and_progress.py](../apps/core-service/tests/unit/tasks/test_task_status_transition_and_progress.py))...
- **Core Service Integration Tests** (`apps/core-service/tests/integration/`): `identity/`, `classroom/`, `work/` (gồm `conftest.py`, `test_work_user_stories.py`, `test_ai_backlog_application_flow.py`, `test_github_link_flow.py`, `test_repository_connection_flow.py`, `test_subtask_decomposition_flow.py`, `test_task_blocked_flow.py`, `test_task_creation_and_status_progress.py`) và `cross_domain/`.
- **AI Service Deterministic Tests** (`apps/ai-service/tests/`): gồm [test_chat_plan_action_bounds.py](../apps/ai-service/tests/test_chat_plan_action_bounds.py) cùng toàn bộ suite `UAssistant`.
- **Postman / Newman API (`tests/api/`):** [api/README.md](api/README.md) — `3` collection chạy qua Gateway `:8080` (`73` req, `102` req, `120` req với `86` req chạy mặc định Core-only).
- **Playwright UI / E2E Full-Stack (`tests/e2e/`):** [e2e/README.md](e2e/README.md) & [e2e/user_story_3/README.md](e2e/user_story_3/README.md) — dùng chung Page Object tại `tests/e2e/pages/` (gồm [project_workspace_page.py](e2e/pages/project_workspace_page.py)); 3 bộ E2E chạy Vite thật qua `localhost:8080` (`5174`, `5175`, `5176`).
- **Grafana k6 Performance (`tests/performance/`):** [performance/README.md](performance/README.md) — 3 bộ kịch bản Load, Spike & Stress Test.

---

## Yêu cầu môi trường trên máy sạch

| Thành phần                         | Mục đích                                                                                  | Điều kiện cần                                                                        |
| ---------------------------------- | ----------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------ |
| **Python 3.11+ & `uv`**            | Chạy Unit / Integration Test, `openpyxl`, Playwright E2E và đo Coverage                   | `uv sync --locked` trong `apps/core-service` & `apps/ai-service`; `openpyxl`         |
| **Docker Desktop + Compose**       | PostgreSQL 16 (cổng `55432` cho test DB) & stack UTask + `ai-service` (`localhost:8080`)  | Bật đủ container khi chạy Integration Test, Newman API, Playwright E2E, k6           |
| **Node.js 22 + `pnpm` + `newman`** | Chạy Vite `apps/web` cho E2E (`5174..5176`) và Postman CLI (`npm install -g newman`)     | Cần cho API Test & UI E2E                                                            |
| **Playwright Chromium**            | Chạy trình duyệt thật cho cả 3 bộ E2E (`tests/e2e/requirements.txt`)                      | `pip install -r tests/e2e/requirements.txt && python -m playwright install chromium` |
| **Grafana k6 (`k6`)**              | Chạy Load, Spike & Stress Test (`tests/performance/`)                                     | Cài `k6` binary (`C:\Program Files\k6\k6.exe` hoặc trong `PATH`)                     |

---

## Lệnh chạy nhanh cho các tầng kiểm thử

> [!NOTE]
> Thư mục `tests/reports/` được cấu hình loại trừ khỏi Git qua quy tắc `reports/` trong `.gitignore` (chỉ giữ tại local hoặc tải từ artifact GitHub Actions). Các lệnh dưới đây sẽ tự tạo lại báo cáo HTML, JSON và ảnh chụp trên máy bạn.

### 1. Unit Test (Core Service — không cần Docker)

```powershell
cd apps/core-service
uv run pytest -m unit -q
```

### 2. Integration Test + Đo Branch Coverage (cần Docker Postgres `55432`)

Đặt `CORE_TEST_DB_PORT=55432` (cùng `CORE_TEST_DB_USER` / `CORE_TEST_DB_PASSWORD` nếu `.env` khác mặc định), chạy toàn bộ bộ test `core-service` (`499 passed`) kèm branch coverage trên **36 module lõi** (**`93,53% > 90%`**):

```powershell
cd apps/core-service
$env:CORE_TEST_DB_PORT = "55432"
uv run coverage run --branch -m pytest -q
$Unified36 = "apps/accounts/permissions.py,apps/authentication/serializers/auth.py,apps/authentication/services/password_authentication.py,apps/authentication/services/session_service.py,apps/authentication/views/auth.py,apps/authentication/views/devices.py,apps/courses/permissions.py,apps/courses/serializers/classes.py,apps/courses/serializers/enrollments.py,apps/courses/services/classes.py,apps/courses/services/enrollments.py,apps/courses/views/classes.py,apps/courses/views/enrollments.py,apps/groups/services/members.py,apps/groups/views/members.py,apps/integrations/serializers/links.py,apps/integrations/serializers/repositories.py,apps/integrations/services/links.py,apps/integrations/services/operations.py,apps/integrations/services/repositories.py,apps/integrations/views/links.py,apps/integrations/views/repositories.py,apps/projects/metrics.py,apps/projects/serializers/ai_plans.py,apps/projects/services/ai_plans.py,apps/projects/views/ai_plans.py,apps/projects/views/dashboard.py,apps/tasks/permissions.py,apps/tasks/serializers/my_work.py,apps/tasks/serializers/tasks.py,apps/tasks/services/creation.py,apps/tasks/services/hierarchy.py,apps/tasks/services/workflow.py,apps/tasks/views/actions.py,apps/tasks/views/my_work.py,apps/tasks/views/tasks.py"
uv run coverage report --fail-under=90 --include="$Unified36"
uv run coverage html -d ..\..\tests\reports\htmlcov_unified --include="$Unified36"
```

### 3. AI Chat Service Tests (`UAssistant`)

```powershell
cd apps/ai-service
uv run pytest -q
```

*(Chạy đạt `480 passed, 11 skipped, 0 failed` trên cả Windows và Linux CI sau khi đóng `BUG-04`.)*

### 4. API Test (Postman + Newman qua Nginx Gateway `localhost:8080`)

Chi tiết: [api/README.md](api/README.md). Chạy lần lượt 3 bộ:

```powershell
# Bộ 1: US1-01..US1-04 & US3-02 (73 requests, 313 assertions)
powershell -ExecutionPolicy Bypass -File tests/api/run_api_tests.ps1
```

```bash
# Bộ 2: US2-01..US2-04 & US1-03 (102 requests, 458 assertions)
bash tests/api/run_user_story_2_api_tests.sh
# Bộ 3: US3-01..US3-03 Core-only (86/120 requests executed, 371 assertions, 0 lỗi 5xx)
bash tests/api/run_user_story_3_api_tests.sh
```

*(Trên Windows Git Bash nếu `python3` trỏ tới Microsoft Store stub, truyền `US2_PYTHON=python` và `US3_PYTHON=python`.)*

### 5. Automation UI / E2E Full-Stack (Playwright Chromium + POM)

Chi tiết: [e2e/README.md](e2e/README.md) và [e2e/user_story_3/README.md](e2e/user_story_3/README.md):

```powershell
# Bộ 1 (Vite 5174 -> Gateway 8080)
powershell -ExecutionPolicy Bypass -File tests/e2e/run_e2e_tests.ps1
```

```bash
# Bộ 2 (Vite 5175) & Bộ 3 full-stack (Vite 5176; cần profile ai-service đang chạy)
bash tests/e2e/user_story_2/run_user_story_2_e2e_tests.sh
bash tests/e2e/user_story_3/run_user_story_3_e2e_tests.sh
```

### 6. Performance Test (k6 — CHỈ chạy `http://localhost:8080`)

Chi tiết: [performance/README.md](performance/README.md):

```powershell
powershell -ExecutionPolicy Bypass -File tests/performance/run_performance_tests.ps1
```

```bash
bash tests/performance/user_story_2/run_user_story_2_performance_tests.sh --stress
bash tests/performance/user_story_3/run_user_story_3_performance_tests.sh --stress
```

---

## Tự động hóa trên GitHub Actions CI

- Workflow [.github/workflows/system-verification.yml](../.github/workflows/system-verification.yml) (`System verification`) chạy trên Pull Request vào `dev`/`main` hoặc thủ công qua `workflow_dispatch` (`run_e2e`, `run_performance_smoke`), tách biệt với `ci.yml`.
- **`test-tooling-lint`:** Kiểm tra cú pháp Python 3.11 AST, lint/format Ruff, liên kết Markdown (cấm link gãy và link tới `reports/`), và cổng truy vết đủ **11 mã US** (`US1_01..US1_04`, `US2_01..US2_04`, `US3_01..US3_03`) xuyên suốt Core/AI, 3 Postman collection và 3 bộ Playwright E2E (đồng thời chặn mọi mã cũ sót lại).
- **`core-coverage`:** Thực thi cổng cứng **`>= 90%`** cho toàn bộ **`36` module lõi**, xuất artifact `core-coverage-report`.
- **`ai-deterministic-suite`:** Chạy `uv run pytest` của `apps/ai-service` trên Ubuntu Linux + PostgreSQL 16.
- **`gateway-api-and-e2e`:** Khởi chạy Compose (`postgres`, `redis`, `core-service`, `nginx`, `ai-service`), chạy tuần tự **3 bộ Newman** (`api-verification-report`, `api-us2-verification-report`, `api-us3-verification-report`), **3 bộ Playwright E2E BTL** (`e2e-verification-report`, `e2e-us2-verification-report`, `e2e-us3-verification-report`), cùng bộ hồi quy giao diện Web sản phẩm (`T0–T5`) tách riêng tại [apps/web/e2e/README.md](../apps/web/e2e/README.md) (`web-e2e-regression-report`).
