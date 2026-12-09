# Bộ kiểm thử hồi quy giao diện Web (Playwright E2E)

Thư mục này chứa bộ kiểm thử hồi quy trình duyệt (`79` ca kiểm thử thuộc các nhóm T0–T5: phân quyền, vòng đời lớp/nhóm, hành trình dự án/công việc, bàn làm việc, tích hợp, bố cục đáp ứng, khả năng tiếp cận `axe-core`, đa trình duyệt, tương tác và độ ổn định) dành riêng cho ứng dụng Web (`apps/web`).

Bộ kiểm thử nghiệm thu chuẩn Bài tập lớn (gắn `case_id` theo User Story) nằm tách biệt tại [tests/e2e/](../../../tests/e2e/README.md). Các Page Object lõi được tái sử dụng trực tiếp từ `tests/e2e/pages/` qua `pythonpath = . ../../..` trong [pytest.ini](pytest.ini) để tránh trùng lặp mã nguồn.

## Cài đặt phụ thuộc

Dùng chung danh sách gói Python đã khóa của dự án:

```powershell
pip install -r tests/e2e/requirements.txt
python -m playwright install chromium
```

## Lệnh chạy cục bộ

Đảm bảo stack Docker local đang chạy tại `http://localhost:8080` và đã cài gói frontend (`pnpm --dir apps/web install --frozen-lockfile`):

```powershell
python -m pytest apps/web/e2e -c apps/web/e2e/pytest.ini --junitxml=apps/web/e2e/reports/web-e2e-junit.xml
```

Báo cáo, bản build xem trước và ảnh chụp màn hình lỗi được xuất vào `apps/web/e2e/reports/` (đã nằm trong quy tắc loại trừ `reports/` của `.gitignore`).
