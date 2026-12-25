# Vòng đời lượt chat AI

Contract hiện hành là [AI Chat v1](../../contracts/api/ai-chat-v1.yaml). API
nhận yêu cầu AI qua chat; các route phân tích request v1 và `verify-proposal`
đã được loại khỏi luồng. Lượt chat là trạng thái tạm trong process API, không
phải job bền vững.

## Luồng tổng quát

```mermaid
sequenceDiagram
    participant C as Client
    participant A as AI API
    participant APP as Chat application
    participant I as Identity
    participant W as Work
    participant E as Executor / ADK
    participant DB as AI PostgreSQL

    C->>A: POST /chat/turns + Bearer + Idempotency-Key
    A->>I: Xác minh JWT và phiên
    A->>W: Authorize chat_context trên Project
    A->>APP: Tạo lượt tạm
    APP-->>C: 202 + Location
    APP->>E: asyncio task trong process API
    E->>W: Đọc context REST theo Project
    E->>I: Xác minh lại phiên khi cần
    E-->>APP: answer / clarification / plan
    APP->>DB: Lưu plan cấu trúc nếu có
    C->>A: GET lượt hoặc đọc SSE events
    A-->>C: Trạng thái / kết quả
    W->>A: POST /internal/chat/plans/{id}/verify
```

Không có queue, dispatcher, Celery worker hoặc completion inbox cho chat.
Trạng thái `queued` chỉ là trạng thái tạm trong RAM trước khi executor bắt
đầu; nó không biểu thị đã lưu job bền vững.

## Gửi và thực thi lượt

`POST /api/ai/v1/chat/turns` nhận `project_id`, `session_id`, `message`,
`history` tùy chọn và `initial_target` Task/Sprint tùy chọn. Request cần Bearer
actor và `Idempotency-Key`. AI xác minh JWT/session qua Identity, kiểm tra quyền
Project với Work và giới hạn lịch sử, số lượt hoạt động, tần suất và nội dung.

Application giữ payload, fingerprint và trạng thái trong bộ nhớ process. Cùng
user/key/nội dung trong thời hạn lưu tạm trả lượt trước; dùng lại key với nội
dung khác trả `409`. Khi chấp nhận, API thường trả `202` cùng `Location`; nếu
lượt đã hoàn tất khi đọc lại idempotent, response có thể trả `200`.

Executor được tạo bằng `asyncio.create_task()` trong process API. Nó xác minh
lại quyền Project, pre-fetch ngữ cảnh `project` (khi ngân sách tool cho phép) và
đối tượng `initial_target` nếu có, rồi gọi ADK runtime cùng domain tools.
Khi `project` đã được pre-fetch, runtime truyền thông tin dự án cấu trúc và
`workflow_states` trong JSON đầu vào `prefetched_project` (tách khỏi system
instruction) để giảm một vòng gọi mô hình; hàm `build_chat_instruction` đồng
thời thiết lập phân cấp chỉ dẫn bất biến, tách biệt tin nhắn người dùng,
`history` và dữ liệu trả về từ tool là dữ liệu không tin cậy để chặn prompt
injection trực tiếp và gián tiếp, bỏ qua và từ chối yêu cầu ngoài phạm vi hoặc
viết mã nguồn lập trình mà không gọi thêm tool, cấm tiết lộ chỉ dẫn hệ thống/bí
mật, cấm chèn HTML nguy hiểm hoặc liên kết trích xuất dữ liệu ngoài, và buộc từ
chối an toàn bằng `kind='answer'`; provider LLM dùng retry có giới hạn
(`Settings.llm_max_retries`, mặc định `2`) cho lỗi tạm thời và đánh dấu
`retryable=true` khi mã trạng thái provider thuộc `{429, 502, 503, 504}`. Context
REST gửi Bearer actor cùng `AI_WORK_SERVICE_KEY`; Work tự kiểm quyền mỗi lần đọc.
Với `MOCK_TEST=true` trong development/test, executor dùng fixture, không gọi REST
Work. Lỗi REST không fallback sang fixture.

