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
