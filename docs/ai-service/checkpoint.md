# Checkpoint AI Service — 06/12/2026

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
- Core đã triển khai trong source endpoint công khai Work apply kế hoạch chat
  (`POST /api/work/projects/{project_id}/chat-plans/apply/` và `GET .../receipt/`) tại
  [`ai_plans.py`](../../apps/core-service/apps/projects/services/ai_plans.py), adapter xác minh
  [`ai.py`](../../apps/core-service/infrastructure/ai.py) (`RemoteChatPlans`) và cập nhật
  [contract Work](../../contracts/api/work-service.yaml). Endpoint apply proposal v1 cũ vẫn đã gỡ.
- Web đã gỡ nút/dialog và caller AI request cũ. **Đã triển khai trong source**
  ngày 06/12/2026: UAssistant theo demo, nút mở/ẩn panel, history, phiên tạm,
  SSE/GET dự phòng, hủy lượt, sửa kế hoạch và nút **Áp dụng** nối tới Work (`Idempotency-Key`,
  khôi phục biên nhận qua `sessionStorage` khi tải lại/xung đột trùng và làm mới cache dự án). Source tại
  [host chat](../../apps/web/src/features/agent-chat/AgentChatWorkspace.tsx),
  [lớp phiên](../../apps/web/src/features/agent-chat/chatSession.ts),
  [thẻ kế hoạch](../../apps/web/src/features/agent-chat/ChatPlanCard.tsx) và
  [API client](../../apps/web/src/lib/api/chat/endpoints.ts); chi tiết ở
  [kế hoạch Web](../web/ai-chatbot-plan.md). Runtime thật với Identity/LLM xuyên container chưa xác minh.

## Dữ liệu và migration

Lịch sử Alembic `0001`–`0005` và dữ liệu đã có được giữ nguyên. Gỡ pipeline không
chạy DROP, xóa bản ghi hoặc thay lịch sử migration. Metadata ORM hiện hành chỉ
đại diện kho kế hoạch chat; không dùng bảng request cũ để lưu hội thoại.

## Kiểm tra và giới hạn bằng chứng

Snapshot kiểm tra local ngày 05/12/2026 của lượt gỡ pipeline; các số dưới đây
không phải kết quả kiểm tra chat Web ngày 06/12/2026:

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

**Chưa xác minh:** luồng mạng xuyên container AI↔Identity/Work với LLM thật và
staging thật; phần đơn vị/contract Work apply và thành phần Web chạy qua test adapter/MSW.
Không tự động triển khai staging/production hoặc xóa volume.

## Kiểm tra giao diện — 06/12/2026

- 140 kiểm thử liên quan đạt trong 11 file: client/auth, lớp giao tiếp chat,
  vòng đời hội thoại, lưu tạm, component và tích hợp layout dự án.
- Typecheck qua build TypeScript và bản build Web đạt; còn cảnh báo kích
  thước bundle lớn sẵn có. Không suy ra toàn bộ suite Web đã đạt từ nhóm test này.
- Chromium với phản hồi HTTP/SSE giả lập đã kiểm panel desktop 1440×900 và
  mobile 390×844, gợi ý/lựa chọn làm rõ không tự gửi, bản sửa đề xuất, tải lại trang và
  dọn dữ liệu khi hết phiên. Không có lời gọi ghi Work trong kịch bản đó.
- Chưa nghiệm thu xuyên container với Identity, Work và LLM thật; Work apply và
  nút Áp dụng trên Web hiện đã có trong source và test tích hợp cục bộ.

Nguồn kiểm thử: [session](../../apps/web/src/features/agent-chat/chatSession.test.ts),
[component](../../apps/web/src/features/agent-chat/AgentChatWorkspace.test.tsx)
và [layout](../../apps/web/src/features/projects/ProjectWorkspaceLayout.test.tsx).

## Việc tiếp theo

1. Nghiệm thu luồng E2E xuyên container thật giữa Web ↔ Identity ↔ AI Service ↔ Work (`POST /chat/turns` → Work context REST → `POST /chat-plans/apply/` → `verify`) với LLM thật.
2. Nghiệm thu staging trước khi phát hành và xóa ghi chú tạm sau khi kiểm thử đầy đủ.

Nguồn chuẩn: [kiến trúc](architecture.md), [vòng đời chat](request-lifecycle.md),
[kết nối service](service-integration.md), [kế hoạch chatbot](plans/chatbot-agent.md).
