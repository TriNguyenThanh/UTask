# Kiểm thử Hiệu năng (Grafana k6 Load, Spike & Stress Test) — UTask BTL

Bộ kịch bản **k6** đo thời gian phản hồi phân vị (`p95`), thông lượng (`req/s`) và tỷ lệ lỗi (`Error %`) trực tiếp trên môi trường **Docker local (`http://localhost:8080`)** cho toàn bộ **11 User Story** trong [user_story.md](../user_story.md).

> [!CAUTION]
> **CHỈ CHẠY TRÊN LOCALHOST (`http://localhost:8080`)!** Tất cả kịch bản k6 đều tự động hủy thực thi nếu `BASE_URL` không trỏ tới `localhost` hoặc `127.0.0.1`, tuyệt đối không bắn tải vào staging/production.

## 1. Bộ hiệu năng Nhóm Project, GitHub & AI (`US1-01..US1-04`, `US3-02`)

- [load_test.js](load_test.js): **Load Test** `20 VUs × 40s` (lặp **3 lần** lấy trung bình `p95`), mô phỏng đọc dự án, danh sách task, chi tiết task kèm liên kết GitHub và ~10% tạo task mới (`p95 < 500 ms`, `Error < 1%`).
- [spike_test.js](spike_test.js): **Spike Test** `5 -> 60 -> 5 VUs` trong `40s` (`p95 < 1.500 ms`, `Error < 5%`).
- [render_perf_report.py](render_perf_report.py): Tổng hợp kết quả và cấu hình máy thành báo cáo HTML tại `tests/reports/performance/k6-summary.html`.

```powershell
# Windows (PowerShell)
powershell -ExecutionPolicy Bypass -File tests/performance/run_performance_tests.ps1
```

```bash
# Linux / macOS (Bash)
bash tests/performance/run_performance_tests.sh
```

---

## 2. Bộ hiệu năng Nhóm Auth, Classroom & Workflow (`US2-01..US2-04`, `US1-03`)

Sử dụng dữ liệu seed từ [seed_user_story_2_fixtures.py](../api/seed_user_story_2_fixtures.py):

- [user_story_2/load_test.js](user_story_2/load_test.js): **Load Test** (`20 VUs`, `40s`) đa vai trò (`US2-01` `/api/auth/me`, `US2-02`/`US2-03` danh sách lớp & tham gia lớp idempotent, `US2-04` My Work / Kanban / Dashboard / Activities, và `US1-03` tạo + chuyển trạng thái task). Ngưỡng: `p95 < 500 ms`, `Error < 1%`.
- [user_story_2/spike_test.js](user_story_2/spike_test.js): **Spike Test** (`5 -> 60 -> 5 VUs`, `40s`) dùng `http.batch`. Ngưỡng: `p95 < 1.500 ms`, `Error < 5%`.
- [user_story_2/stress_test.js](user_story_2/stress_test.js): **Stress Test** (`15 -> 35 -> 70 -> 0 VUs`, `50s`) tìm ngưỡng bão hòa. Ngưỡng: `p95 < 2.000 ms`, `Error < 5%`.
- [user_story_2/run_user_story_2_performance_tests.sh](user_story_2/run_user_story_2_performance_tests.sh): Xuất báo cáo tại `tests/reports/performance/user_story_2/k6-summary.html`.

```bash
bash tests/performance/user_story_2/run_user_story_2_performance_tests.sh --stress
```

---

## 3. Bộ hiệu năng Nhóm Subtask, Blocked & Repository (`US3-01..US3-03`, `US1-01..US1-02`)

Sử dụng dữ liệu seed từ [seed_user_story_3_fixtures.py](../api/seed_user_story_3_fixtures.py):

- [user_story_3/load_test.js](user_story_3/load_test.js): **Load Test** (`20 VUs`, `40s`) đo 6 endpoint đọc chính (công việc cha kèm subtask `US3-01`, backlog `US1-02`, công việc bị chặn & nhật ký `US3-02`, liên kết GitHub `US1-01`, trạng thái kho `US3-03`) kèm đường ghi thưa tạo subtask và đổi trạng thái chặn. Ngưỡng: `p95 < 500 ms`, `Error < 1%`.
- [user_story_3/spike_test.js](user_story_3/spike_test.js): **Spike Test** (`5 -> 60 -> 5 VUs`, `40s`) bắn `http.batch` 6 endpoint đọc chính. Ngưỡng: `p95 < 1.500 ms`, `Error < 5%`.
- [user_story_3/stress_test.js](user_story_3/stress_test.js): **Stress Test** (`15 -> 35 -> 70 -> 0 VUs`, `50s`). Ngưỡng: `p95 < 2.000 ms`, `Error < 5%`.
- [user_story_3/run_user_story_3_performance_tests.sh](user_story_3/run_user_story_3_performance_tests.sh): Xuất báo cáo tại `tests/reports/performance/user_story_3/k6-summary.html`.
- [user_story_3/shared.js](user_story_3/shared.js): Module dùng chung đọc biến môi trường, chặn chạy ngoài `localhost` và gom nhóm endpoint.

```bash
bash tests/performance/user_story_3/run_user_story_3_performance_tests.sh --stress
```

> [!IMPORTANT]
> Core giới hạn mặc định `user: 300/min` ([base.py](../../apps/core-service/config/settings/base.py)), nên tải k6 sẽ bị từ chối `429` nếu không nâng giới hạn tạm thời. Có thể bật tạm qua biến môi trường shell mà **không cần sửa `.env`**: chạy `CORE_THROTTLE_RATE_OVERRIDE=100000/min docker compose up -d --no-deps --force-recreate core-service && docker compose restart nginx` (trên PowerShell đặt `$env:CORE_THROTTLE_RATE_OVERRIDE = "100000/min"`), đo xong thì chạy lại `docker compose up -d --no-deps --force-recreate core-service` khi đã bỏ biến để khôi phục mặc định. Trên Windows Git Bash có thể truyền `US2_PYTHON=python` / `US3_PYTHON=python` nếu `python3` trỏ tới Microsoft Store stub.
