# Bản nghiệm thu cuối T0/T1 — kiểm thử E2E và phân quyền

> **Cập nhật phạm vi (cleanup UI/E2E):** các số PASS trong bản nghiệm thu này là **kết quả lịch sử trước cleanup** và gồm cả test API-only của T1 (`test_role_authorization_e2e.py`; hiện đếm được 55 ca API-only sau khi bổ sung ca oversight, đối với 40 ca ghi tại thời điểm nghiệm thu). Chủ dự án đã quyết định chỉ giữ Browser E2E, nên các ca API-only đã bị loại; còn lại 44 ca trình duyệt của file này (ma trận URL trực tiếp, tab Cài đặt, khách + returnTo, cô lập phiên, phiên bị thu hồi, mất cookie). Các ca phủ định oversight/`classroom_group_ids` ở mục 2 và các kỳ vọng mã lỗi API không còn được kiểm tự động trong `tests/e2e`. Xem [UTask_UI_E2E_Test_Suite_Cleanup_Report.md](UTask_UI_E2E_Test_Suite_Cleanup_Report.md).

Trạng thái: **chờ chủ dự án xem kết quả review**. Chưa commit, chưa push, chưa triển khai T2.

## 1. Baseline và phạm vi
- Nhánh `feat/frontend-improvement`, HEAD `1741db1`, cây làm việc chưa commit.
- Sáu file test/harness thuộc phạm vi review: sửa `tests/e2e/seed_e2e_fixtures.py`, `tests/e2e/pages/project_backlog_page.py`, `tests/e2e/pages/issue_panel_page.py`; tạo mới `tests/e2e/seed_authorization_fixtures.py`, `tests/e2e/backend_api_support.py`, `tests/e2e/test_role_authorization_e2e.py`.
- Không có thay đổi trong `apps/`, `infra/`, `contracts/` (`git diff --stat -- apps infra contracts` rỗng). Ba file `docs/web/*` chưa theo dõi gồm hai file của chủ dự án và báo cáo T0; `UTask_Master_Audit_Handoff.md` không bị sửa.

## 2. Quyết định của chủ dự án đã áp dụng
1. SYSTEM_ADMIN đọc thông tin lớp và ghi danh theo chính sách Backend hiện tại: chấp nhận, không có ca kiểm tra riêng.
2. Oversight trả `200` + danh sách rỗng khi không có nhóm thuộc quyền: tạm chấp nhận. Đã thêm 13 ca negative cho `class_id` và `classroom_group_ids` (kèm 1 ca giới hạn đầu vào và khách), không sửa Backend.
3. Không refactor `LoginPage.expect_logged_in`.
4. Giữ nguyên các assertion phản ánh quyền thực tế; các sửa sau review chỉ làm chặt hơn.

## 3. Kết quả kiểm tra cuối
| Kiểm tra | Kết quả |
|---|---|
| `tests/e2e/run_e2e_tests.ps1` (cả thư mục, sau lần sửa cuối) | **105 passed**, 0 failed, 0 xfail/xpass/skip, 72,67 s |
| Phân tách | 6 ca user story cũ + 99 ca phân quyền T1 |
| `git diff --check` | sạch |
| `py_compile` toàn bộ `tests/e2e/*.py` | sạch |
| `apps/web/.env.local` sau chạy | còn nguyên |
| Frontend `pnpm typecheck` + `pnpm test` | sạch / 122 file, 1360 test PASS (chạy trước các sửa test T1; không có file trong `apps/web/src` thay đổi từ đó) |

Ghi chú vận hành: một lượt chạy giữa chừng báo 40 FAIL (`ERR_CONNECTION_REFUSED` tại Vite 5174). Nguyên nhân là lượt chạy trước bị hủy vẫn còn chạy và giành cổng 5174 với lượt mới, không phải lỗi sản phẩm hay test. Chạy lại khi không còn tiến trình trùng cho kết quả ổn định; hai lần chạy sạch liên tiếp sau đó đều xanh sau khi sửa neo bảng công việc (mục 4).

