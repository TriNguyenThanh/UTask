# Kiểm thử API Tự động (Postman + Newman) — UTask BTL

Bộ kiểm thử này chạy trực tiếp qua **Nginx Gateway (`http://localhost:8080`)** vào các container Docker đang hoạt động (`core-service`, `ai-service`, `postgres`, `redis`) để kiểm chứng các luồng **US-01 đến US-05** và bảo mật **OWASP A01 / A03**.

## Thành phần trong thư mục

- [utask.postman_collection.json](utask.postman_collection.json): Bộ Postman Collection v2.1.0 gồm **6 nhóm thư mục** (`00 - Smoke & Auth`, `01 - US-05`, `02 - US-04`, `03 - US-03`, `04 - US-01`, `06 - OWASP Internal Route Isolation`).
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

1. Import file [utask.postman_collection.json](utask.postman_collection.json) vào Postman.
2. Sau khi chạy `run_api_tests.ps1` một lần (hoặc import [utask.postman_environment.template.json](utask.postman_environment.template.json) rồi điền ID tương ứng), chọn Environment và chạy từng thư mục hoặc bấm **Run collection**. Lưu ý các thư mục `02 -> 03` dùng biến `created_task_id` sinh ra ở bước tạo task nên cần chạy theo thứ tự.

## Ghi chú phạm vi

Nhóm kiểm thử request-analysis và bulk-apply proposal AI cũ đã được gỡ cùng
endpoint. Collection hiện kiểm tra Core và cô lập route nội bộ qua gateway;
không coi đây là nghiệm thu chat. API chat cần bộ kiểm thử theo
[contract chat](../../contracts/api/ai-chat-v1.yaml), Work apply kế hoạch chat
và Web chatbox vẫn chưa triển khai.

---

## Bộ kiểm thử mở rộng cho `user_story_2.md` (`G15-6` .. `G15-10`)

Bộ kiểm thử API độc lập cho 5 User Story trong [user_story_2.md](../user_story_2.md) được tách riêng để không ảnh hưởng cổng CI của `US-01..US-05`:

- [utask_user_story_2.postman_collection.json](utask_user_story_2.postman_collection.json): Bộ Postman Collection gồm **6 thư mục** (`00 - Smoke & Role Logins`, `01 - G15-7 Login, RBAC & Logout`, `02 - G15-8 Teacher Create Class & Join Code`, `03 - G15-9 Student Join Class by Code`, `04 - G15-6 Student Create Project Task`, `05 - G15-10 Update Task Status & Project Progress`).
- [utask_user_story_2.postman_environment.template.json](utask_user_story_2.postman_environment.template.json): File biến môi trường mẫu không chứa mật khẩu hay token thật.
- [seed_user_story_2_fixtures.py](seed_user_story_2_fixtures.py): Script seed dữ liệu cô lập cho 3 vai trò (`SYSTEM_ADMIN`, `TEACHER`, `STUDENT`), các trạng thái lớp/mã lớp và 2 dự án tách biệt cho `G15-6` và `G15-10`.
- [run_user_story_2_api_tests.sh](run_user_story_2_api_tests.sh): Script bash tự động chạy Newman và xuất báo cáo sạch tại `tests/reports/api/newman-us2-summary.html`.

Chạy nhanh (khi Docker Compose đang bật):

```bash
bash tests/api/run_user_story_2_api_tests.sh
```
