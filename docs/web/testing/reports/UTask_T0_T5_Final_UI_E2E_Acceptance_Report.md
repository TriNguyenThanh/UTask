# T0–T5 — Báo cáo nghiệm thu Browser E2E

**Một phần — chưa đủ điều kiện nghiệm thu toàn phạm vi.** Phạm vi là `tests/e2e`: Playwright trên Web/Vite và Docker cục bộ; không phải nghiệm thu phát hành, backend độc lập hay dịch vụ production. Các số liệu lịch sử trước đợt dọn test API-only không nằm trong mẫu số hiện hành. Xem [mốc chuẩn sau dọn dẹp](UTask_UI_E2E_Test_Suite_Cleanup_Report.md).

## 1. Tổng Browser E2E hiện hành

**88 định nghĩa kiểm thử / 155 lượt thực thi theo tham số.** Định nghĩa là một hàm `test_*`; `case_id` nhóm theo chủ đề và có thể dùng chung, không dùng làm số định nghĩa. Một định nghĩa có thể có vài lượt vì khác vai trò, dữ liệu, kích thước hoặc trình duyệt.

| Phạm vi | Định nghĩa | Lượt | PASS | FAIL | BLOCKED |
|---|---:|---:|---:|---:|---:|
| T0 — hành trình nền | 6 | 6 | 6 | 0 | 0 |
| T1 — quyền và phiên | 6 | 44 | 44 | 0 | 0 |
| T2 — Classroom và vòng đời nhóm | 19 | 25 | 25 | 0 | 0 |
| T3 — Project, Work và Bàn làm việc | 13 | 15 | 15 | 0 | 0 |
| T4 — tích hợp | 15 | 18 | 18 | 0 | 0 |
| T5 — chất lượng UI/UX | 29 | 47 | 39 | 4 | 4 |
| **Tổng** | **88** | **155** | **147** | **4** | **4** |

## 2. Phân loại kết quả và kiểm tra

