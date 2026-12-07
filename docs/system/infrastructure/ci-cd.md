# CI/CD

Discovery xuất `gateway_service` dưới dạng chuỗi JSON trong job output.
Workflow điều phối giải mã bằng `fromJSON` trước khi truyền vào workflow deploy;
script trên VPS phải nhận tên service thuần như `nginx`, không có dấu ngoặc kép
JSON. Kiểm thử triển khai đối chiếu output discovery và tham số lệnh Compose
để tránh lỗi `no such service: "nginx"` do truyền nguyên chuỗi đã mã hóa.

**Trạng thái: Một phần.** Workflow đã được cấu hình; staging/production và
branch protection trên GitHub chưa được xác minh. Thiết kế vận hành theo
[baseline](../architecture-baseline.md), mục 20–26.

UTask dùng một workflow điều phối chính, hai workflow dùng lại và hai workflow kiểm tra độc lập trong GitHub Actions:

1. `ci.yml` chạy khi có pull request vào `main` hoặc khi đẩy mã lên `main`. Workflow lọc theo đường dẫn, kiểm tra đúng service bị ảnh hưởng và kiểm tra Compose. Với AI, ngoài pytest CI chạy deterministic evaluation và lưu báo cáo; live evaluation không phải điều kiện deploy. Pull Request dựng image để kiểm tra Dockerfile; lần đẩy lên `main` chỉ gọi phát hành sau khi mọi kiểm tra liên quan thành công.
2. `python-service.yml` không tự khởi động. Đây là workflow dùng lại được `ci.yml` gọi cho từng service Python để tránh lặp các bước cài dependency, lint, format, test và kiểm tra image.
3. `release-staging.yml` build các service đang bật từ commit đã qua CI, chuyển digest (mã xác định nội dung image) giữa các job bằng artifact của GitHub Actions. VPS dùng `docker-compose.staging.yml` cùng file ghi đè `staging-images.json` để chạy đúng image, migration rồi cập nhật container qua SSH.
4. `system-verification.yml` (**Chưa xác minh** trên GitHub Actions) chạy độc lập khi có Pull Request vào `dev`/`main` (chạm `apps/core-service/**`, `apps/ai-service/**`, `apps/web/**`, `infra/**` hoặc `tests/**`) hoặc qua `workflow_dispatch`. Workflow gồm 4 job tự động (`test-tooling-lint` kiểm tra AST/Ruff/link của `tests/`, `core-coverage` đo `--branch` và ép ngưỡng `--fail-under=90` trên 15 module lõi, `ai-deterministic-suite`, `gateway-api-and-e2e` dựng stack Compose 5 container với `MOCK_TEST=false` để chạy Newman + Playwright headless) và `performance-smoke` chạy k6 thủ công khi chọn `run_performance_smoke=true`; workflow này không chặn và không kích hoạt `release-staging.yml`.

