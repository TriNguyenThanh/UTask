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

---

## Bộ kiểm thử mở rộng cho `user_story_3.md` (`US3-01` .. `US3-05`)

Bộ kiểm thử API độc lập cho 5 User Story trong [user_story_3.md](../user_story_3.md), đặt cùng quy ước đặt tên với bộ `user_story_2` để không ảnh hưởng cổng CI của `US-01..US-05`:

- [utask_user_story_3.postman_collection.json](utask_user_story_3.postman_collection.json): **120 request**, phủ **46 case ID** dạng `TC_US3_0X_NNN` của [user_story_3_test_cases.xlsx](../user_story_3_test_cases.xlsx). Lần chạy thật gần nhất: 110 request thực thi, 243 assertion, 0 lỗi; 10 request nhóm GitHub thật bỏ qua vì chưa cấp `US3_PROVIDER_ENV`.
- [seed_user_story_3_fixtures.py](seed_user_story_3_fixtures.py): Script seed dữ liệu cô lập cho các vai trò Trưởng nhóm, Thành viên, Giảng viên và người ngoài dự án.
- [run_user_story_3_api_tests.sh](run_user_story_3_api_tests.sh): Script bash kiểm tra hạ tầng, seed và chạy Newman, dùng chung [render_api_report.py](render_api_report.py).
- [utask_user_story_3.postman_environment.template.json](utask_user_story_3.postman_environment.template.json): Mẫu environment không chứa bí mật; runner tự sinh environment thật tại `tests/reports/api/runtime-us3.postman_environment.json`.

Chạy nhanh (khi Docker Compose đang bật):

```bash
bash tests/api/run_user_story_3_api_tests.sh
```

Nhóm `07 — Chat AI thật` gọi mô hình ngôn ngữ thật qua `ai-service`, nên mặc định bỏ qua. Bật bằng `US3_AI_CHAT=true` và cần `ai-service` đang chạy với `MOCK_TEST=false`, `AI_DATABASE_URL` cùng khóa nhà cung cấp hợp lệ:

```bash
US3_AI_CHAT=true bash tests/api/run_user_story_3_api_tests.sh
```

Nội dung câu trả lời của mô hình không tất định, nên các assertion chỉ kiểm hợp đồng: mã HTTP, `turn_id`, header `Location`, trạng thái cuối, `result.kind`, và với kế hoạch nháp là `plan_id`, `project_id`, `version`, `digest` 64 ký tự hex cùng danh sách `actions` khác rỗng. Khi nhà cung cấp trả lỗi tạm thời (`error.retryable = true`), kịch bản gửi lại lượt chat tối đa 3 lần; hết số lần vẫn lỗi thì tính là thất bại, không chuyển thành PASS.
