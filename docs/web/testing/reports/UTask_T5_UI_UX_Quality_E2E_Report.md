# T5 — Báo cáo chất lượng UI/UX trên trình duyệt

**Một phần.** Chạy Playwright trên Vite và Docker cục bộ. Chỉ các luồng, kích thước và trình duyệt được nêu dưới đây có bằng chứng; đây không phải kiểm toán toàn bộ UI hoặc chứng nhận WCAG. Không sửa mã sản phẩm.

## 1. Kết quả theo nhóm

| Nhóm | Định nghĩa kiểm thử | Lượt | PASS | FAIL | BLOCKED |
|---|---:|---:|---:|---:|---:|
| Bố cục theo kích thước màn hình | 8 | 22 | 21 | 1 | 0 |
| Khả năng tiếp cận | 11 | 11 | 9 | 2 | 0 |
| Nhiều trình duyệt | 2 | 6 | 2 | 0 | 4 |
| Tương tác và điều hướng | 5 | 5 | 5 | 0 | 0 |
| Ổn định trên trình duyệt | 3 | 3 | 2 | 1 | 0 |
| **Tổng** | **29** | **47** | **39** | **4** | **4** |

Một định nghĩa có thể chạy nhiều lượt theo kích thước/trình duyệt. Bốn `skipped` trong pytest là thiếu tệp chạy trình duyệt, không phải bỏ qua lỗi sản phẩm. Không có XFAIL.

## 2. Bố cục theo kích thước màn hình

[`test_responsive_ui_e2e.py`](../../../../apps/web/e2e/test_responsive_ui_e2e.py) chạy trên Chromium. Các kích thước là vùng hiển thị CSS, không phải thiết bị thật.

| Vùng hiển thị | Lượt | Kết quả |
|---|---:|---|
| 390 × 844 | 7 | 7 PASS; menu thu gọn mở/đóng khi điều hướng; đăng nhập, trang sinh viên, trang giảng viên, tạo issue, mở/đóng chi tiết issue, tab Bàn làm việc |
| 768 × 1024 | 7 | 6 PASS; 1 FAIL: trang danh sách sinh viên của giảng viên làm tài liệu cuộn ngang |
| 1440 × 900 | 7 | 7 PASS; thanh điều hướng cố định, các hành vi chính ở trên |
| 844 × 390 | 1 | 1 PASS; cuộn được tới nút gửi trong hộp thoại tạo issue |

Đo chiều rộng tài liệu và vị trí ngang của điều khiển; vùng con được thiết kế để cuộn ngang (ví dụ bảng Kanban) không bị xem là lỗi nếu tài liệu không tràn. Phủ Bàn làm việc, môn/lớp, danh sách dự án, Board, Backlog, Thông tin, Cài đặt và chi tiết issue, cùng bề mặt Thông báo/Hồ sơ/Bảo mật. Không xác nhận nội dung tích hợp ở các bề mặt này; xem [T4](UTask_T4_Integrations_UI_E2E_Report.md).

## 3. Khả năng tiếp cận

[`test_accessibility_ui_e2e.py`](../../../../apps/web/e2e/test_accessibility_ui_e2e.py): thứ tự Tab và kiểu vòng tiêu điểm khi đăng nhập; liên kết bỏ qua đứng đầu thứ tự Tab và có đích; tên và liên kết lỗi trường email; menu thao tác issue và bảng nổi của chuông dùng được bằng bàn phím; vùng nội dung chính và vùng đầu trang; hai lỗi về tiêu điểm dưới đây. Chưa xác minh điểm dừng Tab tiếp theo luôn nằm trong nội dung chính sau khi dùng liên kết bỏ qua.

- `axe-core` quét 16 màn đại diện (khách, trưởng nhóm, giảng viên). Ca thu thập ghi kết quả vào `tests/reports/e2e/axe-findings.json`; PASS nghĩa là quét xong, **không** nghĩa là không có vi phạm. Ca riêng kiểm tập quy tắc cấu trúc đã chọn (tên điều khiển/nhãn, vai trò và thuộc tính ARIA) không thấy vi phạm thuộc tập đó.
- Kết quả quét phát hiện `label-content-name-mismatch` (tên trợ năng không chứa chữ đang hiển thị) và lỗi cấu trúc `definition-list` / `dlitem` ở Thông tin dự án. Mức `serious` là phân loại của axe, không phải mức chặn phát hành của dự án. Đối chiếu tệp JSON theo từng màn; chưa xác minh mức ảnh hưởng với trình đọc màn hình/điều khiển giọng nói.
- Chưa kiểm thủ công trình đọc màn hình, mức phóng to, tương phản ở mọi trạng thái, hoặc tương tác bằng thiết bị cảm ứng thật.

