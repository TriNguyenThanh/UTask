# Báo cáo T2 — Vòng đời lớp học và nhóm

> **Cập nhật phạm vi (cleanup UI/E2E):** số liệu "32 test, 137 PASS" bên dưới là **kết quả lịch sử trước cleanup**. Trong 32 test T2 có 7 ca API-only (J04_API, J10 qua API, N01–N05) đã bị loại; còn **25 ca trình duyệt** (J01–J15 dạng UI, N06 và các test hồi quy DEF-T2-01/DEF-T2-02 được giữ nguyên). Bước tạo nhóm của J10 nay do chính test UI chuẩn bị qua API (API chỉ để seed). Các hành vi chỉ từng được kiểm bằng API (mã lỗi `SOLE_LEADER_DISSOLVE_REQUIRED` ở tầng backend, `CLASS_NOT_OPEN`, thu hồi mã mời, `GROUP_CAPACITY_CONFLICT`, `CLASS_CODE_EXISTS`, quyền lệnh lớp theo giảng viên) hiện không còn kiểm tự động. Xem [UTask_UI_E2E_Test_Suite_Cleanup_Report.md](UTask_UI_E2E_Test_Suite_Cleanup_Report.md).

Phạm vi: hành trình Giảng viên → Sinh viên → Trưởng nhóm → Thành viên → Giảng viên, cộng các ca phủ định quan trọng. Chạy trên backend Docker cục bộ (gateway `http://localhost:8080`) và frontend Vite thật (không MSW). Không sửa backend, hạ tầng, hợp đồng hay migration. Đợt kiểm thử đầu không sửa `apps/web/src`; hai lỗi sản phẩm phát hiện được đã sửa ở Frontend (mục 10). Không commit.

## 1. Kết quả

| Chỉ số | Giá trị |
|---|---|
| Test T2 (`test_classroom_group_lifecycle_e2e.py`) | 32 test: **32 PASS**, 0 XFAIL, 0 FAIL, 0 BLOCKED (sau khi sửa DEF-T2-01/02; trước đó 29 PASS + 2 XFAIL) |
| Hồi quy T0/T1 + T2 (`run_e2e_tests.ps1`) | **137 PASS**, 0 XFAIL, 0 FAIL (trước khi sửa: 134 PASS + 2 XFAIL) |
| Nhóm kịch bản | J01–J15 hành trình, N01–N07 phủ định; J10 UI và file XLSX cắt dở/độc hại từng là test tái hiện lỗi (XFAIL), nay là test thường |

Hai test từng là XFAIL (J10 UI và file XLSX cắt dở) nay là test thường và PASS; xem mục 10. Các mục bên dưới giữ nguyên mô tả tại thời điểm phát hiện lỗi.

## 2. Ma trận vai trò

| Hành động | Giảng viên (lớp mình) | Giảng viên khác | Sinh viên chưa vào lớp | Thành viên | Trưởng nhóm |
|---|---|---|---|---|---|
| Tạo lớp / sửa lớp / đóng–mở | Cho phép (J01, J14, N01) | 404 (J01, N05) | 403 (N05) | 403 | 403 |
| Nhập danh sách sinh viên | Cho phép (J02, J04) | 404 | — | 403 | 403 |
| Tạo nhóm | — | — | Không tìm thấy lớp (J05) | Cho phép nếu chưa có nhóm, trùng → 409 `ALREADY_IN_GROUP` | — |
| Mã mời, chuyển quyền, loại thành viên, sửa đề tài | — | — | — | 403 `LEADER_PERMISSION_REQUIRED` (J07) | Cho phép (J06, J09, N07) |
| Duyệt đề tài | Cho phép (J08) | 404 | — | 403 | 403 |
| Chốt / mở lại lập nhóm | Cho phép (J11, J13) | 404 | 403 | 403 | 403 |
| Đọc thành viên nhóm khác | Cho phép | 404 | 404 | 404 | — |
| Khách chưa đăng nhập | — | — | 401 `AUTHENTICATION_REQUIRED` (J04_API, N05) | | |