- **PASS 147**, **FAIL 4** (bốn lỗi T5 có bằng chứng); **BLOCKED 4** (hai lượt Firefox, hai lượt WebKit). Pytest biểu diễn BLOCKED bằng `skipped` có lý do `ENVIRONMENT BLOCKED`; **0 XFAIL** và **0 skip khác**. BLOCKED không tính PASS.
- **8 kịch bản T4 chưa xác minh ngoài mẫu số**: 6 `GATED_PROVIDER` + 2 `NOT VERIFIED` ở [T4, mục 4](UTask_T4_Integrations_UI_E2E_Report.md#4-luồng-thành-công-chưa-xác-minh). Không cộng 8 vào 155, không cộng lần nữa 4 lượt trình duyệt bị chặn. Các khoảng trống UX và API chưa định thành lượt pytest cũng không nằm trong bảng.
- Nguồn đếm: `tests/reports/e2e/e2e-junit.xml`, đối chiếu `pytest --collect-only` (155 lượt). Báo cáo `tests/reports/e2e/e2e-summary.html` tách tổng lượt, số định nghĩa, FAIL, BLOCKED, skip khác. Tệp kết quả và ảnh được xuất cục bộ, không theo dõi bằng Git.
- Hồi quy toàn bộ: `tests/e2e/run_e2e_tests.ps1` (**147 PASS, 4 FAIL, 4 BLOCKED**). Mốc kiểm trước khi thêm T4/T5: **90/90 PASS**; 5 tệp Browser E2E nền tiếp tục thu thập đủ 90 lượt và giữ nguyên ca.
- `tsc --noEmit` trong Web, `py_compile` cho harness, `git diff --check -- tests docs`, và kiểm liên kết tài liệu trong phạm vi. Không chạy Vitest, Postman, k6 hay test API-only trong đợt Browser E2E này. **GitNexus và LSP không khả dụng**; đối chiếu bằng mã nguồn, Playwright và JUnit.

## 3. Độ phủ theo vai trò và module

| Vai trò | Module và hành vi tiêu biểu |
|---|---|
| Khách | Đăng nhập, quay lại trang đích, kiểm tra/đề nghị khôi phục mật khẩu, liên kết reset không hợp lệ, điều hướng bàn phím trên form |
| Sinh viên thành viên | Môn/nhóm, Bàn làm việc, Board/chi tiết issue, chuyển issue và quyền thao tác, GitHub chưa nối, thông báo khi dịch vụ không sẵn sàng, menu thu gọn |
| Trưởng nhóm | Vòng đời nhóm và dự án, sprint/issue/Backlog, lưu trữ/khôi phục/hủy, tệp đính kèm, thông báo, điều khiển tích hợp GitHub/AI, bộ nhớ đệm khi quay lại Backlog |
| Ngoài nhóm, người mất quyền, người không liên quan | Ma trận truy cập trực tiếp và không lộ dữ liệu, đổi tài khoản/phiên; không có ca nhà cung cấp riêng |
| Giảng viên phụ trách/không phụ trách và tài khoản kiêm vai trò | Lớp, nhập sinh viên, nhóm, xét duyệt, giám sát, quyền truy cập; giảng viên T4 không thấy nút AI; bố cục T5 của giảng viên phụ trách |
| Quản trị viên | Quyền vào các bề mặt quản trị trong T1; chưa có ca tích hợp hoặc chất lượng T4/T5 riêng |

Chi tiết thử nền theo tệp ở [báo cáo dọn test, mục 5](UTask_UI_E2E_Test_Suite_Cleanup_Report.md#5-test-giữ-lại-90-ca-browser-e2e). Số vai trò không phải số lượt vì một ca có thể đổi vai trò.

## 4. T4 — sẵn sàng của nhà cung cấp

[Ma trận T4](UTask_T4_Integrations_UI_E2E_Report.md#2-ma-trận-sẵn-sàng-và-độ-phủ): GitHub, AI và Notification chỉ kiểm được UI suy giảm khi gateway trả 503; kiểm tra đầu vào tệp chạy thật nhưng upload thành công qua R2 bị chặn. UI tiếp nhận yêu cầu khôi phục chạy thật, chưa xác minh giao thư SMTP. Không bật nhà cung cấp, không đổi cờ/thông tin xác thực, không dùng mock để tuyên bố các luồng này thành công.

## 5. T5 — bố cục theo kích thước

Chromium tại 390 × 844, 768 × 1024, 1440 × 900; thêm kiểm hộp thoại ở 844 × 390. **21/22 lượt PASS**; cuộn ngang tài liệu ở danh sách sinh viên của giảng viên tại 768 px là lỗi đang mở. Xem [T5, mục 2](UTask_T5_UI_UX_Quality_E2E_Report.md#2-bố-cục-theo-kích-thước-màn-hình).

## 6. T5 — khả năng tiếp cận

**9/11 lượt PASS**. Hộp thoại tạo issue không trả tiêu điểm sau Escape; tab Bàn làm việc không chuyển tiêu điểm bằng ArrowRight. axe ghi nhận tên trợ năng không khớp chữ hiển thị và cấu trúc danh sách mô tả không đúng. PASS ca thu thập axe không phải chứng nhận WCAG. Xem [T5, mục 3](UTask_T5_UI_UX_Quality_E2E_Report.md#3-khả-năng-tiếp-cận).

## 7. T5 — nhiều trình duyệt

Chromium **2 PASS**; Firefox **2 BLOCKED**; WebKit **2 BLOCKED**. Cùng hai luồng đăng nhập/chi tiết issue và tạo issue trên desktop. Không suy ra tương thích Safari, Firefox hay thiết bị thật. Xem [T5, mục 4](UTask_T5_UI_UX_Quality_E2E_Report.md#4-kết-quả-nhiều-trình-duyệt).

## 8. Lỗi sản phẩm và quan sát đang mở

| Mã | Phát hiện | Trạng thái |
|---|---|---|
| DEF-T3-01 | Mở lại dự án không đồng bộ lại danh sách thành viên Classroom; quyền cũ có thể quay lại. Nguồn: [`membership.py:112–113`](../../../../apps/core-service/apps/projects/services/membership.py#L112-L113). | **Cao**, ghi nhận từ T3; không có kiểm hồi quy Browser E2E sau dọn test. |
| DEF-T4-01 | Nội dung HTML 503 bị hiện ở hộp thư, tùy chọn email và hộp thoại AI. | Mở, chưa có ca bảo vệ riêng; [bằng chứng T4](UTask_T4_Integrations_UI_E2E_Report.md#3-def-t4-01--lộ-nội-dung-lỗi-gateway). |
| DEF-T5-01…04 | Mất tiêu điểm hộp thoại; phím mũi tên không di chuyển tab; tràn ngang ở 768 px; React báo trùng khóa. | **4 FAIL** giữ nguyên; [cách tái hiện và tác động](UTask_T5_UI_UX_Quality_E2E_Report.md#6-lỗi-và-quan-sát-đang-mở). |
| OBS-T5-01 | axe báo tên trợ năng và cấu trúc danh sách. | Chưa xác minh tác động thủ công; không lẫn vào 4 FAIL. |
| O2 / O3 / O4 | Toast xét duyệt đề tài không hiện; gợi ý nút tạo nhóm khi lớp khóa có thể sai; quyền quản lý nhóm khi khóa cần quyết định chính sách. | Mang từ [báo cáo T2](UTask_T2_Classroom_Group_Lifecycle_Report.md), không tái phân loại từ lượt chạy này. |

## 9. Khoảng trống và phần chưa xác minh

- Tám kịch bản provider T4; Firefox/WebKit; Safari thật; thiết bị cảm ứng thật, trình đọc màn hình và theo dõi tiêu điểm sau liên kết bỏ qua. Phép đo thời gian T5 không phải kiểm tải hoặc SLA.
- [Khoảng trống sau gỡ ca API-only](UTask_UI_E2E_Test_Suite_Cleanup_Report.md#8-khoảng-trống-phủ-sóng-mất-cùng-test-api-chưa-có-test-trình-duyệt-tương-đương): đồng bộ quyền thành viên khi mở lại, khóa lạc quan, chống thực thi lặp, xung đột sprint, thu hồi mã mời, ma trận quyền mức API. Oversight trả 200 với dữ liệu rỗng cho người không phải giảng viên là kết quả đã chấp nhận từ đợt trước, không ghi nhận như lỗi mới.
- [`tests/e2e/README.md`](../../../../tests/e2e/README.md) lỗi thời: còn nhắc BUG-01/XFAIL và chưa nêu chỉ Browser E2E. Giữ nguyên theo phạm vi. Dữ liệu seed cục bộ tích lũy giữa phiên; kết quả không nói lên trạng thái production.

## 10. Tệp thay đổi trong T4/T5

| Loại | Tệp |
|---|---|
| Kịch bản | `tests/e2e/test_integrations_ui_e2e.py`, `test_responsive_ui_e2e.py`, `test_accessibility_ui_e2e.py`, `test_cross_browser_e2e.py`, `test_ux_interaction_e2e.py`, `test_browser_stability_e2e.py` |
| Harness | `tests/e2e/conftest.py`, `ui_quality_support.py`, `render_e2e_report.py`, `run_e2e_tests.ps1` |
| Đối tượng trang (Page Object) | `tests/e2e/pages/{__init__,login_page,notification_center_page,github_integration_page,issue_attachments_page,password_recovery_page}.py` |
| Tài liệu | Báo cáo này, [T4](UTask_T4_Integrations_UI_E2E_Report.md), [T5](UTask_T5_UI_UX_Quality_E2E_Report.md) |
| Sản phẩm | **Không đổi trong đợt này:** `apps/web/src`, backend, hạ tầng, hợp đồng, migration, cấu hình provider; không xóa test T0–T3 hoặc API nền. |

## 11. Review độc lập

`BrowserAcceptanceReview` · mô hình: **Chưa xác minh (tự khai)**. Lần gọi reviewer chuyên biệt đầu tiên dừng vì giới hạn dịch vụ; reviewer độc lập thay thế đã đọc mã và JUnit, không sửa file hoặc chạy test. Xác nhận các ca có thao tác trình duyệt thật, API chỉ hỗ trợ, không có PASS giả cho nhà cung cấp, 4 lỗi T5 là thất bại có ý nghĩa; đối chiếu 90 lượt nền với báo cáo dọn dẹp.

| Phát hiện | Xử lý trong phạm vi |
|---|---|
| HTML thiếu BLOCKED, lẫn định nghĩa với lượt, gắn nhãn Chromium cho mọi PASS | Tách các số đếm và phân loại thiếu engine; dùng nhãn Playwright trung tính. |
| Bắt mọi lỗi mở engine rồi biến thành skip; thiếu ảnh lỗi của `engine_page` | Chỉ chặn khi không có tệp thực thi; lỗi khởi chạy khác không bị bỏ qua. Chụp cả trang từ `engine_page` khi có lỗi trong thân ca. |
| Chỉ đợi vùng `main` có thể quét/đo ngay ở khung tải hoặc sai trang | Kiểm URL và dấu hiệu riêng của màn trước khi quét axe hoặc ghi thời gian; không chấm ngưỡng hiệu năng. |
| Backlog chưa được mở trước khi sửa dữ liệu; bấm Thử lại có thể không làm gì; đo vòng tiêu điểm tính cả bóng nền | Mở Backlog và thấy dữ liệu seed trước khi tạo issue; bắt phản hồi lặp qua trình duyệt; so kiểu vòng tiêu điểm trước/sau Tab. |
| Renderer chỉ đọc một `testsuite` | Không mở rộng đầu vào: runner hiện xuất một suite pytest; không dùng báo cáo HTML như trình gộp nhiều nguồn JUnit. |

## 12. Kết luận nghiệm thu

Đủ bằng chứng để chủ dự án **xem xét bộ tự động hóa Chromium và hành vi suy giảm của T4**. **Chưa đề nghị nghiệm thu toàn phạm vi**: còn DEF-T3-01 mức cao, 4 FAIL T5 tái hiện được, DEF-T4-01, 4 lượt cross-browser bị chặn và 8 kịch bản provider chưa có bằng chứng thành công. Dừng tại mốc nghiệm thu; không tự sửa sản phẩm, commit hoặc push.
