# Kiểm thử Tự động Giao diện UI / E2E (Playwright + POM) — UTask BTL

Bộ kiểm thử sử dụng **Playwright (Chromium thật)** theo mô hình **Page Object Model (POM)**, chạy trực tiếp trên giao diện Web React/Vite (`http://127.0.0.1:5174`) kết nối tới backend Docker thật qua Nginx Gateway (`http://localhost:8080`).

## Cấu trúc Page Object Model (`tests/e2e/pages/`)

- [agent_chat_page.py](pages/agent_chat_page.py): Khung trò chuyện nổi `UAssistant` và thẻ đề xuất kế hoạch `ChatPlanCard` (`US-02`).
- [base_page.py](pages/base_page.py): Điều hướng, chụp ảnh minh chứng màn hình và hàm ngày theo múi giờ Việt Nam (`today_vn`).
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

## Ghi chú kết quả, `BUG-01`, `US-02` & tách bộ hồi quy Web

- File báo cáo HTML kèm ảnh chụp tự động xuất tại `tests/reports/e2e/e2e-summary.html` và thư mục ảnh `tests/reports/e2e/screenshots/`.
- **Tái kiểm `BUG-01` (`US-01`):** [workspaceAdapters.ts](../../apps/web/src/lib/api/work/workspaceAdapters.ts) đã ánh xạ `dto.github_links` sang `gitLinks` (từ PR #97), nên ca `test_us01_issue_panel_displays_github_links_real_mode` (`TC_US01_015`) đã gỡ `@pytest.mark.xfail` và xác minh hiển thị liên kết `pull/42` trực tiếp.
- **Khôi phục `US-02` (`UAssistant`):** Luồng dialog backlog AI cũ đã gỡ (PR #92); ca `test_us02_agent_chat_draft_revise_cancel_and_apply_plan` (`TC_US02_015`) kiểm chứng giao diện trò chuyện `UAssistant`, bản nháp không tự áp dụng, hủy/lưu sửa chọn lọc và áp dụng kế hoạch có `Idempotency-Key` + biên nhận.
- **Tách bộ hồi quy giao diện Web:** `10` tệp E2E hồi quy sản phẩm (`T0–T5`) đã được chuyển sang [apps/web/e2e/](../../apps/web/e2e/README.md) để giữ `tests/e2e/` thuần túy cho kiểm thử nghiệm thu BTL (tái sử dụng chung `tests/e2e/pages/`).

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

Báo cáo HTML và ảnh chụp màn hình được xuất tại `tests/reports/e2e/user_story_2/us2-e2e-summary.html` và `tests/reports/e2e/user_story_2/screenshots/`. Ca `test_g15_6_past_due_date_rejected_in_ui` kiểm chứng giao diện tạo công việc từ chối khi bỏ trống `due_date` (AC2) hoặc nhập hạn chót ở quá khứ (AC6).

---

## Bộ UI automation User Story 3 (`US3-01` đến `US3-05`, Linux / Bash)

Bộ kịch bản giao diện cho [user_story_3.md](../user_story_3.md) đặt riêng tại [user_story_3/](user_story_3/README.md), dùng cổng Vite **5176** để không đụng bộ gốc (`5174`) và bộ User Story 2 (`5175`).

- **Fixture biên HTTP:** [user_story_3/network_fixtures.py](user_story_3/network_fixtures.py) phục vụ dữ liệu qua `page.route` theo đúng hợp đồng API, không cần Docker, GitHub hay LLM.
- **Page Object và kịch bản:** [user_story_3/page_objects.py](user_story_3/page_objects.py), [user_story_3/test_task_blocking_ui.py](user_story_3/test_task_blocking_ui.py), [user_story_3/test_ai_proposals_ui.py](user_story_3/test_ai_proposals_ui.py), [user_story_3/test_github_workspace_ui.py](user_story_3/test_github_workspace_ui.py).
- **Hướng dẫn chạy, ánh xạ case ID và các khoảng trống giao diện đã phát hiện:** [user_story_3/README.md](user_story_3/README.md).
- **Runner:** [user_story_3/run_user_story_3_e2e_tests.sh](user_story_3/run_user_story_3_e2e_tests.sh) — tự dựng venv/Chromium, chạy pytest và xuất HTML qua `render_e2e_report.py` (cùng khuôn với bộ User Story 2).

Đây là kiểm thử giao diện trên dữ liệu giả lập ở biên HTTP, **không phải End-to-End toàn hệ thống**: kết quả đạt ở đây không thay thế kiểm thử API và Integration cho cùng tiêu chí chấp nhận.
