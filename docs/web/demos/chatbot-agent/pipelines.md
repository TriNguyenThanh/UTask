# Tổng hợp Pipeline Chatbot Agent (Frontend · AI Service · Core Work · Notification)

Tài liệu này tổng hợp đầy đủ các pipeline đã phân tích và thiết kế trong quá trình xây dựng bản demo tại `docs/web/demos/chatbot-agent/`. Tài liệu chuẩn của hệ thống tiếp tục nằm tại:

- Backend AI & vòng đời chat: [`docs/ai-service/request-lifecycle.md`](../../../../docs/ai-service/request-lifecycle.md#lượt-chat-tạm-thời) · [`docs/ai-service/plans/chatbot-agent.md`](../../../../docs/ai-service/plans/chatbot-agent.md)
- Frontend Web: [`docs/web/ai-chatbot-plan.md`](../../../../docs/web/ai-chatbot-plan.md)
- Hợp đồng API AI Chat: [`contracts/api/ai-chat-v1.yaml`](../../../../contracts/api/ai-chat-v1.yaml)

---

## Hiện trạng triển khai tổng quan

Bảng dưới mô tả mã nguồn và hợp đồng đã đối chiếu; hoạt động trên môi trường
thực **Chưa xác minh** trong lần kiểm tra trước commit này.

| Thành phần | Trạng thái | Ghi chú |
| --- | --- | --- |
| API & Runtime Chat (`apps/ai-service`) | **Đã triển khai trong mã nguồn** | Chat routes luôn được khởi tạo; demo dùng `MOCK_TEST=true` trong development/test và dữ liệu [`chat.json`](../../../../apps/ai-service/src/infrastructure/fixtures/chat.json). REST Work yêu cầu service key và Bearer; runtime thật chưa xác minh. |
| Xác thực Identity (`JWT RS256` + `session-status`) | **Đã triển khai** | Kiểm tra qua `core-service` ngay cả khi bật mock context |
| Tạo, sửa (`revisions`) & `verify` kế hoạch (`ai_chat_plan`) | **Đã triển khai (mock)** | Lưu trong PostgreSQL AI (`TTL 1800s`) |
| Giao diện Chat trên `apps/web` | **Chưa triển khai** | Hiện có bản demo độc lập tại [`index.html`](index.html) |
| Adapter Context thật & Work Apply cho Chat Plan | **Một phần** | AI có adapter REST Work trong source, nhưng runtime chưa xác minh; Work apply kế hoạch chat chưa triển khai. Work có apply proposal v1 riêng, không phải apply chat plan. |

---

## Pipeline 1: Frontend tương tác với Chat Agent (từ lúc mở trang đến tắt/tràn context)

```mermaid
flowchart TD
    A[Mở trang Project / Task / Sprint] --> B[Hiện Floating Button góc dưới bên phải]
    B -->|Ấn mở| C[Mở Panel bên phải + Tạo/Khôi phục sessionStorage theo tab]
    C -->|Ẩn panel| B
    C -->|Gõ tin nhắn| D{Kiểm tra history & lượt chạy}
    D -->|Vượt 20 tin hoặc 24.000 ký tự| E[Cắt tin cũ ở đầu hoặc mở Phiên mới]
    E --> F
    D -->|Hợp lệ| F[POST /api/ai/v1/chat/turns]
    F -->|202 Accepted + turn_id| G[GET /api/ai/v1/chat/turns/{id}/events SSE]
    G -->|Bấm Hủy| H[POST /api/ai/v1/chat/turns/{id}/cancel]
    G -->|Rớt stream| I[Fallback GET /api/ai/v1/chat/turns/{id}]
    G -->|succeeded| J{result.kind}
    J -->|answer| K[Hiện câu trả lời + sources]
    J -->|clarification| L[Hiện nút chọn options -> Gửi lượt tiếp]
    J -->|plan| M[Hiện bảng Trước/Sau + POST /revisions hoặc Duyệt]
    C -->|F5 cùng tab/user/Project| C
    C -->|Đóng tab / Đăng xuất / Đổi Project| Z[Xóa sạch state & sessionStorage]
```

### Bảng Endpoint từ Frontend (qua Nginx `http://localhost:8080`)

| Bước | Method & URL | Header bắt buộc | Phản hồi / Hành vi |
| --- | --- | --- | --- |
| 0. Đăng nhập & Phiên (Demo Hướng A) | `POST /api/auth/login` · `GET /api/auth/csrf` · `POST /api/auth/refresh` · `GET /api/auth/users/me` · `GET /api/auth/sessions` · `DELETE /api/auth/sessions/{id}` | Theo từng endpoint xác thực | Màn hình đăng nhập giống `apps/web`; F5 thử `/refresh` trước, fallback `sessionStorage` (Phương án 1); Đăng xuất yêu cầu thu hồi session hiện tại |
| 1. Mở trang / Mở panel | *(Không gọi API chat)* | — | Đọc/ghi `sessionStorage` theo tab (`user_id` + `project_id`); gắn `initial_target` nếu đang ở Task/Sprint |
| 2. Gửi lượt chat | `POST /api/ai/v1/chat/turns` | `Authorization: Bearer`, `Idempotency-Key` | Trả `202` + `turn_id` + `Location` (hoặc `200` nếu idempotent đã xong) |
| 3. Nghe tiến độ (SSE) | `GET /api/ai/v1/chat/turns/{turn_id}/events` | `Authorization: Bearer` | Dùng `fetch` streaming (không dùng `EventSource`); có thể gửi `Accept: text/event-stream`; nhận `event: status`, `: heartbeat`, `event: error` |
| 4. Đọc lại trạng thái / Fallback | `GET /api/ai/v1/chat/turns/{turn_id}` | `Authorization: Bearer` | Lấy trạng thái tạm trong RAM (TTL 15 phút; quá hạn trả `404 CHAT_TURN_NOT_FOUND`) |
| 5. Hủy lượt đang chạy | `POST /api/ai/v1/chat/turns/{turn_id}/cancel` | `Authorization: Bearer` | Dừng tác vụ ADK, chuyển `cancelled`, xóa kết quả tạm |
| 6. Đọc lại kế hoạch | `GET /api/ai/v1/chat/plans/{plan_id}` | `Authorization: Bearer` | Tải lại bản kế hoạch xem trước (TTL 30 phút) |
| 7. Sửa / bỏ bớt mục trong Plan | `POST /api/ai/v1/chat/plans/{plan_id}/revisions` | `Authorization: Bearer` | Trả `201` tạo bản mới (`plan_id`, `version + 1`, `digest` mới) |

### Bảng xử lý các trường hợp biên phía Frontend

| Tình huống | Xử lý |
| --- | --- |
| **Ẩn panel** (nút Ẩn / `Esc`) | Thu về floating button ở góc dưới bên phải; **không** gọi `/cancel`, **không** xóa `history`. |
| **F5 (tải lại trang)** | Nếu cùng tab, tài khoản và Project → khôi phục từ `sessionStorage`, tự nối lại SSE nếu `active_turn_id` chưa terminal hoặc tải lại `plan_id`. |
| **Đóng tab / Đăng xuất / Đổi Project** | Xóa sạch state RAM và `sessionStorage` của phiên cũ. |
| **Tràn `history`** | Web tự cắt tin cũ ở đầu để giữ `<= 20` tin và `<= 24.000` ký tự (tránh `422 INVALID_INPUT`). |
| **Vượt tần suất** | Khi nhận `429 RATE_LIMITED` (5 req/phút hoặc > 2 lượt active/user), khóa nút gửi theo `details.retry_after_seconds`. |
| **Vượt ngân sách lượt AI** | SSE/GET trả lượt `failed` với mã lỗi công khai `RATE_LIMITED`, hoặc `expired` với `CHAT_INPUT_EXPIRED` khi hết thời gian → hiển thị hướng dẫn chia nhỏ yêu cầu hoặc gửi lại. |

---

## Pipeline 2: Bên trong `ai-service` (Pha 1 — Tiếp nhận, ADK Agent & Tạo Plan)

```mermaid
sequenceDiagram
    participant W as User / Web UI (qua Nginx)
    participant A as AI Chat API (FastAPI + RAM)
    participant I as Core · Identity
    participant G as ADK LlmAgent + 10 Tools
    participant C as Work / Integration (Mock chat.json)
    participant DB as AI PostgreSQL (ai_chat_plan)

    W->>A: 1. POST /api/ai/v1/chat/turns
    A->>I: 2. Check JWT RS256 + POST /internal/auth/session-status
    I-->>A: 3. 200 Principal hợp lệ
    A-->>W: 4. 202 Accepted + Location
    W->>A: 5. GET /api/ai/v1/chat/turns/{id}/events (SSE)
    A->>G: 6. Khởi tạo InMemorySessionService + RunConfig
    G->>C: 7. Gọi domain tools (tối đa 5 calls, 64KB, <=300s)
    C-->>G: 8. Trả ContextDocument (kèm version, as_of)
    G-->>A: 9. validate_chat_context + validate_chat_output (retry <= 1)
    Note over G,A: Xóa session ADK trong finally, tắt log/telemetry nội dung
    alt kind == "plan"
        A->>DB: 10. ChatPlanService.create -> Lưu ai_chat_plan + SHA256 digest (TTL 30p)
        A-->>W: 11A. SSE event: status (succeeded + plan)
    else kind == "answer" | "clarification"
        A-->>W: 11B. SSE event: status (succeeded + sources / options)
    end
```

### Ngân sách & Chốt chặn bảo vệ trong `ai-service`

- **Ngân sách xử lý ([`config.py`](../../../../apps/ai-service/src/config.py)):** tối đa `4` lần gọi model, `5` lần gọi tool, `4.000` output tokens, `64 KB` tổng context, `3s` timeout mỗi tool call, `300s` deadline toàn lượt, `1` lần tự sửa output (`max_revisions`).
- **Chống bịa dữ liệu & chống leo thang quyền ([`workflow/chat.py`](../../../../apps/ai-service/src/workflow/chat.py)):**
  - `history` bị đóng gói là dữ liệu JSON không tin cậy, không chuyển thành `system`/`model` turn.
  - Bắt buộc đọc `get_project_context` và `get_action_permissions` trong lượt hiện tại; mọi ID/version/trạng thái/thành viên phải khớp dữ liệu vừa đọc trong `pool.documents`.
  - Thiếu trường nghiệp vụ bắt buộc (vd `title`, `name`, `content_html`, `unfinished_tasks`) ở lần cuối tự chuyển sang `missing_business_clarification` (hỏi lại, không tự điền).
- **Quyền riêng tư:** [`chat_observability.py`](../../../../apps/ai-service/src/infrastructure/chat_observability.py) chặn log từ `google.adk`, `google.genai`, `litellm`, `openai`, `httpx`; `TelemetryConfig` đặt `ContentCapturingMode.NO_CONTENT`; tin nhắn không bao giờ ghi vào PostgreSQL hay Celery.

---

## Pipeline 3: Duyệt (Approve), Xác minh & Áp dụng sang Work + Kafka (Pha 2)

> **Lưu ý:** Bước `POST /api/ai/v1/internal/chat/plans/{plan_id}/verify` đã triển khai ở `ai-service` (trên context mock); phần Web Approve UI và Work Chat Plan Apply hiện là **Thiết kế mục tiêu / Chưa triển khai**.

```mermaid
sequenceDiagram
    participant W as User / Web UI (qua Nginx)
    participant WK as Core · Work (core_db)
    participant ID as Identity & Classroom
    participant AI as AI Chat API (ai_chat_plan)
    participant K as Kafka & Notification

    W->>WK: 1. POST Duyệt { plan_id, version, digest } + Idempotency-Key
    WK->>ID: 2. Kiểm tra user, vai trò & thành viên nhóm (in-process Core)
    ID-->>WK: 3. Hợp lệ (LEADER / MEMBER)
    WK->>AI: 4. POST /api/ai/v1/internal/chat/plans/{plan_id}/verify (Bearer + X-Service-Key)
    AI-->>WK: 5. 200 PublicChatPlan (actions bất biến đã niêm phong)
    Note over WK: 6. transaction.atomic(): check source_versions, ghi Task/Sprint/Comment, lưu Receipt
    WK-->>K: 7. Outbox Event (Async, sau commit)
    WK-->>W: 8. 200/201 Kết quả thật + Receipt
    Note over K: 9. Notification gửi thông báo giao việc / nhắc tên
```

### Nguyên tắc chống sửa payload khi Approve
1. Client **không** gửi mảng `actions` để Work thực thi khi bấm Duyệt — chỉ gửi `{ plan_id, version, digest }`.
2. Mọi chỉnh sửa của người dùng trước khi duyệt phải đi qua `POST /api/ai/v1/chat/plans/{plan_id}/revisions` để sinh `plan_id`, `version + 1` và `digest` SHA-256 mới.
3. Endpoint `/api/ai/v1/internal/chat/plans/{plan_id}/verify` bị Nginx chặn hoàn toàn từ bên ngoài ([`nginx.conf`](../../../../infra/nginx/nginx.conf#L152-L157)), chỉ Work gọi nội bộ kèm `X-Service-Key` để nhận nguyên bản `PublicChatPlan` từ AI.
4. Work đối chiếu lại quyền và `source_versions` trong cùng transaction trước khi ghi vào `core_db` và lưu `IdempotencyRecord` chống bấm trùng.

---

## Pipeline 4: Chạy Demo độc lập tại `docs/web/demos/chatbot-agent` (Hướng A)

1. Khởi động stack Docker Compose kèm profile `ai-service` (`postgres`, `redis`, `nginx`, `core-service`, `ai-service` với `MOCK_TEST=true` và biến `AI_MODEL` / `AI_LLM_API_BASE` / `AI_LLM_API_KEY`). Chat routes luôn được khởi tạo; mock chỉ dành cho development/test.
2. Đảm bảo `user_id` tài khoản đăng nhập có trong `members` của [`chat.json`](../../../../apps/ai-service/src/infrastructure/fixtures/chat.json).
3. Chạy HTTP server cho thư mục demo (không mở bằng `file://` để tránh lỗi CORS):
   ```bash
   uv run --no-project --python 3.12 python -m http.server 5500 --directory docs/web/demos/chatbot-agent
   ```
4. Mở `http://localhost:5500`, đăng nhập hoặc dán Bearer token, rồi thử toàn bộ luồng từ nút nổi góc dưới bên phải.
