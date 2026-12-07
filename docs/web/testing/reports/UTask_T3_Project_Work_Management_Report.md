# Báo cáo T3 — Quản lý Dự án và Công việc

> **Cập nhật phạm vi (cleanup UI/E2E):** toàn bộ 141 test API của T3 (4 file `test_project_lifecycle_api.py`, `test_task_management_api.py`, `test_sprint_lifecycle_api.py`, `test_work_metrics_api.py`) **đã bị xóa** theo quyết định chỉ giữ Browser E2E. **Toàn bộ các mục 1–10 bên dưới là bản ghi lịch sử trước cleanup**: các mô tả về file API "mới", cột `layer`/tách Pass API, "một xfail duy nhất", `roster_group()` và số liệu 292 PASS không còn đúng với cây hiện tại. Hiện còn 15 Browser E2E T3 (PASS) và 2 test component; toàn bộ `tests/e2e` còn 90 Browser E2E PASS. **DEF-T3-01 vẫn là lỗi sản phẩm đã tái hiện độc lập, nhưng test hồi quy `xfail(strict)` của nó đã bị xóa cùng file API; hiện chưa có test tự động bảo vệ.** Ma trận vai trò mục 2 chỉ còn được kiểm bằng UI ở các ca ẩn nút/404 trong `test_project_work_journey_e2e.py`. Helper `work_api_support.py` và seed vẫn giữ vì Browser E2E dùng để chuẩn bị và đối chiếu dữ liệu (không còn `roster_group()`/section roster). Xem [UTask_UI_E2E_Test_Suite_Cleanup_Report.md](UTask_UI_E2E_Test_Suite_Cleanup_Report.md).

Phạm vi: Project, Task/Subtask/Epic/Label/Relation, Board (Kanban), Sprint, Dashboard/metrics, My Work, Comment/Activity ở module Work, chạy qua gateway `http://localhost:8080` (backend Docker cục bộ) và frontend Vite thật (không MSW). Không sửa backend, hạ tầng, hợp đồng, migration hay mã nguồn sản phẩm (`apps/web/src` chỉ thêm 1 file test). Không bật provider GitHub/AI/SMTP/Notification thật. Không commit. Nguồn mã là chuẩn đối chiếu, tài liệu không bị sửa (mâu thuẫn ghi ở mục 6).

## 1. Kết quả

| Chỉ số | Giá trị |
|---|---|
| Test API T3 (4 file `test_*_api.py`, chạy qua gateway bằng tài khoản seed) | 141 test: **140 PASS**, **1 XFAIL** (`strict`, DEF-T3-01), 0 FAIL |
| Test trình duyệt T3 (`test_project_work_journey_e2e.py` 12 + `test_my_work_e2e.py` 3) | 15 test: **15 PASS** |
| Test component T3 (`WorkCacheInvalidation.test.tsx`) | 2 test: **2 PASS** |
| Hồi quy toàn bộ `run_e2e_tests.ps1` | **292 PASS, 1 XFAIL, 0 FAIL** (137 PASS cũ giữ nguyên + 155 PASS T3; chạy trước khi sửa 4 điểm nhỏ do review, xem mục 8) |
| Vitest `--maxWorkers=3` | **124 file / 1376 test PASS** (trước T3: 123 / 1374) |
| `tsc --noEmit` | exit 0 |

JUnit XML có `<property name="case_id">` và `<property name="layer">` cho cả 293 ca; báo cáo HTML có cột mã kịch bản và tách Pass API / Pass trình duyệt (đã kiểm ở dữ liệu thật). Sau review, đã chạy lại riêng `test_work_metrics_api.py`, `test_task_management_api.py` (80 PASS), test component (2 PASS) và `tsc` (exit 0); chưa chạy lại toàn bộ E2E.

## 2. Ma trận vai trò (điểm đã kiểm bằng API)

| Hành động | Trưởng nhóm | Thành viên (được giao) | Thành viên (không được giao) | Giảng viên lớp | Giảng viên khác / ngoài nhóm / admin / đã bị loại |
|---|---|---|---|---|---|
| Tạo / lưu trữ / mở lại Project | Cho phép | 403 | 403 | 403 `TEACHER_MUTATION_RESTRICTED` | 404 (không lộ tồn tại) |
| Sửa `title`, `description_html`, `acceptance_criteria` | Cho phép | 200 | 403 `PERMISSION_DENIED` | 403 `TEACHER_MUTATION_RESTRICTED` | 404 |
| Sửa trường kế hoạch, người thực hiện, epic | Cho phép | 403 `LEADER_PERMISSION_REQUIRED` | 403 | 403 | 404 |
| Tạo Sprint / bắt đầu / đóng / thêm–bớt task | Cho phép | 403 | 403 | 403 | 404 |
| Tạo Label; gắn Label vào task | Cho phép | Tạo: có; gắn: chỉ khi được giao | — | — | 404 |
| Tạo Epic / sửa Epic | Tạo: Trưởng nhóm; sửa: Trưởng nhóm hoặc lead của Epic | 403 nếu không là lead | 403 | — | 404 |
| Bình luận | Có | Có | Có | Có (gắn `is_teacher_feedback=true`) | Admin: 201 nhưng không đọc được task (xem mục 6); còn lại 404 |
| Dashboard / oversight | Đọc dashboard | Đọc | Đọc | Oversight có dữ liệu | Oversight: 200 + danh sách rỗng cho người không phải giảng viên |

