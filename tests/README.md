# Bộ Kiểm thử BTL — Dự án UTask (5 User Story: US-01 .. US-05)

Thư mục này quản lý kế hoạch kiểm thử, ma trận truy vết (`RTM`), ca kiểm thử, báo cáo và các bộ kịch bản tự động phục vụ **Bài tập lớn Kiểm thử phần mềm** trên dự án **UTask**.

## Tài liệu quản lý chính

- [test_plan.md](test_plan.md): Kế hoạch kiểm thử rút gọn theo IEEE 829 (`TP-UTASK-01`).
- [utask_test_cases.xlsx](utask_test_cases.xlsx): Bảng `Summary`, `RTM` (`44/44` AC), **70 Test Cases** (`US-01`..`US-05`) và `Defect_Log` (`BUG-01..BUG-04`).
- [user_story.md](user_story.md): Đặc tả gốc 5 User Story và 44 Acceptance Criteria.

## Bộ kiểm thử mở rộng cho `user_story_3.md`

Bộ tài liệu và kịch bản độc lập cho 5 User Story trong [user_story_3.md](user_story_3.md) (41 tiêu chí chấp nhận, **79 Test Case** mã `TC_US3_0X_NNN` và `TC_US3_PERF_NNN`), tách riêng khỏi cổng CI của `US-01..US-05`:

- [user_story_3_test_cases.xlsx](user_story_3_test_cases.xlsx): `Summary`, `RTM`, 5 sheet ca kiểm thử theo User Story, `TC_US3_Performance`, `Coverage_Targets` và `Defect_Log`.
- Unit core-service: `apps/core-service/tests/unit/user_story_3/` — `cd apps/core-service && uv run pytest tests/unit/user_story_3 -q` (49 passed).
- Unit ai-service: `apps/ai-service/tests/user_story_3/` — `cd apps/ai-service && uv run pytest tests/user_story_3 -q` (9 passed).
- Integration (cần PostgreSQL test): `apps/core-service/tests/integration/user_story_3/` — `cd apps/core-service && uv run pytest tests/integration/user_story_3 -q` (81 passed).
- API (Newman qua gateway): `bash tests/api/run_user_story_3_api_tests.sh` — xem [api/README.md](api/README.md) (95 request, 217 assertion, 0 lỗi).
- UI automation (Playwright, cổng Vite `5176`): `bash tests/e2e/user_story_3/run_user_story_3_e2e_tests.sh` — xem [e2e/user_story_3/README.md](e2e/user_story_3/README.md) (13 passed, 1 skipped, 1 xfailed).
- Hiệu năng (k6, cần `CORE_THROTTLE_RATE_OVERRIDE` đủ lớn): `bash tests/performance/user_story_3/run_user_story_3_performance_tests.sh --quick --stress` — xem [performance/README.md](performance/README.md) (Load p95 71.69 ms, Spike p95 1.27 s, Stress p95 355.95 ms, 0% lỗi).

---

## Yêu cầu môi trường trên máy sạch

| Thành phần                         | Mục đích                                                                                  | Điều kiện cần                                                                        |
| ---------------------------------- | ----------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------ |
| **Python 3.12 + `uv`**             | Chạy Unit / Integration Test & đo Coverage trong `apps/core-service` và `apps/ai-service` | Cài sẵn trong repo qua `uv sync --locked`                                            |
| **Docker Desktop + Compose**       | PostgreSQL 16 (cổng `55432` cho test DB) & stack UTask (`localhost:8080`)                 | Cần khi chạy Integration Test, API Newman, Playwright E2E, k6                        |
| **Node.js 22 + `pnpm` + `newman`** | Chạy Vite `apps/web` cho E2E (`127.0.0.1:5174`) và Postman CLI (`npm install -g newman`)  | Cần cho API Test & UI E2E                                                            |
| **Python + Playwright**            | Chạy trình duyệt Chromium thật cho E2E (`tests/e2e/requirements.txt`)                     | `pip install -r tests/e2e/requirements.txt && python -m playwright install chromium` |
| **Grafana k6 (`k6`)**              | Chạy Load Test & Spike Test (`tests/performance/`)                                        | Cài `k6` binary (`C:\Program Files\k6\k6.exe` hoặc trong `PATH`)                     |

---

## Lệnh chạy nhanh cho cả 5 loại kiểm thử

> [!NOTE]
> Thư mục `tests/reports/` được cấu hình loại trừ khỏi Git qua quy tắc `reports/` trong `.gitignore` (chỉ lưu minh chứng tại local và trong gói nộp bài). Các lệnh dưới đây sẽ tự động tạo mới lại toàn bộ file HTML và ảnh minh chứng trên máy bạn.

### 1. Unit Test (Core Service — không cần Docker)

```powershell
cd apps/core-service
uv run pytest -m unit -v
```

### 2. Integration Test + Đo Code Coverage > 90% (cần Docker Postgres `55432`)

