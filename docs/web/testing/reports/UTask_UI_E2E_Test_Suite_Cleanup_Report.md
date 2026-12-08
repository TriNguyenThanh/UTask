# Báo cáo dọn dẹp bộ test: chỉ giữ UI / Browser E2E

Phạm vi: các test API-only được thêm trong T0–T3 trong `tests/e2e` đã bị loại bỏ theo quyết định của chủ dự án (chỉ giữ UI Automation / Browser E2E bằng Playwright). Không sửa mã nguồn sản phẩm (`apps/web/src`), Backend, hạ tầng, hợp đồng, migration, Postman/Newman. Không commit, không checkout/reset/clean/stash.

Nhãn trạng thái: `Đã triển khai`, `Một phần`, `Chưa triển khai`, `Chưa xác minh`.

## 1. Trạng thái nền

- Nhánh `feat/frontend-improvement`, HEAD `1741db1`; toàn bộ thay đổi chưa commit.
- Tracked trong `tests/e2e` trước cleanup (giữ nguyên, không xóa file nào): `README.md`, `conftest.py`, `pages/*`, `pytest.ini`, `render_e2e_report.py`, `requirements*`, `run_e2e_tests.ps1`, `seed_e2e_fixtures.py`, `test_user_stories_e2e.py`.
- Các file T0–T3 còn lại là untracked. Bản sao lưu trước khi xóa nằm ngoài repo: `~/utask_e2e_cleanup_backup_20261206_201609` (`e2e/` và `docs/`).

## 2. Cách phân loại

Dùng AST trên mọi `test_*.py`: một test là **Browser E2E** nếu dùng fixture `page`/`browser`/`sign_in`, gọi `new_context(` hoặc `.goto(`; ngược lại là **API-only**. Đối chiếu với `pytest --collect-only` trước (293 ca) và sau (90 ca). Helper dùng API để seed/xác minh trạng thái *bên trong* test trình duyệt không bị coi là test API (TEST_SETUP / UI_WITH_API_VERIFICATION).

## 3. Số liệu trước và sau (Đã xác minh bằng collect-only)

| File | Giai đoạn | Browser (giữ) | API-only (xóa) |
|---|---|---|---|
| `test_user_stories_e2e.py` (có từ trước T0) | T0 | 6 | 0 |
| `test_role_authorization_e2e.py` | T1 | 44 | 55 |
| `test_classroom_group_lifecycle_e2e.py` | T2 | 25 | 7 |
| `test_project_lifecycle_api.py` (xóa file) | T3 | 0 | 39 |
| `test_task_management_api.py` (xóa file) | T3 | 0 | 57 |
| `test_sprint_lifecycle_api.py` (xóa file) | T3 | 0 | 22 |
| `test_work_metrics_api.py` (xóa file) | T3 | 0 | 23 |
| `test_project_work_journey_e2e.py` | T3 | 12 | 0 |
| `test_my_work_e2e.py` | T3 | 3 | 0 |
| **Tổng** | | **90** | **203** |

293 ca trước cleanup (292 PASS + 1 XFAIL) → 90 ca sau cleanup. Phép đối chiếu: T0–T2 cũ = 75 browser + 62 API = 137; T3 = 15 browser + 141 API = 156; 137 + 156 = 293.

**Tách bạch kết quả:** các số PASS trong báo cáo T0–T3 là kết quả **lịch sử trước cleanup**, trong đó phần lớn là test API. Chỉ số ở mục 7 là kết quả Browser E2E hiện hành.

## 4. Test đã xóa

- 4 file API-only xóa nguyên: `test_project_lifecycle_api.py`, `test_task_management_api.py`, `test_sprint_lifecycle_api.py`, `test_work_metrics_api.py` (141 ca).
- `test_role_authorization_e2e.py`: xóa 15 hàm API-only (55 ca): ma trận quyền API theo vai trò, `PROTECTED_PATHS`, oversight `classroom_group_ids`, thu hồi phiên/`TOKEN_REVOKED` qua API, v.v.; dữ liệu `PROTECTED_PATHS`/`PROJECT_READ` đi kèm.
- `test_classroom_group_lifecycle_e2e.py`: xóa 7 test API: `test_import_endpoint_rejects_oversize_empty_and_unauthorized_requests`, `test_sole_leader_leaves_only_with_dissolve_confirmation_api`, và 5 test N01–N05 (lớp đã đóng, mã mời, cài đặt lớp, khóa không `force`, lệnh vòng đời lớp theo giáo viên).
- Danh sách hàm bị xóa lấy từ `/tmp/collect_before.txt` và AST; reviewer độc lập xác nhận không hàm nào dùng fixture/thao tác trình duyệt (116 hàm = 203 ca).

## 5. Test giữ lại (90 ca Browser E2E)