## 4. Kết quả nhiều trình duyệt

[`test_cross_browser_e2e.py`](../../../../apps/web/e2e/test_cross_browser_e2e.py) chạy hai luồng: thành viên đăng nhập rồi mở/đóng chi tiết issue; trưởng nhóm tạo issue từ Board.

| Engine Playwright | Kết quả | Phạm vi |
|---|---|---|
| Chromium | 2 PASS | Hai luồng trên ở 1440 × 900 |
| Firefox | 2 `ENVIRONMENT BLOCKED` | Thiếu tệp chạy; chưa xác minh |
| WebKit | 2 `ENVIRONMENT BLOCKED` | Thiếu tệp chạy; chưa xác minh Safari hoặc thiết bị iOS |

## 5. Tương tác và ổn định

- [`test_ux_interaction_e2e.py`](../../../../apps/web/e2e/test_ux_interaction_e2e.py): hủy lưu trữ giữ dự án hoạt động, bấm đúp Tạo Issue chỉ ghi một issue, lịch sử Back/Forward hoạt động giữa các tab dự án, tải lại URL `?issue=` giữ chi tiết và đóng thì bỏ tham số, issue mới xuất hiện khi quay lại Backlog trong cùng phiên không tải lại trang.
- [`test_browser_stability_e2e.py`](../../../../apps/web/e2e/test_browser_stability_e2e.py): 10 vòng điều hướng Môn học → Dự án → Trang chủ không ghi nhận lỗi script không bắt được; ghi thời điểm từ điều hướng đến khi dấu hiệu UI của 12 màn hiện trong `tests/reports/e2e/navigation-timings-ms.json`. Đây không phải ngưỡng hiệu năng hay phép đo tải thực tế ở production.
- Khi duyệt 12 màn, không ghi nhận `pageerror` nhưng có cảnh báo React trùng khóa, nên ca ổn định **FAIL**. `tests/reports/e2e/browser-console-errors.json` tách cảnh báo React khỏi phản hồi HTTP 401/404. Các phản hồi HTTP được lưu làm bằng chứng, không khẳng định tất cả là hợp lệ và không dùng chúng để chấm ca ổn định.

## 6. Lỗi và quan sát đang mở

| ID | Mức | Tái hiện trên Chromium | Mong đợi → thực tế / tác động |
|---|---|---|---|
| DEF-T5-01 | Trung bình | Trưởng nhóm, desktop: bằng bàn phím mở **Tạo Issue**, Tab trong hộp thoại, nhấn Escape. | Đóng và trả tiêu điểm về nút mở → đóng nhưng tiêu điểm không về nút; người dùng bàn phím mất vị trí. |
| DEF-T5-02 | Trung bình | Thành viên, desktop: ở Bàn làm việc, đặt tiêu điểm vào tab **Hôm nay**, nhấn ArrowRight. | Tiêu điểm sang **Tuần này** → vẫn ở tab đầu; bước kiểm trạng thái chọn kế tiếp chưa chạy. [`MyTasksSection.tsx:108`](../../../../apps/web/src/features/my-work/components/MyTasksSection.tsx#L108) dùng vai trò tab. |
| DEF-T5-03 | Trung bình | Giảng viên, 768 × 1024: mở danh sách sinh viên của lớp đã seed. | Chỉ vùng bảng cần được cuộn ngang → tài liệu rộng hơn 768 px (đã quan sát 808–810 px trong các lần chạy); phải cuộn ngang cả trang. Ảnh: `T5_QUALITY_teacher-students_768.png`. |
| DEF-T5-04 | Thấp | Trưởng nhóm, desktop: duyệt Bàn làm việc/URL Board kèm `?issue=` với dữ liệu seed, xem console. | Không cảnh báo danh tính phần tử → React báo trùng khóa; chưa thấy trang treo hoặc chứng minh dữ liệu trùng hiển thị. Màn xuất hiện có thể thay đổi theo dữ liệu của phiên chạy. |
| OBS-T5-01 | Cần đối chiếu thủ công | Trình đọc màn hình/điều khiển giọng nói, các bề mặt được axe đánh dấu. | Tên trợ năng và cấu trúc danh sách mô tả cần đúng ngữ nghĩa; máy quét ghi nhận các vấn đề ở mục 3. |

Các ca DEF-T5-01…04 giữ nguyên kết quả FAIL, không XFAIL. Ảnh tự động `failure_test_*.png`, tệp JSON và JUnit được xuất vào `tests/reports/e2e/`; đây là bằng chứng cục bộ (không theo dõi bằng Git). Tổng kết tại [báo cáo nghiệm thu T0–T5](UTask_T0_T5_Final_UI_E2E_Acceptance_Report.md).
