# API contracts

Đặt tại đây các hợp đồng API máy đọc được, nếu đã được chốt. Tài liệu giải
thích dành cho đội phát triển nằm trong `docs/<service>/`. Sự hiện diện của thư
mục này không khẳng định một endpoint đã được triển khai hoặc công bố.

Phân biệt API người dùng, API nội bộ, webhook và endpoint health. Đánh dấu rõ
hợp đồng mục tiêu chưa triển khai; không tạo schema giả để lấp đầy thư mục.

## Hợp đồng đã chốt

- [`integration-service-v1.yaml`](integration-service-v1.yaml): OpenAPI 1.5.0;
  public account/consent/installation/repository/webhook và internal Work/AI
  (bao gồm endpoint live `github/activity` cho tab Code của Work) **đã triển
  khai phía provider, flags mặc định tắt**;
  Work đã có test hai backend qua HTTP/Kafka riêng với GitHub/Identity stub;
  AI và GitHub live cho Project chưa nghiệm thu.
  Xem [ADR-004](../../docs/system/adr/004-integration-github-account-ownership.md) và
  [ADR-005](../../docs/system/adr/005-integration-work-ai-contracts.md).

- [`ai-chat-v1.yaml`](ai-chat-v1.yaml): API hội thoại hiện hành; lượt tạm,
  kế hoạch cấu trúc và xác minh nội bộ. Pipeline request-analysis cũ đã gỡ;
  lịch sử migration và dữ liệu đã có được giữ. Xem [AI Service](../../docs/ai-service/README.md).
- [`work-ai-context-v1.yaml`](work-ai-context-v1.yaml): contract Work nội bộ
  được [`work-service.yaml`](work-service.yaml) tham chiếu; authorization và
  context Work đã triển khai trong source. Provider cung cấp chín
  domain chat theo Project với intent `chat_context`; mỗi lần đọc yêu cầu
  Bearer actor và service key `AI_WORK_SERVICE_KEY`, rồi kiểm tra quyền Work
  hiện hành. AI có adapter REST trong source; nghiệm thu runtime có phạm vi riêng trong
  [hướng dẫn Work–AI](../../docs/core-service/work/ai-integration.md).

- [`work-service.yaml`](work-service.yaml), [`classroom-service.yaml`](classroom-service.yaml), [`identity-service.yaml`](identity-service.yaml):
  Ba hợp đồng OpenAPI tách biệt theo miền nghiệp vụ, cùng được sinh từ URLconf/view/serializer thật trong `apps/core-service`
  (hợp nhất theo [ADR-006](../../docs/system/adr/006-consolidate-core-monolith.md)) bằng `drf-spectacular`
  (`manage.py export_api_contracts`).

## API chat và context Work

Hợp đồng [AI Chat v1](ai-chat-v1.yaml) được xuất từ route/model thật trong
AI Service bằng `uv run python scripts/export_chat_contract.py`. Backend có
thể dùng fixture trong development/test hoặc adapter REST Work khi
`MOCK_TEST=false`; source contract không chứng minh runtime hai service.
Contract Work mở rộng additive endpoint context hiện có cho chín domain chat
trong phạm vi Project. Chưa có hợp đồng apply kế hoạch chat được Work triển
khai; không coi hai contract đọc/xác minh là nghiệm thu apply. Xem
[kết nối AI](../../docs/ai-service/service-integration.md).

## Đối chiếu baseline và ADR-006

[Baseline](../../docs/system/architecture-baseline.md) không tự thay URL/payload hoặc
ngưỡng chờ của API v1; [ADR-006](../../docs/system/adr/006-consolidate-core-monolith.md) hợp nhất
Identity, Classroom và Work vào `apps/core-service` nhưng giữ nguyên 100% đường dẫn công khai
(`/api/auth/*`, `/api/classroom/*`, `/api/work/*`), đường dẫn nội bộ và tên tệp hợp đồng.
Các thay đổi hợp đồng cần quy tắc tương thích và kiểm thử riêng; xem
[ADR-001](../../docs/system/adr/001-adopt-architecture-baseline.md).

- [`identity-service.yaml`](identity-service.yaml): OpenAPI miền Identity
  (bao gồm bộ quản trị `SYSTEM_ADMIN`, `DELETE /users/me`, `POST /users/me/email-change/{request,confirm}`,
  `POST /password-set`, `GET /users/search` và API nội bộ);
  các thao tác OAuth và Avatar R2 bật theo cờ cấu hình môi trường.
  Trách nhiệm, luồng và cách tích hợp: [Identity Service](../../docs/core-service/identity/README.md).
  Qua gateway hoặc `core-service`, Swagger UI nằm ở `/api/auth/docs/` và OpenAPI JSON ở `/api/auth/openapi/`
  (tương ứng `/api/classroom/openapi/`, `/api/work/openapi/`, và `/openapi/` tổng hợp).

### Xuất và xác thực schema hợp đồng Core (`identity`, `classroom`, `work`)

- Ba artifact chuẩn trong repository là [`identity-service.yaml`](identity-service.yaml), [`classroom-service.yaml`](classroom-service.yaml) và [`work-service.yaml`](work-service.yaml), được xuất từ mã nguồn thật trong `apps/core-service` qua lệnh `manage.py export_api_contracts`.
- Khi thay đổi endpoint/serializer thuộc Identity, Classroom hoặc Work, xuất lại từ source/URLconf thật; không sửa tay schema giả hoặc coi collection là kết quả nghiệm thu.
- Lệnh xuất từ source code và xác thực schema (đều ghi lại artifact trong thư mục đích; `--validate` không so sánh với tệp hiện có):

  ```bash
  # Xuất và xác thực schema của cả 3 hợp đồng trên máy local:
  cd apps/core-service
  uv run python manage.py export_api_contracts --validate

  # Hoặc xuất lại toàn bộ ra contracts/api/:
  uv run python manage.py export_api_contracts --output-dir ../../contracts/api

  # Hoặc chạy trong container core-service:
  docker compose exec core-service python manage.py export_api_contracts --validate
  ```

## Notification

- [Public API v1](notification-service-v1.yaml): danh sách/count, trạng thái đọc
  và tùy chọn email qua `/api/notifications/`.
- [Internal dependencies v1](notification-internal-v1.yaml): contacts Identity
  và resolve quyền/nội dung Work đơn/lô; chỉ backend dùng service token.
- [Tài liệu triển khai và nghiệm thu](../../docs/notification-service/README.md).
