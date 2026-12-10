# Kiểm thử Tự động Giao diện UI / E2E (Playwright + POM) — UTask BTL

Bộ kiểm thử sử dụng **Playwright (Chromium thật)** theo mô hình **Page Object Model (POM)**, chạy trực tiếp trên giao diện Web React/Vite kết nối tới backend Docker thật qua Nginx Gateway (`http://localhost:8080`).

## Cấu trúc Page Object Model dùng chung (`tests/e2e/pages/`)

- [agent_chat_page.py](pages/agent_chat_page.py): Khung trò chuyện nổi `UAssistant` và thẻ đề xuất kế hoạch `ChatPlanCard` (`US1-02`).
- [base_page.py](pages/base_page.py): Điều hướng, chụp ảnh minh chứng màn hình và hàm ngày theo múi giờ Việt Nam (`today_vn`).
- [login_page.py](pages/login_page.py): Màn hình `/login` (`US2-01`: đăng nhập sai/hợp lệ, kiểm tra validation rỗng, điều hướng vai trò và đăng xuất).
- [teacher_courses_page.py](pages/teacher_courses_page.py): Màn hình `/teacher/courses` & `/teacher/courses/:classId/settings` (`US2-02`: tạo lớp, validate dữ liệu, cấp mã tham gia, cô lập giảng viên).
- [courses_page.py](pages/courses_page.py): Màn hình `/courses` (`US2-03`: nhập mã tham gia lớp học, idempotent re-join, chặn truy cập lớp ngoài phạm vi).
- [course_team_page.py](pages/course_team_page.py): Màn hình `/courses/:classId/team` (`US1-04`: nhập mã mời nhóm).
- [my_work_page.py](pages/my_work_page.py): Màn hình `/my-work` (`US2-04`: danh sách công việc được giao hôm nay).
- [project_board_page.py](pages/project_board_page.py): Màn hình `/projects/:projectId/board` (`US1-03` tạo công việc, `US3-02` đánh dấu gặp trở ngại, kiểm tra quyền leader/member/outsider).
- [project_workspace_page.py](pages/project_workspace_page.py): Page Object tổng hợp cho không gian dự án `Board / Backlog / Code / Settings / UAssistant` (`US3-01..US3-03`, `US1-01..US1-02`).
- [issue_panel_page.py](pages/issue_panel_page.py): Modal chi tiết công việc (lý do bị chặn `US3-02`, khối GitHub Development `US1-01`, chuyển trạng thái Kanban và lịch sử thay đổi `US2-04`).
- [project_info_page.py](pages/project_info_page.py): Màn hình `/projects/:projectId/info` (`US2-04`: phần trăm hoàn thành, `Việc xong`, `Điểm xong`).

## Cài đặt trên máy sạch

```powershell
pip install -r tests/e2e/requirements.txt
python -m playwright install chromium
```

Ngoài ra cần cài đặt gói frontend trong `apps/web` (`pnpm install --frozen-lockfile`) và bật Docker Compose local (`http://localhost:8080`). Nếu máy có nhiều phiên bản Python, đặt `$env:E2E_PYTHON` trỏ tới `python.exe` đã cài Playwright trước khi chạy.

## 1. Bộ E2E Nhóm Project, GitHub & AI (`US1-01..US1-04`, `US3-02` — Vite `5174`)

```powershell
# Headless
powershell -ExecutionPolicy Bypass -File tests/e2e/run_e2e_tests.ps1
# Mở cửa sổ Chrome để Demo (-Headed)
powershell -ExecutionPolicy Bypass -File tests/e2e/run_e2e_tests.ps1 -Headed
```

- Báo cáo HTML và ảnh chụp xuất tại `tests/reports/e2e/e2e-summary.html` và `tests/reports/e2e/screenshots/`.
- Kiểm chứng hiển thị liên kết GitHub `pull/42` trong `RealGitLinks` (`TC_US1_01_015`, tái kiểm `BUG-01`), luồng trò chuyện `UAssistant` draft/revise/cancel/apply (`TC_US1_02_015`), đánh dấu trở ngại (`US3-02`), tạo công việc (`US1-03`) và tham gia nhóm (`US1-04`).
- Bộ hồi quy giao diện Web mở rộng (`T0–T5`) được tách riêng tại [apps/web/e2e/](../../apps/web/e2e/README.md) để giữ `tests/e2e/` thuần túy cho kiểm thử nghiệm thu BTL.

---

## 2. Bộ E2E Nhóm Auth, Classroom & Workflow (`US2-01..US2-04`, `US1-03` — Vite `5175`)

- **Seed dữ liệu cô lập:** [seed_us2_e2e_fixtures.py](user_story_2/seed_us2_e2e_fixtures.py)
- **Kịch bản Playwright + POM:** [test_user_story_2_e2e.py](user_story_2/test_user_story_2_e2e.py)
- **Runner Bash:** [run_user_story_2_e2e_tests.sh](user_story_2/run_user_story_2_e2e_tests.sh)

```bash
bash tests/e2e/user_story_2/run_user_story_2_e2e_tests.sh
# Hoặc mở Chromium (--headed):
bash tests/e2e/user_story_2/run_user_story_2_e2e_tests.sh --headed
```

Báo cáo HTML và ảnh chụp xuất tại `tests/reports/e2e/user_story_2/us2-e2e-summary.html` và `tests/reports/e2e/user_story_2/screenshots/`.

---

## 3. Bộ E2E Full-Stack Chuyên sâu (`US3-01..US3-03`, `US1-01..US1-02` — Vite `5176`)

Chi tiết ranh giới stub và bảng ánh xạ mã ca kiểm thử xem tại [user_story_3/README.md](user_story_3/README.md):

- **Seed DB & Redis thật:** [seed_us3_e2e_fixtures.py](user_story_3/seed_us3_e2e_fixtures.py) (`core_db` + cache `github-activity`) và [seed_us3_ai_plan.py](user_story_3/seed_us3_ai_plan.py) (`ai_chat_plan` trong `ai_context_db`).
- **Stub ranh giới ngoài duy nhất:** [external_boundary_stubs.py](user_story_3/external_boundary_stubs.py) — cấm tuyệt đối stub `/api/auth/`, `/api/classroom/`, `/api/work/`; chỉ stub lượt trả lời LLM và 3 route đọc GitHub OAuth picker.
- **Runner:** [user_story_3/run_user_story_3_e2e_tests.sh](user_story_3/run_user_story_3_e2e_tests.sh).

```bash
bash tests/e2e/user_story_3/run_user_story_3_e2e_tests.sh
# Hoặc mở Chromium (--headed):
bash tests/e2e/user_story_3/run_user_story_3_e2e_tests.sh --headed
```
