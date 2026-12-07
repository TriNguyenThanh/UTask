# Báo cáo kiểm thử hệ thống — Đợt T0 (baseline) và sửa lỗi

> **Cập nhật phạm vi (cleanup UI/E2E):** chủ dự án đã chỉ giữ Browser E2E cho T0–T3. Báo cáo này gồm hai phần: (a) đợt T0 (6 Browser E2E + 15 lời gọi API thủ công bằng script tạm, **không phải test lưu trong repo**) — không có test nào bị loại; (b) phần T1 ở cuối tài liệu liệt kê cả **ca API-only** (số liệu lịch sử trước cleanup: 40 ca API + 44 ca trình duyệt), nay các ca API-only đã bị loại khỏi `tests/e2e`. Con số "toàn bộ E2E: 90/90" ở phần T1 là kết quả lịch sử lẫn hai tầng, **không phải** số Browser E2E hiện tại. Xem [UTask_UI_E2E_Test_Suite_Cleanup_Report.md](UTask_UI_E2E_Test_Suite_Cleanup_Report.md).

Ngày chạy: 2026-12-06. Nguồn kế hoạch: [UTask_Full_System_Test_Plan_v1.md](../plans/UTask_Full_System_Test_Plan_v1.md).

## 1. Trạng thái khi bắt đầu

- Nhánh `feat/frontend-improvement`, HEAD `1741db1`.
- Working tree: chỉ có hai file chưa theo dõi (`UTask_Full_System_Test_Plan_v1.md`, `UTask_Master_Audit_Handoff.md`). `apps/web/tsconfig.json` đã sạch.
- Không dùng `switch/checkout/pull/reset/clean/stash/restore`. Không commit, không push.
- Môi trường: Docker Desktop (Windows) chạy stack local `core-service`, `core-worker`, `postgres`, `redis`, `kafka`, `nginx` ở `http://localhost:8080`. Dữ liệu chỉ nằm trong DB local do harness seed. Chưa chạy `ai-service`, `integration-service`, `notification-service`.

## 2. Việc chuẩn bị môi trường (không nằm trong git)

| Việc | Lý do |
|---|---|
| Bổ sung 96 biến còn thiếu vào `.env` gốc từ `.env.example` (đã sao lưu ở `/tmp/utask.env.bak`) | Compose báo thiếu `CORE_DB_NAME` |
| Tạo `.local-secrets/identity-jwt-private.pem` bằng `openssl genpkey` (theo `docs/system/infrastructure/local-development.md`) | Docker tự tạo **thư mục** trùng tên khi thiếu file, khiến `POST /api/auth/login` trả 500 `InvalidKeyError`. File nằm ngoài git |
| `apps/web/.env.local`: `VITE_REAL_SERVICES=auth,classroom,work`, proxy `http://localhost:8080` | Chạy với backend local |

## 3. Kết quả đã chạy

Phân tầng bằng chứng theo kế hoạch (§7 của yêu cầu):

| Tầng | Lệnh | Kết quả |
|---|---|---|
| Unit/Component (MSW) | `pnpm test --maxWorkers=3`, `pnpm typecheck` (không có `.env.local`) | PASS: 122 file, 1360 test. Typecheck sạch |
| Browser E2E thật (Chromium + Vite + backend Docker local) | `tests/e2e/run_e2e_tests.ps1` | Lần đầu 6 FAIL (xem §4). Sau sửa: **6/6 PASS** (US-01..US-05 và đăng nhập) |
| API trực tiếp vào backend local | 15 lời gọi bằng Python (`urllib`) với tài khoản seed | Xem §5 |
| Provider live (GitHub OAuth, AI, SMTP, R2) | — | **NOT VERIFIED / BLOCKED**: không bật provider thật |
| Newman, k6, a11y đa viewport, cross-browser | — | **NOT RUN** |

Phạm vi E2E thật hiện chỉ có 6 kịch bản (US-01..US-05). Các luồng Phase 2–5 (giám sát giảng viên, Admin, nhập XLSX, thành lập nhóm, lập nhóm, GitHub, Settings) **chưa có E2E trên backend thật**; chỉ có test MSW.

## 4. Lỗi tìm thấy và đã xử lý (3/3 giới hạn của phiên)

Cả ba đều là lỗi **harness kiểm thử**, không có lỗi sản phẩm nào trong `apps/web` được tái hiện. Backend không bị sửa.