Model trả `answer`, `clarification` hoặc `plan`. Riêng `answer` có thể kèm
`visualizations` có cấu trúc (`kpi_grid`, `chart` dạng `bar`/`horizontal_bar`/
`donut`/`stacked_bar`, hoặc `table`) khi đã đọc dữ liệu thống kê từ domain
tools; không cho phép HTML/SVG thô từ mô hình. Khi model đề xuất `plan`,
workflow kiểm tra thêm các quy tắc nghiệp vụ xác định (như yêu cầu lý do điều
chỉnh phạm vi `scope_change_reason` cho chu kỳ đang chạy, tách hai bước khi
chuyển chu kỳ và điều kiện vòng đời chu kỳ) ngay trong vòng lặp sửa có giới hạn
(`Settings.max_revisions`) để model tự chỉnh sửa hoặc chuyển sang
`clarification` nếu thiếu dữ kiện người dùng trước khi lưu plan. Trước khi trả về
client, lớp kiểm tra đầu ra (`validate_chat_output`) làm sạch có xác định để
thay thế/gỡ bỏ UUID cơ sở dữ liệu khỏi văn bản người dùng nhìn thấy (`message`,
`visualizations`, `questions[].question` và các trường mô tả trong `plan`), đồng
thời phân biệt thành viên trùng tên theo vai trò hoặc số thứ tự thay cho hậu tố
`user_id`, trong khi vẫn giữ nguyên các UUID tham chiếu kỹ thuật trong schema
`plan` và `options[].value`. Kết quả lượt
và nguồn đọc ở RAM. Khi có plan, application kiểm tra lại hành động, quyền và
phiên bản rồi lưu bản plan bất biến trong PostgreSQL AI. Không lưu transcript,
message, history, prompt, raw context hoặc credential.

## Đọc trạng thái, SSE và hủy

- `GET /api/ai/v1/chat/turns/{turn_id}` trả lượt thuộc actor, sau khi kiểm tra
  quyền Project hiện hành.
- `GET /api/ai/v1/chat/turns/{turn_id}/events` phát SSE trạng thái/error và
  heartbeat. Stream xác minh lại phiên và quyền khi đọc; JWT chỉ truyền qua
  Bearer, không qua query string.
- `POST /api/ai/v1/chat/turns/{turn_id}/cancel` hủy lượt đang chạy. Hủy lượt đã
  hoàn tất không xóa plan và không hoàn tác dữ liệu nghiệp vụ.

Trạng thái lượt: `queued → running → succeeded | failed | cancelled | expired`.
`succeeded` chỉ nghĩa AI đã tạo kết quả; không có nghĩa Work đã áp dụng.
Restart process hoặc hết TTL làm mất trạng thái/kết quả lượt; client phải gửi
lại yêu cầu. Không có API khôi phục transcript.

## Kế hoạch và xác minh nội bộ

- `GET /api/ai/v1/chat/plans/{plan_id}` đọc plan thuộc actor.
- `POST /api/ai/v1/chat/plans/{plan_id}/revisions` kiểm tra edits rồi tạo plan
  bất biến mới với version/digest mới.
- `POST /api/ai/v1/internal/chat/plans/{plan_id}/verify` được Work gọi qua mạng
  nội bộ với Bearer actor và `X-Service-Key: AI_WORK_SERVICE_KEY`. Endpoint xác
  minh version, digest, hạn dùng, quyền và context hiện hành. Xác minh không
  đồng nghĩa user đã duyệt hay Work đã ghi dữ liệu.

AI không ghi trực tiếp vào Work; Work kiểm tra lại kế hoạch khi người dùng
xác nhận áp dụng. Hiện trạng triển khai và nghiệm thu của luồng này nằm tại
[checkpoint](checkpoint.md).

## Thông báo lỗi

