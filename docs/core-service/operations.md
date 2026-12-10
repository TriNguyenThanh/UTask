# Vận hành, Cấu hình & Kiểm thử — UTask Core Service

Tài liệu này hướng dẫn cấu hình môi trường, thành phần runtime, tác vụ nền, lệnh quản trị và kiểm thử cho [`apps/core-service`](../../apps/core-service/README.md).

## 1. Thành phần runtime trong Docker Compose

Định nghĩa tại [`infra/compose/core.yml`](../../infra/compose/core.yml) (được gộp vào [`docker-compose.yml`](../../docker-compose.yml)). Ba container dùng chung một image `core-service`:

| Container | Profile | Vai trò | Cổng / Bí danh mạng | Healthcheck |
| --- | --- | --- | --- | --- |
| `core-service` | Mặc định | API HTTP (Gunicorn) cho Identity, Classroom, Work; entrypoint tự chạy `migrate` trước khi phục vụ | Host `127.0.0.1:8001 → 8000`; bí danh Docker: `identity-service`, `classroom-service`, `work-service` | `GET http://localhost:8000/healthz` |
| `core-worker` | Mặc định | Celery Worker + Beat hợp nhất (`-Q core-worker`, `--concurrency=1`), xử lý outbox Kafka và các tác vụ nền định kỳ | Nội bộ | Tệp heartbeat `/home/django/core-worker.heartbeat` (ngưỡng < 30 giây) |
| `core-consumer` | `integration-service` | Consumer Kafka chạy `python manage.py consume_integration` tiêu thụ sự kiện từ `integration-service` | Nội bộ | Kiểm tra tiến trình `manage.py consume_integration` trong `/proc` |

Các tuyến `/healthz`, `/api/auth/healthz`, `/api/classroom/healthz` và
`/api/work/healthz` chỉ nhận `GET` và `HEAD`. `GET` trả JSON
`{"status": "ok"}` với HTTP 200 khi truy vấn kiểm tra PostgreSQL thành công,
hoặc `{"status": "unavailable"}` với HTTP 503 khi truy vấn thất bại. `HEAD`
trả cùng mã trạng thái, không có nội dung phản hồi. Phương thức khác trả HTTP
405 với header `Allow: GET, HEAD` trước khi truy vấn database. Đây là phản hồi
kiểm tra sức khỏe trực tiếp, không dùng khung phản hồi nghiệp vụ.

Khởi động lõi cơ bản (PostgreSQL, Redis, Nginx, `core-service`, `core-worker`):

```bash
docker compose up --build -d
```

Khởi động kèm Kafka và consumer Integration khi cần kiểm thử luồng GitHub:

```bash
docker compose --profile kafka --profile integration-service up --build -d
```

> Sau khi thay đổi biến môi trường trong `.env`, cần tạo lại container (`docker compose up -d --force-recreate`) để Compose nạp lại giá trị mới; `docker compose restart` không nạp lại biến môi trường.

### Gateway Nginx, OpenAPI công khai & Giới hạn tần suất

- **Tin cậy `X-Forwarded-Proto` (`infra/nginx/nginx.conf`):** Nginx dùng khối `geo $realip_remote_addr $is_cf_edge` khớp dải IP cạnh Cloudflare đã tin cậy; chỉ khi kết nối TCP nguồn thuộc Cloudflare thì `$forwarded_proto` mới nhận `X-Forwarded-Proto` gửi lên, ngược lại ép về `$scheme` thực của kết nối.
- **OpenAPI công khai (`/openapi/`, `/api/{auth,classroom,work}/openapi/`):** Phục vụ qua `PublicSpectacularAPIView` (`config/urls_domains/public_all.py`, loại trừ các tuyến nội bộ `/api/v1/internal/` và ẩn security scheme `WorkServiceKey` qua `custom_settings={"APPEND_COMPONENTS": {}}`), cache schema 60 giây khi `DEBUG=False` theo whitelist ngôn ngữ (bỏ qua `?version=` tùy biến) và giới hạn tần suất theo scope `openapi_docs` (`30/min`). Lệnh xuất hợp đồng nội bộ `manage.py export_api_contracts` vẫn giữ nguyên `WorkServiceKey` từ `SPECTACULAR_SETTINGS`.
- **Giới hạn tần suất mặc định (`config/settings/base.py`):** Bật toàn cục `AnonRateThrottle` (`240/min`) và `UserRateThrottle` (`300/min`) cùng `ScopedRateThrottle` (`dj_rest_auth` `120/min`, `user_lookup` `60/min`, `attachment_upload` `60/min`, `oauth` `30/min`, `user_search` `30/min`, `openapi_docs` `30/min`, `registration` `20/min`, `recovery` `20/min`, `avatar_upload` `20/min`, `classroom_join_code` `15/min`). Biến `CORE_THROTTLE_RATE_OVERRIDE` mặc định để trống để giữ nguyên các ngưỡng bảo mật trên; chỉ đặt (ví dụ `10000/min`) cho stack kiểm thử CI/E2E/hiệu năng (production sẽ ghi cảnh báo logger `core.security` khi bật). Các tuyến S2S nội bộ trên `config/urls_internal.py` đặt `throttle_classes = []` để không bị bóp nghẹt từ IP container nội bộ.