## 3. Kịch bản nghiệp vụ đã kiểm chứng

Hành trình (một lớp dùng chung, thứ tự cố định; thao tác chính qua UI, sau đó đối chiếu API và dữ liệu sau khi tải lại hoặc đăng nhập vai trò khác):

- J01 Giảng viên tạo lớp qua UI với môn học mới, nhóm 2–3 người; giảng viên khác không thấy lớp.
- J02 Nhập file XLSX thật (cột MSSV/Email/Họ/Tên, chỉ email, chỉ MSSV viết thường): 6 sinh viên vào lớp, danh sách còn nguyên sau khi tải lại.
- J03 Bảy loại file lỗi bị từ chối trước khi gửi bất kỳ request nào: sai đuôi, rỗng, thiếu cột định danh, chỉ có tiêu đề, byte rác đặt tên `.xlsx`, hơn 2000 dòng, lớn hơn 1 MB.
- J04 CSV hỗn hợp (dấu `;`): trùng trong file, email sai, thiếu định danh, email giảng viên, MSSV không tồn tại, email–MSSV xung đột; 2 dòng hợp lệ vào lớp, nhập lại không nhân đôi; gửi lại cùng `Idempotency-Key` trả đúng kết quả cũ.
- J04_API 101 dòng → 400, danh sách rỗng → 400, thiếu khóa → `IDEMPOTENCY_KEY_REQUIRED`, sinh viên 403, giảng viên khác 404, khách 401.
- J05–J06 Sinh viên tạo nhóm và thành Trưởng nhóm; vào nhóm bằng mã mời (mã sai báo lỗi); người thứ 4 bị `GROUP_FULL`.
- J07 Thành viên không có điều khiển của Trưởng nhóm; backend từ chối đủ lệnh.
- J08 Đề tài: nháp → nộp → giảng viên yêu cầu sửa → nộp lại → duyệt; đề tài đang chờ duyệt không sửa được; thành viên chỉ đọc.
- J09 Trưởng nhóm còn thành viên: nút "Rời nhóm" bị khóa, API `LEADER_SUCCESSOR_REQUIRED`; chuyển quyền qua UI; phiên bản cũ → `VERSION_CONFLICT`; Trưởng nhóm cũ rời nhóm.
- J10 Trưởng nhóm duy nhất: `SOLE_LEADER_DISSOLVE_REQUIRED`; có `dissolve_if_sole_member` thì nhóm chuyển ARCHIVED và sinh viên lập nhóm lại được (API). Giao diện giải thể: J10_UI (DEF-T2-01, đã sửa, mục 10).
- J11 Chốt lập nhóm: mặc định → 409 `GROUPING_PRECONDITIONS_UNMET`; UI hỏi xác nhận lần hai, Hủy giữ nguyên FORMING, chỉ khi xác nhận mới gửi `force:true` (dãy request `false,false,true`); chốt lại là idempotent.
- J12 Khi LOCKED: nút tạo nhóm bị khóa; tạo/vào/mời/rời đều `GROUPING_LOCKED`; giảng viên vẫn điều chỉnh thành viên nhưng không vượt sức chứa.
- J13 Mở lại: thiếu lý do 400, sinh viên 403, giảng viên khác 404, phiên bản cũ 409; sau mở lại sinh viên tạo nhóm qua UI.
- J14 `VERSION_CONFLICT` hiển thị đúng trên UI (lớp và nhóm), không ghi đè dữ liệu.
- J15 Số liệu cuối khớp giữa các vai trò: số nhóm/sinh viên trên UI, `unassigned = enrolled − grouped`, ranh giới truy cập giữa các nhóm.
- N01 Lớp CLOSED: tạo/vào/rời/chốt đều `CLASS_NOT_OPEN`; mở lại thì khôi phục.
- N02 Mã mời bị thay hoặc tắt → 404, mã mới dùng được.
- N03 `GROUP_CAPACITY_CONFLICT`, min>max 400, ngày đảo ngược 400, trùng mã lớp 409.
- N04 Nhóm thiếu người → unmet; đủ điều kiện thì chốt không cần `force`.
- N05 Lệnh quản lý lớp: sinh viên 403, giảng viên khác 404, khách 401, trạng thái không đổi.
- N06 XLSX có MSSV là ô số và tên tiếng Việt có dấu: payload tới backend đúng `student_id` dạng chuỗi và tên, danh sách hiển thị đúng.
- N07 Trưởng nhóm loại thành viên qua UI; người bị loại tạo/vào nhóm khác được.