## 3. Kịch bản đã kiểm chứng

**API (141 ca)**, `case_id` theo miền:
- Vòng đời Project (`test_project_lifecycle_api.py`, 38): tạo/định danh duy nhất, phạm vi nhóm, lưu trữ/mở lại, đồng bộ thành viên từ Classroom, lọc theo `classroom_group_id` (chỉ giảng viên).
- Task (`test_task_management_api.py`, 57): CRUD, chuyển trạng thái và vị trí cột (409 `VERSION_CONFLICT`, `BOARD_REVISION_CHANGED`), quyền sửa, chặn/bỏ chặn, quan hệ (chu trình `DAG_CYCLE_DETECTED`), Label, Epic, subtask, xóa/khôi phục.
- Sprint (`test_sprint_lifecycle_api.py`, 22): bắt đầu/đóng, `ACTIVE_SPRINT_EXISTS`, `SCOPE_CHANGE_REASON_REQUIRED`, rollover sang sprint đích, snapshot đóng băng.
- Metrics (`test_work_metrics_api.py`, 23): dashboard `work-metrics-v1`, `me/tasks`, `me/overview` (so sánh chênh lệch trước/sau), oversight, activity, danh sách rỗng của kho đính kèm/GitHub.

**Trình duyệt (15 ca)**: cột Board, trạng thái rỗng khi chưa có Sprint (Trưởng nhóm, Thành viên), tạo issue bằng hộp thoại, Thành viên không thấy nút tạo/lưu trữ, chuyển cột bằng menu thẻ và kéo–thả (đối chiếu lại backend, có chờ ghi bền), dashboard khớp API, lưu trữ/mở lại, liên kết trực tiếp tới Project của người ngoài/đã bị loại → "Không tìm thấy", My Work (tab, thẻ Sprint, hành trình trong ứng dụng: hoàn thành task trên Board rồi mở lại My Work không cần tải lại trang).

**Component (2 ca)**: lỗi `409` của một lệnh ghi Work làm cache Board và My Work cũ (invalidate); lỗi `400` không làm vậy.

## 4. Lỗi sản phẩm (Product Defect)

### DEF-T3-01 — Mở lại Project không đồng bộ lại danh sách nhóm; người đã bị loại lấy lại quyền (Mức: Cao)
- **Phân loại**: Product Bug (Đã triển khai ở Backend Work). Ý định thiết kế: Chưa xác minh (không có tài liệu nêu rõ việc bỏ qua Project đã lưu trữ).
- **Tái hiện độc lập** (script riêng ngoài pytest, qua gateway): Trưởng nhóm lưu trữ Project (200) → Classroom loại `member_b` khỏi nhóm (200) → mở lại Project (200) → `GET roster` của Project vẫn `('MEMBER','ACTIVE')`; `member_b` đọc Project 200, đọc danh sách task 200, bình luận 201, và vẫn được gán task.
- **Nguyên nhân (đọc mã)**: `apps/core-service/apps/projects/services/membership.py:112-113` — `synchronize_membership` trả `False` nếu `project.archived_at is not None`; luồng mở lại không bù đồng bộ.
- **Test hồi quy**: `test_member_removed_while_project_was_archived_stays_removed_after_unarchive` (`pytest.mark.xfail(strict=True, reason="DEF-T3-01…")`). Báo cáo là XFAIL, không phải PASS; khi sửa xong test sẽ chuyển XPASS và làm hỏng bản chạy (`strict`) để nhắc gỡ dấu.
- **Không sửa mã sản phẩm** theo quy định T3.

## 5. Phân loại lỗi khác trong T3 (không phải lỗi sản phẩm)