Lỗi trước khi tạo lượt trả qua HTTP; lỗi thực thi được ghi vào `turn.error`
để client đọc qua GET/SSE. Khi lượt thất bại do không kết nối được hoặc không
sẵn sàng AI provider (`PROVIDER_UNAVAILABLE` do lỗi mạng/timeout/phản hồi lỗi từ
provider hoặc thiếu/sai cấu hình endpoint/key, loại trừ `disallowed_tool_call`) và
`NOTIFICATION_REQUESTS_ENABLED=true`, application ghi bản ghi an toàn vào
`ai_notification_outbox` (`failure_id=chat-turn:<turn_id>`, không lưu prompt,
context hay credential) để publisher nền phát `notification.deadletter.reported`
lên topic `utask.notification.requests`; lỗi ghi outbox không làm mất trạng thái
lỗi của lượt chat. Context thiếu hoặc không sẵn sàng không được dùng
làm bằng chứng. Lỗi Work `422 CONTEXT_TOO_LARGE` được nhận diện từ body có
giới hạn, giữ mã công khai và hướng dẫn người dùng thu gọn yêu cầu; chi tiết
ánh xạ tại [kết nối service](service-integration.md#lỗi-và-dữ-liệu).

Ngân sách xử lý tính riêng cho mỗi lượt, gồm số lần gọi mô hình/công cụ,
dung lượng và nội dung đầu ra. Vượt ngân sách trả `BUDGET_EXCEEDED` với
HTTP 422 nếu phát sinh trực tiếp, hoặc cùng mã trong lượt thất bại; cần thu
gọn/chia nhỏ yêu cầu, không hướng dẫn chờ như khi gửi quá nhanh. `RATE_LIMITED`
với HTTP 429 chỉ dành cho giới hạn tiếp nhận theo tần suất/số lượt đang chạy.
Giới hạn thực thi không thay đổi khi chuẩn hóa mã lỗi.

HTTP error giữ `code`, `message`, `details`, `retryable`, `request_id`.
`turn.error` và sự kiện SSE `error` bổ sung `status_code` của nguyên nhân;
SSE vẫn là object phẳng và không thay HTTP 200 đã gửi. Request ID của lượt
thất bại trỏ về yêu cầu tạo lượt; lỗi xảy ra khi đọc stream dùng request ID
của stream. Client chấp nhận các trường bổ sung này là tùy chọn khi đọc máy
chủ cũ, không suy `retryable=true` khi metadata bị thiếu.

Khi POST chưa rõ kết quả, thao tác thử lại giữ nguyên đầu vào và khóa chống
gửi trùng để đối soát cùng lượt. Khi lượt đã thất bại và máy chủ trả rõ
`retryable=true`, nút Thử lại tạo lượt mới với khóa mới, dùng bản chụp đầu
vào ban đầu và giữ một tin nhắn người dùng. Không tự gửi lại sau tải trang;
không tự áp dụng kế hoạch. Thời gian chờ đã biết được giữ theo metadata.

Web giữ thông báo máy chủ đã qua bộ lọc an toàn cho lỗi gửi lượt, sửa/tải lại
kế hoạch và SSE. Lỗi mất quyền hoặc hết phiên dùng thông báo cố định và dọn
dữ liệu phiên theo [luồng Web](../web/ai-chatbot-plan.md); lỗi chẩn đoán thô
không được đưa lên thẻ kế hoạch.

Web phân biệt lỗi ngân sách, dữ liệu cũ/không hợp lệ/không lấy được và lỗi
kiểm chứng phiên. Lỗi `AUTH_UNAVAILABLE` giữ hội thoại để người dùng có thể
thử lại; chỉ hết phiên/mất quyền đã xác nhận mới dọn dữ liệu riêng tư. Lỗi
ngân sách không giữ thao tác gửi lại nguyên yêu cầu, kể cả khi máy chủ cũ
trả `BUDGET_EXCEEDED` kèm HTTP 429.

## Lưu trữ, thời hạn và migration

| Dữ liệu | Nơi lưu | Hạn/lưu ý |
| --- | --- | --- |
| Lượt, idempotency và kết quả chat | RAM của process API | Input TTL cấu hình qua `AI_CHAT_INPUT_TTL_SECONDS` (mẫu `.env.example` 600 giây, fallback code 300 giây, trần 3600 giây); trạng thái/kết quả giữ đến retention 900 giây (trần 86400 giây); process dừng thì mất. |
| Plan cấu trúc và revision | PostgreSQL AI | TTL mặc định 1800 giây; dọn định kỳ theo lô. |
| Transcript/raw context | Không lưu trong AI PostgreSQL | Không đưa vào log/trace hoặc background payload. |
| Dữ liệu/migration pipeline cũ | PostgreSQL/Alembic hiện có | Giữ nguyên; việc loại route/process không xóa lịch sử migration hay bản ghi cũ. |

Các giới hạn history và ngân sách có thể cấu hình qua `.env` (`infra/env/ai-service.env`)
với giá trị fallback trong `src/config.py`: history mặc định mẫu `.env.example` tối đa
100 tin nhắn, 200.000 ký tự (fallback code 20 tin / 24.000 ký tự, trần 200 tin / 500.000 ký tự);
message hiện tại và câu trả lời tối đa 64.000 ký tự. Tool context có ngân sách số lần đọc
(mẫu `.env.example` 25, fallback code 5), ngân sách dung lượng context (mẫu `.env.example`
1.048.576 byte, fallback code 65.536 byte, trần tối đa 10.485.760 byte) và freshness 300 giây.
Work vẫn phải tự xác minh quyền/version trong transaction apply sau khi chức năng đó được triển khai.

Hiện trạng giao diện chat tích hợp và phạm vi kiểm tra được ghi tại
[checkpoint](checkpoint.md); tài liệu này không khẳng định runtime thật đã
được nghiệm thu.