5. [`sonarqube.yml`](../../../.github/workflows/sonarqube.yml) (**Đã triển khai trong cấu hình; chạy thực tế trên SonarQube Cloud/GitHub Actions chưa xác minh**) chạy độc lập khi đẩy mã hoặc mở Pull Request vào `main`/`dev` (hoặc qua `workflow_dispatch`) để thu thập độ phủ kiểm thử Python/Web và gửi phân tích lên SonarQube Cloud (`sonarcloud.io`), không chặn và không kích hoạt `release-staging.yml`. Chi tiết cấu hình và yêu cầu thiết lập nằm ở [SonarQube Cloud](#sonarqube-cloud).

Work dùng bước pytest chung của `python-service.yml`; workflow không dựng Kafka
hoặc có bước e2e riêng theo tên Work. Wire test được giữ để chạy chủ động trên
môi trường PostgreSQL/Kafka test riêng; xem
[phạm vi kiểm chứng Work](../../core-service/work/github-integration.md).

## SonarQube Cloud

**Trạng thái: Một phần.** Đã có [workflow](../../../.github/workflows/sonarqube.yml), [cấu hình phạm vi quét](../../../sonar-project.properties) và [script chuẩn hóa coverage](../../../scripts/normalize_sonar_coverage.py). Kết nối tài khoản, lần quét thực tế trên GitHub Actions và kết quả trên SonarQube Cloud **Chưa xác minh**.

### Phạm vi monorepo và thu thập độ phủ (coverage)

1. Toàn bộ 4 service Python (`core-service`, `ai-service`, `integration-service`, `notification-service`) và ứng dụng frontend (`apps/web`) được khai báo thành một project monorepo duy nhất trong [sonar-project.properties](../../../sonar-project.properties).
2. Các tệp kiểm thử đặt cùng thư mục nguồn của Web (`apps/web/src/**/*.test.ts`, `apps/web/src/**/*.test.tsx`, `apps/web/src/**/*.spec.ts`, `apps/web/src/**/*.spec.tsx`, `apps/web/src/test/**`) được loại khỏi `sonar.sources` qua `sonar.exclusions` và đưa vào `sonar.test.inclusions` để tránh lỗi lập chỉ mục trùng lặp. Migration, `__pycache__`, `.venv`, `node_modules` và `dist` được loại khỏi phạm vi quét nguồn; `tsconfigPaths` trỏ tới [tsconfig của Web](../../../apps/web/tsconfig.json).
3. Trong [sonarqube.yml](../../../.github/workflows/sonarqube.yml):
   - Job `prepare` gọi `scripts/discover_services.py` với `SHARED_CHANGED=true` để tái sử dụng cơ chế nhận diện service chuẩn của repository.
   - Job `python-coverage` chạy `pytest` kèm xuất Cobertura XML (`coverage.xml`) cho từng service Python.
   - Job `web-coverage` chạy Vitest với `@vitest/coverage-v8` để xuất báo cáo LCOV (`lcov.info`).
   - Script [normalize_sonar_coverage.py](../../../scripts/normalize_sonar_coverage.py) chuẩn hóa toàn bộ đường dẫn trong `coverage.xml` và `lcov.info` về đường dẫn tương đối theo gốc repository trước khi tải artifact cho job `sonarqube-scan`.
   - Job `sonarqube-scan` checkout với `fetch-depth: 0`, tải các artifact vào `coverage-reports/<service>/coverage.xml` và `coverage-reports/web/lcov.info`, rồi chạy `SonarSource/sonarqube-scan-action@v8` hướng tới `sonarcloud.io` (không đặt `SONAR_HOST_URL`).

### Độc lập với release và bảo mật Pull Request

- Workflow chạy độc lập hoàn toàn với `ci.yml` và `release-staging.yml`; không chặn và không kích hoạt phát hành staging.
- Pull Request từ fork và Pull Request do `dependabot[bot]` mở sẽ tự động bỏ qua job `sonarqube-scan` do không được cấp repository secret; không dùng `pull_request_target`.
- Trên các lần chạy thuộc chính repository, bước kiểm tra sẽ báo lỗi rõ ràng nếu thiếu secret `SONAR_TOKEN` (không in giá trị secret ra log).

### Cấu hình thủ công cần hoàn tất trước lần chạy đầu tiên

1. Đăng nhập `sonarcloud.io`, import repository UTask và đối chiếu `sonar.organization` (`tringuyenthanh`) cùng `sonar.projectKey` (`TriNguyenThanh_UTask-project-manager-for-education`) trong [sonar-project.properties](../../../sonar-project.properties) cho khớp với project đã tạo.
2. Trong dự án trên SonarQube Cloud, vào **Administration → Analysis Method** và tắt **Automatic Analysis** để tránh xung đột với phân tích chạy từ GitHub Actions.
3. Trên GitHub, vào **Settings → Secrets and variables → Actions** và khai báo repository secret `SONAR_TOKEN` (token có quyền **Execute Analysis**). Đây là secret riêng của GitHub Actions, **không** đưa vào `.env`, `.env.example` hay ánh xạ Compose của ứng dụng.

## Dùng lại kết quả CI của Pull Request sau merge

Khi CI của PR thành công, job `CI result` lưu artifact `ci-validation` trong
7 ngày. Artifact chỉ chứa mã Git tree (đại diện nội dung toàn bộ file đã commit),
danh sách service và các kiểm tra Compose/Web thực sự đã đạt; không chứa secret
hay image Docker.

Sau push `main`, job `changes` tìm PR đã merge tại đúng commit đó và lần chạy
`ci.yml` mới nhất cho head của PR. Nếu lần chạy thành công, workflow đọc artifact
và đối chiếu nội dung code cùng phạm vi kiểm thử cần cho lần release hiện tại.
Nếu đều khớp, các job lint/test/Compose/Web được bỏ qua và `CI result` chấp nhận
kết quả đã xác minh để tiếp tục build image rồi deploy. Commit merge có thể khác
mã commit merge thử của PR nhưng chỉ được dùng lại nếu Git tree giống hệt.

Không tìm được PR, lần chạy mới nhất chưa thành công, artifact hết hạn/không tải
được, code khác hoặc thiếu kiểm tra service còn tồn từ lần chưa deploy thì CI
chạy lại theo lựa chọn hiện có. Không dùng một lần xanh cũ hơn để bỏ qua lần
chạy mới nhất bị lỗi. Push trực tiếp cũng đi qua CI bình thường.

Phần này chỉ dùng lại kết quả kiểm thử; build image phát hành vẫn lấy đúng SHA
trên `main`. Quyết định có release hay không vẫn so với lần deploy thành công
gần nhất. Không thay cấu hình `.env` hoặc yêu cầu thêm token; job đọc bằng
`GITHUB_TOKEN` với quyền `actions: read` và `pull-requests: read`.
Việc bảo vệ `main` bằng required status checks vẫn cần thiết để chặn merge PR lỗi.
Xem [workflow artifacts](https://docs.github.com/en/actions/tutorials/store-and-share-data)
và [download-artifact](https://github.com/actions/download-artifact/tree/v4).

## Mốc so sánh và các thay đổi chưa deploy

Pull Request vẫn lọc thay đổi so với nhánh đích. Với push `main`,
[staging_release.py](../../../scripts/staging_release.py) đọc lịch sử Deployment
của Environment `staging` và lấy SHA (mã commit) có trạng thái deploy thành công
gần nhất làm mốc. `paths-filter` so sánh trực tiếp mốc này với đúng SHA đang chạy
CI; các service bị ảnh hưởng bởi phần thay đổi còn tồn cũng được kiểm thử.
Không lấy lần CI thành công hoặc lần build image thành công làm mốc triển khai.

| Tình huống | Quyết định |
| --- | --- |
| Deploy A thành công, B chỉ sửa test | Chạy các kiểm tra liên quan, không release; mốc vẫn là A. |
| A chưa deploy được, B sửa test | Kiểm tra cả phần code chưa deploy; release B nếu các kiểm tra đạt. |
| Chưa có deployment thành công | Kiểm tra và release đầy đủ các service đang bật. |
| Có lần deploy lỗi sau mốc thành công | Buộc kiểm tra và triển khai lại đầy đủ, kể cả khi code đã được hoàn nguyên về mốc cũ. |
| Không đọc được lịch sử hoặc không xác định được trạng thái | Báo lỗi, không tự bỏ qua release. |

File trong thư mục `tests/`, `tests.py`, `conftest.py`, `test_*.py` và `*_test.py`
vẫn kích hoạt kiểm thử service nhưng riêng các file này không kích hoạt release.
Các đầu vào triển khai khác tiếp tục theo bộ lọc trong `ci.yml`; không thêm
biến cấu hình vào `.env`.

Workflow chỉ đọc lịch sử bằng quyền `deployments: read` của `GITHUB_TOKEN`.
GitHub ghi nhận trạng thái của job gắn Environment; job deploy chỉ thành công
sau khi script hoàn tất migration, chờ container và kiểm tra health qua gateway.
Xem [Deployment statuses](https://docs.github.com/en/rest/deployments/statuses).
Trạng thái này xác nhận lần triển khai qua workflow, không phải giám sát liên tục
VPS hoặc xác nhận các thay đổi thủ công ngoài workflow.

Sau khi vào nhóm concurrency `staging`, workflow đọc lại lịch sử trước khi build,
và kiểm tra thêm trước mọi thay đổi trên VPS để bảo vệ cả trường hợp chạy lại
riêng job deploy. Bản đã được triển khai hoặc đã có bản mới hơn sẽ không được
triển khai đè. Nếu trạng thái staging thay đổi làm kế hoạch kiểm thử không còn
khớp, workflow dừng và yêu cầu chạy lại toàn bộ CI. Job deploy bỏ qua bản ghi
`in_progress` của chính nó; không bỏ qua deployment đang chạy của workflow khác.
Mốc Git phải là tổ tiên của commit định triển khai; triển khai lùi tự động bị chặn.

Deployment còn `pending`, `queued` hoặc `in_progress` luôn chặn release khác,
kể cả khi nó bắt đầu trước mốc thành công gần nhất. Bản ghi không có status
chỉ được bỏ qua nếu có thời điểm tạo cũ hơn mốc thành công; thiếu thời điểm tạo,
chưa có lần thành công hoặc bản ghi mới hơn thì workflow dừng để tránh kết luận
sai trạng thái staging. Lỗi HTTP/API vẫn làm workflow dừng.

## Phạm vi service đang triển khai

CI và script local dùng `scripts/discover_services.py` để tự nhận diện thư mục trực
tiếp trong `apps/` có đủ `pyproject.toml`, `uv.lock` và Dockerfile. Không còn danh sách
`STAGING_SERVICES` phải sửa tay trong workflow. Thư mục
chỉ có README được bỏ qua. Có một phần đầu vào thì báo lỗi thiếu file, không bỏ qua để
báo xanh. Kết quả nhận diện là đầu vào build/test, chưa phải xác nhận tính năng hoàn thiện.

Mỗi service phải có cấu hình trong Compose staging; app có thể chạy mặc định hoặc
dùng profile cùng tên service, không có ngoại lệ theo tên Identity. Dependency `depends_on` phải tồn tại; nếu phụ thuộc app chưa có code
thì CI dừng. Đây là cấu hình runtime vốn phải khai báo khi thêm service, không phải danh
sách bật CI thứ hai. Web chưa có source thì không chạy; khi có thư mục Web, thiếu
manifest/lockfile cũng là lỗi.

Service được nhận diện phải khai báo `x-deploy.gateway_health_path` (một đường
dẫn hoặc `null` cho service nội bộ) hoặc `x-deploy.gateway_health_paths` (danh
sách đường dẫn cho service phục vụ nhiều tiền tố gateway; ví dụ `core-service`
khai báo `["/api/auth/healthz", "/api/classroom/healthz", "/api/work/healthz"]`).
Service chỉ dùng nội bộ khai báo giá trị `null`; workflow vẫn
chờ healthcheck của container nhưng không gọi nó qua gateway. Discovery cũng kiểm tra
healthcheck của mọi container runtime được profile ứng dụng kích hoạt, gồm app, worker,
scheduler, Nginx và dependency; migration một lần được kiểm tra bằng exit status.
Thiếu healthcheck hoặc dùng `NONE`/`disable: true` ở container runtime thì dừng.
Metadata này nằm ngay trong cấu hình Compose của service, không phải danh sách service thứ hai
trong workflow. Thiếu metadata, path không hợp lệ hoặc trùng path thì discovery
dừng trước khi phát hành. Thêm service không cần sửa workflow nghiệm thu.

Container ngoài app khai báo `x-deploy.role`: `infrastructure` cho database/cache/broker,
`gateway` cho Nginx, `worker` cho tiến trình dùng image app và `migration` cho tiến trình
migration một lần. Worker/migration khai báo thêm `x-deploy.application` là app sở hữu
image. Discovery kiểm tra quan hệ này, không đoán vai trò từ chuỗi image. App nội bộ
khai báo `x-deploy.gateway_health_path: null`; app có route health qua gateway khai báo
path tuyệt đối. Stack staging có một gateway; tên lấy từ Compose.
### Quy ước dùng chung cấu hình Compose

Compose local (`infra/compose/*.yml`) và staging (`infra/compose/staging/*.yml`)
dùng YAML extension field `x-*` kết hợp anchor để gom cấu hình runtime lặp lại
giữa các container của cùng service (kèm `x-logging` xoay vòng log). Đặt anchor
gần đầu từng file Compose theo trách nhiệm như `x-core-runtime`,
`x-integration-runtime`, `x-notification-runtime` hoặc `x-ai-runtime` / `x-ai`,
rồi kế thừa bằng `<<: *...` trong từng mục `services`. Có thể tách anchor phụ
cho dependency hoặc metadata dùng chung nếu nhiều container cùng cần.

Anchor chứa cấu hình nền giống nhau, thường gồm image, `env_file`, `restart`,
`logging`, volume và dependency nền. Mỗi container giữ `build` (chỉ đặt một lần
trên service chính để an toàn với Bake), command, healthcheck, `deploy.resources`,
metadata `x-deploy`/`x-ci` và dependency riêng theo vai trò. Áp dụng cùng quy
ước cho cả Compose local và staging để cấu hình service không bị lặp hoặc trôi
khác nhau giữa hai môi trường. Compose resolve anchor trước khi tạo container;
`x-*` tự nó không tạo service hay container.

Trong kiến trúc Modular Monolith ([ADR-006](../adr/006-consolidate-core-monolith.md)),
`x-core-runtime` chia sẻ image (`utask/core-service`), env mappings
(`infra/env/core-service.env`), volumes và dependency giữa `core-service`,
`core-worker` và `core-consumer`; các service ngoại biên dùng
`x-integration-runtime`, `x-notification-runtime` và `x-ai` / `x-ai-runtime`.

Các script CI là automation chung của repository, không phải Python service hoặc
project triển khai riêng. Khi chạy script cần đọc YAML, workflow dùng
`uv run --no-project --no-build --with PyYAML==6.0.3`: uv tạo môi trường tạm với dependency
được pin, không mượn dependency của Identity. Bộ test trong `scripts/tests` cần
thêm `cryptography` và `jsonschema` nên dùng `scripts/pyproject.toml` và
`scripts/uv.lock` (chỉ khai báo công cụ kiểm thử, không phải service) cùng
`uv run --project scripts --locked --no-build`, để toàn bộ dependency gián tiếp được khóa
phiên bản. `read_python_services` đọc manifest, `validate_runtime` kiểm tra
Compose, `discover_services` xuất matrix; các hàm này không khởi động container
hoặc đọc secret.

Workflow Python kiểm thử dùng `uv sync --all-groups --locked`, còn image Core
dùng `uv sync --frozen --no-dev --no-install-project`; cả hai giới hạn build bằng
`--no-build --no-binary-package dj-rest-auth`. Ngoại lệ theo tên chỉ cho phép
`dj-rest-auth` dựng từ source; các dependency khác phải có wheel dùng được.
Build backend là mã Python thực hiện quá trình dựng gói.
`apps/core-service/uv.lock` khóa `dj-rest-auth==7.2.0` cùng hash sdist, chưa có
wheel cho gói này. Không bỏ ngoại lệ chỉ để đóng cảnh báo vì sẽ làm build sạch lỗi.

**Một phần:** giới hạn này giảm phạm vi chạy build backend, chưa loại bỏ nó.
Build của `dj-rest-auth` vẫn thực thi mã từ sdist; dependency của build backend
không được khóa bởi lockfile runtime. Khi đổi dependency/lockfile cần kiểm tra lại
ngoại lệ và thử build với cache rỗng. `docker:S8541` không đồng nghĩa đã an toàn
hoàn toàn chỉ vì có `--no-build`; xem [cấu hình giới hạn build của uv](https://docs.astral.sh/uv/reference/settings/#no-build).
Kiểm tra build cục bộ không chứng minh image đã được phát hành hoặc staging đã cập nhật.

Workflow tự tạo matrix cho service bị thay đổi hoặc bị ảnh hưởng bởi cấu hình chung,
không cần thêm job/path filter cho từng service. PostgreSQL/Redis dành test được chọn
từ dependency Compose; biến test riêng đặt tại `x-ci.test_env` của service trong Compose
(chỉ chứa giá trị kiểm thử, không chứa secret thật). Các dependency khác cần hỗ trợ
kiểm thử thực tế; nhận diện thư mục không tự dựng broker/provider hoặc service bên ngoài.
Job lỗi hoặc bị hủy vẫn chặn release. Thay đổi scaffolding chưa triển khai không kích
hoạt release. Django được nhận diện từ dependency trong `pyproject.toml` để chọn migration.
Settings kiểm thử lấy từ `tool.pytest.ini_options.DJANGO_SETTINGS_MODULE`, dùng chung
cho pytest và gate Django. CI chạy `check`, `makemigrations --check --dry-run` trước
tests. PR kiểm diff trong phạm vi `apps/${SERVICE}/**/migrations/*.py` với cha thứ nhất
của merge commit để chặn sửa/xóa/đổi tên migration đã trên nhánh gốc của chính
service đó; migration mới được phép thêm. Gate này bảo vệ lịch sử đã merge, không
xác định migration nào đã áp dụng trên từng VPS.

Compose staging mặc định chạy PostgreSQL, Redis, `core-service` (với network
aliases `identity-service`, `classroom-service`, `work-service`) và Nginx.
`core-worker`, `core-consumer` và các app ngoài (`ai-service`,
`integration-service`, `notification-service`) dùng profile cùng tên service;
Kafka Docker chỉ chạy khi bật profile `kafka`
trong `COMPOSE_PROFILES` của `.env` trên VPS. Bỏ profile này khi dùng broker
bên ngoài; worker không bắt buộc phụ thuộc broker Docker. Xem
[cấu hình Kafka theo môi trường](environment.md#chọn-kafka-docker-hoặc-kafka-bên-ngoài).
Workflow cấp profile app từ kết quả nhận diện; script deploy giữ thêm lựa chọn
profile `kafka` của máy chủ.
Nginx dùng Docker DNS khi nhận request, không cần các app chưa chạy để khởi động;
backend chưa khả dụng trả HTTP 503. Route Identity nội bộ vẫn bị gateway chặn bằng 404.

`docker-compose.yml` dành cho local, có build context và port hỗ trợ phát triển.
`docker-compose.staging.yml` dùng cấu trúc mô-đun `include:` (Docker Compose v2.20+,
`project_directory: .`) trỏ tới 5 tệp trong `infra/compose/staging/{infra,core,integration,notification,ai}.yml`
(kèm `logging` rotation `json-file` 10 MB × 3 tệp và `deploy.resources.limits.memory`),
chỉ dùng image đã phát hành và chỉ publish Nginx. Với staging 1 VPS đơn node, các worker
(`core-worker`, `integration-worker`, `notification-worker`) nhúng Celery Beat
(`worker -B`) và bỏ 2 container `*-migrate` dư thừa do `scripts/deploy_staging.sh` đã chạy
`manage.py migrate --noinput` + `migrate --check` tường minh trước/sau rollout (giảm từ 20 xuống
15 dịch vụ có thể chạy, 0 container migrate tồn dư; production đa replica bắt buộc tách Beat
singleton riêng theo hướng dẫn chính thức của Celery).
PostgreSQL/Redis vẫn thuộc stack staging; Kafka mặc định thuộc stack hoặc dùng
broker bên ngoài theo profile `kafka`. Không dùng cấu hình này làm production.
Hai file giữ project name `utask` và tên volume để server staging đang dùng có thể chuyển
file mà không tạo một bộ dữ liệu khác. Không chạy cả hai stack trong cùng Docker host/project.

Thay riêng Compose local chạy CI nhưng không kích hoạt deploy.
Thay Compose staging (`docker-compose.staging.yml` hoặc `infra/compose/staging/**`), mapping `infra/env/*.env`, Nginx, init script hoặc `mock-data/`
có thể kích hoạt release trên push `main`. Đổi `ci.yml` hoặc `release-staging.yml` cũng
kích hoạt release để áp dụng phạm vi/cách deploy mới và dựng image đang bật cho lần đầu.

Workflow dùng chung nhận các input tùy chọn từ job gọi trong `ci.yml`:

| Input | Mặc định | Trách nhiệm |
| --- | --- | --- |
| `postgres` | `false` | Khởi tạo PostgreSQL 16 tại `127.0.0.1:5432`, database `ci`, user `utask_ci`, password `ci-only-postgres-password`. |
| `redis` | `false` | Khởi tạo Redis 7 tại `127.0.0.1:6379`. |
| `django` | `false` | Chạy system check, kiểm tra lệch model/migration và bảo vệ lịch sử migration trên PR. |

Hai container thuộc riêng từng job trên runner tạm thời. Health checks phải đạt trước
khi chạy các bước kiểm tra. Credential trên chỉ dành cho CI; không dùng secrets
staging/production hoặc `.env` local cho pytest. `x-ci.test_env` trong Compose
chỉ chứa cấu hình kiểm thử, không phải cơ chế truyền secrets.

Matrix truyền giữa các job chỉ chứa tên service và các cờ chọn PostgreSQL,
Redis, Django. Không đưa `test_env` hoặc giá trị mật khẩu kiểm thử vào job output:
GitHub có thể bỏ toàn bộ output khi nhận diện giá trị giống secret, khiến
matrix không khởi tạo được dù job nhận diện service báo thành công.
Sau checkout, mỗi job Python chạy `scripts/discover_services.py --write-test-env
<service>` để đọc lại metadata của cùng commit và ghi vào `GITHUB_ENV` (tệp biến
môi trường dành cho các bước tiếp theo trong chính job đó). Các bước tạo database
kiểm thử, Django check và pytest nhận cùng cấu hình như CI local, không truyền
credential qua output giữa các job và không in giá trị ra log.

Job `core-service` bật cả hai dependency PostgreSQL/Redis và truyền `CORE_TEST_DB_*`,
`CORE_TEST_DATABASE=test_core_ci` cùng `CORE_REDIS_URL` dùng Redis DB15 qua
`x-ci.test_env`. pytest-django tự tạo/migrate/xóa test database. Workflow chung
chạy một bước `uv run pytest`, không rẽ nhánh theo tên service.

Các service khác tự nhận dependency PostgreSQL/Redis theo Compose. Discovery nhận diện
PostgreSQL từ image của dependency, không dựa vào tên service; service dùng database
riêng có thể khai báo tên database test trong `x-ci.test_env`, workflow tạo database cô
lập trước pytest. Nếu cần biến test khác với quy ước chung, khai báo `x-ci.test_env` cạnh
service, không cần sao chép workflow hoặc tạo môi trường staging cho test. Bộ lọc `shared`
kiểm tra các service được nhận diện từ source hiện tại; không dùng source thiếu của service
chưa bật để chặn service khác.

Schema tests xuất OpenAPI từ URLconf/serializers thật và kiểm response của các API.
Không so với `contracts/api/identity.openapi.json` khi artifact này không được lưu trong
repository; xem [cách xuất hợp đồng](../../../contracts/api/README.md).

## Kiểm tra CI local trước khi đẩy mã

### Core Modular Monolith dùng nền CI chung

Sau [ADR-006](../adr/006-consolidate-core-monolith.md), ba miền Identity,
Classroom và Work được discovery nhận diện dưới một service duy nhất là
`apps/core-service` (từ `pyproject.toml`, `uv.lock`, `Dockerfile` và metadata
Compose staging). Thay đổi riêng AI chỉ chọn kiểm thử AI; thay đổi trong
`apps/core-service` chọn kiểm thử `core-service`; thay đổi cấu hình dùng chung
chọn tất cả các service hiện hữu (`core-service`, `ai-service`,
`integration-service`, `notification-service`).

Workflow Python chạy `uv run pytest` một lần cho collection mặc định của
service; các thư mục `unit/`, `integration/`, `contract/` chỉ tổ chức test, không tạo
thêm matrix hoặc bước phân tầng chung. Các test gắn marker `external` hoặc `e2e`
được bỏ qua trong chạy mặc định (`-m "not external and not e2e"`) và chỉ chạy khi
chủ động gọi với hạ tầng tương ứng. Kết quả kiểm tra cấu hình không thay bằng
chứng chạy GitHub Actions hoặc deploy staging thật.

Chạy từ thư mục gốc repository:

```bash
uv run --no-project --with PyYAML==6.0.3 python scripts/ci_local.py
```

Script tự nhận diện service bằng cùng hàm với GitHub Actions, kiểm tra tất cả service
đã có đầu vào trên máy và chỉ kiểm tra Web nếu có source. Kết nối PostgreSQL/Redis local
được cấp qua biến môi trường của người chạy; các giá trị này ưu tiên hơn mẫu kết nối CI.
Script chạy cùng bộ regression deployment với GitHub trước khi kiểm tra Compose và
service. Regression shell yêu cầu Linux/WSL có Bash; chạy CI local trong môi trường
này, không coi Python Windows là môi trường đã được kiểm chứng. Script không đẩy
image hoặc triển khai staging. `--skip-images` chỉ bỏ bước build image, vẫn chạy
regression deployment.

Kiểm tra regression của cấu hình lựa chọn service và việc dừng deploy khi migration lỗi:

```bash
uv run --project scripts --locked --no-build python -m unittest discover -s scripts/tests -p 'test_*.py'
```

Test shell deploy chạy [deploy_staging.sh](../../../scripts/deploy_staging.sh) trên Linux,
với fake Docker/SSH dùng chung tại [fixtures/deployment.py](../../../scripts/tests/fixtures/deployment.py).
Regression không thực hiện deploy. Kiểm tra cú pháp workflow bằng
actionlint; kiểm tra Compose với `.env.example`, image prefix/tag mẫu và các profile đang bật.

Khi chạy tests Identity trên máy local, chuẩn bị PostgreSQL có quyền tạo test database
và Redis dành kiểm thử, rồi cấp các biến kết nối tương ứng. Script local không tự tạo
service containers như GitHub Actions; không dùng credential staging/production cho test.

## Cấu hình GitHub

Tạo Environment có tên `staging` và giới hạn nhánh triển khai là `main`. Việc yêu cầu người duyệt trước khi triển khai là tùy chọn quản trị, không thay đổi cơ chế workflow tự khởi động sau CI.

| Tên                         | Khai báo tại         | Bắt buộc | Mục đích                                            |
| --------------------------- | -------------------- | -------- | --------------------------------------------------- |
| `STAGING_WORKDIR`           | Environment variable | Có       | Thư mục triển khai, ví dụ `/opt/utask`.             |
| `STAGING_URL`               | Environment variable | Không    | Địa chỉ hiển thị trong GitHub Deployment.           |
| `STAGING_HOST`              | Environment secret   | Có       | Tên máy hoặc địa chỉ máy staging.                   |
| `STAGING_USER`              | Environment secret   | Có       | Tài khoản SSH dùng để triển khai.                   |
| `STAGING_SSH_PRIVATE_KEY`   | Environment secret   | Có       | Khóa riêng SSH tương ứng với máy staging.           |
| `STAGING_KNOWN_HOSTS`       | Environment secret   | Có       | Nội dung `known_hosts` đã xác minh cho máy staging. |
| `STAGING_REGISTRY_USERNAME` | Environment secret   | Có       | Tài khoản có quyền đọc package trên GHCR.           |
| `STAGING_REGISTRY_TOKEN`    | Environment secret   | Có       | Token chỉ có quyền đọc package trên GHCR.           |

Các giá trị sau do GitHub hoặc workflow cung cấp, không cấu hình thủ công: `GITHUB_TOKEN`, `STAGING_REGISTRY`, `STAGING_IMAGE_PREFIX` và `STAGING_IMAGE_TAG`.

Không đưa khóa SSH, token registry, khóa Django hoặc `.env` staging vào repository.

`Configure SSH` ghi secret nguyên nội dung bằng `printf '%s\n'` như trước, rồi kiểm tra
bằng `ssh-keygen -y -P ''` trước khi kết nối. Bước này không đổi CRLF, không chuyển đổi
định dạng và không tự sửa secret. Public/private key và stderr chứa dữ liệu tùy ý không
được in ra log. Nếu lỗi, workflow chỉ báo thông báo cố định tương ứng với lỗi OpenSSH
(`error in libcrypto`, `incorrect passphrase` hoặc lỗi chưa xác định), rồi dừng.

Trong [mã nguồn OpenSSH](https://github.com/openssh/openssh-portable/blob/V_9_6_P1/ssherr.c),
`error in libcrypto` là một mã lỗi chung, không xác định nguyên nhân CRLF hay dán thiếu
khóa. [Tài liệu ssh-keygen](https://man.openbsd.org/ssh-keygen) mô tả kiểm tra private key
bằng `-y`; `-P ''` thử đọc với passphrase rỗng để tránh prompt trong CI. Test trên khóa
thử chỉ chứng minh bước kiểm tra hoạt động; nguyên nhân của secret thật phải được xác
minh trên runner. Khóa có passphrase chưa được workflow hỗ trợ. Đọc được khóa chưa
chứng minh VPS chấp nhận nó; nếu SSH vẫn trả `Permission denied`, tiếp tục kiểm tra
user, khóa được cấp và cấu hình SSH phía VPS.

## Bảo vệ nhánh chính

Trong cài đặt repository, bảo vệ `main` với các quy tắc sau:

- Chỉ nhập mã qua Pull Request; không cho đẩy trực tiếp hoặc force push.
- Bắt buộc CI thành công trước khi gộp mã và yêu cầu ít nhất một người duyệt.
- Chọn squash merge và xóa nhánh ngắn hạn sau khi gộp.
- Giới hạn Environment `staging` cho nhánh `main`; nếu môi trường có phê duyệt, bật phê duyệt bắt buộc.

## Chuẩn bị máy staging

### HTTP và HTTPS

Cấu hình trong repository hiện chỉ chạy HTTP: [Nginx](../../../infra/nginx/nginx.conf)
nghe port 80, [Compose staging](../../../docker-compose.staging.yml) publish
`${UTASK_HTTP_PORT:-8080}:80`. Đặt `UTASK_HTTP_PORT=80` trong `.env` VPS nếu muốn
truy cập HTTP không cần ghi port. Security Group/firewall phải cho phép port đã chọn.

Compose không mount chứng chỉ, publish 443 hoặc cấu hình Certbot/gia hạn. TLS trên
VPS thực tế **chưa xác minh**; không dùng workflow hay tài liệu này để kết luận HTTPS
đã hoạt động. Bật TLS cần cấu hình riêng và nghiệm thu HTTPS, nằm ngoài luồng hiện tại.
Kiểm tra HTTP bằng `http://<host>:<UTASK_HTTP_PORT>/api/auth/healthz` và mở Swagger tại
`http://<host>:<UTASK_HTTP_PORT>/api/auth/docs/` (bỏ phần port khi dùng 80).

Máy staging cần Docker Engine/Compose plugin, `.env` tại `STAGING_WORKDIR` và khóa RSA
riêng cho Identity. Dùng [.env.example](../../../.env.example) làm mẫu rồi thay toàn bộ
giá trị local của service đang bật bằng cấu hình staging, gồm secrets, domain và đường dẫn
PEM. Workflow không upload/ghi đè `.env` hoặc file PEM.

Workflow upload `docker-compose.staging.yml`, các tệp mô-đun `infra/compose/staging/*.yml`, `.env.example`, bộ ánh xạ dùng chung `infra/env/*.env`,
Nginx, init PostgreSQL, script deploy và `mock-data/` nếu thư mục có trong source,
không rẽ nhánh theo tên AI. Compose staging gắn `mock-data` read-only vào container AI;
việc mount chỉ cung cấp file, không bật mock hoặc tự seed dữ liệu Core. Staging vẫn đặt
`MOCK_TEST=false`. Các biến Google/GitHub/R2/caller keys nếu dùng
được cung cấp trong `.env` server, không đặt giá trị bí mật vào file ánh xạ tracked.

Các biến runtime trong `.env` staging tối thiểu cho Core Service:

```dotenv
POSTGRES_USER=utask
POSTGRES_PASSWORD=<secret>
POSTGRES_DB=postgres
POSTGRES_HOST=postgres
POSTGRES_PORT=5432

CORE_DB_NAME=core_db
CORE_DJANGO_SECRET_KEY=<secret>
CLASSROOM_ACCESS_CODE_HMAC_KEY=<secret>
INTEGRATION_DB_NAME=integration_db
NOTIFICATION_DB_NAME=notification_db
AI_DB_NAME=ai_context_db

DJANGO_DEBUG=false
DJANGO_ALLOWED_HOSTS=<staging-domain>,localhost,127.0.0.1,nginx,core-service,identity-service,classroom-service,work-service
IDENTITY_JWT_PRIVATE_KEY_HOST_PATH=/etc/utask/secrets/identity-jwt-private.pem
```

Tên database của app chưa bật vẫn được script PostgreSQL dùng để tạo database rỗng;
không chạy Django migration hoặc truyền secret của app đó. Khi deploy `core-service`
hoặc `ai-service`, `scripts/deploy_staging.sh` chạy lại `init-databases.sh` một
cách idempotent trước bước migration để bảo đảm `core_db`/`ai_context_db` tồn tại
ngay cả trên volume PostgreSQL cũ. Khi bật app Django khác,
điền `<SERVICE>_DJANGO_SECRET_KEY` tương ứng trong cùng `.env`. Kafka cluster ID cần
khi chủ động bật profile Kafka; việc đó không triển khai publisher/consumer của app.

File PEM phải tồn tại và user trong container Core (UID 10001) đọc được; bind mount
read-only không tự tạo đường dẫn còn thiếu. Không sinh khóa mặc định trên server khi deploy.
Mail key/key ID cần cho đăng ký/recovery; OAuth/R2 cần cấu hình riêng khi bật flags.

`UTASK_HTTP_PORT` mặc định 8080. Workflow đặt `UTASK_IMAGE_PREFIX` và
`UTASK_IMAGE_TAG=sha-<commit>` để nội suy file Compose gốc; image app và worker thực tế
được ghi đè bằng `image@sha256:...` trong `staging-images.json`. File này do workflow
ghép từ artifact của đúng lần phát hành rồi upload, không phải file env hoặc danh sách
service phải quản lý tay. Khi thao tác trên VPS sau deploy, giữ cả hai file Compose
và cấp hai biến nội suy như lần phát hành; không chạy riêng file Compose gốc.
Ví dụ với `core-service`:

```bash
compose=(docker compose --env-file .env -f docker-compose.staging.yml -f staging-images.json --profile core-service)
"${compose[@]}" config --quiet
"${compose[@]}" pull
"${compose[@]}" up -d --no-build --wait postgres redis
"${compose[@]}" run --rm --no-deps --interactive=false core-service /app/.venv/bin/python manage.py migrate --noinput < /dev/null
"${compose[@]}" up -d --no-build --wait --wait-timeout 120
```

Không dùng `docker compose down -v` khi chuyển file. File Compose local cũ trên server
không còn được workflow gọi; không cần xóa nó để triển khai bằng `-f` rõ ràng.

## Luồng phát hành

```text
Pull Request → CI theo đường dẫn → merge vào main
                                  ↓
                 build image → artifact digest → staging-images.json
                                  ↓
                    Environment staging gate (nếu cấu hình)
                                  ↓
       SSH → pull → nginx -t → dependency healthy → migrate → app/worker healthy
                                                     ↓
               cập nhật/reload Nginx → migrate --check → JSON health qua gateway
```

Mỗi service đang bật có image độc lập. Khi một thay đổi kích hoạt release, workflow
build tất cả image đang bật bằng BuildKit và đẩy manifest theo digest; cache GitHub
Actions chỉ tái sử dụng layer build. Mỗi job xuất artifact riêng chứa image app cùng
worker sở hữu bởi app đó. Job deploy tải artifact của cùng workflow run, kiểm tra đủ
app được chọn rồi ghép `staging-images.json`. Compose trên VPS đọc image theo digest,
không dùng tag registry để chọn phiên bản. Chạy lại riêng job deploy dùng artifact
cũ còn lưu nhưng vẫn phải qua bước đối chiếu trạng thái staging; nếu kế hoạch đã
cũ thì cần chạy lại toàn bộ CI. Chạy lại job build có thể tạo digest khác và thay artifact của job đó.
Quyền registry và thời hạn lưu artifact vẫn cần quản lý; không xóa image còn dùng
trên VPS hoặc cần cho phục hồi.

CI chỉ hủy run cũ khi là Pull Request. Push `main` không hủy run đang migration/deploy;
workflow phát hành dùng một nhóm concurrency `staging` cho cả publish và deploy,
không khai báo thêm nhóm trùng tại job deploy.
Concurrency mặc định không bảo đảm mỗi commit đều được deploy hay thứ tự FIFO;
run đang chờ có thể được thay bằng run mới. Không tự hủy run đang thực thi.

Namespace GHCR luôn chuyển owner repository về chữ thường, ví dụ
`TriNguyenThanh` → `ghcr.io/tringuyenthanh/utask`. Workflow phát hành tính namespace
một lần, dùng chung khi publish image và deploy. Bước kiểm tra Compose
cũng chuẩn hóa cùng quy tắc; tên hiển thị tài khoản GitHub không cần đổi.

Workflow upload `scripts/deploy_staging.sh`; SSH gọi file này trên VPS. Giá trị runtime,
gồm token registry, được truyền qua stdin, không đặt trong đối số secret hay file env mới.
Sau dòng workdir dùng để gọi script, mỗi đầu vào có dạng `tên=giá trị`; thứ tự các
trường không ảnh hưởng. Script chỉ nhận tên trường đã khai báo, từ chối tên lạ hoặc
thiếu trường trước khi gọi Docker, không dùng `eval`/`source` để thực thi giá trị.
Giá trị phải nằm trên một dòng. Token không ghi ra file hay log; script xóa biến token
sau login và logout khi kết thúc.
Docker interactive được đóng stdin; không trộn mã Bash cần thực thi với dữ liệu/migration.
Workflow chạy `manage.py migrate --noinput` cho app có dependency Django được nhận diện,
bằng `/app/.venv/bin/python`. App không có Django không bị ép chạy lệnh Django.
Dependency hạ tầng được lấy từ Compose đang bật, gồm cả dependency của worker;
workflow chờ chúng healthy trước migration, không cố định PostgreSQL/Redis.
Migration Django và Alembic của AI được chạy trước khi khởi động stack app; lỗi migration
dừng deploy trước bước `up` toàn stack. Các service dùng framework/lệnh khác cần khai báo
cơ chế migration riêng khi được đưa vào release.
AI cũng chạy migration bằng `compose run --rm --no-deps ai-service
/app/.venv/bin/alembic upgrade head` sau khi PostgreSQL chung và Redis healthy.
Lệnh trả lỗi sẽ dừng deploy trước cập nhật runtime. Sau đó script khởi động rõ
các process runtime bằng `--no-deps`; mỗi API tự chạy migration trong entrypoint
trước server, còn worker bỏ qua migration. Khi dùng Compose trực tiếp, worker
đợi API healthy. Không giữ một container migration riêng giữa các lần deploy.
Nginx config được upload dưới tên `nginx.deployment.conf`, kiểm tra bằng container
chạy `nginx -t` trước migration; file đang dùng được giữ nguyên khi validation lỗi.
Sau khi app/worker healthy, script ghi nội dung mới vào đúng bind mount hiện có,
chạy `compose up` cho gateway để áp dụng cả thay đổi image, port hoặc mount, rồi
`nginx -t` và `nginx -s reload`. Khi cấu hình container không đổi, Compose giữ
container đang chạy và Nginx thay worker bằng graceful reload. Nếu container cần
tạo lại, có thể gián đoạn ngắn; staging không bảo đảm không gián đoạn.
Sau khi các container sẵn sàng, workflow chạy `migrate --check` cho mọi service
Django được nhận diện, rồi chạy probe Python trong một container app để gọi tất cả
path health qua Docker DNS `http://nginx`. Không dùng `localhost` của container
Nginx, tránh lựa chọn IPv6 loopback khi Nginx chỉ nghe IPv4. Probe yêu cầu HTTP 200,
không redirect và JSON có `status: "ok"` ở root hoặc trong envelope `data`;
`success: false` bị từ chối. Mỗi request có timeout 5 giây, tối đa 3 lần thử, chờ
2 giây giữa các lần và ghi path đang kiểm tra, không in response body.
Header `Host: nginx` dùng tên gateway
đã có trong `DJANGO_ALLOWED_HOSTS` chung; giữ tên này trong cấu hình môi trường.
Lệnh lỗi dừng deploy và giữ mã lỗi, không báo thành công khi chỉ một service vượt
kiểm tra. Script không tự phục hồi runtime hoặc đảo ngược migration; các container
đã cập nhật có thể vẫn đang chạy. Khi cần phục hồi, chọn lần phát hành thành công
trước đó và chạy lại riêng job `deploy-staging`, giữ nguyên artifact chứa digest và
source của lần đó. Không chạy lại toàn workflow nếu cần giữ image gốc. Cách này cần
artifact còn hạn và run còn được GitHub cho phép chạy lại (tối đa 30 ngày; xem
[hướng dẫn GitHub](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/re-run-workflows-and-jobs)).
Migration đã chạy vẫn còn, vì vậy phiên bản trước phải tương thích với schema hiện
tại; kiểm tra lại health và nghiệp vụ sau phục hồi. Quy trình này không thay thế
nghiệm thu từng API hoặc kiểm tra HTTPS bên ngoài. Health
response không có mã định danh backend nên probe chưa chứng minh danh tính service
ở đầu kia; route vẫn phải được đối chiếu với Nginx. `core-worker` chạy `celery -A config worker -B -Q core-worker` (an toàn cho staging 1 VPS đơn node; tách riêng `core-beat` nếu scale `core-worker > 1`) và dùng heartbeat file `/home/django/core-worker.heartbeat` (qua signal `worker_ready`/`worker_shutdown` trong `config/celery.py`) để healthcheck không gây spike CPU định kỳ;
`core-consumer` dùng cùng profile/image pin của `core-service` với command
`python manage.py consume_integration` để tiêu thụ `utask.integration.events` (giữ
group/offset/retry/DLQ riêng) khi chọn adapter thật. Các phép kiểm tra liveness/heartbeat
này chưa chứng minh scheduler tiến triển, task được thực thi hay event tới Kafka.
Chi tiết cấu hình GitHub Integration tại
[Work GitHub](../../core-service/work/github-integration.md#cấu-hình-và-khởi-động).

Không dùng `--remove-orphans` trong deploy; không tự xóa container hoặc volume của
service nằm ngoài phạm vi. Nếu thu hẹp danh sách, các container đã chạy trước đó phải
được dừng riêng có chủ đích; bỏ profile hoặc source không tự dừng chúng.

Job kiểm tra Python dùng matrix `Check <service>`. Check tổng hợp có tên cố định
`CI result`, thất bại nếu nhận diện hoặc bất kỳ job được chọn nào lỗi/bị hủy/bị bỏ qua;
chỉ cho phép bỏ qua job không được chọn. Release
phải chờ check này thành công. Khi đổi từ cấu hình cũ, quản trị repository chọn
`CI result` làm required check một lần trên GitHub, không phải thêm tên check mỗi khi
có service mới. Thay file workflow không tự đổi branch protection.

Nếu chưa cấu hình Environment hoặc secrets, bước triển khai sẽ dừng với thông báo thiếu cấu hình; không có triển khai giả hoặc tự động bỏ qua lỗi.

## Production

Baseline yêu cầu production từ release/tag hoặc workflow được kiểm soát, với PostgreSQL,
Redis/Kafka bên ngoài và secrets của nền tảng production. Compose local/staging không thay thế quyết
định hạ tầng đó. Khi có production cần Environment/quy trình triển khai riêng và image SHA.

## Pipeline AI trong CI/CD

**Đã triển khai trong cấu hình; staging thực tế chưa xác minh.** CI build và
publish image `ai-service`; staging chạy một process API AI trong profile
`ai-service`, không còn AI worker/dispatcher/Beat hoặc Redis dependency.
`x-deploy.gateway_health_path: null` giữ AI là app không có probe gateway
riêng. Healthcheck không nghiệm thu quyền/context hoặc LLM.

AI dùng database riêng `AI_DB_NAME` trên PostgreSQL 16 chung. Deploy chuẩn
bị database còn thiếu rồi chạy `alembic upgrade head` trước cập nhật API;
entrypoint API cũng chạy Alembic trước Uvicorn. Migration lỗi chặn startup.
Giữ lịch sử migration và dữ liệu đã có, không tự chuyển dữ liệu từ volume cũ.
Không có service migration AI riêng. `x-ci.test_env` cấp
`TEST_DATABASE_NAME=ai_test` và `TEST_DATABASE_URL`; workflow Python chuẩn bị
database test rồi chạy pytest. CI không còn request evaluation của pipeline cũ.

Cấp database URL, JWT issuer/audience, khóa AI→Identity/Work và model/base
URL/API key theo [biến môi trường](environment.md#cấu-hình-ai-trong-compose-root).
Staging giữ `AI_ENVIRONMENT=staging`, `MOCK_TEST=false`. AI lấy JWKS từ URL
Identity nội bộ trong `src/config.py`; không cấu hình PEM/JWKS URL riêng.
REST Work luôn yêu cầu service key và Bearer actor; mock chỉ dùng development/test.

Kiểm thử tự động dùng doubles/fake không chứng minh mạng service hoặc LLM
thật. Work apply chat plan, Web chatbox và nghiệm thu VPS còn phải thực hiện
riêng. Không suy ra zero downtime hoặc rollback database tự động.