| Mã | Loại | Mô tả | Xử lý |
|---|---|---|---|
| H1 | Test Harness Bug | Hook chụp ảnh khi lỗi dùng tên test đầy đủ làm tên file; id tham số hóa tiếng Việt dài làm Playwright ném `FileNotFoundError` và sập cả phiên (INTERNALERROR) | `conftest.py`: làm sạch và cắt tên file; thêm id ASCII cho test tham số hóa |
| H2 | Test Harness Bug | Test trình duyệt kiểm backend ngay sau khi UI cập nhật lạc quan (3 ca fail ngắt quãng) | Thêm `eventually()` trong `work_api_support.py`; sau 10 s vẫn sai mới là fail |
| H3 | Test Harness Bug | `me/tasks` của `member` tích lũy task giữa các test, làm test phụ thuộc thứ tự | Lọc theo `project_id`; kiểm `me/overview` theo chênh lệch trước/sau |
| H4 | Test Harness Bug | Test component 409 từng PASS giả: handler lỗi đặt sau handler mặc định nên không được dùng | Đặt handler lỗi đầu danh sách, thêm đếm số lần handler được gọi |
| H5 | Test Harness Bug | Kỳ vọng sai ở vài ca (admin có thể bình luận; tiêu đề trạng thái rỗng của Thành viên; khóa phân trang `meta.pagination.next_cursor`; lọc theo nhóm chỉ dành cho giảng viên) | Sửa kỳ vọng theo mã nguồn |
| E1 | Environment Issue | Axes khóa đăng nhập: `AXES_FAILURE_LIMIT=5`, `AXES_COOLOFF_TIME=15 phút`, theo `username` + `ip_address`; khóa cũ của `gv.minh@demo.utask.dev` làm mọi lần đăng nhập trả 429 đến khi hết hạn | Tránh quá 4 lần đăng nhập sai liên tiếp trong bản chạy |

Điều chỉnh nhận định trước đó: giả thuyết "mutation Work không invalidate cache My Work" **sai**. `apps/web/src/lib/query/workWriteHooks.ts:186-191` invalidate cả `workKeys.all` và `myWorkKeys.all`; hành trình trình duyệt xác nhận My Work cập nhật. Cache giảng viên (`teacherKeys`) không bị invalidate bởi lệnh ghi Work; vì giảng viên bị chặn ghi (`TEACHER_MUTATION_RESTRICTED`) nên chưa có kịch bản trong cùng phiên cần điều đó (xem mục 9).

## 6. Khoảng trống hợp đồng / tài liệu (Contract / Doc Gap, không sửa trong T3)

- `contracts/api/work-service.yaml:5021-5034`: `DELETE` task không khai báo body, nhưng runtime yêu cầu `expected_version` trong body.
- Các schema `Patched*` bỏ `required`; YAML không khai báo enum `error.code`.
- `tests/e2e/README.md:42` ghi test GitHub là strict xfail, nhưng `test_user_stories_e2e.py:275-298` không có xfail (README không bị sửa theo yêu cầu).
- `api-specification.md:270-289` ghi mỗi nhóm một Project đang hoạt động, mã nguồn cho phép nhiều Project.
- `docs/web/api-integration.md:360`, `work/README.md:27-29,43` và DG7 trong `docs/system/backend-web-gap-implementation-plan.md` về trường Thành viên được sửa, quyền Label, đường dẫn bắt đầu Sprint không khớp mã nguồn.
- Admin hệ thống bình luận được (201, `is_teacher_feedback=false`) trên Project gắn lớp/nhóm qua `apps/core-service/apps/collaboration/permissions.py:17` (`admin_feedback_access`) nhưng đọc task trả 404; thiết kế có chủ ý nhưng chưa có tài liệu.
- Hành vi quan sát được, không chốt thành yêu cầu: subtask lồng subtask trả 201 (chưa có quy tắc độ sâu), tên Sprint trùng được phép, Sprint không ngày tạo được (chỉ bắt đầu bị từ chối), quan hệ BLOCKS không chặn chuyển trạng thái, bớt task không thuộc Sprint trả 200.
- Oversight trả 200 + rỗng cho người không phải giảng viên: owner đã chấp nhận (mang từ các phiên trước); chưa có bằng chứng trong repo, nên ghi nhận là khoảng trống chính sách, không dùng làm oracle yêu cầu.
- Adapter oversight của giảng viên: nhãn `"sprint-points"`, `memberCount=0`, số đếm theo nhãn "nhóm" thực chất đếm Project (quan sát, không kiểm thành yêu cầu).

## 7. File thay đổi

**Mới**: `tests/e2e/{seed_project_work_fixtures,work_api_support,test_project_lifecycle_api,test_task_management_api,test_sprint_lifecycle_api,test_work_metrics_api,test_project_work_journey_e2e,test_my_work_e2e}.py`, `tests/e2e/pages/{project_info_page,my_work_page}.py`, `apps/web/src/features/projects/WorkCacheInvalidation.test.tsx`, báo cáo này.