| # | Mức | Triệu chứng | Nguyên nhân gốc | Sửa |
|---|---|---|---|---|
| D1 | P2 | `us04` và `us05` fail (không tìm thấy checkbox "Trần Thành Viên", không thấy tên nhóm) | `seed_e2e_fixtures.py` in JSON `ensure_ascii=False`; PowerShell đọc stdout của `docker exec` bằng code page console nên tên tiếng Việt thành mojibake (`Tráº§n ThĂ nh ViĂªn`) trong `e2e-fixtures.json`. Ảnh chụp cho thấy UI hiển thị đúng | `tests/e2e/seed_e2e_fixtures.py`: `ensure_ascii=True` (kèm chú thích) |
| D2 | P2 | `us02` fail ở bước "Hủy" | Locator cũ tìm nút "Hủy" trong hộp thoại gợi ý AI. Nút này đã đổi thành "Đóng" có chủ đích ở commit `ad792a4` (nút "Ngừng chờ" chỉ dừng chờ, không hủy việc ở server). Hộp thoại có hai nút tên "Đóng" (nút ở chân và nút X) | `tests/e2e/pages/project_backlog_page.py`: `get_by_role("button", name="Đóng").first` |
| D3 | P3 | `us03` fail xen kẽ (lần đầu pass, lần sau fail) | `expect_blocked_reason` dùng `get_by_text(reason)` khớp hai phần tử khi lịch sử hoạt động đã tải ("đã đổi lý do chặn: (trống) → …" và dòng lý do); strict mode lỗi tùy thời điểm tải | `tests/e2e/pages/issue_panel_page.py`: `exact=True`. Đây là locator chính xác hơn, không nới điều kiện; kiểm tra XSS giữ nguyên |

Chưa thêm test mới ngoài bộ E2E hiện có: kịch bản tái hiện chính là các test đã fail. Mỗi sửa đã được xác nhận bằng cách chạy lại toàn bộ 6 test (6/6 PASS ở lần cuối).

## 5. Kiểm tra API trực tiếp (backend local)

| Lời gọi | Kết quả | Ý nghĩa |
|---|---|---|
| `PATCH /groups/{id}/` thiếu `Idempotency-Key` | 400 `IDEMPOTENCY_KEY_REQUIRED` | Xác nhận trên backend thật lỗi P1 đã sửa ở frontend (`updateRecruitment`) |
| `PATCH /groups/{id}/` có `Idempotency-Key` | 200 | Cách sửa đúng |
| `GET /classes/{id}/my-group/` (Trưởng nhóm, sinh viên chưa nhóm) | 200 | khớp contract |
| `GET /teacher/classes/summary/` bằng tài khoản sinh viên | 403 `PERMISSION_DENIED` | đúng |
| `GET /auth/admin/users` bằng tài khoản không phải admin | 403 `FORBIDDEN_ADMIN_ONLY` | đúng |
| `GET /auth/users/search` bằng sinh viên | 403 `FORBIDDEN_TEACHER_OR_ADMIN` | đúng |
| `GET /work/me/overview/`, `/work/me/tasks/`, open-groups, unassigned-students, `GET /work/projects/{id}/kanban/` | 200 | đúng |

Tất cả lời gọi trên chỉ chạy với dữ liệu seed trong DB local. Các tài khoản giả, không có email hay mật khẩu thật; không ghi token vào báo cáo.

## 6. Chưa xử lý / cần chủ dự án quyết

1. **Test AI hybrid:** `test_us02_ai_backlog_cancel_and_selective_confirm` chặn `POST /api/ai/v1/requests` bằng stub nhưng ghi vào Work thật, với `VITE_REAL_SERVICES=auth,classroom,work,ai` trong `tests/e2e/conftest.py`. Kế hoạch (§6 mode M2/M3) yêu cầu thiết kế lại; mình không nới guard để test xanh. Kết quả này là **MOCK CONTRACT**, không phải bằng chứng AI live.
2. **Hạ tầng local dễ vỡ:** chưa có bước nào trong tài liệu tự tạo `.local-secrets` nếu thiếu, nên `docker compose up` âm thầm tạo thư mục và đăng nhập 500. Nên bổ sung cảnh báo hoặc kiểm tra ở script/README (không đổi trong phiên này vì ngoài phạm vi).
3. **Lỗi frontend chưa tái hiện:** chưa phát hiện P0/P1 nào ở `apps/web`; phạm vi quét hẹp (6 kịch bản + 15 lời gọi API), không có nghĩa là không có lỗi.
4. Hai tiến trình dev server Vite cũ có thể còn giữ cổng 5173/5174 trên Windows; harness của E2E dựng Vite riêng ở 5174.