Các quyết định của chủ sản phẩm: (2) chốt có `force` chỉ sau xác nhận rõ — J11/N04; (3) chuyển quyền trước khi rời — J09; (4) giải thể khi là thành viên duy nhất — API đạt (J10), UI đạt sau khi sửa DEF-T2-01 (J10_UI); (5) XLSX thật — J02/J03/N06; (6) không kiểm thử nhà cung cấp thông báo — đúng.

## 4. Lỗi sản phẩm (Product Defect)

| Mã | Mức | Mô tả | Tái hiện |
|---|---|---|---|
| DEF-T2-01 | Trung bình — **Đã sửa** (mục 10) | Khi phát hiện: giao diện không có đường giải thể nhóm. Nút "Rời nhóm" của Trưởng nhóm duy nhất bị khóa (`disabled={team.isLeader}`); frontend không bao giờ gửi `dissolve_if_sole_member`. Mâu thuẫn quyết định 4 ở phía UI; API đã hỗ trợ. | `test_sole_leader_can_dissolve_group_from_ui` (từng XFAIL strict, nay PASS). Phần API: `test_sole_leader_leaves_only_with_dissolve_confirmation_api` PASS. |
| DEF-T2-02 | Cao (trình duyệt treo) — **Đã sửa** (mục 10) | Khi phát hiện: chọn file `.xlsx` bị cắt dở (120 byte đầu của file hợp lệ) làm trang nhập sinh viên đứng ở "Đang đọc file…" và tab không phản hồi. File hợp lệ và byte rác không treo. Nguyên nhân gốc ban đầu là suy luận; đã xác minh ở mục 10. | `test_truncated_xlsx_shows_a_readable_error_instead_of_staying_in_reading_state` (từng XFAIL strict, nay PASS) và `test_xlsx_with_unterminated_deflate_stream_is_stopped_without_freezing_the_page` (mới, PASS). |

Quan sát nhẹ (không có test khẳng định):
- O2: sau khi giảng viên duyệt đề tài, form unmount nên toast "Đã lưu kết quả xét duyệt đề tài." không hiện dù API trả 200; trạng thái và nhận xét vẫn hiển thị.
- O3: khi lớp LOCKED, nút "Tạo nhóm mới" bị khóa nhưng gợi ý nói "Môn học không cho phép sinh viên tự tạo nhóm." thay vì lý do đã chốt lập nhóm (suy ra từ `CourseTeamRoute.tsx`, chưa khẳng định bằng test).
- O4 (câu hỏi chính sách): khi LOCKED, Trưởng nhóm vẫn chuyển quyền, loại thành viên, đổi tên nhóm được (API 200). Chỉ chặn sinh viên vào/tạo/rời.

## 5. Khoảng trống chính sách Backend (Backend Policy Gap — tách khỏi lỗi sản phẩm)

- Endpoint oversight của giảng viên không chặn theo vai trò: tài khoản không có nhóm thuộc quyền trả 200 với danh sách rỗng, trong khi endpoint tóm tắt giảng viên anh em trả 403. Chủ sản phẩm chấp nhận tạm thời; không đổi kỳ vọng thành 403 và không sửa backend. Nằm ở T1 (`test_role_authorization_e2e.py`), không thuộc file T2.

