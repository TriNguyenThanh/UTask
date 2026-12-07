# Bộ Kiểm thử BTL — Dự án UTask (5 User Story: US-01 .. US-05)

Thư mục này quản lý kế hoạch kiểm thử, ma trận truy vết (`RTM`), ca kiểm thử, báo cáo và các bộ kịch bản tự động phục vụ **Bài tập lớn Kiểm thử phần mềm** trên dự án **UTask**.

## Tài liệu quản lý chính

- [test_plan.md](test_plan.md): Kế hoạch kiểm thử rút gọn theo IEEE 829 (`TP-UTASK-01`).
- [utask_test_cases.xlsx](utask_test_cases.xlsx): Bảng `Summary`, `RTM` (`44/44` AC), **70 Test Cases** (`US-01`..`US-05`) và `Defect_Log` (`BUG-01..BUG-04`).
- [user_story.md](user_story.md): Đặc tả gốc 5 User Story và 44 Acceptance Criteria.

---

## Yêu cầu môi trường trên máy sạch

| Thành phần | Mục đích | Điều kiện cần |
| --- | --- | --- |
| **Python 3.12 + `uv`** | Chạy Unit / Integration Test & đo Coverage trong `apps/core-service` và `apps/ai-service` | Cài sẵn trong repo qua `uv sync --locked` |
| **Docker Desktop + Compose** | PostgreSQL 16 (cổng `55432` cho test DB) & stack UTask (`localhost:8080`) | Cần khi chạy Integration Test, API Newman, Playwright E2E, k6 |
| **Node.js 22 + `pnpm` + `newman`** | Chạy Vite `apps/web` cho E2E (`127.0.0.1:5174`) và Postman CLI (`npm install -g newman`) | Cần cho API Test & UI E2E |
| **Python + Playwright** | Chạy trình duyệt Chromium thật cho E2E (`tests/e2e/requirements.txt`) | `pip install -r tests/e2e/requirements.txt && python -m playwright install chromium` |
| **Grafana k6 (`k6`)** | Chạy Load Test & Spike Test (`tests/performance/`) | Cài `k6` binary (`C:\Program Files\k6\k6.exe` hoặc trong `PATH`) |

---

## Lệnh chạy nhanh cho cả 5 loại kiểm thử

> [!NOTE]
> Thư mục `tests/reports/` được cấu hình loại trừ khỏi Git qua quy tắc `reports/` trong `.gitignore` (chỉ lưu minh chứng tại local và trong gói nộp bài). Các lệnh dưới đây sẽ tự động tạo mới lại toàn bộ file HTML và ảnh minh chứng trên máy bạn.

### 1. Unit Test (Core Service — không cần Docker)

```powershell
cd D:\Projects\UTask\apps\core-service
uv run pytest -m unit -v
```

### 2. Integration Test + Đo Code Coverage > 90% (cần Docker Postgres `55432`)

Đặt `CORE_TEST_DB_PORT=55432` theo cấu hình `infra/compose/infra.yml` (nếu tài khoản Postgres trong `.env` khác mặc định `postgres`, đặt thêm `CORE_TEST_DB_USER` / `CORE_TEST_DB_PASSWORD` tương ứng), chạy toàn bộ bộ test `core-service` kèm branch coverage và xuất HTML báo cáo cho 15 module lõi thuộc phạm vi 5 US:

```powershell
cd D:\Projects\UTask\apps\core-service
$env:CORE_TEST_DB_PORT = "55432"
uv run coverage run --branch -m pytest -q
uv run coverage report --include="apps/integrations/services/links.py,apps/integrations/serializers/links.py,apps/integrations/views/links.py,apps/tasks/services/ai_apply.py,apps/tasks/serializers/ai.py,apps/tasks/views/ai.py,apps/tasks/services/workflow.py,apps/tasks/permissions.py,apps/tasks/serializers/tasks.py,apps/tasks/views/actions.py,apps/tasks/services/creation.py,apps/tasks/views/tasks.py,apps/groups/services/members.py,apps/groups/views/members.py,apps/courses/serializers/enrollments.py"
uv run coverage html -d ..\..\tests\reports\htmlcov --include="apps/integrations/services/links.py,apps/integrations/serializers/links.py,apps/integrations/views/links.py,apps/tasks/services/ai_apply.py,apps/tasks/serializers/ai.py,apps/tasks/views/ai.py,apps/tasks/services/workflow.py,apps/tasks/permissions.py,apps/tasks/serializers/tasks.py,apps/tasks/views/actions.py,apps/tasks/services/creation.py,apps/tasks/views/tasks.py,apps/groups/services/members.py,apps/groups/views/members.py,apps/courses/serializers/enrollments.py"
```

Báo cáo độ phủ HTML xuất tại local: `tests/reports/htmlcov/index.html`.

### 3. AI Service Deterministic Tests (chế độ ADK stub, không tốn API key)

```powershell
cd D:\Projects\UTask\apps\ai-service
uv run pytest tests/test_evaluation.py tests/test_workflow_intents.py tests/test_models.py tests/test_api_transport.py tests/test_architecture.py tests/test_security.py tests/test_instructions.py tests/test_contract.py -v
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
- Thực thi tự động `test-tooling-lint`, `core-coverage` (ép ngưỡng branch coverage `>= 90%` trên 15 module lõi và xuất artifact `core-coverage-report`), `ai-deterministic-suite`, cùng `gateway-api-and-e2e` (Postman/Newman + Playwright headless trên Compose 5 container) và xuất các artifact báo cáo HTML đã loại bỏ token/mật khẩu. *(Trạng thái trên GitHub Actions hiện **Chưa xác minh** cho tới khi push nhánh và chạy thử workflow.)*
