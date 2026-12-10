# Biến môi trường

`docker-compose.yml` dành local; `docker-compose.staging.yml` dành triển khai staging
bằng image đã phát hành. Hai Compose dùng chung bộ ánh xạ `infra/env/*.env` và
một mẫu [.env.example](../../../.env.example). Mỗi máy có `.env` riêng, không commit:

- `database.env`: thông tin PostgreSQL dùng chung (`POSTGRES_*`).
- `django.env`: cấu hình dùng chung cho các dịch vụ Django.
- `postgres.env`: tên database do script khởi tạo sử dụng (`CORE_DB_NAME`, `INTEGRATION_DB_NAME`, `NOTIFICATION_DB_NAME`, `AI_DB_NAME`).
- `core-service.env`: cấu hình thống nhất cho **Core Modular Monolith** (`apps/core-service`, hợp nhất Identity, Classroom và Work theo [ADR-006](../adr/006-consolidate-core-monolith.md)), gồm `CORE_DB_NAME`, `CORE_DJANGO_SECRET_KEY`, `CORE_REDIS_URL`, `CORE_THROTTLE_RATE_OVERRIDE` (để trống giữ hạn mức tần suất mặc định bảo mật; chỉ đặt opt-in cho kiểm thử CI/E2E/hiệu năng), cấu hình JWT/OAuth/proxy và kích hoạt/mật khẩu mặc định (`IDENTITY_REQUIRE_EMAIL_ACTIVATION`, `IDENTITY_ALLOW_EMAIL_DEFAULT_PASSWORD`) của Identity, `CLASSROOM_ACCESS_CODE_HMAC_KEY`, lưu trữ R2 hợp nhất (`CORE_STORAGE_ADAPTER`, `CORE_R2_*` có fallback tương thích ngược sang `WORK_R2_*`/`IDENTITY_R2_*`), Kafka đối ngoại (`utask.identity.events`, `utask.work.events`, `utask.work.integration.dlq`) và adapter Integration.
- `<service>.env`: cấu hình riêng của từng service ngoài (`ai-service.env`, `integration-service.env`, `notification-service.env`).

## Quy tắc chọn `.env` hay cấu hình trong mã nguồn

Chỉ tạo biến môi trường khi giá trị cần được cung cấp hoặc thay đổi theo máy,
môi trường, nhà cung cấp hay lần triển khai mà không sửa mã nguồn. Không đưa một
giá trị vào `.env` chỉ vì muốn nó “có thể cấu hình”; mỗi biến env là một đầu vào
triển khai cần được duy trì qua mẫu, ánh xạ và đúng nơi tiêu thụ.

| Đặt ở đâu | Dùng cho |
| --- | --- |
| `.env` | Bí mật như mật khẩu, token, khóa ký/mã hóa và API key. Không ghi giá trị thật vào `.env.example`. |
| `.env` | Thông tin phụ thuộc hạ tầng, môi trường hoặc hạn mức vận hành cần chỉnh theo triển khai, như URL database/broker, địa chỉ API nhà cung cấp, model, tên database cần tạo, cổng host, chế độ chạy, cờ bật/tắt tính năng và các quota/limit của AI Service (`AI_MAX_*`, `AI_REQUESTS_PER_MINUTE`, `AI_WORKFLOW_TIMEOUT_SECONDS`, `AI_CHAT_*`). |
| `config.py` / `settings.py` | Hành vi ổn định và giá trị fallback mặc định: thuật toán, chính sách, thời gian chờ HTTP nội bộ, độ mới dữ liệu, thời gian tồn tại (TTL) và thời gian lưu dữ liệu mặc định. |
| `config.py` / `settings.py` | Địa chỉ nội bộ ổn định theo cách bố trí service và contract, như URL Identity/Work trong Compose. Không đưa URL vào `.env` chỉ vì nó có dạng URL. |

Khi phân vân, hỏi: **giá trị này có khác giữa các môi trường hoặc cần được người
vận hành đổi độc lập với bản build không?** Nếu có lý do triển khai cụ thể, dùng
`.env`; nếu không, giữ giá trị mặc định trong config của service. Với URL, phân
biệt địa chỉ do hạ tầng/nhà cung cấp cấp với hostname nội bộ đã cố định trong
cách bố trí service. Ví dụ, AI giữ `AI_DATABASE_URL`, model và
địa chỉ API LLM trong `.env`; URL Identity và URL target Work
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