## 6. Khoảng trống phủ

- Không kiểm thử: Notification, GitHub, AI, SMTP, Newman, k6, nhiều viewport.
- Phân tích XLSX chỉ ở phía client (thư viện `xlsx`, sheet đầu); backend nhận JSON tối đa 100 dòng mỗi lô.
- Chưa có E2E cho: duyệt/từ chối/hủy yêu cầu tham gia nhóm; giao diện "Điều chỉnh nhóm" của giảng viên (chỉ phủ qua API); "Loại khỏi lớp"; lưu trữ lớp; vai trò quản trị trên dữ liệu lớp; chia lô trên 100 dòng qua UI (chỉ phủ API 101 → 400 và giới hạn 2000 dòng của UI); alias tiêu đề ngoài MSSV/Email/Họ/Tên; `.xls`/`.xlsm`.
- Nhập danh sách tạo tài khoản thật cho email chưa có; dữ liệu seed không có bước dọn nên còn lại trong DB cục bộ (mỗi lần chạy dùng tag ngẫu nhiên nên không đụng nhau).
- Sự cố môi trường: Docker Desktop tự dừng giữa chừng khi đang xử lý DEF-T2-02 (có thể do tiến trình trình duyệt treo, `[CHƯA XÁC MINH]`); đã khởi động lại và chạy lại toàn bộ hồi quy.

## 7. File thay đổi

Mới:
- `tests/e2e/test_classroom_group_lifecycle_e2e.py`
- `tests/e2e/seed_classroom_lifecycle_fixtures.py` (chỉ tạo tài khoản)
- `tests/e2e/student_import_files.py` (tạo XLSX/CSV)
- `tests/e2e/backend_api_support.py` (đổi tên từ `authorization_support.py` vì giờ dùng chung cho T1 và T2; thêm `run_seed_script`, `seed_lifecycle_fixtures`, `ApiResult.data`, `ApiSession.write`); đã cập nhật import ở `test_role_authorization_e2e.py` và hai báo cáo T0/T1.
- Báo cáo này.

Từ trước (T0/T1, chưa commit): `tests/e2e/seed_authorization_fixtures.py`, `tests/e2e/test_role_authorization_e2e.py`, ba file harness đã sửa.

Sửa lỗi sản phẩm (mục 10), chỉ trong Frontend:
- Mới: `apps/web/src/features/teacher/lib/{xlsxContainerCheck,xlsxParse,xlsxWorker,xlsxReader}.ts`, `xlsxReader.test.ts`, `apps/web/src/test/inlineXlsxWorker.ts`.
- Sửa: `csvImport.ts`, `lib.test.ts`, `TeacherSetup.test.tsx`, `TeacherStudentImportRoute.tsx`, `vite.config.ts`, `useGroupCommands.tsx`, `CourseTeamRoute.tsx`, `GroupActions.test.tsx`, `groupErrors.ts`, `ReasonDialog.tsx`, `lib/api/classroom/{endpoints.ts,commands.test.ts}`, `lib/query/classroomHooks.ts`, `docs/web/api-integration.md`; E2E: `student_import_files.py`, `test_classroom_group_lifecycle_e2e.py`.

Không đụng tới: `infra/`, `contracts/`, `apps/core-service`, migration, file env, `docs/web/UTask_Master_Audit_Handoff.md`.

## 8. Review độc lập

Chạy bằng `agent: reviewer` (tự báo `anthropic/claude-opus-5`), 21 phát hiện (8 major, 13 minor), kết luận quyết định 2–4 được phủ chắc. Đã xử lý:

