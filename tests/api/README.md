# Kiểm thử API Tự động (Postman + Newman) — UTask BTL

Bộ kiểm thử này chạy trực tiếp qua **Nginx Gateway (`http://localhost:8080`)** vào các container Docker đang hoạt động (`core-service`, `ai-service`, `postgres`, `redis`) để kiểm chứng toàn bộ **11 User Story** trong [user_story.md](../user_story.md) và bảo mật **OWASP A01 / A03 / A07**.

## 1. Bộ API Nhóm Project, GitHub & AI (`US1-01..US1-04`, `US3-02`)

- [utask.postman_collection.json](utask.postman_collection.json): Bộ Postman Collection v2.1.0 gồm **7 nhóm thư mục** (`00 - Smoke & Auth`, `01 - US1-04 Join Group by Code`, `02 - US1-03 Task Create & Assign`, `03 - US3-02 Task Blocked & Unblocked`, `04 - US1-01 Task GitHub Links`, `05 - US1-02 AI Chat & Plan Apply`, `06 - OWASP A01 Gateway Internal Route Isolation`) với **73 request** (`313` assertions, kèm kiểm soát `< 500` và `< 5000ms`).
- [utask.postman_environment.template.json](utask.postman_environment.template.json): File biến môi trường mẫu **không chứa mật khẩu hay token thật**.
- [seed_api_fixtures.py](seed_api_fixtures.py): Script tạo bộ dữ liệu cô lập mới cho mỗi lần chạy (user, lớp, nhóm, dự án, task, GitHub link) trong container `utask-core-service-1`, không xóa hay sửa dữ liệu đang có.
- [render_api_report.py](render_api_report.py): Xóa token/mật khẩu khỏi kết quả Newman và xuất báo cáo HTML tiếng Việt tại `tests/reports/api/newman-summary.html`.
- [run_api_tests.ps1](run_api_tests.ps1): Script chạy tự động trọn gói bằng 1 lệnh.

```powershell
powershell -ExecutionPolicy Bypass -File tests/api/run_api_tests.ps1
```

*(Thư mục `05 - US1-02 AI Chat & Plan Apply` kiểm chứng ngữ cảnh chat, biên nhận áp dụng kế hoạch `POST /api/work/projects/{id}/chat-plans/apply/` và chặn lỗi theo [contract chat](../../contracts/api/ai-chat-v1.yaml).)*

---

## 2. Bộ API Nhóm Auth, Classroom & Workflow (`US2-01..US2-04`, `US1-03`)

- [utask_user_story_2.postman_collection.json](utask_user_story_2.postman_collection.json): Bộ Postman Collection gồm **6 thư mục** (`102` request, `458` assertions: `00 - Smoke & Role Logins`, `01 - US2-01 Login, RBAC & Logout`, `02 - US2-02 Teacher Create Class & Join Code`, `03 - US2-03 Student Join Class by Code`, `04 - US1-03 Student Create Project Task`, `05 - US2-04 Update Task Status & Project Progress`).
- [utask_user_story_2.postman_environment.template.json](utask_user_story_2.postman_environment.template.json): File biến môi trường mẫu không chứa mật khẩu hay token thật.
- [seed_user_story_2_fixtures.py](seed_user_story_2_fixtures.py): Script seed dữ liệu cô lập cho 3 vai trò (`SYSTEM_ADMIN`, `TEACHER`, `STUDENT`), các trạng thái lớp/mã lớp và 2 dự án tách biệt cho `US1-03` và `US2-04`.
- [run_user_story_2_api_tests.sh](run_user_story_2_api_tests.sh): Script bash tự động chạy Newman và xuất báo cáo sạch tại `tests/reports/api/newman-us2-summary.html`.

```bash
bash tests/api/run_user_story_2_api_tests.sh
```

---

## 3. Bộ API Chuyên sâu Subtask, Blocked & Repository Connection (`US3-01..US3-03`, `US1-01..US1-02`)

- [utask_user_story_3.postman_collection.json](utask_user_story_3.postman_collection.json): **120 request** (`95` request nhóm `00..05` — gồm `86` chạy mặc định Core-only [`371` assertions, kèm kiểm soát `< 500` và `< 5000ms`] và `9` yêu cầu cờ `WORK_GITHUB_CONNECTION_ENABLED=true`; `15` request opt-in GitHub thật ở nhóm `06`; `10` request opt-in Chat AI thật ở nhóm `07`), gắn truy vết `TC_US*` trực tiếp vào [utask_test_cases.xlsx](../utask_test_cases.xlsx).
- [seed_user_story_3_fixtures.py](seed_user_story_3_fixtures.py): Script seed dữ liệu cô lập cho các vai trò Trưởng nhóm, Thành viên, Giảng viên và người ngoài dự án.
- [run_user_story_3_api_tests.sh](run_user_story_3_api_tests.sh): Script bash kiểm tra hạ tầng, seed và chạy Newman, dùng chung [render_api_report.py](render_api_report.py).
- [utask_user_story_3.postman_environment.template.json](utask_user_story_3.postman_environment.template.json): Mẫu environment không chứa bí mật; runner tự sinh environment tạm tại `tests/reports/api/runtime-us3.postman_environment.json`.

```bash
bash tests/api/run_user_story_3_api_tests.sh
```

*(Nhóm `07 — Chat AI thật` mặc định bỏ qua; bật bằng `US3_AI_CHAT=true` khi `ai-service` chạy với khóa nhà cung cấp hợp lệ. Các assertion chỉ kiểm hợp đồng cấu trúc JSON, `digest` 64 ký tự hex và mã HTTP thay vì câu chữ phi tất định.)*

## Cách mở bằng giao diện Postman Desktop

1. Import tệp collection tương ứng vào Postman.
2. Import tệp `*.postman_environment.template.json` (hoặc tệp runtime sau khi chạy runner) rồi bấm **Run collection** theo thứ tự thư mục.