## 7. Chưa kiểm chứng

- GitHub OAuth, repository, PR, webhook (`integration-service` chưa chạy).
- AI live, SMTP, R2, thông báo (`notification-service` chưa chạy).
- Newman, k6, a11y trên 375/768/1440, cross-browser, E2E đa vai (Teacher, Admin, nhiều vai trò, IDOR).
- Review độc lập bằng Opus: **chưa chạy** trong phiên này (chưa có bằng chứng model thực tế để khẳng định); nên chạy trước khi nghiệm thu.

## 8. Diff cần chủ dự án review

```
tests/e2e/seed_e2e_fixtures.py          (ensure_ascii=True)
tests/e2e/pages/project_backlog_page.py (nút "Đóng")
tests/e2e/pages/issue_panel_page.py     (exact=True)
docs/web/UTask_Full_System_Test_Report_T0.md  (file này, mới)
```

Chưa commit. `docs/web/UTask_Full_System_Test_Plan_v1.md` và `UTask_Master_Audit_Handoff.md` vẫn là file chưa theo dõi của bạn. Báo cáo HTML/JUnit của harness nằm ở `tests/reports/e2e/` (thư mục này đã bị Git bỏ qua hoặc chưa theo dõi; mật khẩu tạm đã được harness xóa khỏi file fixture).

## 9. Nghiệm thu T0 (cập nhật)

- Baseline: nhánh `feat/frontend-improvement`, HEAD `1741db1`, chưa commit gì.
- E2E chạy lại sau khi chuẩn hóa CRLF→LF của 3 file harness: 6/6 PASS thật, không có xfail/skip/xpass (không có marker nào trong `test_user_stories_e2e.py`).
- `git diff --check` sạch; `py_compile` sạch cho cả file harness cũ và mới.
- Diff 3 file harness cũ còn 5 dòng: JSON ASCII, nút "Đóng" (`.first`, nút chân dialog đứng trước nút X), `get_by_text(reason, exact=True)`. Các locator chặt hơn hoặc tương đương, vẫn giữ kiểm tra XSS.
- Frontend: `pnpm typecheck` sạch; `pnpm test` 122 file / 1360 test PASS trên cây làm việc cuối (không có thay đổi nào trong `apps/web/src`).
- Cấu hình ngoài Git (không ghi giá trị): `.env` gốc được bổ sung 96 khóa mặc định từ `.env.example`; `.local-secrets/identity-jwt-private.pem` sinh cục bộ (đã gitignore); `apps/web/.env.local` (mock + `auth,classroom,work`, proxy `localhost:8080`).

## 10. Đợt T1 — phân quyền theo vai trò

### 10.1 Phạm vi và cách làm
- File mới: `tests/e2e/seed_authorization_fixtures.py` (dữ liệu cô lập trong DB local, tag ngẫu nhiên mỗi lần), `tests/e2e/backend_api_support.py` (seed + client API có cookie/CSRF), `tests/e2e/test_role_authorization_e2e.py`.
- Tầng kiểm thử: **API thật** qua gateway `localhost:8080` (status + `error.code`) và **E2E trình duyệt thật** (Chromium, Vite 5174 → Docker core-service). Không dùng mock.
- Tài khoản: `dual` (Leader dự án A, Member dự án B), `member_a`, `leader_b`, `outsider` (có lớp, chưa có nhóm), `stranger` (không lớp), `teacher` (lớp S1), `teacher_other` (không lớp), `mixed` (sinh viên S1 + giảng viên S2), `admin` (chỉ SYSTEM_ADMIN), cùng khách (chưa đăng nhập).

### 10.2 Kết quả

| Kết quả | Số ca |
|---|---|
| PASS | 84 (T1) — toàn bộ E2E: 90/90 |
| FAIL | 0 |
| BLOCKED | 0 |

Phân tách: 40 ca API; 44 ca trình duyệt (32 truy cập URL trực tiếp, 4 tab Cài đặt, 5 khách + returnTo, 1 cô lập phiên, 1 phiên bị thu hồi, 1 mất cookie phiên).

### 10.3 Ma trận đã phủ

