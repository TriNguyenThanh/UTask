# Kiểm thử API Tự động (Postman + Newman) — UTask BTL

Bộ kiểm thử này chạy trực tiếp qua **Nginx Gateway (`http://localhost:8080`)** vào các container Docker đang hoạt động (`core-service`, `ai-service`, `postgres`, `redis`) để kiểm chứng các luồng **US-01 đến US-05** và bảo mật **OWASP A01 / A03**.

## Thành phần trong thư mục

- [utask_btl.postman_collection.json](utask_btl.postman_collection.json): Bộ Postman Collection v2.1.0 gồm **7 nhóm thư mục** (`00 - Smoke & Auth`, `01 - US-05`, `02 - US-04`, `03 - US-03`, `04 - US-01`, `05 - US-02`, `06 - OWASP Internal Route Isolation`).
- [utask.postman_environment.template.json](utask.postman_environment.template.json): File biến môi trường mẫu **không chứa mật khẩu hay token thật**.
- [seed_api_fixtures.py](seed_api_fixtures.py): Script tạo bộ dữ liệu cô lập mới cho mỗi lần chạy (user, lớp, nhóm, dự án, task, GitHub link) trong container `utask-core-service-1`, không xóa hay sửa dữ liệu đang có.
- [render_api_report.py](render_api_report.py): Xóa token/mật khẩu khỏi kết quả Newman và xuất báo cáo HTML tiếng Việt tại `tests/reports/api/newman-summary.html`.
- [run_api_tests.ps1](run_api_tests.ps1): Script chạy tự động trọn gói bằng 1 lệnh.

## Cách chạy nhanh (Khi Docker đang bật)

Chạy lệnh sau tại thư mục gốc `D:\Projects\UTask`:

```powershell
powershell -ExecutionPolicy Bypass -File tests/api/run_api_tests.ps1
```

Sau khi chạy xong, mở file báo cáo `tests/reports/api/newman-summary.html` bằng trình duyệt để xem bảng thống kê chi tiết (Request, Assertion, HTTP Status, thời gian phản hồi trung bình & `p95`, số lỗi `5xx`).

## Cách mở bằng giao diện Postman Desktop

1. Import file [utask_btl.postman_collection.json](utask_btl.postman_collection.json) vào Postman.
2. Sau khi chạy `run_api_tests.ps1` một lần (hoặc import [utask.postman_environment.template.json](utask.postman_environment.template.json) rồi điền ID tương ứng), chọn Environment và chạy từng thư mục hoặc bấm **Run collection**. Lưu ý các thư mục `02 -> 03` dùng biến `created_task_id` sinh ra ở bước tạo task nên cần chạy theo thứ tự.

## Ghi chú phạm vi & minh bạch kỹ thuật

- Các request gửi tới **AI Service (`/api/ai/v1/requests`)** trong collection này kiểm thử lớp bảo mật `401`, biên đầu vào `422 INVALID_INPUT`, phân quyền dự án `403 TARGET_ACCESS_DENIED` và `404 REQUEST_NOT_FOUND` (không kích hoạt gọi LLM trả phí trong mỗi lần chạy CI/demo).
- Ở cấu hình Docker local hiện tại (`WORK_AI_ADAPTER=UnavailableProposals`), các ca gọi `/tasks/bulk-apply-ai/` trong Newman kiểm thử các lớp bảo vệ `403`, `404` và `400` trước khi chạm adapter AI; toàn bộ luồng `201 Created`, replay `Idempotency-Key`, kiểm tra nguồn gốc `AI_BACKLOG` và xung đột hash `422 AI_ITEM_PAYLOAD_CONFLICT` đã được kiểm chứng tự động ở tầng Integration Test trong [test_work_user_stories.py](../../apps/core-service/tests/integration/work/test_work_user_stories.py).
