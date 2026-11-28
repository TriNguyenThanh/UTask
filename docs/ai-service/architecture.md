# Kiến trúc AI Service

## Mục tiêu

AI Service nhận ý định phân tích từ người dùng, lấy dữ liệu cần thiết qua API
nội bộ có kiểm tra quyền, dùng mô hình ngôn ngữ để tạo kết quả có cấu trúc và
trả kết quả dưới dạng đề xuất. Service không sở hữu dữ liệu nghiệp vụ và không
tự áp dụng thay đổi lên Project, Task, Sprint hoặc thành viên.

Các ý định phân tích gồm tạo backlog, phân rã task và phân tích rủi ro. Mỗi ý
định mới cần định nghĩa input, context được phép dùng và schema kết quả riêng.

## Thành phần

```mermaid
flowchart LR
    Client[Web / client] --> API[AI API]
    API --> APP[Application]
    APP --> DB[(AI PostgreSQL)]
    DISPATCH[Dispatcher] -->|claim delivery| DB
    DISPATCH --> REDIS[(Redis broker)]
    REDIS --> WORKER[Celery worker]
    WORKER --> APPW[Application / execution]
    APPW --> WF[ADK workflow]
    WF --> AGENT[LlmAgent]
    AGENT --> TOOLS[Domain context tools]
    TOOLS --> GATEWAY[Context Layer / internal API adapters]
    GATEWAY --> IDENTITY[Identity]
    GATEWAY --> WORK[Work]
    GATEWAY --> INTEGRATION[Integration]
    APPW --> INBOX[Completion inbox in AI PostgreSQL]
    INBOX --> API
    API --> Client
```

### AI API

API xác thực request, kiểm tra input, gọi application để lưu request và ý định
giao việc, đồng thời cung cấp endpoint đọc trạng thái. API không chạy workflow
hoặc gọi mô hình trong HTTP handler.

### Application

Application điều phối các use case: tiếp nhận request, kiểm tra quyền, lưu
request, quản lý trạng thái, thực thi workflow qua các port và bàn giao kết quả.
Application không phụ thuộc trực tiếp vào framework HTTP, SDK mô hình hay cách
lưu trữ cụ thể.

### Dispatcher và worker

Dispatcher lấy các delivery đến hạn từ AI PostgreSQL và gửi UUID request vào
Redis. Celery worker nhận UUID, gọi application để claim và xử lý request.
Dispatcher, worker, API và beat là các process của cùng AI Service; chúng dùng
chung code và persistence của service.

### Workflow và Context Layer

ADK workflow kiểm soát thứ tự bắt buộc: chạy agent, kiểm tra context cần thiết,
validate kết quả và revise/retry trong giới hạn. `LlmAgent` suy luận trong phạm
vi được cấp và chọn domain tool phù hợp. Tool chỉ biết interface context; adapter
chịu trách nhiệm gọi API nội bộ, lọc dữ liệu, kiểm tra schema, giới hạn kích
thước và timeout.

Model được gọi qua adapter tương thích OpenAI/LiteLLM. Workflow giới hạn số lần
gọi mô hình, gọi tool, token đầu ra và thời gian thực thi; kết quả dùng bởi
backend phải qua schema validation theo intent.

### Persistence và kết quả

AI PostgreSQL lưu request, payload, trạng thái, idempotency, ngân sách thực thi,
delivery, completion đang chờ tiếp nhận và dead-letter. Redis chỉ là broker
task, không phải nơi lưu trạng thái hoặc kết quả chuẩn.

Worker ghi completion vào inbox trong cùng transaction với PostgreSQL
`NOTIFY`. API listener dùng tín hiệu để đánh thức việc đọc inbox; inbox mới là
nguồn phục hồi nếu tín hiệu bị bỏ lỡ. API kiểm tra completion rồi cập nhật trạng
thái cuối. Client đọc kết quả qua API và kiểm tra quyền sở hữu request.

## Ranh giới trách nhiệm

- **Identity** xác thực user và phiên đăng nhập; AI xác minh JWT và trạng thái
  phiên qua API Identity.
- **Work** sở hữu Project, Task, Sprint, quyền truy cập và context nghiệp vụ.
- **Integration** sở hữu kết nối GitHub và là service duy nhất gọi GitHub API.
- **AI** sở hữu request, ngân sách, trạng thái xử lý và proposal; không đọc DB
  của service khác, không tạo foreign key xuyên service và không ghi dữ liệu
  nghiệp vụ.
- Service sở hữu dữ liệu xác minh quyền và quy tắc nghiệp vụ khi người dùng
  xác nhận proposal.

## Nguyên tắc mở rộng

Context đồng bộ cho một request được lấy qua internal REST API sau domain
tools. Kafka chỉ phù hợp cho thông báo bất đồng bộ hoặc projection có use case
và contract riêng; không dùng Kafka làm cơ chế hỏi–đáp để lấy quyền hoặc context.
Projection không thay thế kiểm tra quyền tại service sở hữu.

Hội thoại nhiều lượt có thể dùng lại application, workflow và Context Tool
Pool, với conversation thuộc user đã xác thực và được kiểm tra ownership. SSE
có thể truyền trạng thái và kết quả tới client; API đọc trạng thái vẫn là nguồn
bền vững. Agent chuyên biệt chỉ được thêm khi có trách nhiệm nghiệp vụ riêng,
và không làm thay đổi ranh giới quyền hay quyền ghi dữ liệu.

Các quy tắc này tuân theo [architecture baseline](../system/architecture-baseline.md),
[ADR-002](../system/adr/002-ai-request-pipeline.md) và
[quyền sở hữu dữ liệu](../system/data-ownership.md).