| Mục yêu cầu | API | Trình duyệt |
|---|---|---|
| Khách vào route cần đăng nhập | 7 endpoint → 401 `AUTHENTICATION_REQUIRED` | 5 route → `/login`, đăng nhập xong quay lại đúng route |
| Chỉ-sinh viên vào khu giảng viên/admin | 403 `PERMISSION_DENIED` / `FORBIDDEN_ADMIN_ONLY` | `ForbiddenPage` ở `/teacher/*`, `/admin/*` |
| Chỉ-giảng viên vào khu sinh viên | — | `/courses`, `/courses/:id/team` → `ForbiddenPage` |
| Admin ngoài quyền admin | Dự án/Task → 404 | `/projects/:id/board` → "Không tìm thấy dự án"; `/courses` → Forbidden |
| Leader mở Project Settings | PATCH 200 | trang Cài đặt hiển thị; tab "Cài đặt" có |
| Member mở Settings của Leader | 403 `LEADER_PERMISSION_REQUIRED` | `ForbiddenPage`; tab "Cài đặt" không có |
| Người ngoài nhóm với Project/Task | GET/PATCH/POST → 404 `RESOURCE_NOT_FOUND` | "Không tìm thấy dự án", không lộ tên dự án |
| Tài khoản hai vai trò | `mixed`: S1 my-group 200 / S1 enrollments 403 / S2 enrollments 200 / S2 my-group 403 `ENROLLMENT_REQUIRED`; tóm tắt giảng viên chỉ S2 | `/courses` OK, `/teacher/courses` OK, `/teacher/courses/S1` → không tìm thấy |
| Leader dự án A, Member dự án B | PATCH A 200, PATCH B 403 | tab Cài đặt có ở A, không có ở B |
| Phiên hết hạn/thu hồi | logout/revoke-all → refresh 401 `INVALID_TOKEN`, access cũ 401 `TOKEN_REVOKED`, đăng nhập lại được | thu hồi giữa phiên → lần điều hướng kế tiếp về `/login`; xóa cookie + reload → `/login` |
| Cô lập phiên | — | đăng xuất `dual`, đăng nhập `outsider` cùng trình duyệt: không còn dữ liệu/email/ID dự án cũ trong storage hay giao diện |

Ghi chú hành vi đã xác minh nhưng chưa nâng thành ca kiểm tra: `GET /api/work/teacher/oversight/projects/?class_id=` trả 200 với danh sách rỗng (không phải 403) cho tài khoản không phụ trách lớp; chỉ khẳng định không lộ dự án. Admin đọc được `GET /classes/{id}/` và `enrollments` của lớp bất kỳ (chưa có tài liệu nói rõ đây là chính sách) — chưa đưa vào ca kiểm tra.

### 10.4 Lỗi
- **Lỗi sản phẩm: 0.** Mọi ca API và giao diện khớp quyền mong đợi; không cần ca hồi quy hay Defect Report.
- **Lỗi harness trong lúc viết T1 (đã sửa trong file T1 mới, không đụng file cũ):**
  - H1: `LoginPage.expect_logged_in` chờ `navigation "Điều hướng chính"`, chỉ đúng với layout sinh viên; layout giảng viên/admin chỉ đặt tên cho thanh bên. T1 dùng `get_by_label("Điều hướng chính").first`. `LoginPage` chưa sửa (đề xuất sửa riêng).
  - H2: kiểm tra "không lộ tên dự án" áp sai cho Member bị chặn ở trang Cài đặt (họ là thành viên nên tên hiện ở breadcrumb là đúng); giới hạn lại cho trường hợp "không tìm thấy".
  - H3: tiêu đề trang nhóm của sinh viên chưa có nhóm là "Thành lập Nhóm Đồ án", không phải tên môn.

### 10.5 Bằng chứng và mức tự động
- Chạy `tests/e2e/run_e2e_tests.ps1` (cả thư mục): 90 passed trong 73,68 s; JUnit và HTML trong `tests/reports/e2e/` (thư mục bị gitignore).
- Tự động hoàn toàn, lặp lại được (seed mới mỗi lần, tag ngẫu nhiên). Cần Docker local + Windows Python có playwright.

### 10.6 Khoảng trống
- Chưa kiểm tra ghi (POST/PATCH/DELETE) cho mọi endpoint của Comment, Sprint, Epic, Label, Member; mới phủ project PATCH, task PATCH, task POST.
- Chưa kiểm tra Integration/GitHub, AI, Notification (service không chạy), Admin ghi (đổi vai trò/khóa) theo ma trận.
- Chưa phủ token hết hạn tự nhiên (TTL) và race refresh nhiều tab; chỉ kiểm tra thu hồi và mất cookie.
- Chưa kiểm tra đa viewport/trình duyệt; Newman, k6 chưa chạy.
- Chưa có đánh giá độc lập bằng Opus; GitNexus và LSP không dùng được trong phiên này.
