# Kiểm thử Tự động Giao diện UI / E2E (Playwright + POM) — UTask BTL

Bộ kiểm thử sử dụng **Playwright (Chromium thật)** theo mô hình **Page Object Model (POM)**, chạy trực tiếp trên giao diện Web React/Vite (`http://127.0.0.1:5174`) kết nối tới backend Docker thật qua Nginx Gateway (`http://localhost:8080`).

## Cấu trúc Page Object Model (`tests/e2e/pages/`)

- [base_page.py](pages/base_page.py): Điều hướng và chụp ảnh minh chứng màn hình.
- [login_page.py](pages/login_page.py): Màn hình `/login` (đăng nhập sai & đăng nhập hợp lệ, kiểm tra validation rỗng, điều hướng vai trò và đăng xuất).
- [teacher_courses_page.py](pages/teacher_courses_page.py): Màn hình `/teacher/courses` & `/teacher/courses/:classId/settings` (tạo lớp, validate dữ liệu, cấp mã tham gia, cô lập giảng viên).
- [courses_page.py](pages/courses_page.py): Màn hình `/courses` (nhập mã tham gia lớp học `G15-9`, idempotent re-join, kiểm tra chặn truy cập lớp ngoài phạm vi).
- [course_team_page.py](pages/course_team_page.py): Màn hình `/courses/:classId/team` (nhập mã mời nhóm `US-05`).
- [my_work_page.py](pages/my_work_page.py): Màn hình `/my-work` (danh sách công việc được giao hôm nay `G15-10`).
- [project_board_page.py](pages/project_board_page.py): Màn hình `/projects/:projectId/board` (tạo issue `US-04`/`G15-6`, kiểm tra quyền leader/member/outsider, đánh dấu bị chặn `US-03`, xác nhận cột theo trạng thái).
- [issue_panel_page.py](pages/issue_panel_page.py): Modal chi tiết công việc (lý do bị chặn, khối GitHub Development `US-01`, chuyển trạng thái `To Do -> In Progress -> Code Review -> Done` và lịch sử có mốc thời gian `G15-10`).
- [project_info_page.py](pages/project_info_page.py): Màn hình `/projects/:projectId/info` (phần trăm hoàn thành, `Việc xong`, `Điểm xong` `G15-10`).

## Cài đặt trên máy sạch

Cài đặt phụ thuộc Python cho bộ E2E và trình duyệt Chromium của Playwright (1 lần):

```powershell
pip install -r tests/e2e/requirements.txt
python -m playwright install chromium
```

Ngoài ra cần cài đặt gói frontend trong `apps/web` (`pnpm install --frozen-lockfile`) và bật Docker Compose local (`http://localhost:8080`). Nếu máy có nhiều phiên bản Python, đặt `$env:E2E_PYTHON` trỏ tới `python.exe` đã cài Playwright trước khi chạy.

## Cách chạy nhanh

**Chạy chế độ tự động không hiện cửa sổ (Headless):**

```powershell
powershell -ExecutionPolicy Bypass -File tests/e2e/run_e2e_tests.ps1
```

**Chạy mở cửa sổ Chrome để quay video / Demo bảo vệ (`-Headed`):**

```powershell
powershell -ExecutionPolicy Bypass -File tests/e2e/run_e2e_tests.ps1 -Headed
```

## Ghi chú kết quả & `BUG-01`

- File báo cáo HTML kèm ảnh chụp tự động xuất tại `tests/reports/e2e/e2e-summary.html` và thư mục ảnh `tests/reports/e2e/screenshots/`.
- Ca kiểm thử `test_us01_issue_panel_displays_github_links_real_mode` được đánh dấu `@pytest.mark.xfail(strict=True)` để ghi nhận lỗi thật **BUG-01** ở [workspaceAdapters.ts](../../apps/web/src/lib/api/work/workspaceAdapters.ts): hàm `toIssueDetail` đang gán cứng `gitLinks: []` dù database đã có liên kết Pull Request `#42` được xác nhận.

Luồng dialog backlog AI cũ đã gỡ. Bộ E2E hiện không nghiệm thu chatbox hoặc Work apply kế hoạch chat.

## Bộ E2E User Story 2 (`G15-6` đến `G15-10`, Linux / Bash)

Bộ kịch bản bổ sung cho `tests/user_story_2.md` được đặt tách biệt tại [user_story_2/](user_story_2/test_user_story_2_e2e.py) (loại trừ khỏi `tests/e2e/pytest.ini` để không làm đổi cấu hình chạy CI mặc định):

- **Seed dữ liệu cô lập:** [seed_us2_e2e_fixtures.py](user_story_2/seed_us2_e2e_fixtures.py)
- **Kịch bản Playwright + POM:** [test_user_story_2_e2e.py](user_story_2/test_user_story_2_e2e.py)
- **Runner Bash:** [run_user_story_2_e2e_tests.sh](user_story_2/run_user_story_2_e2e_tests.sh)

**Chạy trên Linux (Headless):**

```bash
bash tests/e2e/user_story_2/run_user_story_2_e2e_tests.sh
```

**Chạy mở cửa sổ Chromium (`--headed`):**

```bash
bash tests/e2e/user_story_2/run_user_story_2_e2e_tests.sh --headed
```

Báo cáo HTML và ảnh chụp màn hình được xuất tại `tests/reports/e2e/user_story_2/us2-e2e-summary.html` và `tests/reports/e2e/user_story_2/screenshots/`. Ca `test_g15_6_past_due_date_rejected_in_ui` được đánh dấu `@pytest.mark.xfail(strict=True)` để ghi nhận khoảng trống validate hạn chót quá khứ ở form tạo issue và `CreateTaskSerializer`.