Đặt `CORE_TEST_DB_PORT=55432` theo cấu hình `infra/compose/infra.yml` (nếu tài khoản Postgres trong `.env` khác mặc định `postgres`, đặt thêm `CORE_TEST_DB_USER` / `CORE_TEST_DB_PASSWORD` tương ứng), chạy toàn bộ bộ test `core-service` kèm branch coverage và xuất HTML báo cáo cho 15 module lõi thuộc phạm vi 5 US:

```powershell
cd apps/core-service
$env:CORE_TEST_DB_PORT = "55432"
uv run coverage run --branch -m pytest -q
uv run coverage report --include="apps/integrations/services/links.py,apps/integrations/serializers/links.py,apps/integrations/views/links.py,apps/projects/services/ai_plans.py,apps/projects/serializers/ai_plans.py,apps/projects/views/ai_plans.py,apps/tasks/services/workflow.py,apps/tasks/permissions.py,apps/tasks/serializers/tasks.py,apps/tasks/views/actions.py,apps/tasks/services/creation.py,apps/tasks/views/tasks.py,apps/groups/services/members.py,apps/groups/views/members.py,apps/courses/serializers/enrollments.py"
uv run coverage html -d ..\..\tests\reports\htmlcov --include="apps/integrations/services/links.py,apps/integrations/serializers/links.py,apps/integrations/views/links.py,apps/projects/services/ai_plans.py,apps/projects/serializers/ai_plans.py,apps/projects/views/ai_plans.py,apps/tasks/services/workflow.py,apps/tasks/permissions.py,apps/tasks/serializers/tasks.py,apps/tasks/views/actions.py,apps/tasks/services/creation.py,apps/tasks/views/tasks.py,apps/groups/services/members.py,apps/groups/views/members.py,apps/courses/serializers/enrollments.py"
```

Báo cáo độ phủ HTML xuất tại local: `tests/reports/htmlcov/index.html`.

### 3. AI Chat Service Tests (`UAssistant` — không cần LLM API key)

```powershell
cd apps/ai-service
uv run pytest -v
```

### 4. API Test (Postman + Newman qua Nginx Gateway `localhost:8080`)

Chi tiết: [api/README.md](api/README.md) | Báo cáo HTML (local): `tests/reports/api/newman-summary.html`

```powershell
powershell -ExecutionPolicy Bypass -File tests/api/run_api_tests.ps1
```

### 5. Automation UI / E2E (Playwright Chromium + Page Object Model)

Chi tiết: [e2e/README.md](e2e/README.md) | Báo cáo HTML (local): `tests/reports/e2e/e2e-summary.html`

```powershell
powershell -ExecutionPolicy Bypass -File tests/e2e/run_e2e_tests.ps1
# Hoặc mở trình duyệt thật để trình diễn khi bảo vệ:
powershell -ExecutionPolicy Bypass -File tests/e2e/run_e2e_tests.ps1 -Headed
```

### 6. Performance Test (k6 Load + Spike — CHỈ chạy `http://localhost:8080`)

Chi tiết: [performance/README.md](performance/README.md) | Báo cáo HTML (local): `tests/reports/performance/k6-summary.html`

```powershell
powershell -ExecutionPolicy Bypass -File tests/performance/run_performance_tests.ps1
```

---

## Tự động hóa trên GitHub Actions CI

- Workflow [.github/workflows/system-verification.yml](../.github/workflows/system-verification.yml) (`System verification`) chạy độc lập với `ci.yml` trên Pull Request vào `dev`/`main` hoặc thủ công qua `workflow_dispatch` (`run_e2e`, `run_performance_smoke`).
- Thực thi tự động `test-tooling-lint`, `core-coverage` (ép ngưỡng branch coverage `>= 90%` trên 15 module lõi và xuất artifact `core-coverage-report`), `ai-deterministic-suite`, cùng `gateway-api-and-e2e` (Postman/Newman + Playwright headless trên Compose 5 container) và xuất các artifact báo cáo HTML đã loại bỏ token/mật khẩu. _(Trạng thái trên GitHub Actions hiện **Chưa xác minh** cho tới khi push nhánh và chạy thử workflow.)_

---

## Bộ kiểm thử mở rộng — User Story 2 (`G15-6` .. `G15-10`)

Bộ tài liệu và kịch bản kiểm thử bổ sung cho 5 User Story (`34` Acceptance Criteria, `72` Test Cases) được quản lý tách biệt khỏi cấu hình CI mặc định của `US-01..US-05`:

- [test_plan_user_story_2.md](test_plan_user_story_2.md): Kế hoạch kiểm thử IEEE 829 (`TP-UTASK-02`).
- [utask_user_story_2_test_cases.xlsx](utask_user_story_2_test_cases.xlsx): Bảng `Summary`, `RTM` (`34/34` AC), **72 Test Cases** (`TC_G15_06_001`..`TC_G15_10_014`) và `Defect_Log` (`BUG-US2-01`, `BUG-US2-02` đều `Closed`).
- [user_story_2.md](user_story_2.md): Đặc tả gốc 5 User Story `G15-6..G15-10` và 34 Acceptance Criteria.

### Lệnh chạy nhanh cho cả 5 loại kiểm thử (Linux / Bash)

1. **Unit Test US2 (Core Service — không cần Docker):**