## 2. Pipeline cấu hình môi trường

Cấu hình đi theo chuỗi chuẩn: `.env` (mẫu tại [`.env.example`](../../.env.example)) → `infra/env/{database,django,core-service}.env` → Compose `env_file` → `config/settings/{base,development,production,test}.py`. Chi tiết toàn hệ thống xem tại [tài liệu biến môi trường](../system/infrastructure/environment.md).

### Các nhóm biến chính trong `infra/env/core-service.env`

| Nhóm | Biến tiêu biểu | Ghi chú vận hành |
| --- | --- | --- |
| Cơ sở dữ liệu, Redis & Tần suất | `CORE_DB_NAME` (`DATABASE_NAME`), `CORE_DJANGO_SECRET_KEY` (`DJANGO_SECRET_KEY`), `CORE_REDIS_URL`, `CORE_THROTTLE_RATE_OVERRIDE` (trống giữ ngưỡng mặc định; đặt opt-in cho CI/E2E/k6) | Bắt buộc cấu hình DB và secret key; không có secret mặc định cho production. |
| Xác thực JWT & Phiên | `IDENTITY_JWT_PRIVATE_KEY_HOST_PATH` (mount chỉ đọc vào `/run/identity-secrets/jwt-private.pem`), `IDENTITY_JWT_ISSUER`, `IDENTITY_JWT_AUDIENCE`, `IDENTITY_ACCESS_TOKEN_SECONDS` (9000), `IDENTITY_REFRESH_TOKEN_SECONDS` (604800) | Private key không được commit vào Git. |
| Chính sách tài khoản & Mail | `IDENTITY_REQUIRE_EMAIL_ACTIVATION` (`false` local; production bắt buộc `true` trừ khi bật tường minh `IDENTITY_ALLOW_EMAIL_DEFAULT_PASSWORD=true`), `IDENTITY_MAIL_KEY`, `IDENTITY_MAIL_KEY_ID`, `IDENTITY_FRONTEND_URL`, `IDENTITY_CSRF_TRUSTED_ORIGINS` | Khóa AES-256-GCM dùng mã hóa secret trong sự kiện mail gửi sang `notification-service`. |
| Cờ OAuth & Avatar/R2 | `IDENTITY_GOOGLE_ENABLED` (`false`), `IDENTITY_GITHUB_ENABLED` (`false`), `IDENTITY_AVATAR_ENABLED` (`false`), `CORE_STORAGE_ADAPTER`, `CORE_R2_*` | Tắt mặc định; chỉ bật khi đủ cấu hình OAuth / Cloudflare R2. |
| Mã truy cập Classroom | `CLASSROOM_ACCESS_CODE_HMAC_KEY` | Khóa HMAC-SHA-256 băm mã tham gia lớp và mã mời nhóm. |
| Kafka | `KAFKA_BOOTSTRAP_SERVERS`, `KAFKA_SECURITY_PROTOCOL`, `KAFKA_SASL_*`, `IDENTITY_KAFKA_TOPIC`, `WORK_KAFKA_TOPIC`, `WORK_INTEGRATION_KAFKA_GROUP`, `WORK_INTEGRATION_DLQ_TOPIC` | Dùng chung cho `core-worker` (publisher) và `core-consumer` (consumer Integration). |
| Tích hợp S2S vệ tinh | `IDENTITY_SERVICE_KEYS`, `IDENTITY_NOTIFICATION_SERVICE_KEY`, `NOTIFICATION_SERVICE_TOKEN`, `WORK_SERVICE_KEYS` (Integration), `AI_WORK_SERVICE_KEY` (AI↔Work), `WORK_INTEGRATION_ADAPTER`, `WORK_GITHUB_CONNECTION_ENABLED`, `WORK_INTEGRATION_BASE_URL`, `WORK_INTEGRATION_SERVICE_KEY`, `WORK_INTEGRATION_INBOUND_KEYS` | Adapter Integration mặc định là `UnavailableIntegration`. Work apply kế hoạch chat chưa triển khai; xác thực AI↔Work luôn bắt buộc. |

