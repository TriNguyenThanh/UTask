# Vòng đời một request AI

Contract request/response chuẩn là
[AI Service v1](../../contracts/api/ai-service-v1.yaml). Tài liệu này mô tả
đường đi xử lý từ API đến kết quả.

## Luồng tổng quát

```mermaid
sequenceDiagram
    participant C as Client
    participant A as AI API
    participant I as Identity / Work
    participant DB as AI PostgreSQL
    participant D as Dispatcher
    participant R as Redis
    participant W as Celery worker
    participant X as ADK workflow / context adapters

    C->>A: POST request + Bearer + Idempotency-Key
    A->>I: Xác minh JWT/session; Work authorize target
    A->>DB: Lưu request và delivery trong transaction
    A-->>C: 200 kết quả hoặc 202 + Location
    D->>DB: Claim delivery có lease
    D->>R: Gửi request_id
    R->>W: Celery task(request_id)
    W->>DB: Claim request, chuyển queued → running
    W->>I: Xác minh lại JWT/session/quyền
    W->>X: Chạy workflow, lấy context, gọi model
    X-->>W: Proposal đã validate hoặc lỗi
    W->>DB: Lưu completion và NOTIFY trong transaction
    DB-->>A: NOTIFY đánh thức listener
    A->>DB: Đọc inbox, cập nhật trạng thái cuối
    C->>A: GET trạng thái/kết quả
    A->>DB: Kiểm tra ownership và đọc kết quả
    A-->>C: Response hiện tại
```

## Các bước xử lý

1. **Tiếp nhận và xác thực.** API kiểm tra Bearer JWT RS256, session Identity,
   input theo intent và `Idempotency-Key`. Khi request có target, AI yêu cầu
   Work authorize `ai.analyze` trước khi enqueue.
2. **Ghi nhận bền vững.** Trong một transaction, AI lưu payload đã chuẩn hóa,
   fingerprint, user sở hữu, trạng thái `queued` và delivery cần gửi. Unique
   `(user_id, idempotency_key)` chống tạo request trùng: cùng key/cùng payload
   trả lại request trước; cùng key/khác payload trả conflict. Bearer được lưu
   trong database AI để worker xác minh lại; Redis chỉ nhận request UUID.
3. **Phản hồi POST.** API chờ tối đa 10 giây. Nếu request thành công trong
   thời gian này, API trả `200`; nếu còn xử lý, API trả `202` cùng `Location`
   để client polling. Lỗi xử lý được trả theo error contract.
4. **Giao job.** Dispatcher claim delivery bằng lease rồi gửi Celery task qua
   Redis. Lỗi broker được thử lại có giới hạn; delivery bền vững cho phép giao
   lại nếu worker chưa claim.
5. **Claim và xác minh lại.** Worker chuyển request `queued` sang `running`,
   đặt execution token/deadline, xác minh lại JWT/session với Identity và
   authorize target với Work. Request đã terminal hoặc task trùng không chạy
   workflow lần nữa.
6. **Lấy context và suy luận.** ADK workflow gọi `LlmAgent` với domain tools
   được phép. Context Layer lấy Work data hoặc, khi phù hợp, GitHub activity
   qua Integration. Workflow áp dụng budget model/tool/token và deadline,
   validate output theo schema intent, rồi revise/retry trong giới hạn.
7. **Bàn giao completion.** Worker ghi response hoặc lỗi vào bảng inbox
   `ai_completion`, kiểm tra execution token, xóa Bearer và phát PostgreSQL
   `NOTIFY` trong cùng transaction. Notification chỉ mang request ID; inbox
   là dữ liệu bền vững.
8. **Chốt trạng thái.** API listener đọc inbox, kiểm tra token/schema/intent,
   rồi cập nhật request thành `succeeded` hoặc `failed` và xóa completion trong
   cùng transaction. Nếu API tạm ngừng, listener đọc lại inbox sau khi kết nối
   lại; không cần chạy lại model.
9. **Trả kết quả.** Client gọi GET bằng access token. AI kiểm tra request thuộc
   user đó rồi trả trạng thái/kết quả. Proposal chỉ là dữ liệu gợi ý; Work kiểm
   tra quyền và business rule khi người dùng xác nhận áp dụng.

## Trạng thái và giới hạn

```text
queued → running → succeeded
                 ↘ failed
```

Budget, số request mới và số request đang hoạt động được giới hạn theo cấu
hình. Deadline không được đặt lại khi giao lại task; completion có execution
token cũ không được phép ghi đè kết quả mới. Request terminal được dọn theo
retention policy trong AI database.

Các bảng request, delivery, dead-letter và completion thuộc persistence của AI.
Schema chi tiết được định nghĩa trong Alembic migrations dưới
[`apps/ai-service/migrations/versions`](../../apps/ai-service/migrations/versions/).

## Lượt chat tạm thời

Contract chat riêng là [AI Chat v1](../../contracts/api/ai-chat-v1.yaml).
`POST /api/ai/v1/chat/turns` nhận `project_id`, `session_id`, `message`,
`history` tùy chọn và `initial_target` Task/Sprint tùy chọn; yêu cầu Bearer
và `Idempotency-Key`. History chỉ nhận role `user`/`assistant` dưới dạng dữ
liệu không tin cậy, không cấp quyền hoặc xác nhận thao tác.

1. API xác thực phiên; application kiểm tra quyền Project, giới hạn history,
   một lượt đang chạy mỗi session, tần suất và số lượt đang chạy theo user.
2. Application giữ đầu vào trong task tạm ở process API, trả `202` cùng
   `Location`. Cùng user/key/nội dung trả lượt cũ; khác nội dung trả `409`.
   Dấu vân tay dùng HMAC với khóa ngẫu nhiên trong process, không giữ raw
   message trong metadata. Cơ chế chống trùng này chỉ tồn tại trong thời hạn
   bộ nhớ của process, không phải biên nhận thực thi Work.