| Phát hiện | Xử lý |
|---|---|
| Kiểm tra "đề tài đang chờ không sửa được" pass vì sai lý do (`VERSION_CONFLICT`) | Dùng version hiện tại, khẳng định mã khác `VERSION_CONFLICT` |
| Khoảng `status in (403, 404)` quá rộng (3 chỗ) | Ghim nhãn chính xác; thực tế `my-group` của người ngoài lớp là `404 RESOURCE_NOT_FOUND` (khác giả định của reviewer là 403) |
| Nhánh `if False else` thừa; biến chết; hằng số không dùng | Xóa |
| xfail bao cả bước chuẩn bị (khi test còn là XFAIL) | `raises=AssertionError` + bọc điều kiện đầu bằng `RuntimeError`; đã gỡ cùng với xfail khi lỗi được sửa |
| Tên test mang số thứ tự J##/N## (vi phạm quy tắc đặt tên) | Đổi sang tên theo hành vi; giữ `case_id` để truy vết |
| `authorization_support.py` sai tên theo trách nhiệm | Đổi thành `backend_api_support.py` |
| Builder XLSX không tạo được MSSV dạng số | Hỗ trợ ô số; thêm N06 (MSSV số + tên có dấu) |
| Chưa có ca dương tính cho nút "Loại" | Thêm N07 |
| "Nhập lại idempotent" chưa thử `Idempotency-Key` | Thêm lần gửi lại cùng khóa; so sánh kết quả giống nhau (khóa phải là UUID, phát hiện khi chạy) |
| Dòng trùng email chưa được khẳng định | Khẳng định thông báo và bộ đếm "Dòng trùng" |
| Khách chỉ kiểm `401` | Ghim `401 AUTHENTICATION_REQUIRED` |
| `get_by_role("status")` không giới hạn | Giới hạn trong vùng "Mã mời nhóm" |
| Dữ liệu file lỗi dựng lúc thu thập | Chuyển sang hàm dựng lười |
| Lỗi J01 gây 14 lỗi dây chuyền | `pytest.skip` khi chưa có lớp |
| Ca "xlsx hỏng" chỉ khớp tiêu đề chung | Ca byte rác khớp "Thiếu cột định danh"; ca cắt dở tách thành DEF-T2-02 |
| `wait_for_timeout(500)` | Thay bằng `networkidle` |

Chưa xử lý: các khẳng định chuỗi tiếng Việt vẫn gắn vào giao diện hiện tại (đã chủ ý, là hợp đồng hiển thị); ca file lớn 1 MB vẫn dựng trong bộ nhớ lúc chạy (không còn lúc thu thập).

## 9. Chưa xác minh / hạn chế

- GitNexus và LSP không khả dụng; không chạy phân tích đồ thị.
- Frontend sau khi sửa lỗi: `tsc --noEmit` exit 0, `vite build` thành công, vitest toàn bộ với `--maxWorkers=3` **123 file / 1374 test PASS** (chạy trên trạng thái cuối). Mốc T0/T1 trước đó: 122 file / 1360 test.
- Lỗi tái hiện cũ đã gỡ xfail; không còn test XFAIL nào trong T0/T1/T2.
- Nguyên nhân gốc DEF-T2-02 đã được xác minh bằng node và bản sao có instrument của thư viện (mục 10), không còn là suy luận.

## 10. Xử lý lỗi sản phẩm (cập nhật)

Phạm vi: chỉ Frontend (`apps/web`) và test liên quan; không sửa Backend, hạ tầng, hợp đồng.