## 3. Tác vụ nền định kỳ (`core-worker`)

Định nghĩa tại `CELERY_BEAT_SCHEDULE` trong [`config/settings/base.py`](../../apps/core-service/config/settings/base.py#L405-L420):

| Tên lịch | Task Celery | Chu kỳ | Trách nhiệm |
| --- | --- | --- | --- |
| `core-outbox` | `apps.messaging.tasks.drain_outbox` | 2 giây | Đọc bản ghi chờ trong `core_outbox_events` theo thứ tự aggregate và phát lên Kafka; chỉ ghi `published_at` sau ACK. |
| `work-github-connections` | `apps.integrations.tasks.recover_connections` | 10 giây | Đối soát, xác nhận hoặc hủy các thao tác kết nối/ngắt kết nối repository GitHub đang chờ xử lý. |
| `work-deadline` | `apps.tasks.tasks.scan_deadlines` | 300 giây | Quét công việc sắp đến hạn hoặc quá hạn để ghi sự kiện nhắc hạn vào outbox. |
| `work-attachment-cleanup` | `apps.collaboration.tasks.cleanup_attachments` | 300 giây | Dọn tệp đính kèm quá hạn xác nhận hoặc mồ côi trên lưu trữ R2. |
| `core-retention-cleanup` | `apps.messaging.tasks.cleanup_core_data` | 3600 giây | Dọn dữ liệu kỹ thuật hết hạn lưu trữ (session hết hạn, idempotency receipt, outbox đã gửi, token hết hạn) và xóa secret mail quá hạn. |

Xem thêm tổng quan hạ tầng tại [tác vụ nền](../system/infrastructure/background-jobs.md) và [Kafka & Outbox](../system/infrastructure/kafka.md).

## 4. Lệnh quản trị (`manage.py`)

Chạy trong container `core-service` hoặc trong `apps/core-service` với môi trường `uv`:

| Lệnh | Mục đích |
| --- | --- |
| `python manage.py seed_global_roles` | Khởi tạo 3 vai trò toàn cục (`STUDENT`, `TEACHER`, `SYSTEM_ADMIN`). |
| `python manage.py bootstrap_identity_admin` | Tạo tài khoản `SYSTEM_ADMIN` ban đầu cho môi trường mới. |
| `python manage.py export_api_contracts` | Xuất đồng bộ 3 hợp đồng OpenAPI YAML tại `contracts/api/{identity,classroom,work}-service.yaml` (hỗ trợ `--validate` để kiểm tra schema). |
| `python manage.py cleanup_core [--apply]` | Xem trước hoặc thực thi (`--apply`) dọn dữ liệu kỹ thuật hết hạn theo cấu hình retention. |
| `python manage.py consume_integration` | Chạy vòng lặp tiêu thụ sự kiện `utask.integration.events` (được container `core-consumer` sử dụng). |

Dữ liệu mẫu Identity, Classroom và Work nằm trong `mock-data/core.json`, nạp thủ
công bằng script riêng cho development/test. Xem [tài khoản và cách nạp dữ liệu
mẫu](development-data.md); quy trình khởi động container không tự chạy seed này.

## 5. Kiểm tra chất lượng & Kiểm thử cục bộ

Từ thư mục `apps/core-service` (dùng dependency khóa trong `uv.lock` và PostgreSQL 16 test theo `config.settings.test`):

```bash
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run python manage.py check --settings=config.settings.test
uv run python manage.py makemigrations --check --dry-run --settings=config.settings.test
uv run pytest -v
```

### Cấu trúc bộ kiểm thử (`apps/core-service/tests/`)

- `tests/test_architecture_boundaries.py`: kiểm tra ranh giới import liên miền và tính thuần túy của `common/`.
- `tests/unit/`: kiểm thử đơn vị cho tầng `common/` (heartbeat, envelope, lỗi) và `messaging/` (outbox, publisher, mã hóa mail).
- `tests/integration/identity/`: luồng đăng ký, đăng nhập, JWT/rotation/replay, quản trị và hồ sơ.
- `tests/integration/classroom/`: luồng môn học, lớp, phân công giảng viên, ghi danh, nhóm, ghép nhóm mở và đề tài nhóm.
- `tests/integration/work/`: luồng dự án, Sprint, Task, Kanban, bình luận, tệp đính kèm, giám sát và tích hợp GitHub/AI.
- `tests/integration/cross_domain/`: luồng nghiệp vụ xuyên miền Identity → Classroom → Work trong cùng giao dịch ACID.
- `tests/contract/`: kiểm thử hợp đồng OpenAPI và giao tiếp nội bộ với các đội vệ tinh (AI, Integration, Notification).
