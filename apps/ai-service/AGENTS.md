# Quy tắc phát triển AI Service

## Tài liệu chuẩn

Đọc [README AI Service](../../docs/ai-service/README.md) để chọn tài liệu phù
hợp với task:

- Kiến trúc và ranh giới: `architecture.md`.
- Giao tiếp với Identity, Work và Integration: `service-integration.md`.
- API, worker, workflow và persistence theo vòng đời request:
  `request-lifecycle.md`.
- Hiện trạng và việc bàn giao: `checkpoint.md`.
- Contract API: `../../contracts/api/ai-service-v1.yaml` và các contract được
  README dẫn tới.

Đọc nguồn của service sở hữu khi thay đổi hoặc mô tả contract liên service.
Không suy ra runtime đã hoạt động chỉ từ thiết kế, cấu hình hay test fake.

## Phạm vi và trách nhiệm

- Source, test và cấu hình của service nằm trong `apps/ai-service/**`.
- Tài liệu service nằm trong `docs/ai-service/**`; architecture và service
  contract không được sao chép thành nguồn thứ hai trong file này.
- AI chỉ tạo proposal. Service sở hữu dữ liệu xác minh quyền/quy tắc nghiệp vụ
  và áp dụng thay đổi sau xác nhận của người dùng.
- Không đọc database service khác, tạo foreign key xuyên service hoặc cho agent
  gọi HTTP/Kafka/database tùy ý.
- Giữ hướng phụ thuộc: API/application → ADK workflow → agent → domain tools →
  context adapter. Context được lọc và kiểm tra trước khi đưa cho agent.
- Bounded workflow phải giới hạn model call, tool call, token và thời gian.
  Output dùng bởi backend phải qua schema validation; retry/revise có giới hạn.
- Dùng fake provider khi kiểm thử có thể chạy deterministic; kiểm tra cả đường
  thành công và nhánh lỗi/biên có ý nghĩa.

## Thay đổi và xác minh

- Trước khi tạo abstraction mới, tìm kiếm source để ưu tiên `reuse → extend →
  create`.
- Khi đổi hành vi, cập nhật contract, tài liệu và test trong phạm vi được phép.
- Sau mỗi thay đổi code trong `apps/ai-service/**`, cập nhật
  [TASKS.md](.agent/TASKS.md) trong cùng thay đổi: ghi việc hoàn thành, file,
  kiểm tra và việc còn lại. Chỉ sửa tài liệu không yêu cầu cập nhật task log.
- Không ghi secret, token, raw context hoặc raw provider response vào log hay
  response client. Message hướng người dùng phải rõ ràng, tự nhiên bằng tiếng Việt.

Các lệnh CI được chạy từ thư mục này:

```sh
uv sync --all-groups --locked
uv run ruff check .
uv run ruff format --check .
uv run pytest
docker build --tag utask/ai-service:local .
```
