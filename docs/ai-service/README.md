# AI Service

Tài liệu AI Service gồm bốn nội dung:

- [Kiến trúc](architecture.md): thành phần, trách nhiệm và nguyên tắc mở rộng.
- [Kết nối service](service-integration.md): giao tiếp với Identity, Work và Integration.
- [Vòng đời request](request-lifecycle.md): từ tiếp nhận đến trả kết quả.
- [Checkpoint](checkpoint.md): hiện trạng và việc bàn giao cho phiên làm việc tiếp theo.

Contract API công khai là [`ai-service-v1.yaml`](../../contracts/api/ai-service-v1.yaml).
Contract context Work là [`work-ai-context-v1.yaml`](../../contracts/api/work-ai-context-v1.yaml);
contract GitHub context là [`integration-service-v1.yaml`](../../contracts/api/integration-service-v1.yaml).

Tài liệu kiến trúc mô tả cấu trúc và hành vi thiết kế của service. Checkpoint là
nguồn duy nhất trong thư mục này ghi tình trạng triển khai và bằng chứng tại
một thời điểm cụ thể.