**Sửa (chỉ harness)**: `tests/e2e/conftest.py` (fixture `work_world`, `project`, `case_metadata`, `sign_in`; làm sạch tên ảnh), `tests/e2e/render_e2e_report.py` (cột mã kịch bản + tách API/trình duyệt), `tests/e2e/backend_api_support.py` (`seed_project_work_fixtures`), `tests/e2e/pages/{project_board_page,project_backlog_page,__init__}.py`.

Không sửa: Backend, hạ tầng, hợp đồng, migration, `tests/e2e/README.md`, `docs/web/UTask_Master_Audit_Handoff.md`, test T0/T1/T2. Các thay đổi chưa commit từ trước T3 (xlsx, tài liệu T2…) giữ nguyên.

## 8. Review độc lập

- Người review: một agent `reviewer` chạy riêng, chỉ đọc mã. Mô hình: `Chưa xác minh (tự khai)` (hệ thống không cho xác minh mô hình).
- Phát hiện đã xử lý: bỏ khẳng định tautology (`other["id"] != parent["id"]`); chốt mã lỗi cụ thể `422 MEMBER_NOT_ACTIVE` thay cho `>= 400`; đổi tên test chỉ kiểm danh sách rỗng cho đúng nội dung (không còn khẳng định "gated"); test component phủ định nay xác nhận lỗi 400 đã tới client trước khi kết luận.
- Phát hiện giữ lại: (a) `roster_group()` cạn sau 24 nhóm sẽ ném `StopIteration` (hiện dùng 11); (b) mỗi phiên pytest seed thêm người dùng/lớp, không teardown và không tái dùng seed; (c) khẳng định oversight rỗng cho người không phải giảng viên đang là hành vi quan sát (mục 6); (d) kế hoạch ban đầu có `MyWorkInvalidation.test.tsx` và nhiều test component hơn — không thực hiện vì `RealMyWork.test.tsx` đã phủ invalidation My Work và mục 5 đã đính chính giả thuyết, nên T3 chỉ có 2 test component.
- Review xác nhận: chỉ có một xfail (strict, đúng với `membership.py:113`), không có skip ẩn, test độc lập thứ tự (mỗi test tạo Project riêng, test roster dùng nhóm riêng), tên theo `test_<behavior>_<expected_result>`.

## 9. Chưa xác minh / hạn chế

| Hạng mục | Trạng thái |
|---|---|
| Tải tệp lên R2 (`CORE_STORAGE_ADAPTER=R2Storage`) | `Chưa xác minh` (BLOCKED, không dùng provider thật) |
| GitHub (kết nối/link/PR) | GATED (`WORK_GITHUB_CONNECTION_ENABLED=false`); chỉ kiểm GET trả danh sách rỗng |
| AI đề xuất / apply | GATED (`WORK_AI_ADAPTER=UnavailableProposals`); không thực thi |
| Thông báo / SMTP | `Chưa xác minh` |
| Trạng thái CANCELLED trong mẫu số dashboard | `Chưa xác minh` — không API nào tạo trạng thái CANCELLED (workflow mặc định 5 trạng thái) |
| `reparent_task` | `Chưa triển khai` ở tầng route (không có endpoint) |
| Invalidate cache giảng viên (`teacherKeys`) sau lệnh ghi Work | `Chưa xác minh` — không có kịch bản cùng phiên |
| Quyền Teacher thực hiện bình luận phản hồi trên Board bằng UI | `Chưa xác minh` (chỉ kiểm API) |
| Hành vi lệnh kéo–thả trên trình duyệt thật khác Chromium | `Chưa xác minh` (chỉ Chromium qua Playwright) |
| Tải (số Project/task lớn), concurrency đồng thời | `Chưa xác minh` |
| GitNexus, LSP | Không khả dụng trong phiên; kiểm tĩnh bằng `tsc` và đọc mã |

Carry-over (không thuộc T3): O2 (toast duyệt đề tài của giảng viên không hiện), O3 (gợi ý nút tạo khi LOCKED sai), O4 (LOCKED vẫn cho Trưởng nhóm chuyển/loại/đổi tên). Oversight rỗng cho người không phải giảng viên: owner đã chấp nhận.

## 10. Cách chạy lại

- Một file (từ `tests/e2e`): `python -m pytest <file> -c pytest.ini -q --tb=short -p no:cacheprovider`.
- Toàn bộ: `powershell -File tests/e2e/run_e2e_tests.ps1` (một runner tại một thời điểm, cổng 5174). Báo cáo: `tests/reports/e2e/e2e-summary.html`, `e2e-junit.xml`.
- Component: `node node_modules/vitest/vitest.mjs run --maxWorkers=3 <đường dẫn>` từ `apps/web`.
- Tránh quá 4 lần đăng nhập sai liên tiếp cho cùng tài khoản/IP (E1).
