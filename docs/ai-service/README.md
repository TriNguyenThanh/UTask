# AI Service

Tài liệu AI Service gồm bốn nội dung:

- [Kiến trúc](architecture.md): thành phần, trách nhiệm và nguyên tắc mở rộng.
- [Kết nối service](service-integration.md): giao tiếp với Identity, Work và Integration.
- [Vòng đời request](request-lifecycle.md): từ tiếp nhận đến trả kết quả.
- [Checkpoint](checkpoint.md): hiện trạng và việc bàn giao cho phiên làm việc tiếp theo.

Contract API công khai là [`ai-service-v1.yaml`](../../contracts/api/ai-service-v1.yaml).
Contract context Work là [`work-ai-context-v1.yaml`](../../contracts/api/work-ai-context-v1.yaml);
contract GitHub context là [`integration-service-v1.yaml`](../../contracts/api/integration-service-v1.yaml).
API chat riêng được xuất từ route và model thật tại
[`ai-chat-v1.yaml`](../../contracts/api/ai-chat-v1.yaml). Cách cấu hình và bộ
context mẫu xem [kết nối service](service-integration.md#context-cho-chat-mock);
thời hạn dữ liệu xem [vòng đời chat](request-lifecycle.md#lượt-chat-tạm-thời).

Tài liệu kiến trúc mô tả cấu trúc và hành vi thiết kế của service. Checkpoint là
nguồn duy nhất trong thư mục này ghi tình trạng triển khai và bằng chứng tại
một thời điểm cụ thể.

## Kế hoạch phát triển

- [Chatbot agent hỗ trợ dự án](plans/chatbot-agent.md): thiết kế mục tiêu cho
  chat tạm thời, hỏi lại khi thiếu thông tin và áp dụng kế hoạch sau khi người
  dùng duyệt. Đây là kế hoạch mở rộng, không thay thế bốn tài liệu chuẩn ở trên.
