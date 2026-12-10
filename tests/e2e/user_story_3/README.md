# Bộ E2E Full-Stack Chuyên sâu (`US3-01..US3-03`, `US1-01..US1-02`) — Playwright Python

## Phạm vi và ranh giới kiểm chứng

Bộ kiểm thử chạy **E2E full-stack thật** trên trình duyệt Chromium (Playwright), khởi chạy bản build Vite của `apps/web` tại cổng `5176` (`VITE_ENABLE_MOCKS=false`, `VITE_REAL_SERVICES=auth,classroom,work,integrations`, `VITE_API_PROXY_TARGET=http://localhost:8080`) kết nối qua Nginx Gateway tới stack Docker thật (`core-service`, `ai-service`, PostgreSQL 16, Redis):

- **Không mock nội bộ:** Cấm tuyệt đối mọi `page.route` chặn `/api/auth/**`, `/api/classroom/**` hoặc `/api/work/**` (được kiểm soát cứng trong [external_boundary_stubs.py](external_boundary_stubs.py)). Toàn bộ xác thực, phân quyền `LEADER`/`MEMBER`, chặn/bỏ chặn, xác nhận/gỡ liên kết GitHub, đọc hoạt động kho từ Redis cache và `POST /api/work/projects/{project_id}/chat-plans/apply/` đều chạy xuyên suốt stack thật tới PostgreSQL 16.
- **Seed dữ liệu thật cô lập:**
  - [seed_us3_e2e_fixtures.py](seed_us3_e2e_fixtures.py) tạo người dùng, lớp, nhóm, dự án, 8 công việc cô lập, liên kết `PENDING`/`CONFIRMED` trong `core_db` và nạp snapshot GitHub activity vào Redis.
  - [seed_us3_ai_plan.py](seed_us3_ai_plan.py) ghi 2 bản ghi kế hoạch AI bất biến hợp lệ (`preview` và `apply`) vào bảng `ai_chat_plan` trong `ai_context_db` để luồng `chat-plans/apply/` được xác minh thật từ Core sang AI Service.
- **Chỉ giữ stub ở đúng 2 ranh giới ngoài không có API key / OAuth token trong môi trường kiểm thử:**
  1. **Lượt trả lời LLM (`/api/ai/v1/chat/turns*`):** Trả phản hồi câu trả lời hoặc kế hoạch tham chiếu đúng `plan_id`/`digest` vừa seed trong `ai_context_db`; mọi bước áp dụng `POST .../chat-plans/apply/` vẫn chạy qua backend thật. *(Riêng ca kiểm tra phân quyền giao diện `test_TC_US1_02_023_TC_US3_01_007_member_has_no_leader_apply_action` bật `stub_plan_get=True` để kiểm tra ẩn nút `Áp dụng` khi Member mở thẻ đề xuất.)*
  2. **GitHub OAuth Picker (`/api/integrations/api/v1/github/account`, `/installations*`):** Cấp dữ liệu danh sách repo cho modal `Chọn repository GitHub` vì stack Compose không dùng GitHub App OAuth token thật.

---

## Cách chạy (Khi Docker Compose `--profile ai-service` đang chạy)

```bash
bash tests/e2e/user_story_3/run_user_story_3_e2e_tests.sh
# Hoặc mở cửa sổ Chromium để trình diễn:
bash tests/e2e/user_story_3/run_user_story_3_e2e_tests.sh --headed
```

Báo cáo HTML và ảnh chụp màn hình xuất tại local:
- `tests/reports/e2e/user_story_3/us3-e2e-summary.html`
- `tests/reports/e2e/user_story_3/screenshots/`

*(Nếu chạy `pytest` trực tiếp sau khi tự seed và export `E2E_FIXTURES_FILE`)*:

```bash
python -m pytest tests/e2e/user_story_3 -c tests/e2e/user_story_3/pytest.ini -v
```

| Biến môi trường | Mặc định | Ý nghĩa |
| --- | --- | --- |
| `E2E_US3_VITE_PORT` | `5176` | Cổng Vite riêng cho bộ E2E 3 (tránh đụng `5174` và `5175`) |
| `E2E_GATEWAY_URL` | `http://localhost:8080` | URL Nginx Gateway của stack Docker |
| `E2E_FIXTURES_FILE` | *(tự seed nếu trống)* | Đường dẫn JSON fixture chứa thông tin dự án, task và `ai_plans` |
| `E2E_HEADED` | `0` | Đặt `1` hoặc truyền `--us3-headed` để hiện Chromium |

---

## Ánh xạ ca kiểm thử & trạng thái hiện tại

| Mã Test Case | Phạm vi thực thi full-stack | Trạng thái / Ghi chú |
| --- | --- | --- |
| `TC_US3_01_014` | [test_ai_proposals_ui.py](test_ai_proposals_ui.py) — Member gửi yêu cầu phân rã, giữ nguyên `/backlog` thật | **Đạt** (stub lượt LLM) |
| `TC_US1_02_025` | Cùng file — Leader xem bản nháp `v1`, chưa bấm Áp dụng nên `/backlog` thật không đổi | **Đạt** (stub lượt LLM) |
| `TC_US1_02_021` | Cùng file — Leader bấm Áp dụng → `POST chat-plans/apply/` → `ai_chat_plan` thật → Task mới trên `/backlog` | **Đạt** (stub lượt LLM; bước Apply full-stack thật) |
| `TC_US1_02_023`, `TC_US3_01_007` | Cùng file — Kiểm tra Member không thấy nút `Áp dụng` đối với kế hoạch quản lý (`create_task`) và thấy thông báo tiếng Việt rõ ràng | **Đạt** (đã đóng `BUG-07` trong `ChatPlanCard.tsx` / `AgentChatWorkspace.tsx`) |
| `TC_US3_02_015` (×2) | [test_task_blocking_ui.py](test_task_blocking_ui.py) — Member & Leader đánh dấu trở ngại với lý do chứa `<script>`, viền & badge đỏ, không thực thi JS | **Full-stack thật hoàn toàn** (0 stub) |
| `TC_US3_02_016` | Cùng file — Đánh dấu rồi bỏ đánh dấu trên stack thật, reload kiểm tra trạng thái sạch | **Full-stack thật hoàn toàn** (0 stub) |
| `TC_US3_02_005` (×3) | Cùng file — Lý do rỗng/khoảng trắng/tab giữ dialog và không gửi `PATCH` | **Full-stack thật hoàn toàn** (0 stub) |
| `TC_US1_01_019` | [test_github_workspace_ui.py](test_github_workspace_ui.py) — Xác nhận ứng viên PR `PENDING` lưu xuống DB thật và reload vẫn giữ `Đã xác nhận` | **Full-stack thật hoàn toàn** (0 stub) |
| `TC_US1_01_022` | Cùng file — Hủy dialog giữ nguyên DB; xác nhận gỡ xóa mềm thật và reload giữ trống | **Full-stack thật hoàn toàn** (0 stub) |
| `TC_US3_03_015` | Cùng file — Leader đọc trạng thái repo thật từ DB và mở `Chọn repository GitHub` | **Core DB thật** + stub 3 endpoint đọc GitHub OAuth picker |
| `TC_US3_03_003` | Cùng file (kèm `TC_US3_03_015`) — Member đọc tab `/code` qua Core + Redis thật; bị chặn `/settings` | **Full-stack thật hoàn toàn** (0 stub) |

*(Đã chạy xác minh thật trên stack Docker local + Vite `5176`: **`14 passed, 0 skipped, 0 xfailed`** trong `52.53s`.)*
