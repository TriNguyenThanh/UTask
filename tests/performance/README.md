# Kiểm thử Hiệu năng (k6 Load & Spike Test) — UTask BTL

Bộ kịch bản **k6** đo tốc độ phản hồi (`p95`), thông lượng (`req/s`) và tỷ lệ lỗi (`Error %`) trực tiếp trên môi trường **Docker local (`http://localhost:8080`)**.

> [!CAUTION]
> **CHỈ CHẠY TRÊN LOCALHOST (`http://localhost:8080`)!** Cả [load_test.js](load_test.js) và [spike_test.js](spike_test.js) đều tự động hủy thực thi nếu `BASE_URL` không trỏ tới `localhost` hoặc `127.0.0.1`, tuyệt đối không bắn tải vào staging/production.

## Kịch bản kiểm thử

- [load_test.js](load_test.js): **Load Test** 20 người dùng ảo (`20 VUs`, `40 giây`), mô phỏng đọc dự án, danh sách task, chi tiết task kèm liên kết GitHub và ~10% tạo task mới. Chạy **3 lần liên tiếp** để lấy giá trị trung bình tin cậy. Ngưỡng SLA theo [test_plan.md](../test_plan.md): `p95 < 500 ms`, `Error < 1%`.
- [spike_test.js](spike_test.js): **Spike Test** tăng đột biến từ `5 -> 60 -> 5 VUs` trong `40 giây` để kiểm tra khả năng chịu tải đột ngột và phục hồi của gateway/backend.
- [render_perf_report.py](render_perf_report.py): Tổng hợp 3 lần Load + Spike + cấu hình máy thành báo cáo HTML tại `tests/reports/performance/k6-summary.html`.

## Cách chạy bằng 1 lệnh

```powershell
powershell -ExecutionPolicy Bypass -File tests/performance/run_performance_tests.ps1
```