## 4. Review độc lập
- Reviewer: tác tử `reviewer`, mô hình báo cáo `anthropic/claude-opus-5` (do tác tử tự khai; tôi không xác minh cấu hình ngoài). Review tĩnh, không chạy test.
- Kết luận: **chấp nhận có điều kiện**, không có P0.

| Mức | Phát hiện | Xử lý |
|---|---|---|
| P1 | Ma trận oversight ghi nhận `200` cho người không phải giảng viên, trong khi endpoint teacher khác trả 403 (`projects/views/oversight.py` không có `permission_classes`) | Giữ nguyên theo quyết định 2; thêm ghi chú trong test. **Khoảng trống Backend cần chủ dự án quyết định riêng** (đề xuất thêm cổng giảng viên/admin; khi đó 5 ca đổi sang 403) |
| P2 | Heading "ok" do layout cha hiển thị, không chứng minh trang con đã tải | Đã thêm neo của trang con cho `board_a`, `settings_a/b`, `teacher_s1`. **Còn lại:** `teacher_list`, `admin_users`, `courses`, `team_s1` vẫn neo vào `main` (yếu) |
| P2 | `"Không tìm thấy"` khớp cả trang lỗi router "Không tìm thấy trang" | Đã dùng văn bản riêng theo từng route và khẳng định "Không tìm thấy trang" có 0 phần tử |
| P2 | Timeout `expect` mặc định 5 s ở vài assertion đầu trang | Đã đặt `expect.set_options(timeout=15_000)` ở đầu module |
| P2 | Chưa có ca âm cho endpoint ghi của admin | Đã thêm `revoke-all`: khách 401, `dual`/`teacher`/`mixed` 403 `FORBIDDEN_ADMIN_ONLY`, kèm kiểm tra không có phiên nào bị thu hồi |
| P3 | PATCH task của `member_a` chỉ kiểm tra status | Đã ghim `403 PERMISSION_DENIED` |
| P3 | `item.get("id") or item.get("class_id")` có nhánh chết | Đã dùng `item["class_id"]` |
| P3 | Kiểm tra rò rỉ ID sau khi danh sách rỗng là tautology | Đã bỏ phần tautology, giữ kiểm tra tổng quá hạn/bị chặn bằng 0 |
| P3 | Seed không dọn dữ liệu | Đã ghi chú trong docstring: không khẳng định số lượng tuyệt đối trên danh sách phạm vi admin |
| P3 | `check=True` che lỗi seed | Đã báo lỗi kèm 2000 ký tự stderr cuối |
| P3 | `.first` là biện pháp duy nhất chọn nút "Đóng" | Giữ nguyên: đúng theo DOM hiện tại; bọc theo footer là cải tiến sau |

Reviewer đã đối chiếu các kỳ vọng API với mã Backend (có số dòng) và xác nhận khớp; xác nhận 3 file harness cũ không làm yếu assertion; không tìm thấy tương tác thứ tự giữa các ca (mỗi ca có context trình duyệt và phiên đăng nhập riêng).

Reviewer không xác minh được: chạy thực tế (review tĩnh), hiển thị runtime của `h1` `sr-only`, hình dạng payload `my-work` cho `mixed`/`courses`.

## 5. Lỗi
- Sản phẩm: **0** (không ca nào lộ dữ liệu hay cho vượt quyền).
- Harness: 3 lỗi đã sửa ở T0 (D1–D3), 3 lỗi trong T1 (H1–H3, xem báo cáo T0 mục 10.4), cộng 1 lỗi giả định sai trong lúc thêm negative test: tôi từng giả định `class_id`/`classroom_group_ids` bị kiểm tra UUID; hợp đồng và serializer chỉ giới hạn độ dài 100 ký tự, tối đa 100 mục và không cho phần tử rỗng. Test đã sửa theo hợp đồng.
- Khoảng trống Backend (chưa phải lỗi sản phẩm theo quyết định hiện hành): oversight không có cổng vai trò.

## 6. Cấu hình ngoài Git (không ghi giá trị)
`.env` gốc (96 khóa mặc định thêm từ `.env.example`), `.local-secrets/identity-jwt-private.pem` (gitignore), `apps/web/.env.local`. Dữ liệu seed T1 cộng dồn trong DB local, không có bước dọn.