| Mã | Trạng thái | Nguyên nhân gốc đã xác minh | Cách xử lý |
|---|---|---|---|
| DEF-T2-02 | **Đã sửa** | SheetJS `xlsx` 0.20.3 (`xlsx.mjs`, `parse_zip`) không kiểm tra đã tìm thấy End-of-Central-Directory (EOCD). File cắt dở cho `fcnt`/offset rác, rồi bộ giải nén `inflate` viết bằng JS lặp vô hạn khi luồng deflate hết dữ liệu (đọc quá cuối buffer ra 0, vòng `while((header&1)==0)` không kết thúc). Đã tái hiện bằng node: cắt 120 và 300 byte treo; cắt 800/1200 byte báo lỗi. Một luồng deflate kết thúc bằng `Z_SYNC_FLUSH` (không có khối cuối) trong container zip hợp lệ cũng treo, nên chỉ kiểm tra container là chưa đủ. | `xlsxContainerCheck.ts` kiểm tra cấu trúc zip trên luồng chính (EOCD, thư mục trung tâm, header cục bộ, tối đa 4096 mục và 64 MB khai báo giải nén); `xlsxReader.ts` đọc trong Web Worker (`xlsxWorker.ts`) với hạn 8 giây rồi `terminate()`. Lỗi hiện bằng thông báo tiếng Việt; ô chọn file bị khóa trong lúc đang đọc để kết quả cũ không ghi đè kết quả mới. |
| DEF-T2-01 | **Đã sửa** | Frontend không có đường giải thể nên nút "Rời nhóm" của Trưởng nhóm bị khóa vô điều kiện và không bao giờ gửi `dissolve_if_sole_member`. | Khi người dùng là Trưởng nhóm và không còn thành viên ACTIVE nào khác, nút đổi thành "Giải thể nhóm", mở hộp thoại nêu hậu quả và xin lý do; chỉ sau khi xác nhận mới gửi `POST /groups/{id}/leave/` với `dissolve_if_sole_member: true` và `version` hiện tại. Xử lý `VERSION_CONFLICT` (refetch, "Dữ liệu nhóm đã thay đổi, hãy thử lại.") và `LEADER_SUCCESSOR_REQUIRED` (nhóm vừa có thêm người: phải chuyển quyền). Thành công thì làm mới dữ liệu lớp/nhóm và quay về màn chưa có nhóm. Không đổi quy tắc "Trưởng nhóm còn thành viên phải chuyển quyền trước" và chính sách LOCKED. |

Bằng chứng sau sửa:

- E2E (`run_e2e_tests.ps1`, chạy sau lần sửa cuối): **137 PASS, 0 XFAIL, 0 FAIL**. Test mới/chuyển từ XFAIL: `LIFECYCLE_J03_TRUNCATED_XLSX` (cắt 120/300/800 byte), `LIFECYCLE_J03_HOSTILE_XLSX` (luồng deflate không kết thúc, trang vẫn dùng được, không có POST, `enrolled_count` không đổi), `LIFECYCLE_J10_UI` (hủy hộp thoại không gửi gì; thiếu lý do bị chặn; xác nhận gửi `dissolve_if_sole_member: true`; nhóm cũ ARCHIVED; sinh viên lập nhóm lại được).
- Vitest: toàn bộ với `--maxWorkers=3` trên trạng thái cuối: **123 file / 1374 test PASS**. Lần chạy mặc định nhiều worker trước đó có 36 test lỗi do quá tải thời gian chờ ở các file không liên quan, không lặp lại khi giảm worker (chưa điều tra riêng nguyên nhân quá tải).
- Chạy lại sau sửa review: vitest 29 file thuộc `src/features/teacher`, `src/features/courses`, `src/lib/api/classroom`, `src/components` PASS; `tsc --noEmit` exit 0; `tsc -b && vite build` thành công, `xlsx` chỉ nằm trong chunk `xlsxWorker`.
- Review độc lập (`agent: reviewer`, tự báo `claude-opus-5`): nhận 6 điểm, đã xử lý khóa ô chọn file khi đang đọc (P2), dọn thông báo giữa các test (P2), chuẩn hóa lại line ending LF cho 4 file, đổi test "parser failure" để thật sự đi qua worker, sửa chú thích. Hạn mức 64 MB/4096 mục chỉ giới hạn kích thước *khai báo*; việc giải nén thực tế được giới hạn bởi hạn 8 giây trong worker (không phải giới hạn bộ nhớ).

Còn mở: chưa có unit test riêng cho việc khóa ô chọn file lúc đang đọc (phủ gián tiếp qua E2E); chưa kiểm thử trên trình duyệt ngoài Chromium; O2/O3/O4 và các khoảng trống phủ ở mục 6 giữ nguyên.
