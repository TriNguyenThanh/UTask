# Kiểm thử Hiệu năng (k6 Load & Spike Test) — UTask BTL

Bộ kịch bản **k6** đo tốc độ phản hồi (`p95`), thông lượng (`req/s`) và tỷ lệ lỗi (`Error %`) trực tiếp trên môi trường **Docker local (`http://localhost:8080`)**.

> [!CAUTION]
> **CHỈ CHẠY TRÊN LOCALHOST (`http://localhost:8080`)!** Cả [load_test.js](load_test.js) và [spike_test.js](spike_test.js) đều tự động hủy thực thi nếu `BASE_URL` không trỏ tới `localhost` hoặc `127.0.0.1`, tuyệt đối không bắn tải vào staging/production.

## Kịch bản kiểm thử

- [load_test.js](load_test.js): **Load Test** 20 người dùng ảo (`20 VUs`, `40 giây`), mô phỏng đọc dự án, danh sách task, chi tiết task kèm liên kết GitHub và ~10% tạo task mới. Chạy **3 lần liên tiếp** để lấy giá trị trung bình tin cậy. Ngưỡng SLA theo [test_plan.md](../test_plan.md): `p95 < 500 ms`, `Error < 1%`.
- [spike_test.js](spike_test.js): **Spike Test** tăng đột biến từ `5 -> 60 -> 5 VUs` trong `40 giây` để kiểm tra khả năng chịu tải đột ngột và phục hồi của gateway/backend.
- [render_perf_report.py](render_perf_report.py): Tổng hợp 3 lần Load + Spike + cấu hình máy thành báo cáo HTML tại `tests/reports/performance/k6-summary.html`.

## Cách chạy bằng 1 lệnh

**Windows (PowerShell — bộ cơ bản US-01..US-05):**

```powershell
powershell -ExecutionPolicy Bypass -File tests/performance/run_performance_tests.ps1
```

**Linux / macOS (Bash — bộ cơ bản US-01..US-05):**

```bash
bash tests/performance/run_performance_tests.sh
```

## Bộ Performance Test User Story 2 (`G15-6` đến `G15-10`)

Bộ kịch bản k6 mở rộng cho [user_story_2.md](../user_story_2.md) sử dụng dữ liệu seed từ [seed_user_story_2_fixtures.py](../api/seed_user_story_2_fixtures.py), bao gồm:

- [user_story_2/load_test.js](user_story_2/load_test.js): **Load Test** (`20 VUs`, `40 giây`) đo tải ổn định đa vai trò (`G15-7` `/api/auth/me`, `G15-8`/`G15-9` danh sách lớp & tham gia lớp idempotent, `G15-10` My Work / Kanban / Dashboard / Activities, và `G15-6` tạo + chuyển trạng thái task tuần tự). Ngưỡng: `p95 < 500 ms`, `Error < 1%`.
- [user_story_2/spike_test.js](user_story_2/spike_test.js): **Spike Test** (`5 -> 60 -> 5 VUs`, `40 giây`) bắn `http.batch` đồng thời các endpoint đọc chính giữa các vai trò. Ngưỡng: `p95 < 1500 ms`, `Error < 5%`.
- [user_story_2/stress_test.js](user_story_2/stress_test.js): **Stress Test** (`15 -> 35 -> 70 -> 0 VUs`, `50 giây`) kiểm tra ngưỡng bão hòa theo bậc thang. Ngưỡng: `p95 < 2000 ms`, `Error < 5%`.
- [user_story_2/run_user_story_2_performance_tests.sh](user_story_2/run_user_story_2_performance_tests.sh): Script Bash chạy trọn bộ (mặc định 3 lần Load + 1 lần Spike; hỗ trợ `--quick` cho 1 lần Load + Spike và `--stress` để chạy thêm Stress Test), xuất báo cáo tại `tests/reports/performance/user_story_2/k6-summary.html`.

```bash
# Chạy đầy đủ (3 lần Load + Spike)
bash tests/performance/user_story_2/run_user_story_2_performance_tests.sh

# Chạy nhanh kiểm chứng hoặc chạy kèm Stress Test
bash tests/performance/user_story_2/run_user_story_2_performance_tests.sh --quick --stress
```

## Bộ Performance Test User Story 3 (`US3-01` đến `US3-05`)

Bộ kịch bản k6 mở rộng cho [user_story_3.md](../user_story_3.md), dùng dữ liệu seed từ [seed_user_story_3_fixtures.py](../api/seed_user_story_3_fixtures.py):

- [user_story_3/load_test.js](user_story_3/load_test.js): **Load Test** (`20 VUs`, `40 giây`) đo đường đọc chính của cả 5 User Story: công việc cha kèm công việc con (`US3-01`), danh sách công việc dự án (`US3-02`), công việc bị chặn và nhật ký lý do (`US3-03`), liên kết GitHub của công việc (`US3-04`), trạng thái kho mã nguồn (`US3-05`); kèm đường ghi thưa là tạo công việc con và đổi trạng thái chặn. Ngưỡng: `p95 < 500 ms`, `Error < 1%`.
- [user_story_3/spike_test.js](user_story_3/spike_test.js): **Spike Test** (`5 -> 60 -> 5 VUs`, `40 giây`) bắn `http.batch` sáu endpoint đọc chính. Ngưỡng: `p95 < 1500 ms`, `Error < 5%`.
- [user_story_3/stress_test.js](user_story_3/stress_test.js): **Stress Test** (`15 -> 35 -> 70 -> 0 VUs`, `50 giây`) tìm ngưỡng bão hòa theo bậc thang. Ngưỡng: `p95 < 2000 ms`, `Error < 5%`.
- [user_story_3/run_user_story_3_performance_tests.sh](user_story_3/run_user_story_3_performance_tests.sh): Script Bash chạy trọn bộ, xuất báo cáo tại `tests/reports/performance/user_story_3/k6-summary.html`.
- [user_story_3/shared.js](user_story_3/shared.js): module dùng chung cho cả ba kịch bản — đọc biến môi trường, chặn chạy ngoài `localhost`, danh sách sáu endpoint đọc, hai dạng gửi (tuần tự và `http.batch`) và hai đường ghi (tạo công việc con, đổi trạng thái chặn).

```bash
# Chạy đầy đủ (3 lần Load + Spike)
bash tests/performance/user_story_3/run_user_story_3_performance_tests.sh

# Chạy nhanh kiểm chứng hoặc chạy kèm Stress Test
bash tests/performance/user_story_3/run_user_story_3_performance_tests.sh --quick --stress
```

> [!IMPORTANT]
> Core giới hạn mặc định `user: 300/min` ([base.py](../../apps/core-service/config/settings/base.py)), nên tải k6 sẽ bị từ chối `429` và số đo mất ý nghĩa. Runner dừng ngay nếu `CORE_THROTTLE_RATE_OVERRIDE` chưa đủ lớn. Trước khi đo, đặt `CORE_THROTTLE_RATE_OVERRIDE=100000/min` trong `.env`, chạy `docker compose up -d --force-recreate core-service`, và trả biến này về rỗng sau khi đo xong. Load Test cũng khôi phục trạng thái chặn ban đầu của công việc trong `teardown` để chạy lại được nhiều lần.