3. Executor kiểm tra đối tượng ban đầu trong cùng Project, chạy ADK với các
   domain tools. Model phải đọc Project và dữ kiện liên quan trước khi lập
   kế hoạch; ID/quyền/phiên bản không lấy từ history. Thiếu thông tin nghiệp
   vụ tối thiểu thì trả câu hỏi làm rõ; lỗi lấy dữ liệu không biến thành kết
   luận không có dữ liệu.
4. Kết quả là `answer`, `clarification` hoặc `plan`. Với plan, application
   xác minh quyền/phiên bản, trạng thái mặc định, thành viên, phụ thuộc và quy
   tắc Task/Sprint; dựng bản trước/sau rồi lưu kế hoạch bất biến. Không lưu
   message, history hoặc câu trả lời hội thoại vào PostgreSQL/Celery.
5. `GET /chat/turns/{id}` đọc trạng thái/kết quả tạm, kiểm tra owner và quyền
   Project hiện hành. `/events` gửi SSE `status`/`error` và heartbeat; dùng
   fetch với Bearer, không truyền JWT trong query. Stream kiểm tra lại phiên
   và quyền ở mỗi nhịp; không có kho sự kiện transcript để replay.
6. `POST /chat/turns/{id}/cancel` dừng lượt đang chạy, chặn tạo kế hoạch tiếp
   theo và xóa kết quả tạm. Chủ lượt được dừng xử lý ngay cả khi vừa mất quyền
   Project, nhưng không nhận context/kết quả được bảo vệ. Hủy lượt đã hoàn
   tất không hoàn tác kế hoạch hoặc dữ liệu nghiệp vụ.
7. Session ADK được xóa trong `finally`, kể cả lỗi/hủy/timeout. Transcript
   không được ghi log/trace: runtime tắt ghi nội dung telemetry, từ chối cấu
   hình quản trị ép ghi nội dung và lọc log SDK/provider trong task chat.
   Các process API/worker/dispatcher chỉ ghi log JSON metadata theo allowlist
   (gắn `request_id`, mã lỗi, lý do nghiệp vụ/schema ở mức cấu trúc và vị trí
   frame khi gặp lỗi nội bộ, không ghi nội dung tin nhắn, context, dữ liệu
   trả về hay credential); độ chi tiết log điều chỉnh qua `AI_LOG_LEVEL`.
   Trạng thái/kết quả phản hồi chỉ giữ RAM đến TTL; cleanup xóa lượt và kế
   hoạch quá hạn theo lô tối đa 500.

Trạng thái lượt: `queued → running → succeeded | failed | cancelled | expired`;
hủy trước khi task bắt đầu cũng chuyển `queued → cancelled`. `succeeded`
chỉ nghĩa là AI đã trả kết quả; không có nghĩa Work đã áp dụng.

Các giá trị ổn định dưới đây nằm trong
[`Settings` tại `src/config.py`](../../apps/ai-service/src/config.py), không
cần khai báo lại trong `.env` hoặc mapping Compose.

| Cấu hình | Mặc định | Ý nghĩa |
| --- | --- | --- |
| `chat_input_ttl_seconds` | 300 giây | Thời gian thực thi tối đa giữ đầu vào tạm; bị giới hạn tiếp bởi deadline workflow. |
| `chat_turn_retention_seconds` | 900 giây | Thời hạn lượt/kết quả tạm trong RAM kể từ tiếp nhận. |
| `chat_plan_ttl_seconds` | 1800 giây | Hạn dùng kế hoạch có cấu trúc. |
| `chat_max_history_messages` | 20 | Số tin lịch sử nhận; schema giới hạn tuyệt đối 40. |
| `chat_max_history_characters` | 24000 | Tổng ký tự history; message hiện tại giới hạn riêng 16000. |
| `chat_validation_max_context_calls` | 30 | Ngân sách đọc lại khi kiểm tra một kế hoạch. |

Workflow dùng chung giới hạn model/tool/token/thời gian của AI. Bước kiểm tra
kế hoạch có deadline `http_timeout_seconds`, tổng byte theo
`max_context_bytes` và tối đa 100 action. Các bước cùng sửa một đối tượng
phải khai báo phụ thuộc; bản xem trước mô phỏng tuần tự thay đổi. Work vẫn
phải kiểm tra lại và thực thi theo phiên bản trong transaction của mình.

`GET /chat/plans/{id}` đọc kế hoạch thuộc user; `POST .../{id}/revisions`
kiểm tra lại actions rồi tạo ID/version/digest mới. Không sửa bản đã lưu.
API verify nội bộ kiểm tra đúng version/digest, hạn dùng, quyền và các phiên
bản nguồn; thay đổi dữ liệu trả lỗi cần tạo lại kế hoạch. Verify không phải
hành động duyệt hoặc apply; câu trả lời làm rõ cũng không kích hoạt ghi dữ liệu.

Nhánh mock yêu cầu **một process API**: RAM không chia sẻ giữa các worker hay
replica. Restart, đóng process hoặc TTL làm mất lượt; API trả
`CHAT_TURN_NOT_FOUND` và yêu cầu gửi lại, không phục hồi transcript từ kế
hoạch. Client mới có thể đọc kế hoạch có cấu trúc theo ID nếu còn quyền và
chưa hết hạn. Web có thể giữ tạm hội thoại trong `sessionStorage` theo tab (khóa
theo tài khoản và Project) để khôi phục khi reload, và tự xóa khi đóng tab, đăng
xuất hoặc đổi Project theo plan; frontend chưa được thay đổi ở phạm vi này.