| File | Ca | Nội dung |
|---|---|---|
| `test_user_stories_e2e.py` | 6 | Đăng nhập sai/đúng, US-01…US-05 (không đổi) |
| `test_role_authorization_e2e.py` | 44 | Ma trận UI theo URL trực tiếp (32), tab Cài đặt theo vai trò (4), khách quay lại `returnTo` (5), đổi tài khoản, phiên bị thu hồi, mất cookie |
| `test_classroom_group_lifecycle_e2e.py` | 25 | Tạo lớp, nhập danh sách `.xlsx` (hợp lệ/không hợp lệ), tạo/tham gia nhóm bằng mã, đề tài, rời/giải thể nhóm, khóa/mở khóa lớp |
| `test_project_work_journey_e2e.py` | 12 | Board, tạo/kéo thả issue, dashboard, lưu trữ/khôi phục dự án, 404 với người ngoài dự án |
| `test_my_work_e2e.py` | 3 | Nhóm công việc theo hạn, thẻ sprint, cập nhật sau khi hoàn thành trên board |

Đã triển khai. Lý do giữ: mỗi ca điều khiển Chromium thật trên backend Docker thật và không bị nới assertion (reviewer so với bản sao lưu: không assertion nào bị yếu đi).

Thay đổi trong test giữ lại: `test_sole_leader_can_dissolve_group_from_ui` trước đây dựa vào `journey["s7_group_id"]` do test API đã xóa tạo. Nay tự tạo nhóm một trưởng nhóm bằng `_create_group_api(...)` (chỉ để chuẩn bị dữ liệu), thao tác và assertion UI không đổi, vẫn gán `journey["s7_group_id"]` ở cuối cho các ca sau.

## 6. Phụ thuộc giữ lại và mã đã bỏ

Giữ (Browser E2E cần): fixture `work_world`, `project`, `sign_in`, `e2e_fixtures`, `vite_base_url`, `screenshot_dir` trong `conftest.py`; `backend_api_support.py`; `work_api_support.py` (`ok`, `eventually`, `today_vn`, `WorkProject`, `WorkWorld`); seed `seed_e2e_fixtures.py`, `seed_authorization_fixtures.py`, `seed_classroom_lifecycle_fixtures.py`, `seed_project_work_fixtures.py`; `student_import_files.py`; Page Objects; `ApiSession`/`_api`/`_email` trong test phân quyền (chuẩn bị trạng thái cho ca phiên bị thu hồi).

Đã bỏ: `roster`, `roster_group`, `classroom_roster_change` trong `work_api_support.py`; section roster và `closed` cùng khóa `roster`/`closed` trong `seed_project_work_fixtures.py`; thuộc tính `layer` của `case_metadata` trong `conftest.py`; `LAYER_LABELS`, cột layer và thẻ Pass API/trình duyệt trong `render_e2e_report.py` (ghi chú luôn là "Đạt kỳ vọng trên trình duyệt Chromium").

Thêm: guard `pytest_collection_modifyitems` trong `conftest.py` ném `pytest.UsageError` nếu có test không dùng `page`/`browser`, ngăn test API quay lại bộ này. Reviewer ghi nhận guard hủy cả phiên thay vì chỉ fail một ca và chặn cả test đơn vị cho harness; giữ nguyên có chủ đích.

Đã chuẩn hóa CRLF → LF cho `conftest.py`, `render_e2e_report.py`, `pages/__init__.py`, `pages/project_board_page.py` (git HEAD dùng LF; trước đó `git diff --check` báo ghi lại toàn file).

## 7. Kết quả hồi quy (hiện hành)

| Kiểm tra | Kết quả |
|---|---|
| `pytest --collect-only` | 90 ca, tất cả có `page`/`browser`; guard đạt |
| `run_e2e_tests.ps1` (toàn bộ) | **90 passed, 0 failed, 0 xfail**, 165,78 s |
| Kiểm import không dùng (AST) trên `tests/e2e` | sạch |
| `tsc --noEmit` (`apps/web`) | exit 0 |
| Vitest `src/features/projects`, `my-work`, `courses` | 53 file / 520 test PASS |
| `git diff --check -- tests docs` | sạch (sau chuẩn hóa LF) |

Lưu ý: bản chạy 90 PASS thực hiện trước bước chuẩn hóa LF; sau đó chỉ chạy lại `--collect-only` (90 ca) và biên dịch, không chạy lại toàn bộ trình duyệt (nội dung không đổi).

## 8. Khoảng trống phủ sóng (mất cùng test API, chưa có test trình duyệt tương đương)

