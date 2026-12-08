# Kiến trúc AI Service

**Phạm vi hiện hành:** AI chỉ nhận yêu cầu qua API hội thoại. Source có lượt chat
tạm trong process API, domain tools có giới hạn và kho kế hoạch cấu trúc trong
PostgreSQL AI. Tích hợp runtime với Work, Identity, LLM và staging **Chưa xác
minh**. Giao diện chat trong `apps/web` và Work apply kế hoạch chat **Chưa triển
khai**.

## Luồng chat

```mermaid
flowchart LR
    C[Client] --> API[AI API · chat routes]
    API --> APP[Chat application]
    APP --> RAM[(Lượt tạm trong RAM)]
    APP --> EXEC[Chat executor]
    EXEC --> WF[ADK runtime / agent]
    WF --> TOOLS[Project-bound context tools]
    TOOLS --> ID[Identity · phiên]
    TOOLS --> WORK[Work · context và quyền]
    APP --> PLAN[(AI PostgreSQL · kế hoạch cấu trúc)]
    WORK -->|Xác minh plan nội bộ| API
    API --> C
```

Không có request-analysis v1, Celery worker, dispatcher hoặc completion listener
trong luồng AI hiện hành. Lượt chạy trong process API bằng
`asyncio.create_task`; trạng thái và kết quả lượt chỉ ở RAM đến TTL hoặc khi
process dừng. PostgreSQL AI giữ kế hoạch cấu trúc theo TTL và bảng outbox độc
lập (`ai_notification_outbox`) để phát cảnh báo `notification.deadletter.reported`
qua publisher nền trong API process khi lỗi kết nối/không sẵn sàng AI provider
(`PROVIDER_UNAVAILABLE`, mặc định tắt qua `NOTIFICATION_REQUESTS_ENABLED`). Chat
không lưu transcript, prompt hoặc payload hội thoại vào kho kế hoạch hoặc outbox.

## Thành phần

### API và application chat

API xác thực Bearer, kiểm tra payload, idempotency và quyền Project; cung cấp
gửi/đọc/hủy lượt, SSE, đọc/sửa kế hoạch và endpoint xác minh nội bộ. Application
giới hạn history, số lượt hoạt động, tần suất, TTL và quyền trên Project. Lượt
không phải job durable: restart hoặc hết TTL làm mất trạng thái tạm.

### Executor, workflow và Context Layer

Executor dựng context tools gắn actor và một Project. ADK agent trả một trong
ba dạng `answer`, `clarification` hoặc `plan`. Workflow giới hạn model/tool/
token/thời gian, kiểm tra bằng chứng context và validate kết quả trước khi
application giữ kết quả hoặc lưu plan.

Context Layer gọi các adapter REST nội bộ được giới hạn. Work kiểm tra
`chat_context` trên Project và tự xác minh quyền trong từng lần đọc; AI gửi
Bearer actor cùng `AI_WORK_SERVICE_KEY`. Identity xác minh chữ ký JWT và phiên.
Model không nhận URL, credential hoặc quyền gọi HTTP/Kafka/database tùy ý.

Khi `MOCK_TEST=true` trong development/test, adapter dùng fixture và không gọi
REST Work. Khi mock tắt, adapter dùng REST Work; lỗi REST không fallback sang
fixture. Chat REST không có công cụ GitHub. Integration vẫn là service duy nhất
gọi GitHub API.

### Lượt, kế hoạch và áp dụng

Trạng thái/kết quả lượt chat nằm trong RAM của process API. Kế hoạch chỉ lưu
các action có cấu trúc, owner, Project, version, digest, bản xem trước và hạn
dùng; không lưu tin nhắn, history, prompt, raw context hoặc credential. Sửa
plan tạo bản mới bất biến. Endpoint nội bộ của AI chỉ xác minh plan/version/
digest và dữ liệu nguồn; không duyệt hoặc áp dụng.

**Work apply kế hoạch chat chưa triển khai.** AI không ghi dữ liệu nghiệp vụ;
mọi thao tác ghi phải qua Work sau khi có contract apply, kiểm tra quyền/version
và biên nhận từ Work. Không giả định endpoint apply proposal cũ còn tồn tại.

## Dữ liệu và migration

AI PostgreSQL tiếp tục lưu kế hoạch chat (`ai_chat_plan`) và bảng outbox cảnh
báo vận hành (`ai_notification_outbox` ở migration `0006`). Lịch sử Alembic và
dữ liệu đã có của pipeline cũ được giữ nguyên; việc gỡ route/process không xóa
bảng, migration hoặc bản ghi cũ. Chat không dùng lại bảng request cũ để lưu hội
thoại và không lưu transcript vào outbox.

## Ranh giới trách nhiệm

- **Identity** xác thực user và phiên đăng nhập.
- **Work** sở hữu Project/Task/Sprint, context và quyền nghiệp vụ.
- **Integration** sở hữu kết nối GitHub và là service duy nhất gọi GitHub API.
- **AI** điều phối hội thoại, đọc context qua REST và lưu plan có cấu trúc; AI
  không sở hữu dữ liệu nghiệp vụ và không tự áp dụng thay đổi.
- **Người dùng** xem/làm rõ/duyệt đề xuất; Work phải xác minh và áp dụng sau khi
  endpoint apply được triển khai.

## Lịch sử quyết định

[ADR-002](../system/adr/002-ai-request-pipeline.md) ghi quyết định cũ về request
bền vững, dispatcher, Celery và completion inbox. Quyết định đó đã được thay
thế cho API phân tích AI; migration và dữ liệu cũ vẫn được giữ. Chat không dùng
Celery queue hoặc worker cho lượt hội thoại, chỉ giữ tác vụ nền nhẹ trong API
process cho dọn plan và outbox cảnh báo dead-letter.
