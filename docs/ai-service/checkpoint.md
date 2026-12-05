# Checkpoint AI Service — 05/12/2026

## Phạm vi hiện hành

**Đã triển khai trong source:** AI chỉ cung cấp API chat, context Work có kiểm
quyền, ADK runtime và kho kế hoạch cấu trúc PostgreSQL. Chat luôn được khởi tạo;
không còn cờ bật chat hoặc cờ tắt xác thực service.

- Các route request-analysis, polling request và xác minh proposal cũ đã bị gỡ.
  Contract hiện hành là [AI Chat v1](../../contracts/api/ai-chat-v1.yaml).
- Worker Celery, dispatcher, completion inbox/listener và pipeline evaluation
  request cũ đã bị gỡ khỏi runtime, dependency, Compose và CI.
- Lượt chat chạy tạm trong process API; transcript và kết quả lượt không được
  lưu vào PostgreSQL. PostgreSQL chỉ giữ kế hoạch cấu trúc theo TTL.
- `MOCK_TEST=true` trong development/test chọn fixture; mock tắt chọn REST Work.
  Mọi lần gọi REST gửi Bearer actor và `AI_WORK_SERVICE_KEY`; không fallback
  sang fixture khi quyền hoặc REST lỗi.
- Context có chín domain Work trong một Project, giới hạn phân trang, byte,
  độ mới, số lần gọi và thời gian. Chat REST chưa có tool GitHub; GitHub minh
  họa chỉ xuất hiện trong mock khi bật cấu hình tương ứng.
- Core đã gỡ endpoint apply proposal cũ và adapter verify-proposal. **Work apply
  kế hoạch chat chưa triển khai**; verify plan không phải xác nhận áp dụng.
- Web đã gỡ nút/dialog và caller AI request cũ. **Chatbox trong `apps/web` chưa
  triển khai**; demo không phải bằng chứng luồng trình duyệt đã hoàn chỉnh.

## Dữ liệu và migration

Lịch sử Alembic `0001`–`0005` và dữ liệu đã có được giữ nguyên. Gỡ pipeline không
chạy DROP, xóa bản ghi hoặc thay lịch sử migration. Metadata ORM hiện hành chỉ
đại diện kho kế hoạch chat; không dùng bảng request cũ để lưu hội thoại.

## Kiểm tra và giới hạn bằng chứng

Kết quả kiểm tra local của lượt gỡ pipeline:

- AI: **381 passed**, có PostgreSQL test riêng; LLM và HTTP Identity/Work dùng
  test doubles, không phải nhà cung cấp/service thật.
- Core: **146 passed**; gồm hợp đồng context, quyền và bốn route apply/tra
  operation cũ trả 404.
- Compose/CI, Ruff, định dạng, tham chiếu YAML/JSON và liên kết file Markdown đạt.
- Web: typecheck và build đạt. Lượt test một worker có **1131 passed, 1 failed**:
  `CreateProject.test.tsx` không tìm thấy nút “Tạo dự án” trong ca thử lại.
  Bản HEAD đối chiếu cũng có lỗi ở nhóm tạo dự án và Teacher; chưa kết luận
  nguyên nhân của ca thất bại hiện hành. Không báo toàn bộ Web đã xanh.

Nguồn kiểm thử: [AI tests](../../apps/ai-service/tests/),
[Core contracts](../../apps/core-service/tests/contract/) và
[CreateProject test](../../apps/web/src/features/projects/CreateProject.test.tsx).
Postman CLI hiện có không hỗ trợ `status`, không có Postman MCP trong phiên;
chưa xác minh caller bên ngoài repository qua Context Graph Postman.

**Chưa xác minh:** luồng mạng AI↔Identity/Work, LLM và staging thật; chat Web và
Work apply kế hoạch. Không tự động triển khai container hoặc xóa volume.

## Việc tiếp theo

1. Nghiệm thu chat đọc dữ liệu Work qua HTTP với phiên Identity và LLM thật.
2. Chốt và triển khai contract Work áp dụng plan/version/digest nguyên tử,
   kiểm quyền/version và trả biên nhận chống gửi trùng.
3. Nối Web chat, xác nhận plan và cập nhật giao diện từ kết quả Work.

Nguồn chuẩn: [kiến trúc](architecture.md), [vòng đời chat](request-lifecycle.md),
[kết nối service](service-integration.md), [kế hoạch chatbot](plans/chatbot-agent.md).