```bash
cd apps/core-service
uv run pytest -m unit \
  tests/unit/authentication/test_login_rbac_and_logout.py \
  tests/unit/courses/test_class_creation_and_join_code.py \
  tests/unit/courses/test_class_join_by_code.py \
  tests/unit/tasks/test_task_creation.py \
  tests/unit/tasks/test_task_permissions_and_blocking.py \
  tests/unit/tasks/test_task_status_transition_and_progress.py -v
```

2. **Integration Test + Đo Branch Coverage `> 90%` cho 23 module lõi US2 (cần Postgres `55432`):**

```bash
cd apps/core-service
CORE_TEST_DB_PORT=55432 uv run coverage run --branch -m pytest -q
US2_MODULES="apps/accounts/permissions.py,apps/authentication/serializers/auth.py,apps/authentication/services/password_authentication.py,apps/authentication/services/session_service.py,apps/authentication/views/auth.py,apps/authentication/views/devices.py,apps/courses/permissions.py,apps/courses/serializers/classes.py,apps/courses/serializers/enrollments.py,apps/courses/services/classes.py,apps/courses/services/enrollments.py,apps/courses/views/classes.py,apps/courses/views/enrollments.py,apps/projects/metrics.py,apps/projects/views/dashboard.py,apps/tasks/permissions.py,apps/tasks/serializers/my_work.py,apps/tasks/serializers/tasks.py,apps/tasks/services/creation.py,apps/tasks/services/workflow.py,apps/tasks/views/actions.py,apps/tasks/views/my_work.py,apps/tasks/views/tasks.py"
uv run coverage report --include="$US2_MODULES"
uv run coverage html -d ../../tests/reports/htmlcov_user_story_2 --include="$US2_MODULES"
```

Báo cáo độ phủ HTML US2 xuất tại local: `tests/reports/htmlcov_user_story_2/index.html`.

3. **API Test (Postman + Newman qua Nginx `localhost:8080`):** Báo cáo HTML tại `tests/reports/api/newman-us2-summary.html` ([chi tiết](api/README.md))

```bash
bash tests/api/run_user_story_2_api_tests.sh
```

4. **Automation UI / E2E (Playwright Chromium + POM):** Báo cáo HTML tại `tests/reports/e2e/user_story_2/us2-e2e-summary.html` ([chi tiết](e2e/README.md))

```bash
bash tests/e2e/user_story_2/run_user_story_2_e2e_tests.sh
```

5. **Performance Test (k6 Load, Spike & Stress — CHỈ chạy `http://localhost:8080`):** Báo cáo HTML tại `tests/reports/performance/user_story_2/k6-summary.html` ([chi tiết](performance/README.md))

```bash
bash tests/performance/user_story_2/run_user_story_2_performance_tests.sh --stress
```

- Bộ hồi quy giao diện Web sản phẩm (`T0–T5`, ngoài phạm vi BTL gốc) được đặt tách riêng tại [apps/web/e2e/README.md](../apps/web/e2e/README.md) và chạy ở bước/artifact riêng trong CI.
- Thực thi tự động `test-tooling-lint` (gồm kiểm tra đủ `case_id` cho `US-01..US-05`), `core-coverage` (ép ngưỡng branch coverage `>= 90%` trên 15 module lõi gồm `ai_plans.py` và xuất artifact `core-coverage-report`), `ai-deterministic-suite`, cùng `gateway-api-and-e2e` (Postman/Newman + Playwright BTL + Playwright hồi quy Web trên Compose) và xuất các artifact báo cáo HTML đã loại bỏ token/mật khẩu.

## Kiểm thử Bảo mật (`SEC-01` .. `SEC-05` — `TP-UTASK-SEC-01`)

Đặc tả tại [user_story_security.md](user_story_security.md), kế hoạch tại [test_plan_security.md](test_plan_security.md) và workbook 70 ca kiểm thử tại [utask_security_test_cases.xlsx](utask_security_test_cases.xlsx).

1. **Core Service (Unit + Integration bảo mật):**

```bash
cd apps/core-service
uv run pytest \
  tests/unit/collaboration/test_attachment_upload_security.py \
  tests/unit/common/test_error_and_input_security.py \
  tests/integration/identity/test_auth_and_session_security.py \
  tests/integration/cross_domain/test_access_control_and_input_security.py \
  tests/integration/work/test_attachment_upload_security_flows.py -q
```

2. **AI Service, Notification Service, Gateway & Web XSS:**

```bash
cd apps/ai-service && uv run pytest tests/test_security.py tests/test_security_boundaries.py -q
cd apps/notification-service && uv run pytest tests/test_smtp_tls.py tests/test_boundaries.py -q
uv run --project scripts --locked --no-build python -m unittest scripts/tests/test_gateway_security.py
cd apps/web && corepack pnpm exec vitest run src/features/agent-chat/ChatMarkdown.test.tsx
```

3. **Playwright Security E2E (5 ca UI/E2E qua `localhost:8080` + Vite `5176`):** Báo cáo HTML xuất tại `tests/reports/security/e2e/security-e2e-summary.html`.

```bash
bash tests/e2e/security/run_security_e2e_tests.sh
```