### Đồng bộ mẫu và file cục bộ

`.env.example` và `.env` dùng cùng danh sách biến, thứ tự và chú thích theo
bảy nhóm dịch vụ. File mẫu giữ mặc định an toàn/placeholder; file `.env` giữ
giá trị của máy đang chạy. Khi đồng bộ, giữ nguyên giá trị đã điền, bổ sung biến
còn thiếu từ mẫu và kiểm tra biến chỉ có ở một phía. Không sao chép secret từ
`.env` sang file mẫu và không thay mật khẩu PostgreSQL của volume hiện có chỉ
để khớp mẫu. Biến có đủ trong file chưa chứng minh dịch vụ đã kết nối thật.

### Điều kiện cho luồng dữ liệu thật và chat

Kiểm tra theo luồng sử dụng thay vì buộc điền mọi ô trống trong mẫu:

| Phạm vi | Điều kiện cấu hình và phần triển khai cần có |
| --- | --- |
| Dữ liệu nghiệp vụ | Core kết nối đúng PostgreSQL qua mapping `database.env`/`core-service.env`, đã migration và có User/Project/ProjectMember/Task cùng quyền phù hợp. PostgreSQL có dữ liệu không tự làm agent đọc được dữ liệu đó. |
| Phiên đăng nhập và Web | File khóa RSA tồn tại, issuer/audience khớp, Core và gateway đang chạy; Web dùng các service thật qua cấu hình build của Web. Root `.env` không tự thay `VITE_REAL_SERVICES` của Web. |
| Chat với dữ liệu Work thật | Chat routes luôn được khởi tạo; `MOCK_TEST=false` chọn adapter REST, còn mock chỉ dành cho development/test và dùng fixture không gọi HTTP. Mọi request AI→Work qua REST đều cần Bearer actor cùng `AI_WORK_SERVICE_KEY` hợp lệ, không có chế độ tắt key. Work kiểm quyền trên target Project và từng lần đọc. Runtime AI↔Work **Chưa xác minh**; Work apply kế hoạch chat **Chưa triển khai** theo [kế hoạch chatbot](../../ai-service/plans/chatbot-agent.md). Lỗi REST không fallback sang fixture; AI không trỏ `AI_DATABASE_URL` vào `core_db`. |
| Xác thực AI | `AI_IDENTITY_SERVICE_KEY` khớp `IDENTITY_SERVICE_KEYS.ai`; `AI_WORK_SERVICE_KEY` là khóa chung được ánh xạ vào AI và Core cho cả AI→Work lẫn Work→AI. Các giá trị `change-me` chỉ là mẫu, cần thay bằng cùng một secret ở hai phía khi triển khai. Bearer actor và quyền Work vẫn được kiểm tra riêng. |
| GitHub và chat | Chat REST chưa có tool GitHub. `AI_GITHUB_CONTEXT_ENABLED` chỉ gắn tool dữ liệu mẫu trong development/test khi `MOCK_TEST=true`. |
| Xác minh kế hoạch chat | AI có API nội bộ xác minh plan/version/digest, yêu cầu `AI_WORK_SERVICE_KEY` và Bearer actor. Work apply kế hoạch chat **Chưa triển khai**; endpoint apply proposal cũ đã gỡ. |
| GitHub, nếu dùng | Tích hợp Work–GitHub tiếp tục độc lập theo [hướng dẫn Work–GitHub](../../core-service/work/github-integration.md). Chat REST hiện không đọc GitHub. |
| Thông báo/email, nếu dùng | Bật riêng nhận Identity, nhận Work và gửi email; ghép token/key theo [runbook Notification](../../notification-service/operations.md), map key mã hóa mail theo `IDENTITY_MAIL_KEY_ID` và cung cấp SMTP. Những giá trị này không phải điều kiện để đọc Task từ PostgreSQL trong chat. |

Kiểm riêng phần cấu hình thiếu, phần source chưa triển khai, container đang
dừng và kết nối chưa nghiệm thu. Compose render thành công chỉ xác nhận nội
suy cấu hình. Sau khi đổi env của process đang chạy, tạo lại đúng container để
nạp giá trị; không xóa volume để áp dụng cấu hình.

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

