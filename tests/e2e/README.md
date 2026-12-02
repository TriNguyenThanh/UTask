# Kiểm thử Tự động Giao diện UI / E2E (Playwright + POM) — UTask BTL

Bộ kiểm thử sử dụng **Playwright (Chromium thật)** theo mô hình **Page Object Model (POM)**, chạy trực tiếp trên giao diện Web React/Vite (`http://127.0.0.1:5174`) kết nối tới backend Docker thật qua Nginx Gateway (`http://localhost:8080`).

## Cấu trúc Page Object Model (`tests/e2e/pages/`)

- [base_page.py](pages/base_page.py): Điều hướng và chụp ảnh minh chứng màn hình.
- [login_page.py](pages/login_page.py): Màn hình `/login` (đăng nhập sai & đăng nhập hợp lệ).
- [course_team_page.py](pages/course_team_page.py): Màn hình `/courses/:classId/team` (nhập mã mời nhóm `US-05`).
- [project_board_page.py](pages/project_board_page.py): Màn hình `/projects/:projectId/board` (tạo issue `US-04`, đánh dấu/bỏ đánh dấu bị chặn + cảnh báo đỏ `US-03`).
- [project_backlog_page.py](pages/project_backlog_page.py): Màn hình `/projects/:projectId/backlog` (đề xuất backlog AI có chọn lọc `US-02`).
- [issue_panel_page.py](pages/issue_panel_page.py): Modal chi tiết công việc (lý do bị chặn, khối GitHub Development `US-01`).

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
- Trong `test_us02_ai_backlog_cancel_and_selective_confirm`, riêng request `POST /api/ai/v1/requests` được chặn trả kết quả gợi ý mẫu để không tiêu tốn token LLM trả phí; thao tác **Xác nhận tạo việc** vẫn gọi API backend thật để ghi vào cơ sở dữ liệu.
