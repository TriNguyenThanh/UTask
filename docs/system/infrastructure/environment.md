# Biến môi trường

`docker-compose.yml` dành local; `docker-compose.staging.yml` dành triển khai staging
bằng image đã phát hành. Hai Compose dùng chung bộ ánh xạ `infra/env/*.env` và
một mẫu [.env.example](../../../.env.example). Mỗi máy có `.env` riêng, không commit:

- `database.env`: thông tin PostgreSQL dùng chung (`POSTGRES_*`).
- `django.env`: cấu hình dùng chung cho các dịch vụ Django.
- `postgres.env`: tên database do script khởi tạo sử dụng (`CORE_DB_NAME`, `INTEGRATION_DB_NAME`, `NOTIFICATION_DB_NAME`, `AI_DB_NAME`).
- `core-service.env`: cấu hình thống nhất cho **Core Modular Monolith** (`apps/core-service`, hợp nhất Identity, Classroom và Work theo [ADR-006](../adr/006-consolidate-core-monolith.md)), gồm `CORE_DB_NAME`, `CORE_DJANGO_SECRET_KEY`, `CORE_REDIS_URL`, cấu hình JWT/OAuth/proxy của Identity, `CLASSROOM_ACCESS_CODE_HMAC_KEY`, lưu trữ R2 hợp nhất (`CORE_STORAGE_ADAPTER`, `CORE_R2_*` có fallback tương thích ngược sang `WORK_R2_*`/`IDENTITY_R2_*`), Kafka đối ngoại (`utask.identity.events`, `utask.work.events`, `utask.work.integration.dlq`) và adapter AI/Integration.
- `<service>.env`: cấu hình riêng của từng service ngoài (`ai-service.env`, `integration-service.env`, `notification-service.env`).

## Quy tắc chọn `.env` hay cấu hình trong mã nguồn

Chỉ tạo biến môi trường khi giá trị cần được cung cấp hoặc thay đổi theo máy,
môi trường, nhà cung cấp hay lần triển khai mà không sửa mã nguồn. Không đưa một
giá trị vào `.env` chỉ vì muốn nó “có thể cấu hình”; mỗi biến env là một đầu vào
triển khai cần được duy trì qua mẫu, ánh xạ và đúng nơi tiêu thụ.

| Đặt ở đâu | Dùng cho |
| --- | --- |
| `.env` | Bí mật như mật khẩu, token, khóa ký/mã hóa và API key. Không ghi giá trị thật vào `.env.example`. |
| `.env` | Thông tin phụ thuộc hạ tầng hoặc môi trường, như URL database/broker, địa chỉ API nhà cung cấp, model, tên database cần tạo, cổng host, chế độ chạy và cờ bật/tắt tính năng khi triển khai. |
| `config.py` / `settings.py` | Hành vi ổn định của ứng dụng: thuật toán, chính sách, ngân sách, giới hạn, thời gian chờ, thời gian tồn tại (TTL) và thời gian lưu dữ liệu mặc định. Đổi các giá trị này đi cùng thay đổi mã nguồn. |
| `config.py` / `settings.py` | Địa chỉ nội bộ ổn định theo cách bố trí service và contract, như URL Identity/Work trong Compose. Không đưa URL vào `.env` chỉ vì nó có dạng URL. |

Khi phân vân, hỏi: **giá trị này có khác giữa các môi trường hoặc cần được người
vận hành đổi độc lập với bản build không?** Nếu có lý do triển khai cụ thể, dùng
`.env`; nếu không, giữ giá trị mặc định trong config của service. Với URL, phân
biệt địa chỉ do hạ tầng/nhà cung cấp cấp với hostname nội bộ đã cố định trong
cách bố trí service. Ví dụ, AI giữ `AI_DATABASE_URL`, `AI_BROKER_URL`, model và
địa chỉ API LLM trong `.env`; URL Identity và map URL authorize/context Work
nằm trong `apps/ai-service/src/config.py`.

Khi thêm một biến env, cập nhật `.env.example` bằng giá trị an toàn hoặc để trống,
`infra/env/<service>.env` và mapping Compose tới đúng nơi sử dụng, như Compose
hoặc process của service. Nếu ứng dụng đọc biến, cấu hình ứng dụng phải đọc và
kiểm tra giá trị đó. Chỉ thêm phần cần thiết cho luồng chạy thực tế; không tạo biến env
song song với mặc định config nếu không có nhu cầu triển khai rõ ràng. Biến cấu
hình nằm trong mã nguồn không cần thêm vào `.env.example` hay mapping.