1. **DEF-T3-01** (unarchive không đồng bộ lại roster Classroom, người đã bị loại lấy lại quyền; `apps/core-service/apps/projects/services/membership.py:112-113`): lỗi sản phẩm vẫn tồn tại, test hồi quy `xfail(strict)` đã bị xóa, hiện không có test tự động bảo vệ. Mức Cao.
2. Idempotency: thiếu key, phát lại, dùng lại key với payload khác (project/task/sprint start).
3. Khóa lạc quan: `expected_version` cũ/thiếu.
4. Đồng bộ thành viên Classroom → Work cùng giao dịch, `MEMBER_NOT_ACTIVE`.
5. Sprint: `ACTIVE_SPRINT_EXISTS`, rollover khi đóng, snapshot bất biến.
6. Ma trận 403/404 và `TEACHER_MUTATION_RESTRICTED`/`LEADER_PERMISSION_REQUIRED`, whitelist trường của thành viên.
7. T2: `CLASS_NOT_OPEN`, thu hồi mã mời, `GROUP_CAPACITY_CONFLICT`, `CLASS_CODE_EXISTS`.
8. T1: oversight `classroom_group_ids` không nới được phạm vi; thu hồi phiên/`TOKEN_REVOKED` ở mức API.

Postman/Newman và test Backend có sẵn không bị chạm (không có thay đổi trong `git status`); khoảng trống trên có thể do chúng bù hoặc không: `Chưa xác minh`.

## 9. Tài liệu

- Banner phạm vi (khối trích dẫn đầu file, trỏ về báo cáo này) đã thêm vào: `UTask_Full_System_Test_Plan_v1.md`, `UTask_Full_System_Test_Report_T0.md`, `UTask_T0_T1_Acceptance_Report.md`, `UTask_T2_Classroom_Group_Lifecycle_Report.md`, `UTask_T3_Project_Work_Management_Report.md`. Banner T3 được mở rộng để coi toàn bộ mục 1–10 là lịch sử, theo góp ý của reviewer. Thân các báo cáo cũ giữ nguyên để làm bản ghi lịch sử.
- `docs/web/UTask_Master_Audit_Handoff.md` không bị sửa.
- `tests/e2e/README.md` **chưa cập nhật** (theo quyết định ở T3) và hiện lỗi thời: còn mô tả ca xfail strict `test_us01_issue_panel_displays_github_links_real_mode` theo BUG-01 và không nêu quy tắc browser-only. Đề xuất cập nhật ở lần sau.

## 10. Danh sách thay đổi tệp

- Xóa (untracked, có sao lưu): 4 file `test_*_api.py` nêu ở mục 4.
- Sửa trong cleanup: `tests/e2e/conftest.py`, `render_e2e_report.py`, `work_api_support.py`, `seed_project_work_fixtures.py`, `test_role_authorization_e2e.py`, `test_classroom_group_lifecycle_e2e.py`, `pages/__init__.py`, `pages/project_board_page.py` (chỉ chuẩn hóa dòng cuối), 5 tài liệu mục 9.
- Thêm: báo cáo này.
- Không sửa: `apps/web/src`, backend, infra, contracts, migrations, Postman/Newman.

## 11. Kết quả reviewer độc lập (`CleanupReviewer`, mô hình: `Chưa xác minh (tự khai)`)

Kết luận xác nhận: không mất ca browser; 116 hàm / 203 ca bị xóa đều là API-only; assertion giữ lại nguyên vẹn; không còn tham chiếu lủng; guard đúng. Phát hiện và xử lý:

| Mức | Phát hiện | Xử lý |
|---|---|---|
| Cao | Link tới báo cáo này chưa tồn tại | Đã tạo báo cáo |
| Cao | Mất hồi quy DEF-T3-01 | Ghi rõ ở mục 8 và banner T3; không thêm test vì ngoài phạm vi |
| Trung bình | Mục 7–9 báo cáo T3 vẫn mô tả harness đã bỏ | Banner T3 mở rộng: mục 1–10 là lịch sử |
| Thấp | Guard `UsageError` hủy cả phiên | Giữ có chủ đích |
| Thấp | Tham số chết `status`/`with_ex_member`/`with_outsider` trong `build_group` (`seed_project_work_fixtures.py`) | Chưa xử lý, vô hại |
| Thấp | Seed dữ liệu không còn test dùng (`task_a/b`, `group_a/b`, `class_s2` trong `seed_authorization_fixtures.py`) | Chưa xử lý, tránh đổi seed đang ổn định |
| Thấp | Nhiễu diff do CRLF→LF | Đã chuẩn hóa; diff thực chỉ còn thay đổi thật |

## 12. Chưa xác minh / lưu ý

- `apps/web/src/features/courses/lib/groupErrors.ts` làm `git diff --check` báo khoảng trắng cuối dòng (CR, 2 dòng) từ trước cleanup, ngoài phạm vi, không sửa.
- GitNexus và LSP không dùng được trong phiên này; kiểm tra bằng AST, pytest collect-only và chạy thực tế.
- Không chạy lại toàn bộ Browser E2E sau chuẩn hóa LF (xem mục 7).
- Mỗi phiên pytest seed người dùng/lớp mới, không dọn; dữ liệu staging cục bộ tích lũy.