AI Service đọc secret và đầu vào triển khai từ `.env` root qua
`infra/env/ai-service.env` → Compose `env_file` → `Settings`.
Chi tiết nằm ở [cấu hình AI trong Compose root](#cấu-hình-ai-trong-compose-root)
và [kết nối AI](../../ai-service/service-integration.md). Không còn broker,
worker, dispatcher hoặc cờ bật pipeline request cũ. Chat luôn được khởi tạo;
REST luôn cần Bearer actor và service key. Work apply kế hoạch chat chưa triển khai.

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

AI chat chạy trong process API; Kafka client và R2 tùy service vẫn là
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
export ở shell được ưu tiên hơn mặc định; API nhận cấu hình qua mapping chung. Đã kiểm tra nội suy Compose, chưa xác minh deploy thật.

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
`WORK_INTEGRATION_ADAPTER` mặc định là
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
`IDENTITY_SERVICE_KEYS` tiếp tục lưu khóa cho service ngoài (`ai`,
`notification`); `WORK_SERVICE_KEYS` chỉ lưu khóa caller `integration`.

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

**Đã triển khai trong cấu hình/source; runtime staging chưa xác minh.** AI chỉ
có API chat, dùng PostgreSQL riêng để lưu kế hoạch cấu trúc. Không còn broker,
Celery worker, dispatcher hoặc completion listener của pipeline request cũ.

Luồng cấu hình là `.env` root → `infra/env/ai-service.env` → `env_file` trong
`infra/compose/ai.yml` hoặc `infra/compose/staging/ai.yml` →
[`Settings`](../../../apps/ai-service/src/config.py). Standalone dùng cùng
mapping và thêm `infra/env/database.env` cho PostgreSQL. Không đưa toàn bộ
`.env` vào container. `AI_HTTP_PORT` chỉ nội suy cổng host của standalone.

| Đầu vào trong `.env` | Cách sử dụng |
| --- | --- |
| `AI_ENVIRONMENT`, `MOCK_TEST` | Mapping mặc định `staging`/`false`. Mẫu local đặt rõ `development`/`true`; mock chỉ dùng development/test. |
| `AI_DB_NAME`, `AI_DATABASE_URL` | Root bootstrap database `ai_context_db` trên `postgres:5432`; URL phải trỏ đúng database đó. Standalone dùng `database:5432/<POSTGRES_DB>`. Chạy Python trên host dùng địa chỉ host truy cập được. Password đặc biệt phải percent-encode trong URL. |
| `AI_JWT_ISSUER`, `AI_JWT_AUDIENCE` | Mặc định `https://identity.utask.internal` / `utask-platform`, có alias Identity. AI xác minh RS256 và lấy JWKS từ URL Identity nội bộ, không nhận PEM/JWKS URL riêng. |
| `AI_IDENTITY_SERVICE_KEY` | Khớp `IDENTITY_SERVICE_KEYS.ai`, dùng kiểm tra phiên tại Identity. |
| `AI_WORK_SERVICE_KEY` | Cùng secret ở AI và Core qua hai mapping, 32–4096 ký tự ASCII có thể in, không có khoảng trắng ở đầu/cuối. Mọi REST AI→Work và verify plan Work→AI đều cần key cùng Bearer actor; không có cờ tắt xác thực. |
| `AI_MODEL`, `AI_LLM_API_BASE`, `AI_LLM_API_KEY` | Model, endpoint và credential nhà cung cấp LLM. Không dùng proxy development làm cấu hình staging mặc định. |
| `AI_LOG_LEVEL`, `AI_GITHUB_CONTEXT_ENABLED` | Mức log và tool GitHub minh họa; chat REST chưa đọc GitHub, cờ GitHub chỉ gắn tool mock. |
| `AI_WORKFLOW_TIMEOUT_SECONDS`, `AI_CHAT_INPUT_TTL_SECONDS`, `AI_REQUESTS_PER_MINUTE`, `AI_MAX_ACTIVE_REQUESTS_PER_USER`, `AI_MAX_MODEL_CALLS`, `AI_MAX_CONTEXT_TOOL_CALLS`, `AI_MAX_OUTPUT_TOKENS`, `AI_MAX_REVISIONS`, `AI_MAX_CONTEXT_BYTES`, `AI_CHAT_MAX_HISTORY_MESSAGES`, `AI_CHAT_MAX_HISTORY_CHARACTERS`, `AI_CHAT_VALIDATION_MAX_CONTEXT_CALLS` | Ngân sách thực thi mỗi lượt chat (timeout/TTL đến `3600` giây), giới hạn tần suất/số lượt đồng thời theo user, dung lượng context tích lũy tối đa (đến `10_485_760` byte) và giới hạn lịch sử (đến `200` tin / `500_000` ký tự) cùng xác minh kế hoạch (đến `500` lần gọi). Mapping `infra/env/ai-service.env` đặt sẵn giá trị mặc định cho hội thoại dài; `src/config.py` giữ giá trị fallback khi chạy trực tiếp ngoài Compose. |
| `KAFKA_*`, `NOTIFICATION_REQUESTS_ENABLED`, `NOTIFICATION_REQUESTS_TOPIC` | Dùng chung với nhóm Kafka/Notification trong `.env`. Mặc định `NOTIFICATION_REQUESTS_ENABLED=false`; khi bật, `ai-service` ghi `ai_notification_outbox` và phát `notification.deadletter.reported` lên Kafka nếu không kết nối được AI provider (`PROVIDER_UNAVAILABLE`). Compose gắn `/run/kafka-certificates` chỉ đọc cho `ai-service` giống các service dùng Kafka khác. |

URL Identity và `WORK_TARGET_URL` nằm trong `src/config.py`; hostname
`identity-service`/`work-service` là network alias của Core theo
[ADR-006](../adr/006-consolidate-core-monolith.md). Đổi các URL nội bộ cần sửa
config và build image. Thời gian chờ HTTP (`http_timeout_seconds`), độ mới
context (`context_max_age_seconds`) và các TTL phiên/lượt/plan tiếp tục nằm
trong `src/config.py`. Sau khi sửa các biến quota AI trong `.env`, cần tạo lại
container `ai-service` để nạp giá trị mới.

`MOCK_TEST=false` chọn REST Work; lỗi quyền hoặc HTTP không fallback sang
fixture. Work kiểm quyền theo dữ liệu hiện hành mỗi lần authorize/context.
Gateway chặn `/api/ai/v1/internal`; verify plan chỉ đi mạng nội bộ và không
đồng nghĩa áp dụng dữ liệu. Web chatbox và Work apply plan **Chưa triển khai**.

Root dùng PostgreSQL 16 chung container và volume `postgres_data`, AI có
DB riêng; standalone có PostgreSQL riêng. Lịch sử Alembic và dữ liệu request
cũ được giữ, không DROP hoặc tự di chuyển dữ liệu. Giữ credential khớp volume
đã khởi tạo; đổi `.env` không đổi mật khẩu role. Không chạy `down -v` để áp
cấu hình. Sau khi đổi env, tạo lại container đúng service; restart không nạp
lại Compose environment. Xem [CI/CD](ci-cd.md) và
[kết nối AI](../../ai-service/service-integration.md).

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


### Email chung và cảnh báo vận hành

`NOTIFICATION_REQUESTS_ENABLED` (false) và `NOTIFICATION_REQUESTS_TOPIC`
(`utask.notification.requests`) được ánh xạ vào Core/Integration/AI/Notification;
Notification nhận tên topic runtime `KAFKA_REQUESTS_TOPIC`. Consumer mới còn nhận
`NOTIFICATION_REQUESTS_KAFKA_GROUP`. `NOTIFICATION_DEADLETTER_ENABLED` (false) và
`NOTIFICATION_OPERATIONS_EMAILS` (địa chỉ vận hành theo môi trường) chỉ cấp cho
Notification. `.env.example` và các mapping chứa mặc định an toàn; không sửa
`.env` thật để bật tính năng khi chưa chuẩn bị vận hành. Khoảng gộp 5 phút và
quy tắc template là hành vi ổn định trong code, không có biến env mới cho chúng.
AI nhận thêm mapping `KAFKA_*` để phát `notification.deadletter.reported` khi
lỗi kết nối/không sẵn sàng AI provider (`PROVIDER_UNAVAILABLE`), mặc định tắt.
Xem [runbook](../../notification-service/operations.md#bật-yêu-cầu-email-chung-và-cảnh-báo-vận-hành).
