# API contracts

Đặt tại đây các hợp đồng API máy đọc được, nếu đã được chốt. Tài liệu giải
thích dành cho đội phát triển nằm trong `docs/<service>/`. Sự hiện diện của thư
mục này không khẳng định một endpoint đã được triển khai hoặc công bố.

Phân biệt API người dùng, API nội bộ, webhook và endpoint health. Đánh dấu rõ
hợp đồng mục tiêu chưa triển khai; không tạo schema giả để lấp đầy thư mục.

## Hợp đồng đã chốt

- [`integration-service-v1.yaml`](integration-service-v1.yaml): OpenAPI 1.4.0;
  public account/consent/installation/repository/webhook đã có trong source,
  internal Work/AI M5/M6 **đã triển khai phía provider, flags mặc định tắt**;
  Work đã có test hai backend qua HTTP/Kafka riêng với GitHub/Identity stub;
  AI và GitHub live cho Project chưa nghiệm thu.
  Xem [ADR-004](../../docs/system/adr/004-integration-github-account-ownership.md) và
  [ADR-005](../../docs/system/adr/005-integration-work-ai-contracts.md).

- [`ai-service-v1.yaml`](ai-service-v1.yaml): API AI giai đoạn 1; pipeline
  PostgreSQL/Celery/ADK đã triển khai, tích hợp domain production chưa nghiệm thu.
  Xem [tài liệu AI Service](../../docs/ai-service/README.md).
- [`work-ai-context-v1.yaml`](work-ai-context-v1.yaml): contract Work nội bộ
  được [`work-service.yaml`](work-service.yaml) tham chiếu; authorization và
  project/task/team/progress context **đã triển khai phía Work**, bắt buộc
  Bearer actor và service key của đúng caller. AI consumer đã có adapter và
  contract test; nghiệm thu runtime có phạm vi riêng trong
  [hướng dẫn Work–AI](../../docs/project-service/ai-service-integration-guide.md).

- [`work-service.yaml`](work-service.yaml): sinh từ URLconf/view/serializer Work
  bằng drf-spectacular; có POST/DELETE repository trả 202, con trỏ
  `command_generation` và receipt nội bộ cho Integration. Xem
  [cấu hình và giới hạn nghiệm thu](../../docs/project-service/github-integration.md).

## Đối chiếu baseline mới

[Baseline](../../docs/system/architecture-baseline.md) không tự thay URL/payload hoặc
ngưỡng chờ của API v1. Quy tắc gateway-auth trong YAML cần đối chiếu với việc
service xác thực token theo baseline. Internal-context API của Work đã có
contract mục tiêu nêu trên. Các thay đổi cần version/quy tắc tương thích và kiểm thử riêng; xem
[ADR-001](../../docs/system/adr/001-adopt-architecture-baseline.md).

- [`identity-service.yaml`](identity-service.yaml): OpenAPI 1.8 của Identity Service,
  sinh tự động từ URLconf và serializers thật bằng `drf-spectacular`
  (`manage.py export_identity_api`). Artifact mặc định gồm **35 paths / 41 thao tác / 61 schemas**
  (bao gồm bộ quản trị `SYSTEM_ADMIN`, `DELETE /users/me`, `POST /users/me/email-change/{request,confirm}`,
  `POST /password-set`, `GET /users/search` và API nội bộ);
  9 thao tác OAuth (6) và Avatar R2 (3, gồm `DELETE /users/me/avatar`) tắt mặc định qua feature flags
  và chỉ xuất hiện khi bật cờ môi trường đủ cấu hình.
  Trách nhiệm, luồng và cách tích hợp: [Identity Service](../../docs/identity-service/README.md).
  Khi Identity chạy local, Swagger UI ở `/docs/` và OpenAPI JSON ở `/openapi/`.
  Trên staging qua Nginx, dùng `/api/auth/docs/` và `/api/auth/openapi/`.

### Xuất hợp đồng Identity

- Artifact chuẩn trong repository là [`identity-service.yaml`](identity-service.yaml) (được kiểm tra đồng bộ trực tiếp trong `apps/identity-service/tests/test_openapi.py`).
- Khi thay đổi endpoint/serializer Identity, xuất lại từ source/URLconf thật (hỗ trợ cả `.yaml` và `.json`); không sửa tay schema giả hoặc coi collection là kết quả nghiệm thu.
- Lệnh xuất OpenAPI mới nhất từ source code:

  ```bash
  # Trong container:
  docker compose exec identity-service /app/.venv/bin/python manage.py export_identity_api --output /tmp/identity-service.yaml
  docker compose cp identity-service:/tmp/identity-service.yaml contracts/api/identity-service.yaml

  # Hoặc trên môi trường local có uv/python:
  cd apps/identity-service
  uv run --locked --env-file ../../.env python manage.py export_identity_api --output ../../contracts/api/identity-service.yaml
  ```

## Notification

- [Public API v1](notification-service-v1.yaml): danh sách/count, trạng thái đọc
  và tùy chọn email qua `/api/notifications/`.
- [Internal dependencies v1](notification-internal-v1.yaml): contacts Identity
  và resolve quyền/nội dung Work đơn/lô; chỉ backend dùng service token.
- [Tài liệu triển khai và nghiệm thu](../../docs/notification-service/README.md).
