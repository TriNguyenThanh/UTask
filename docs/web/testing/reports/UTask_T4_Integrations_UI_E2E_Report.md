# T4 — Báo cáo kiểm thử tích hợp trên trình duyệt

**Phạm vi:** Playwright Chromium trên Web/Vite và Docker cục bộ, đối chiếu cấu hình chọn dịch vụ ở [`services.ts`](../../../../apps/web/src/lib/config/services.ts) và tuyến gateway ở [`nginx.conf:137–164`](../../../../infra/nginx/nginx.conf#L137-L164). Không bật nhà cung cấp, đổi thông tin xác thực hay sửa mã sản phẩm. API chỉ dùng chuẩn bị dữ liệu hoặc đối chiếu sau thao tác UI (giao diện người dùng).

## 1. Môi trường và cách đọc kết quả

- Đợt chạy này quan sát thấy PostgreSQL, Redis, Kafka, Core, Core worker và Nginx hoạt động; lấy CSRF được HTTP 200, kiểm tra sức khỏe Classroom/Work trả `ok`. Không thấy container Integration, Notification và AI chạy; ba tuyến được khảo sát trả HTTP 503. Kết quả chỉ áp dụng cho cấu hình cục bộ đã chạy, không suy ra trạng thái staging hoặc production.
- [`conftest.py`](../../../../apps/web/e2e/conftest.py) khởi động Vite riêng ở 5175 cho T4 để UI gọi gateway thật cho cả Integration, Notification và AI; cổng 5174 vẫn dùng cấu hình kiểm thử cơ sở. Không dùng dữ liệu mô phỏng để xác nhận provider (nhà cung cấp) hoạt động.
- `READY_REAL`: hành vi cụ thể đã chạy thật. `DEGRADED_UI_TESTABLE`: kiểm được hành vi UI khi phụ thuộc bị lỗi. `GATED_PROVIDER`: thiếu điều kiện chạy luồng thành công. `NOT VERIFIED`: chưa có bằng chứng; không phải PASS.

## 2. Ma trận sẵn sàng và độ phủ

| Module | Sẵn sàng | Hành vi được kiểm trên UI | Lượt PASS |
|---|---|---|---:|
| GitHub | **Một phần** · `DEGRADED_UI_TESTABLE` | Cài đặt tài khoản báo lỗi rõ ràng; bấm Thử lại phát sinh yêu cầu thật; tab Mã nguồn khi chưa nối; trưởng nhóm mở trình chọn kho mã rồi đóng; thành viên bị từ chối khi mở cài đặt. Kiểm không lộ trang lỗi gateway ở cả cài đặt tài khoản lẫn trình chọn. | 4 |
| AI | **Một phần** · `DEGRADED_UI_TESTABLE` | Mô tả không hợp lệ chặn gửi; gửi từ hộp thoại gặp lỗi thì không sinh issue (đối chiếu dữ liệu); nút không hiện với thành viên hoặc giảng viên trong ngữ cảnh đã kiểm. | 4 |
| Thông báo | **Một phần** · `DEGRADED_UI_TESTABLE` | Chuông, hộp thư và tùy chọn nhận email hiển thị lỗi; nút Thử lại trên chuông phát sinh yêu cầu thật. Bộ đếm về 0 trong trạng thái lỗi, không chứng minh hộp thư thật không có thông báo. | 3 |
| Tệp đính kèm | **Một phần** · `READY_REAL` cho kiểm tra đầu vào; R2 `GATED_PROVIDER` | Loại không hỗ trợ, tệp rỗng, tệp vượt 25 MB bị từ chối trước khi tải. Tệp hợp lệ đi đến lỗi lưu trữ; tải lại vẫn không thấy tệp. | 4 |
| Email khôi phục | **Một phần** · `READY_REAL` cho giao diện yêu cầu | Chặn địa chỉ sai; yêu cầu từ tài khoản có/không tồn tại có cùng thông báo trung tính; liên kết reset thiếu dữ liệu dẫn về màn yêu cầu mới. Phản hồi nhận yêu cầu không chứng minh giao thư. | 3 |
| **Tổng** | **15 định nghĩa kiểm thử, 18 lượt** | Hai biến thể vai trò AI và ba biến thể tệp không hợp lệ. | **18** |

Nguồn các kỳ vọng: [`test_integrations_ui_e2e.py`](../../../../apps/web/e2e/test_integrations_ui_e2e.py). Vai trò: khách (khôi phục mật khẩu), sinh viên thành viên, trưởng nhóm và giảng viên; không có ca T4 riêng cho quản trị viên.

## 3. DEF-T4-01 — Lộ nội dung lỗi gateway

**Mở · Trung bình · chưa có ca tự động bảo vệ.** Trên Chromium, đăng nhập trưởng nhóm và vào `/notifications`; ở hồ sơ mở vùng **Thông báo qua email**; hoặc trong Backlog nhập mô tả hợp lệ và chọn **Tạo gợi ý** trong dialog AI. Khi gateway trả 503, UI phải báo lỗi bằng tiếng Việt dễ hiểu, không hiển thị chi tiết nội bộ. Quan sát thực tế: nội dung HTML của trang 503 xuất hiện dưới dạng văn bản trên cả ba bề mặt. GitHub hiển thị lỗi thân thiện, không nằm trong lỗi này. Ảnh trong `tests/reports/e2e/screenshots/`: `T4_INT_NOTIFICATIONS_inbox_unavailable.png`, `T4_INT_AI_unavailable.png`. PASS của các ca suy giảm chỉ xác nhận trạng thái lỗi, không xác nhận nội dung lỗi đã đạt yêu cầu.

## 4. Luồng thành công chưa xác minh

| ID theo dõi | Kịch bản | Trạng thái và điều kiện còn thiếu |
|---|---|---|
| T4-G1 | Hoàn tất OAuth GitHub và giữ kết nối tài khoản | `GATED_PROVIDER` · Integration/GitHub không sẵn sàng |
| T4-G2 | Gắn/đổi kho mã và đồng bộ dữ liệu GitHub hiện lên dự án/issue | `GATED_PROVIDER` · chưa có kết nối GitHub chạy thật |
| T4-G3 | Nhận gợi ý AI và duyệt để tạo issue | `GATED_PROVIDER` · AI không sẵn sàng |
| T4-G4 | Chia nhiệm vụ con bằng AI từ chi tiết issue | `NOT VERIFIED` · lần dò không cho kết quả quan sát được |
| T4-G5 | Nhận, đánh dấu đã đọc và cập nhật bộ đếm thông báo thật | `GATED_PROVIDER` · Notification không sẵn sàng |
| T4-G6 | Lưu tùy chọn thông báo email và đọc lại sau tải trang | `GATED_PROVIDER` · Notification không sẵn sàng |
| T4-G7 | Lưu, tải xuống và xóa tệp qua Cloudflare R2 | `GATED_PROVIDER` · tải tệp hợp lệ không thành công |
| T4-G8 | Nhận email và đổi mật khẩu bằng liên kết hợp lệ | `NOT VERIFIED` · không xác minh được giao thư SMTP hay token hợp lệ |

Tám kịch bản theo dõi trên **không thuộc mẫu số 18 lượt pytest**. Đối chiếu tổng và quyết định nghiệm thu tại [báo cáo T0–T5](UTask_T0_T5_Final_UI_E2E_Acceptance_Report.md).
