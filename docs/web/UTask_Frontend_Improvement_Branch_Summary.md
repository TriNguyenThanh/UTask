# UTask — Tổng hợp nhánh `feat/frontend-improvement`

**Mốc kiểm kê:** nền `40027d9` (merge PR #91) → HEAD `1741db1`: **40 commit, 186 tệp thay đổi**. Mốc nền lấy từ [báo cáo rà soát frontend](ui-ux/frontend-review-fixes.md); không tính các thay đổi backend/CI đã được nhập vào trước mốc này là công việc của nhánh cải tiến. Báo cáo tách commit, thay đổi chưa commit và dữ liệu local. Không phải biên bản nghiệm thu phát hành.

## 1. Đã commit: cải tiến frontend Phase 1–5

| Mảng | Đã triển khai trong mã | Commit đối chiếu |
|---|---|---|
| Xác thực và phân tách demo/thật | Dùng endpoint riêng cho CSRF và đăng xuất; bỏ nút đăng nhập GitHub không được hỗ trợ (khác với OAuth nối tài khoản GitHub); tách trình xử lý mô phỏng khỏi dịch vụ thật, không dùng dữ liệu demo thay cho kết quả lỗi dịch vụ thật. | `79ddc2b`, `6f07b09`, `807ec04`, `09e654d` |
| Sinh viên và Bàn làm việc | Dùng `my-group` để xác định lớp/nhóm của sinh viên; dùng API dành cho người đang đăng nhập ở Bàn làm việc; cập nhật dữ liệu sau thao tác ghi. | `36e3859`, `2a806fb` |
| Giảng viên và quản trị | Danh sách lớp từ API tổng quan, tìm/thêm đồng giảng viên theo trạng thái lớp, nhập sinh viên từ XLSX và báo kết quả từng tài khoản; giám sát dự án qua Work; quản trị người dùng và xem nhật ký kiểm toán. | `a0dcbd0`, `b83f0ac`, `7396f9a`, `78ea6bc`, `ea403af` |
| Lập nhóm và đề tài | Danh sách nhóm tuyển thành viên và sinh viên chưa có nhóm; yêu cầu gia nhập, duyệt và cấu hình tuyển; soạn/xét đề tài; khóa/mở lập nhóm, kích hoạt lại và lưu trữ nhóm. Gửi khóa chống lặp cho cập nhật tuyển; chặn thao tác không hợp lệ khi đã khóa. | `b7cb5be`, `957e9d9`, `db34f67`, `0188eb3`, `0274bc3` |
| Project và Work | Cài đặt gọi API thật, giới hạn trưởng nhóm; Board đọc endpoint Kanban; trang Thông tin có phản hồi dự án; bổ sung tab Mã nguồn/Cài đặt và chuẩn hóa thông báo lỗi Classroom. | `3e70ed2`, `04ec56a`, `96a5333`, `6118d03`, `26681a6`, `1625e3b` |
| GitHub | Xem/ngắt kết nối tài khoản, kết nối OAuth, chọn kho mã, xem hoạt động dự án, xác nhận/gỡ liên kết GitHub của issue; bỏ bộ lọc PR chưa được hỗ trợ. **Một phần về nghiệm thu:** có mã tích hợp nhưng chưa xác minh luồng thành công với nhà cung cấp trong đợt T4. | `a550057`, `6155ef6`, `2d9fd19`, `18a61f0`, `aeeed3d`, `d1cd47e` |
| Chất lượng | Thao tác thông báo chưa đọc bằng bàn phím, làm rõ hủy AI chỉ dừng chờ, bổ sung tên trợ năng; ESLint và test hành trình sinh viên/giảng viên/quản trị; xử lý các phát hiện rà soát và dọn mã chết. | `2ebc61d`, `ad792a4`, `8ecd8bb`, `706aafa`, `7f7f832`, `1741db1` |

Chi tiết: [kế hoạch cải tiến](plans/frontend-improvement-plan.md), [đối chiếu API](integrations/api-integration.md) và [kết quả rà soát Phase 1–5](ui-ux/frontend-review-fixes.md). Kết quả được ghi ở mốc rà soát: **122 tệp / 1.360 test frontend đạt**, typecheck, ESLint và build đạt. Đây là kết quả lịch sử ở mốc đó, không phải lần chạy lại cho toàn bộ worktree hiện tại.

## 2. Có trong worktree, chưa commit

- **Classroom:** thêm xác nhận giải thể cho trưởng nhóm duy nhất, truyền `dissolve_if_sole_member` qua lệnh rời nhóm đã có; cập nhật hộp thoại, lỗi và test. Nguồn: `useGroupCommands.tsx`, `CourseTeamRoute.tsx`, `lib/api/classroom/endpoints.ts`.
- **Nhập XLSX:** tách đọc/kiểm tra tệp và phân tích Excel sang các module chuyên trách; dùng Web Worker (luồng xử lý riêng khỏi giao diện) với Vite xuất worker dạng ES module. Kèm test cho bộ đọc và trang nhập. Nguồn: `features/teacher/lib/xlsx*.ts`, `csvImport.ts`, `TeacherStudentImportRoute.tsx`, `vite.config.ts`.
- **Work:** bổ sung `WorkCacheInvalidation.test.tsx` để kiểm việc làm mới dữ liệu sau thao tác ghi.
- **Browser E2E:** thêm kịch bản theo vai trò, vòng đời Classroom, Project/Work, Bàn làm việc, tích hợp và chất lượng UI. `tests/e2e` chỉ thu thập test có trình duyệt; API dùng để chuẩn bị dữ liệu hoặc đối chiếu. Cập nhật fixture, đối tượng trang, ảnh lỗi và báo cáo JUnit/HTML; chế độ thiếu trình duyệt được tính riêng. Giữ nguyên các ca browser T0–T3 sau lần dọn test API-only.
- **Tài liệu:** gom tài liệu Web theo `handoff/`, `integrations/`, `plans/`, `testing/`, `ui-ux/`, `workflows/`. Các đường dẫn cũ ở thư mục gốc đang xuất hiện là xóa trong Git, còn các thư mục đích có tệp chưa được theo dõi. `docs/web/testing/reports/` hiện bị Git bỏ qua; không mặc định các báo cáo cục bộ sẽ đi cùng nhánh khi push.

## 3. Kiểm thử đã chạy và trạng thái nghiệm thu

| Phạm vi | Lượt Browser E2E | PASS | FAIL | BLOCKED |
|---|---:|---:|---:|---:|
| T0–T3: hành trình nền, quyền/phiên, Classroom, Project/Work | 90 | 90 | 0 | 0 |
| T4: GitHub, AI, thông báo, tệp đính kèm, khôi phục mật khẩu | 18 | 18 | 0 | 0 |
| T5: bố cục, khả năng tiếp cận, nhiều trình duyệt, tương tác, ổn định | 47 | 39 | 4 | 4 |
| **Tổng** | **155** | **147** | **4** | **4** |

Kết quả của lần hồi quy `tests/e2e/run_e2e_tests.ps1` đã ghi trong `docs/web/testing/reports/UTask_T0_T5_Final_UI_E2E_Acceptance_Report.md` (bản local): **88 định nghĩa**, 155 lượt chạy theo tham số, 0 XFAIL. Đã đối chiếu JUnit/HTML và `collect-only`; không chạy lại suite để viết bản tổng hợp này. T4 PASS là UI kiểm tra đầu vào và xử lý khi phụ thuộc bị lỗi, **không** chứng minh GitHub/AI/Notification/R2/SMTP hoạt động. T5 đã quét axe trên 16 màn; quét thành công không đồng nghĩa đạt WCAG. Firefox/WebKit thiếu tệp chạy, mỗi loại 2 lượt bị chặn.

## 4. Lỗi và khoảng trống còn mở

- **DEF-T3-01 (cao):** mở lại dự án không đồng bộ lại thành viên Classroom; quyền cũ có thể quay lại. Không còn ca hồi quy tự động sau khi dọn test API-only.
- **DEF-T4-01:** UI hộp thư, tùy chọn email và hộp thoại AI lộ HTML lỗi 503. Chưa có ca bảo vệ riêng. Tám kịch bản tích hợp thành công chưa xác minh, ngoài mẫu số 155.
- **DEF-T5-01…04:** đóng hộp thoại không trả tiêu điểm, ArrowRight không chuyển tab Bàn làm việc, danh sách sinh viên giảng viên tràn ngang ở 768 px, React cảnh báo trùng khóa. Giữ 4 FAIL, không che bằng XFAIL. axe còn ghi nhận tên trợ năng và cấu trúc danh sách mô tả cần đối chiếu thủ công.
- **T2:** toast xét duyệt đề tài chưa hiện (O2), gợi ý lý do khóa tạo nhóm có thể sai (O3), quyền quản lý nhóm khi lớp khóa cần quyết định nghiệp vụ (O4). Không coi là đã xử lý.
- **Chưa xác minh:** trình đọc màn hình và thiết bị thật, Firefox/WebKit, các luồng provider, và một số kiểm tra API-level đã bỏ (khóa lạc quan, chống lặp, xung đột sprint). `tests/e2e/README.md` còn mục lỗi thời về XFAIL.

**Kết luận:** đủ bằng chứng bàn giao bộ test Chromium và UI suy giảm của T4; **chưa đủ để nghiệm thu toàn phạm vi**. Hệ thống không được đánh giá lại trên staging trong đợt này.

## 5. Dữ liệu chạy thử local (không nằm trong Git)

- Tạo một tài khoản sinh viên riêng, sau đó seed thêm bộ Classroom/Work `e2f347`: một lớp, một nhóm, dự án Thư viện, 4 issue trong sprint đang chạy, 1 issue Backlog và 1 sprint nháp. Đã xác nhận qua API local: đăng nhập thành công cho trưởng nhóm, hai thành viên, giảng viên và sinh viên ngoài nhóm; đọc lại đúng 4 issue trong sprint. Chưa smoke qua trình duyệt cho bộ seed này.
- Khi Vite trỏ gateway Docker local (`http://localhost:8080`), vào `/login` trên `localhost:5173` bằng tài khoản local. Tài khoản demo và staging là hai tập khác. Mật khẩu không nằm trong tài liệu hoặc repo. Seed không đổi cấu hình provider, không sửa staging và không tự commit.
