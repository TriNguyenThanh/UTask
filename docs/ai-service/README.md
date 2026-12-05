# AI Service

Tài liệu AI Service gồm bốn nội dung:

- [Kiến trúc](architecture.md): thành phần, trách nhiệm và nguyên tắc mở rộng.
- [Kết nối service](service-integration.md): giao tiếp với Identity, Work và Integration.
- [Vòng đời lượt chat](request-lifecycle.md): từ tiếp nhận đến trả câu trả lời,
  câu hỏi làm rõ hoặc kế hoạch.
- [Checkpoint](checkpoint.md): hiện trạng và việc bàn giao cho phiên làm việc tiếp theo.

Contract API hiện hành là [`ai-chat-v1.yaml`](../../contracts/api/ai-chat-v1.yaml).
Contract context Work là [`work-ai-context-v1.yaml`](../../contracts/api/work-ai-context-v1.yaml);
API chat được xuất từ route/model tại `ai-chat-v1.yaml`. Tài liệu này không
tham chiếu contract request-analysis v1 đã loại khỏi luồng. Cách cấu hình và
adapter context chat xem [kết nối service](service-integration.md#context-cho-chat);
thời hạn lượt/kế hoạch xem [vòng đời chat](request-lifecycle.md#lưu-trữ-thời-hạn-và-migration).

Tài liệu kiến trúc mô tả cấu trúc và hành vi thiết kế của service. Checkpoint là
nguồn duy nhất trong thư mục này ghi tình trạng triển khai và bằng chứng tại
một thời điểm cụ thể.

## Kế hoạch phát triển

- [Chatbot agent hỗ trợ dự án](plans/chatbot-agent.md): phạm vi chat là cửa vào
  AI duy nhất. Lượt chạy trong API process, plan lưu cấu trúc trong PostgreSQL;
  không có queue/worker AI. Tài liệu phân biệt source với runtime chưa xác minh,
  giao diện Web chưa triển khai và Work apply chưa có. Giao diện mục tiêu hiện có tại
  [kế hoạch Web](../web/ai-chatbot-plan.md); hiện trạng tiếp tục theo bốn tài liệu
  chuẩn ở trên.