## 7. Chưa kiểm chứng
Ghi (POST/PATCH/DELETE) của Comment, Sprint, Epic, Label, Member; token hết hạn tự nhiên và race refresh nhiều tab; Integration/AI/Notification (service không chạy); đa viewport và trình duyệt; Newman, k6; neo yếu `main` ở bốn route (mục 4). GitNexus và LSP không dùng được trong phiên này.

## 8. Đề xuất T2 (chưa triển khai) — hành trình Teacher → Student → Leader → Member → Teacher

Một kịch bản xuyên suốt trên dữ liệu seed riêng; mỗi bước kiểm tra cả giao diện (E2E thật) và API.

| # | Vai trò | Bước | Kiểm tra chính |
|---|---|---|---|
| T2-01 | Teacher | Tạo môn/lớp (hoặc dùng lớp seed), cấu hình giai đoạn lập nhóm, min/max thành viên | Lưu thành công; `Idempotency-Key` bắt buộc cho PATCH nhóm; số liệu hiển thị khớp API |
| T2-02 | Teacher | Nhập danh sách sinh viên bằng XLSX hợp lệ | Số dòng nhập/bỏ qua đúng; sinh viên xuất hiện trong danh sách lớp; sinh viên trùng không nhân đôi |
| T2-03 | Teacher | XLSX lỗi: sai định dạng/đuôi, thiếu cột, email sai, trùng trong file, file rỗng, file quá lớn, ô công thức/ký tự đặc biệt | Thông báo tiếng Việt, dòng lỗi chỉ rõ vị trí; không có ghi danh một phần ngoài ý muốn; kiểm tra tính nguyên tử |
| T2-04 | Student | Đăng nhập, thấy đúng lớp, chưa có nhóm | `/my-work`, `/courses` chỉ có lớp của mình; lớp khác 404 |
| T2-05 | Student | Tạo nhóm và trở thành Leader; sinh mã mời | Vai trò LEADER; mã mời hiển thị; quy tắc min/max |
| T2-06 | Student(Member) | Dùng mã mời để vào nhóm; mã sai/hết hạn/nhóm đầy; vào hai nhóm cùng lớp | Lỗi đúng mã; không vào được nhóm thứ hai |
| T2-07 | Leader | Chọn/đăng ký đề tài (topic); sửa thông tin đề tài | Chỉ Leader sửa được; Member thấy chỉ đọc (UI + API 403) |
| T2-08 | Leader | Tạo dự án từ nhóm, mở Settings, mời/xóa Member, đổi vai trò | Quyền Leader đúng; Member không thấy tab Cài đặt |
| T2-09 | Member | Xem dự án, nhận và cập nhật công việc được giao | Chỉ sửa được việc được giao; sửa việc người khác 403 `PERMISSION_DENIED` |
| T2-10 | Member | Rời nhóm / bị Leader xóa; Leader rời nhóm | Mất quyền ngay (404 trên dự án); chuyển Leader hoặc chặn rời theo quy tắc |
| T2-11 | Teacher | Xem oversight và danh sách nhóm của lớp; duyệt/chốt nhóm và đề tài | Thấy đúng nhóm/dự án thuộc lớp; thao tác ghi bị chặn với `TEACHER_MUTATION_RESTRICTED` ở dự án |
| T2-12 | Teacher | Khóa giai đoạn lập nhóm sau khi chốt | Sinh viên không tạo/vào/rời nhóm được; thông báo tiếng Việt |
| T2-13 | Mọi vai trò | Nhật ký thay đổi và thông báo liên quan (nếu service chạy) | Chỉ ghi nhận khi có service; nếu không, đánh dấu BLOCKED có lý do |

Điều kiện tiên quyết cần chủ dự án xác nhận trước khi làm T2: chính sách khóa giai đoạn lập nhóm, quy tắc chuyển/rời Leader, quy tắc kích thước và định dạng XLSX (mẫu, giới hạn dòng/dung lượng) theo hợp đồng Classroom, và việc có dùng Notification service ở T2 hay không.