Phần miền Work trong `core-service` kết nối Integration có URL, key hai chiều, cờ
nhận lệnh và consumer riêng trong `infra/env/core-service.env`, cùng nguồn `.env`
như các biến khác. Mặc định adapter unavailable và cờ tắt; cách ghép key, bật
profile và recreate process Core nằm tại
[hướng dẫn Work GitHub](../../core-service/work/github-integration.md#cấu-hình-và-khởi-động).
Không cần thêm giá trị cố định vào Compose hoặc sửa nghiệp vụ service khác.

## Web gọi API và CORS

Nginx chỉ cho origin Web staging `https://utask.u-code.dev` và các origin local
đã ghi rõ trong map đọc response API. Nginx bật gửi cookie; không dùng `*` vì
trình duyệt từ chối wildcard khi request cần credentials. API vẫn xác thực
`Bearer` token ở backend; CORS không cấp quyền đăng nhập hay quyền dữ liệu.

Origin được phép cho CSRF vẫn giới hạn theo frontend. `.env` dùng
`http://localhost:5173` và `http://127.0.0.1:5173`; `.env.staging` dùng
`https://utask.u-code.dev` cho `IDENTITY_FRONTEND_URL` và
`IDENTITY_CSRF_TRUSTED_ORIGINS`. Origin gồm scheme, host và port; không thêm
đường dẫn `/` ở cuối. CORS allowlist và `CSRF_TRUSTED_ORIGINS` là hai kiểm tra
riêng.

Web đọc `VITE_API_BASE_URL` lúc build; mặc định mã nguồn để trống và gọi đường
dẫn cùng origin. Khi Web chạy trên Vercel cùng API ở host riêng, cấu hình biến
build của Vercel thành `https://utask-api.u-code.dev`; `.env.staging` trên VPS
không được Vercel đọc. Xem [Web API client](../../../apps/web/src/lib/api/ApiClientProvider.tsx)
và [Nginx gateway](../../../infra/nginx/nginx.conf).

## Chọn Kafka Docker hoặc Kafka bên ngoài

**Đã triển khai ở cấu hình và client Kafka.** Khi dùng broker bên ngoài, cần chuẩn bị trước đầy đủ các topic nghiệp vụ, DLQ và quyền consumer group tương ứng (chi tiết tại [Kafka và Outbox](kafka.md#kafka-bên-ngoài)).
Dùng cùng một bộ biến trên local và staging:

```dotenv
# Local: bật profile kafka để chạy broker trong Docker.
COMPOSE_PROFILES=kafka
KAFKA_BOOTSTRAP_SERVERS=kafka:9092
KAFKA_SECURITY_PROTOCOL=PLAINTEXT
```

```dotenv
# Staging: thay bằng địa chỉ do nhà cung cấp Kafka cấp.
COMPOSE_PROFILES=
KAFKA_BOOTSTRAP_SERVERS=broker.example.com:9092
```

Nếu nhà cung cấp yêu cầu đăng nhập, điền thêm đúng thông số họ cấp:

```dotenv
KAFKA_SECURITY_PROTOCOL=SASL_SSL
KAFKA_SASL_MECHANISM=PLAIN
KAFKA_SASL_USERNAME=...
KAFKA_SASL_PASSWORD=...
```

`KAFKA_SECURITY_PROTOCOL` chọn kiểu kết nối: `PLAINTEXT` không mã hóa,
`SSL` mã hóa đường truyền, `SASL_PLAINTEXT` đăng nhập không mã hóa,
`SASL_SSL` đăng nhập qua đường truyền mã hóa. `KAFKA_SASL_MECHANISM` là
cách đăng nhập, hỗ trợ `PLAIN`, `SCRAM-SHA-256`, `SCRAM-SHA-512`;
chỉ cần điền theo nhà cung cấp, không tự đoán. Khi không dùng SASL, client
không gửi thông tin đăng nhập. Giá trị không hợp lệ hoặc thiếu tài khoản/mật
khẩu khi dùng SASL khiến client dừng với lỗi cấu hình, không tự hạ kiểu kết nối.

`KAFKA_SSL_CA_LOCATION` để trống để dùng chứng chỉ tin cậy mặc định của client.
Nếu nhà cung cấp cấp chứng chỉ CA riêng (chứng chỉ dùng để xác minh máy chủ),
Compose gắn thư mục `infra/env` chỉ đọc vào `/run/kafka-certificates`
cho các container Core (`core-service`, `core-worker`, `core-consumer`) và các
service dùng Kafka khác. Đặt tệp tại `infra/env/ca.pem`, rồi cấu hình:

```dotenv
KAFKA_SSL_CA_LOCATION=/run/kafka-certificates/ca.pem
```

Đây là đường dẫn **trong container**, không phải đường dẫn Windows. Khi không
dùng CA riêng, để biến trống; không bắt buộc có `ca.pem` nếu dùng Kafka Docker.
Tệp CA chỉ dùng với `SSL`/`SASL_SSL`. Chỉ đặt chứng chỉ CA công khai và các
mapping không chứa bí mật trong thư mục này, không đặt khóa riêng hoặc `.env`
chứa thông tin đăng nhập.

Trên VPS cũng cần tệp tại `STAGING_WORKDIR/infra/env/ca.pem`. Tệp PEM đang được
Git bỏ qua; workflow chỉ chuyển các mapping `*.env`, không tự chuyển CA.
Chuẩn bị CA trên VPS trước khi tạo lại container; không đưa khóa riêng vào Git.

Chạy trực tiếp Docker Compose từ repository root. Compose tự đọc `.env`:

```bash
docker compose up --build -d

# Trên VPS, dùng .env của staging cạnh file Compose.
# Workflow deploy vẫn cấp image đã phát hành qua staging-images.json.
docker compose -f docker-compose.staging.yml -f staging-images.json up -d
```

Nếu cần chạy thêm worker/consumer Core hoặc app có profile khi thao tác staging
thủ công, thêm `--profile core-service` (cùng các profile dịch vụ ngoài nếu dùng)
trước `up`.
Khi truyền `--profile` trên lệnh, Docker Compose ưu tiên danh sách đó thay cho
`COMPOSE_PROFILES`; nếu vẫn dùng broker Docker, thêm cả `--profile kafka`.
Deploy staging tự bật profile các app được phát hành và giữ lựa chọn profile
`kafka` nếu máy chủ đã chọn. `core-worker` và `core-consumer` chạy cùng profile
`core-service` dùng chung image `utask/core-service`; consumer `consume_integration`
chỉ tiêu thụ nguồn Integration khi chọn adapter thật. Để dùng cloud, bỏ `kafka` khỏi `COMPOSE_PROFILES`
(giữ các profile khác nếu có) rồi điền địa chỉ broker.
Không cần file Compose riêng hay script khởi động bổ sung.
Worker chỉ chờ broker Docker khi profile `kafka` được bật; khi tắt, dependency
này không bắt buộc. Docker Compose cần hỗ trợ `depends_on.required` (từ 2.20).
Biến đã export trong shell được Compose ưu tiên hơn giá trị trong `.env`.

Tắt profile `kafka` không tạo topic trên cloud, không chuyển dữ liệu/offset và không tự
xóa container Kafka cũ. Chuẩn bị topic, quyền gửi/nhận, nhóm đọc và thời gian
lưu theo [hướng dẫn Kafka](kafka.md#kafka-bên-ngoài). Giữ nguyên volume nếu
cần quay lại broker Docker. Sau khi sửa cấu hình kết nối, tạo lại các container
liên quan để nhận biến mới; chỉ restart không nạp lại giá trị.

Các biến kết nối đi qua `.env` → `infra/env/core-service.env` → Compose
`env_file` → settings → client gửi/nhận và gửi thông điệp lỗi. Profile chỉ chọn
container cần chạy, không thay đổi nội dung sự kiện.

AI Service dùng `.env` root cho secret, kết nối, model, mức log và các cờ triển khai;
tạo file này theo [mẫu root](../../../.env.example), không đưa giá trị thật vào Git.
Timeout, ngân sách, giới hạn, TTL và lịch lưu/dọn dữ liệu dùng mặc định tại
[`src/config.py`](../../../apps/ai-service/src/config.py), không lặp lại trong env.
Phân loại chi tiết và lưu ý chuyển cấu hình cũ tại
[env và config của AI](../../ai-service/service-integration.md#phân-chia-env-và-config).
`infra/env/ai-service.env` là mapping chung cho các process AI trong Compose:
nó ánh xạ biến thường lẫn placeholder secret `${TEN_BIEN:-}` vào container,
không phải nơi lưu giá trị runtime riêng. Mọi process AI dùng mapping này.
Mapping mặc định `AI_ENVIRONMENT=staging`, `MOCK_TEST=false`, `AI_LOG_LEVEL=INFO` và yêu cầu
`AI_DATABASE_URL` cùng `AI_BROKER_URL` từ `.env` root hoặc process environment;
nó không tự tạo URL theo topology. `.env.example` chủ động khai báo
`AI_ENVIRONMENT=development`, `MOCK_TEST=true` và URL database/broker của stack
root local. Staging phải đặt rõ `AI_ENVIRONMENT=staging`, `MOCK_TEST=false` cùng
URL staging. PostgreSQL standalone nhận riêng
[`database.env`](../../../infra/env/database.env).
Compose nội suy mapping từ `.env` root; vì vậy giá trị đã khai báo trong `.env`
thay mặc định mapping. Python chạy trên host cũng cần URL DB/broker dùng địa chỉ
truy cập được từ host, không dùng DNS nội bộ Docker.

`AI_WORKER_CONCURRENCY` chỉ nội suy tham số `--concurrency` của worker Compose
(mặc định 2), còn `AI_HTTP_PORT` chỉ nội suy cổng host standalone; cả hai không
được truyền vào environment runtime. Giá trị runtime thực tế trên máy staging
chưa được xác minh. Dữ liệu giả lập được adapter đọc khi `MOCK_TEST=true` trong
`development` hoặc `test`; staging giữ `MOCK_TEST=false`. Đường dẫn là cấu hình
ổn định `Settings.mock_data_dir` trong
[`src/config.py`](../../../apps/ai-service/src/config.py): mặc định trỏ tới
[`mock-data/`](../../../mock-data/README.md) ở root khi chạy trên máy và
`/app/mock-data` trong Docker. Không đặt `AI_MOCK_DATA_DIR` trong `.env` hoặc
process environment; biến này không còn được ánh xạ. Compose local và staging
mount thư mục dữ liệu read-only; mount không tự bật mock hoặc nạp seed Core.
Compose root dùng chung container
`postgres` cho mọi service, AI nhận database riêng qua `AI_DB_NAME` (mặc định
`ai_context_db`), cùng `POSTGRES_USER`/`POSTGRES_PASSWORD` như các service còn
lại. `AI_DB_NAME` dùng để bootstrap database AI trong PostgreSQL root và phải
khớp database trong `AI_DATABASE_URL`; khi đổi tên phải cập nhật cả hai. URL
trong `.env.example` trỏ tới `postgres:5432` và Redis DB1 cho stack root.
Standalone cần cấu hình `AI_DATABASE_URL` trỏ `database:5432/<POSTGRES_DB>`
và `AI_BROKER_URL=redis://broker:6379/0`; password phải percent-encode trong
URL, còn `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` cấp cho PostgreSQL
standalone qua `infra/env/database.env`. Khi dùng volume cũ, giữ nguyên các giá
trị PostgreSQL đã khởi tạo. CI/CD tiếp tục dùng
`infra/env/*.env`, không upload `.env` root. Xem
[cách AI kết nối service](../../ai-service/service-integration.md).

Chat backend AI dùng thêm `AI_CHAT_ENABLED` (mapping mặc định `false`, mẫu
local `true`), chỉ chấp nhận khi `MOCK_TEST=true` trong development/test.
Key `AI_CHAT_VERIFY_SERVICE_KEY` đi qua cùng mapping AI và dành riêng
cho Work gọi AI xác minh kế hoạch. TTL, giới hạn lịch sử chat và số lần đọc
context khi xác minh kế hoạch được cấu hình tại `src/config.py`.
Thời hạn và hành vi mất bộ nhớ nằm trong
[vòng đời chat](../../ai-service/request-lifecycle.md#lượt-chat-tạm-thời).
Giới hạn dùng chung `http_timeout_seconds=3`, `max_context_bytes=65536`
và `context_max_age_seconds=300` cũng nằm trong config. Chat mở rộng
hiện chưa có adapter context thật; không bật trên staging.

Không ghi bí mật thật vào các tệp được theo dõi trong Git. Tạo `.env` cục bộ
theo mẫu repository rồi kiểm tra cấu hình Compose:

```powershell
if (-not (Test-Path -LiteralPath .env)) {
    Copy-Item -LiteralPath .env.example -Destination .env
}
docker compose -p utask config --quiet
```

Điền các giá trị local còn thiếu trước khi khởi động. Với Identity–Classroom–Work,
dùng một nguồn hướng dẫn là [quy trình local](local-development.md#khởi-động-identity-classroom-và-work).
Trong local, `start-postgres.sh` gọi `init-databases.sh` sau khi PostgreSQL sẵn
sàng; script tạo các database còn thiếu kể cả khi volume đã được khởi tạo.
`start-kafka.sh` khởi động broker rồi tạo các topic còn thiếu theo
`kafka-startup.env`. API chạy migration trong entrypoint trước Gunicorn; worker
bỏ qua migration và đợi API tương ứng healthy. Build không kết nối database.
Staging không dùng hai startup wrapper local: PostgreSQL tiếp tục dùng script
khởi tạo database theo cơ chế volume mới của image, còn migration chạy tuần tự
trước runtime theo [quy trình CI/CD](ci-cd.md).

Các tệp ánh xạ Compose không phải kho chứa mật khẩu. Không commit `.env`, khóa
Django, token hoặc thông tin xác thực môi trường dùng chung.

## Phân tách theo môi trường

- Local dùng `.env` không commit.
- CI dùng `.env.example` với giá trị kiểm tra an toàn.
- Staging giữ `.env` trên server, cũng dùng mẫu `.env.example`; thay toàn bộ mật khẩu,
  secret, domain, Kafka cluster ID và đường dẫn PEM bằng giá trị dành cho staging.
  Workflow upload mapping dùng chung, không upload `.env` hoặc PEM.
- Production dùng cấu hình của nền tảng và hạ tầng bên ngoài theo baseline; không đặt secret trong repository.

<a id="phan-tach-volume-local-staging"></a>

### Volume khi kiểm staging trên máy local

Giữ Compose project riêng cho local và staging để hai môi trường dùng volume
riêng. Khi tái hiện deploy trên máy local, thư mục release tạm dùng bản sao
`.env.staging` làm `.env`, image theo digest và project staging riêng; không
đổi credential của volume local để ép nó chạy với cấu hình staging.

`POSTGRES_PASSWORD` chỉ khởi tạo mật khẩu role khi volume mới. Recreate với
giá trị khác không đổi mật khẩu đã lưu trong volume. Nếu migration báo sai mật
khẩu trên volume cũ, xác minh đúng project/volume và credential đăng nhập TCP
trước; không dùng `down -v`, reset mật khẩu hoặc xóa dữ liệu để vượt lỗi.

**Một phần:** các service Django local/staging hiện dùng chung `POSTGRES_USER` và
`POSTGRES_PASSWORD`, mỗi service nhận `DATABASE_NAME` riêng. Baseline mục 8
yêu cầu database và user/credential riêng cho từng service. Script khởi tạo
hiện chỉ tạo database, chưa tạo role hoặc giới hạn quyền theo service; đây là
khoảng trống triển khai, không phải lựa chọn bảo mật production.

AI đã có Celery broker qua Redis; Kafka client và R2 tùy service vẫn là
công nghệ mục tiêu theo baseline; biến môi trường của từng adapter chỉ được liệt kê như đã có sau khi kiểm tra mã
triển khai. Không xem URL service trong file env là bằng chứng client đã gọi
service đó. Xem [job nền](background-jobs.md), [Kafka](kafka.md) và
[lưu trữ file](storage.md).

## Điền biến trên VPS staging

Điền trước lần deploy đầu vào **một file `.env` tại `STAGING_WORKDIR`**, cạnh
`docker-compose.staging.yml`. Ví dụ `STAGING_WORKDIR=/opt/utask` thì dùng
`/opt/utask/.env`. Mẫu nằm trong repository và được upload thành `.env.example`;
chỉ copy thành `.env` nếu chưa có file thật, rồi sửa trên VPS. Không ghi đè file đã có.

```bash
cd /opt/utask
# Chỉ thực hiện khi chưa có .env:
cp -n .env.example .env
nano .env
chmod 600 .env
```

Khi bật AI trên staging, đặt `AI_ENVIRONMENT=staging` và `MOCK_TEST=false`
trong `.env` VPS. `.env.example` khai báo `development`/`true` cho local;
không giữ hai giá trị đó khi sao chép mẫu sang staging. Nếu hai biến trống
hoặc chưa khai báo, Compose staging dùng mặc định `staging`/`false`, còn
Compose local dùng `development`/`true`. Giá trị đã điền trong `.env` hoặc
export ở shell được ưu tiên hơn mặc định; cả API, worker và dispatcher nhận
cùng cấu hình. Đã kiểm tra nội suy Compose, chưa xác minh deploy thật.

Workflow đọc `.env` này nhưng không upload hoặc ghi đè nó. Secrets GitHub như khóa SSH
và token GHCR phục vụ triển khai; chúng không tự trở thành biến của ứng dụng.

| Giá trị trong `.env` VPS | Container nhận |
| --- | --- |
| `POSTGRES_*` | PostgreSQL và các app cần database, qua mapping dùng chung |
| `CORE_DB_NAME`, `CORE_DJANGO_SECRET_KEY`, `CORE_REDIS_URL`, `IDENTITY_*`, `CLASSROOM_ACCESS_CODE_HMAC_KEY`, `WORK_*`, `CORE_R2_*` | Core Service (`core-service`, `core-worker`, `core-consumer`): `DATABASE_NAME`, `DJANGO_SECRET_KEY` và cấu hình hợp nhất của Identity/Classroom/Work |
| `INTEGRATION_DB_NAME`, `INTEGRATION_DB_USER`, `INTEGRATION_DB_PASSWORD`, `INTEGRATION_DJANGO_SECRET_KEY`, `INTEGRATION_IDENTITY_URL` | Integration khi bật |
| `NOTIFICATION_DB_NAME`, `NOTIFICATION_DJANGO_SECRET_KEY` | Notification khi bật |
| `AI_DB_NAME`, `AI_*` | AI khi bật |

Giá trị thật nằm trong `.env`; `infra/env/<service>.env` chỉ ánh xạ `${TEN_BIEN}`.
Không tạo thêm `.env` trong từng container và không đưa nguyên `.env` chung vào tất cả
app. Hiện cần điền secret runtime của Core Service (`CORE_DJANGO_SECRET_KEY`,
`CLASSROOM_ACCESS_CODE_HMAC_KEY`, khóa RSA Identity) và PostgreSQL, cùng khóa mail nếu
dùng đăng ký/reset; các app ngoài chưa bật chưa cần secret riêng. Giữ các tên database theo
mẫu cho script khởi tạo PostgreSQL. Xem [phạm vi staging và biến cần có](ci-cd.md).

Sau khi sửa `.env`, phải tạo lại container của service để áp dụng biến mới, không chỉ
`restart`. Workflow deploy lần tiếp theo sẽ áp dụng; nếu thao tác thủ công, cấp đúng
hai biến nội suy image prefix/tag và giữ file `staging-images.json` của lần phát hành.
Dùng cả `-f docker-compose.staging.yml -f staging-images.json` khi gọi
`up -d --no-build --force-recreate <service>`; xem lệnh trong [CI/CD](ci-cd.md).

Các service Django hiện dùng chung `POSTGRES_USER` và `POSTGRES_PASSWORD`, nhưng mỗi service vẫn nhận `DATABASE_NAME` riêng. Đây là hiện trạng chưa đáp ứng credential riêng theo baseline đã nêu ở trên.

Core Service nhận cấu hình qua `.env` → `infra/env/core-service.env` → `env_file`
của `core-service`, `core-worker` và `core-consumer` → `config/settings/base.py`.
Bốn biến lưu trữ Cloudflare R2 hợp nhất là `CORE_R2_ENDPOINT`, `CORE_R2_ACCESS_KEY`,
`CORE_R2_SECRET_KEY`, `CORE_R2_BUCKET` (kèm `CORE_R2_PUBLIC_URL` cho avatar), tự
động fallback sang `WORK_R2_*` và `IDENTITY_R2_*` nếu tệp `.env` cũ còn dùng tên
trước [ADR-006](../adr/006-consolidate-core-monolith.md). `CORE_STORAGE_ADAPTER`
mặc định là `infrastructure.storage.R2Storage` (fallback `WORK_STORAGE_ADAPTER`).
`WORK_AI_ADAPTER` và `WORK_INTEGRATION_ADAPTER` mặc định vẫn là
`infrastructure.ai.UnavailableProposals` và
`infrastructure.integration.UnavailableIntegration`: thêm mapping không tự nối
service thật. Kiểm propagation với env test riêng không thay nghiệm thu R2/provider.

`env_file` chỉ đưa các biến của file đó vào service được khai báo; không gán một file chung chứa toàn bộ secret cho mọi service.

<a id="ip-client-qua-proxy"></a>

### IP client qua proxy

Luồng staging là client → Cloudflare → Nginx → Identity. Nginx chỉ tin
`CF-Connecting-IP` nếu IP kết nối nằm trong CIDR Cloudflare chính thức; truy cập
trực tiếp từ nguồn khác không được tự khai IP qua header này. Danh sách IPv4/IPv6
nằm ngay trong `infra/nginx/nginx.conf`, đối chiếu ngày 2026-10-19 với
[Cloudflare IPv4](https://www.cloudflare.com/ips-v4) và
[Cloudflare IPv6](https://www.cloudflare.com/ips-v6). Cần cập nhật khi nhà cung cấp
đổi dải IP. Nginx ghi đè `X-Real-IP` và `X-Forwarded-For` bằng IP đã xác nhận.

**Dùng Compose hiện tại không cần khai báo biến IP trong `.env`, `.env.staging`
hoặc `.env.example`.** Hạ tầng tự cấp cấu hình mạng Docker qua
`infra/env/core-service.env`; Nginx gửi IP người dùng đã xác nhận cho Core Service.

Trường hợp hạ tầng tùy chỉnh: mapping có thể ghi đè bằng biến môi trường nội bộ
`IDENTITY_TRUSTED_PROXY_CIDRS` (hoặc `CORE_TRUSTED_PROXY_CIDRS`), là danh sách IP/CIDR proxy cách nhau bằng dấu phẩy.
Mặc định `172.16.0.0/12` bao gồm mạng bridge Docker thông thường; nếu chuyển sang
subnet ngoài dải này hoặc muốn giới hạn chặt hơn, quản trị hạ tầng cấu hình theo
IP/subnet Nginx thực tế. Không dùng `0.0.0.0/0` hoặc `::/0` và không publish cổng
HTTP của Core ra ngoài. Chạy app ngoài Compose mặc định không tin header proxy.

Middleware `common.middleware.TrustedProxyClientIPMiddleware` chuẩn hóa `REMOTE_ADDR` trước session, audit, Axes và rate
limit. DRF bỏ qua header XFF thô (`NUM_PROXIES=0`); Axes đọc `REMOTE_ADDR` đã chuẩn
hóa. Header không hợp lệ hoặc nguồn không được tin cậy giữ IP kết nối ban đầu.
Các service khác chưa được đổi cách lấy IP trong thay đổi này.

Triển khai cần cả image Core mới và cấu hình Nginx mới; chỉ reload Nginx hoặc
restart image cũ chưa đủ. Sau deploy, đăng nhập mới qua domain Cloudflare rồi kiểm
tra `user_sessions.ip_address` và audit của lần đó. Có thể đối chiếu IP proxy bằng
`docker inspect utask-nginx-1 --format '{{json .NetworkSettings.Networks}}'`.
Kiểm tra thêm request trực tiếp có header giả không được ghi nhận là IP giả.
Session/audit cũ giữ nguyên IP lịch sử; kiểm thử local không thay cho xác minh VPS.

Sau [ADR-006](../adr/006-consolidate-core-monolith.md), Identity, Classroom và
Work chạy chung trong `apps/core-service` nên không còn cần các khóa caller nội
bộ giữa ba miền (`IDENTITY_CLASSROOM_SERVICE_KEY`, `IDENTITY_WORK_SERVICE_KEY`,
`CLASSROOM_WORK_SERVICE_KEY`) hay consumer Kafka nội bộ Classroom/Identity trong
Work. Core Service dùng chung `CORE_REDIS_URL` (mặc định `redis://redis:6379/0`
với `KEY_PREFIX="core"`), cần `CLASSROOM_ACCESS_CODE_HMAC_KEY` cho mã lớp/mã mời,
và chỉ giữ 2 topic Kafka outbound đối ngoại (`IDENTITY_KAFKA_TOPIC=utask.identity.events`,
`WORK_KAFKA_TOPIC=utask.work.events`) cùng 1 consumer inbound
(`WORK_INTEGRATION_KAFKA_GROUP`, `WORK_INTEGRATION_DLQ_TOPIC=utask.work.integration.dlq`).
`IDENTITY_SERVICE_KEYS` và `WORK_SERVICE_KEYS` tiếp tục lưu các khóa cho service
ngoài (`ai`, `integration`, `notification`).

Image prefix/tag và khóa RSA Identity là các đầu vào của staging Compose.
Workflow cấp image app/worker theo digest qua `staging-images.json`;
deploy thủ công vẫn cần UTASK_IMAGE_PREFIX/UTASK_IMAGE_TAG để nội suy file gốc và
phải dùng kèm file ghi đè image. Khóa phải có trước khi startup và user container
đọc được; workflow không vận chuyển PEM. Nginx hiện chỉ nghe HTTP trong container
trên port 80; port trên host lấy từ `UTASK_HTTP_PORT` (mặc định 8080). Compose hiện
không publish HTTPS 443, mount chứng chỉ hoặc chạy Certbot. TLS trên VPS thực tế
chưa được xác minh; xem [cấu hình staging](ci-cd.md#chuẩn-bị-máy-staging).
Các giá trị OAuth/R2/caller keys nằm trong `.env` của từng máy; file ánh xạ chỉ
chứa `${...}` hoặc hằng cấu hình container không bí mật. Không điền credential hoặc
flags trực tiếp vào `infra/env/core-service.env`.

`infra/env/core-service.env` đặt mặc định `CORE_REDIS_URL=redis://redis:6379/0`
và `IDENTITY_INTEGRATION_URL=http://integration-service:8000`;
giá trị không trống trong `.env` có thể thay các mặc định này. Chỉ bật OAuth/avatar sau
khi có đủ credential và callback theo [tài liệu Identity](../../core-service/identity/README.md).

Nếu đổi tên database, cập nhật giá trị trong `.env` và chuẩn bị database tương ứng có
chủ đích. Local wrapper gọi script bảo đảm database ở mỗi lần khởi động; trên staging,
khi deploy có `core-service` hoặc `ai-service`, `scripts/deploy_staging.sh` gọi
`init-databases.sh` trên PostgreSQL đã healthy để tạo các database còn thiếu trước
bước migration. Sửa `.env` không tự đổi tên database hoặc
chuyển dữ liệu. Không xóa volume để áp dụng biến môi trường.

## Cấu hình AI trong Compose root

`.env` root giữ secret và giá trị thay đổi theo triển khai local/staging của AI;
timeout, ngân sách, giới hạn, TTL và retention nằm trong `src/config.py`.
Mapping chung ở
`infra/env/ai-service.env` ánh xạ biến runtime chung và placeholder secret vào
mọi process AI trong Compose. Mọi stack AI chỉ dùng mapping chung này;
PostgreSQL standalone dùng thêm `database.env`. Mapping mặc định
`AI_ENVIRONMENT=staging`, `MOCK_TEST=false` và yêu cầu
`AI_DATABASE_URL` cùng `AI_BROKER_URL` từ `.env` root hoặc process environment.
`.env.example` đặt rõ `AI_ENVIRONMENT=development`, `MOCK_TEST=true` và URL
database/broker root local. Khi triển khai staging, phải cấu hình
`AI_ENVIRONMENT=staging`, `MOCK_TEST=false` cùng URL database/broker staging.
Giá trị có sẵn trong `.env` được Compose ưu tiên khi nội suy mapping. Runtime
staging chưa được xác minh. `AI_WORKER_CONCURRENCY` chỉ nội suy tham số worker
(mặc định 2), còn `AI_HTTP_PORT` chỉ nội suy cổng host standalone; hai giá trị
không vào environment runtime.

Root Compose chỉ có một container PostgreSQL 16 (`postgres`), với các database
riêng cho từng service. AI dùng `AI_DB_NAME=ai_context_db`; tên này được truyền
qua `infra/env/postgres.env` cho script khởi tạo database. Không còn container
`ai-postgres` trong Compose local/staging. PostgreSQL standalone dùng chung
`POSTGRES_USER`, `POSTGRES_PASSWORD` và `POSTGRES_DB` từ `.env` root qua
`infra/env/database.env`; khi volume đã có dữ liệu, các giá trị này phải giữ
khớp với cấu hình đã dùng để khởi tạo.

`AI_DATABASE_URL` và `AI_BROKER_URL` là bắt buộc; mapping không tự dựng URL
theo topology. `.env.example` khai báo URL root local với PostgreSQL chung tại
`postgres:5432/${AI_DB_NAME}` và Redis DB1. Tên database phải trùng
`AI_DB_NAME` dùng để bootstrap; khi đổi tên phải cập nhật URL. Password có ký tự
đặc biệt phải percent-encode trong URL. Standalone cần URL PostgreSQL tới
`database:5432/<POSTGRES_DB>` với user/password khớp `POSTGRES_USER` và
`POSTGRES_PASSWORD`, cùng URL Redis `redis://broker:6379/0`.
Python chạy trên host cần URL dùng
địa chỉ host truy cập được, không dùng hostname nội bộ Docker.
AI xác minh JWT như Work:
RS256, issuer mặc định `https://identity.utask.internal`, audience mặc định
`utask-platform`. Host Settings đọc `.env` root; container nhận các giá trị
qua mapping Compose. Nếu không có `AI_JWT_ISSUER`/`AI_JWT_AUDIENCE`, Settings
có thể dùng alias `IDENTITY_JWT_ISSUER`/`IDENTITY_JWT_AUDIENCE`; biến process
được ưu tiên hơn file. AI luôn lấy JWKS từ `Settings.identity_base_url` trong
`src/config.py` cộng `/.well-known/jwks.json`; không nhận PEM hoặc URL JWKS riêng.

Cấu hình xác thực trong `.env` trên server staging:

```dotenv
AI_ENVIRONMENT=staging
MOCK_TEST=false
AI_DATABASE_URL=<URL PostgreSQL của môi trường staging>
AI_BROKER_URL=<URL Redis của môi trường staging>
AI_JWT_ISSUER=https://identity.utask.internal
AI_JWT_AUDIENCE=utask-platform
AI_IDENTITY_SERVICE_KEY=<secret khớp IDENTITY_SERVICE_KEYS.ai>
AI_WORK_SERVICE_AUTH_ENABLED=true
AI_WORK_SERVICE_KEY=<secret khớp WORK_SERVICE_KEYS.ai>
```

URL Identity và hai map URL Work nằm trong `apps/ai-service/src/config.py`,
tương ứng với `Settings.identity_base_url`, `Settings.authorization_urls`,
`Settings.context_urls`; mặc định dùng `http://identity-service:8000` và
`work-service:8000`. Cả hai tên host đều trỏ về `core-service:8000` nhờ Docker network aliases theo
[ADR-006](../adr/006-consolidate-core-monolith.md). Ba biến env cũ
`AI_IDENTITY_BASE_URL`, `AI_AUTHORIZATION_URLS`, `AI_CONTEXT_URLS` không còn
nằm trong `.env.example` và không được mapping Compose truyền vào container.
Đổi URL bằng cách sửa config rồi build lại image.

Identity giữ khóa RSA và công bố JWKS. Qua gateway, đường dẫn công khai là
`/api/auth/.well-known/jwks.json`; AI dùng URL nội bộ phía trên. AI kiểm tra
phiên tại Identity bằng service key riêng; không tự tạo secret hoặc ghi đè
`.env` server.

Work provider hiện có source/config/test và bắt buộc cả Bearer actor lẫn service
key caller `ai`. Vì vậy tích hợp thật phải bật
`AI_WORK_SERVICE_AUTH_ENABLED=true`; key phải khớp `WORK_SERVICE_KEYS.ai`.
Work vẫn tự kiểm tra quyền domain mỗi lần authorize/context; cờ này không tắt
JWT, kiểm tra session Identity hoặc kiểm tra quyền.

Settings của AI từ chối khởi động staging/production khi thiếu issuer,
audience, key AI→Identity hoặc URL authorize/context bắt buộc. API, worker và
dispatcher dùng chung environment (trên staging 1 VPS, `ai-worker` nhúng Beat
qua cờ `-B`; production đa replica cần tách Beat singleton riêng). Compose vẫn render được khi
không bật AI mà thiếu secret; khi bật AI phải điền đủ trước khi chạy
migration/khởi động. Kiểm thử mock và render Compose không thay thế kiểm
tra phiên Identity hoặc quyền domain thật. Bảng URL/key và thứ tự rollout nằm
trong [hướng dẫn kết nối AI với các service](../../ai-service/service-integration.md).

LLM cần model/base URL/key và REST adapter cần URL quyền/context thật. Xem
[cách AI kết nối service](../../ai-service/service-integration.md).
Đừng dùng endpoint proxy development trong staging nếu chưa chủ động cấu hình.
Các biến `EVAL_AI_*` và `EVAL_EXPECTED_MODEL` chỉ dành cho evaluation live
(đánh giá bằng mô hình thật) thủ công tùy chọn; cấp riêng cho lệnh evaluation
khi cần, không nằm trong mẫu env runtime. Deploy staging không đọc hoặc yêu
cầu chúng.

Không truyền toàn bộ `.env` chung vào container. Đổi password `.env` không tự
thay password role đã lưu trong volume PostgreSQL. Redis DB1 là broker AI;
Redis DB0 dành cấu hình Identity. Compose hiện tại không khai báo hoặc mount
volume `ai_database`; database AI nằm trong `postgres_data` chung với database
riêng `ai_context_db`. Volume `ai_database` có thể còn sót từ Compose cũ và
việc bỏ khai báo không tự xóa volume đó. Nếu AI từng có dữ liệu trong volume
cũ hoặc stack standalone, giữ để kiểm tra/backup; không chạy `down -v`. Muốn
dùng dữ liệu cũ thì cần xuất và khôi phục có chủ đích vào database đích.

## Notification Service

Notification dùng credential `POSTGRES_*` chung từ `infra/env/database.env`,
như Identity/Work/Classroom. `infra/env/notification-service.env` mapping
`NOTIFICATION_DB_NAME` thành `DATABASE_NAME`; không còn đọc
`NOTIFICATION_DB_USER`/`NOTIFICATION_DB_PASSWORD`. Đây là hiện trạng theo yêu
cầu đơn giản hóa, chưa đáp ứng tách credential theo baseline. Các key nội bộ, Gmail
App Password, AES key ring và cờ rollout theo
[runbook Notification](../../notification-service/operations.md).
`NOTIFICATION_EMAIL_ENABLED=false` mặc định; ba cờ nhận Identity/Work và gửi
email được bật độc lập. Gmail credential không nằm trong source hay Web.
