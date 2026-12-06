# Kế hoạch sửa các lỗi xử lý trạng thái context và thông báo lỗi (06/12/2026)

> **Trạng thái tài liệu:** Kế hoạch triển khai (`Thiết kế mục tiêu`, chưa thực thi các đợt bên dưới).  
> **Mục đích:** Giúp session mới triển khai trực tiếp mà không phải rà lại toàn bộ codebase.

---

## 1. Bối cảnh và phần đã hoàn tất trước kế hoạch này

Trong lượt xử lý trước (`06/12/2026`), đã sửa xong 2 lỗi gây ra sự cố `chat_turn_failed` (`502 PROVIDER_UNAVAILABLE / CONTEXT_STALE`) khi chọn người được phân công từ gợi ý clarification (`Chọn "Nam" ...`):

1. **Đã triển khai:** [`ChatPlanService._validate_bounded`](../../../apps/ai-service/src/application/chat_plans.py#L319-L338) đã chấp nhận `doc.status in {"available", "partial"}` khi `as_of` còn hạn, đồng thời chặn `has_more is True` cho các domain đơn lẻ ngoài `sprints`; giữ từ chối `CONTEXT_STALE` với `"stale"`, `"unavailable"`, `"missing"`. Test hồi quy tại [`test_chat_plans.py`](../../../apps/ai-service/tests/test_chat_plans.py#L532-L574).
2. **Đã triển khai:** [`friendlyTurnError`](../../../apps/web/src/features/agent-chat/chatSession.ts#L137-L166) và [`ChatSession.accept`](../../../apps/web/src/features/agent-chat/chatSession.ts#L494-L501) đã ưu tiên hiển thị `turn.error.message` tiếng Việt sạch từ backend khi `turn.status === "failed"`. Test hồi quy tại [`chatSession.test.ts`](../../../apps/web/src/features/agent-chat/chatSession.test.ts#L772-L808).

**Không lặp lại 2 sửa đổi trên** khi thực hiện kế hoạch này.

---

## 2. Quyết định mở cần chốt trước khi chạy

1. **Xử lý `public_error` trong [`errors.py`](../../../apps/ai-service/src/errors.py#L37-L56) (Đợt 2.3):**
   - **Phương án A (Khuyên dùng — tương thích an toàn):** Giữ `mapping` hiện tại của `public_error` (vì [`test_identity_session_auth.py`](../../../apps/ai-service/tests/test_identity_session_auth.py#L350-L351) và [`test_ai_chat_plan_adapter.py`](../../../apps/core-service/tests/unit/common/test_ai_chat_plan_adapter.py#L121-L123) đang kiểm tra `error_code` công khai kèm `details.reason`), và giải quyết trải nghiệm người dùng bằng cách cho Web hiển thị đầy đủ `error.message` ở Đợt 1.
   - **Phương án B (Tách mã công khai triệt để):** Tách `CONTEXT_STALE` (và/hoặc `CONTEXT_UNAVAILABLE`) ra khỏi `PROVIDER_UNAVAILABLE` trong `public_error`; khi đó cần kiểm tra và cập nhật đồng thời [`RemoteChatPlans._raise_http_error`](../../../apps/core-service/infrastructure/ai.py#L385-L394), `contracts/` nếu đổi mã/HTTP status, và bộ test cả `ai-service` lẫn `core-service`.
2. **Phạm vi thực hiện:** Mặc định triển khai **Đợt 1 + Đợt 2** (luồng AI Chat và HTTP/tool context); bổ sung **Đợt 3** (`has_more` cho `team > 100`) và **Đợt 4** (toast lỗi Notification/Settings) nếu xác nhận cần làm trong cùng đợt.

---

## 3. Phân tích ảnh hưởng (GitNexus & tra cứu caller)

Các kiểm tra trước sửa đã thực hiện trên nhánh `feat/ai-service`:

- `watchChatTurn` ([`endpoints.ts`](../../../apps/web/src/lib/api/chat/endpoints.ts#L131)): `CRITICAL` (`impactedCount: 336`, `processes_affected: 173`).
- `InternalContextAdapter` ([`context_http.py`](../../../apps/ai-service/src/infrastructure/context_http.py#L32)): `CRITICAL` (`impactedCount: 380`).
- `ChatContextToolPool` ([`chat_tools.py`](../../../apps/ai-service/src/context/chat_tools.py#L21)): `MEDIUM` (`impactedCount: 58`).
- `ChatPlanCard` ([`ChatPlanCard.tsx`](../../../apps/web/src/features/agent-chat/ChatPlanCard.tsx#L141)): `LOW` (`impactedCount: 3`).
- `public_error` ([`errors.py`](../../../apps/ai-service/src/errors.py#L37)) và `team_context` ([`ai_context.py`](../../../apps/core-service/apps/projects/queries/ai_context.py#L134)): GitNexus CLI trả `UNKNOWN`, đã xác minh caller trực tiếp:
  - `public_error` chỉ được gọi ở [`api/exception_handlers.py`](../../../apps/ai-service/src/api/exception_handlers.py#L21-L50) và [`application/chat.py`](../../../apps/ai-service/src/application/chat.py#L220).
  - `team_context` / `TeamContextSerializer` / `TeamData` liên kết giữa [`queries/ai_context.py`](../../../apps/core-service/apps/projects/queries/ai_context.py#L134), [`serializers/ai_context.py`](../../../apps/core-service/apps/projects/serializers/ai_context.py#L208) và [`models/chat_context_data.py`](../../../apps/ai-service/src/models/chat_context_data.py#L81).

*(Trước khi chỉnh sửa thực tế bất kỳ symbol nào khác ở session mới, vẫn cần chạy `node .gitnexus/run.cjs impact ...` theo quy tắc dự án.)*

---

## 4. Chi tiết các đợt triển khai

### Đợt 1 — Web Agent Chat: giữ thông báo lỗi server an toàn cho toàn bộ session & thẻ kế hoạch

#### 1.1 Dùng chung bộ lọc message an toàn và sửa `friendlyError`
- **File:** [`apps/web/src/features/agent-chat/chatSession.ts`](../../../apps/web/src/features/agent-chat/chatSession.ts#L72-L166)
- **Vấn đề hiện tại:**
  - [`friendlyError`](../../../apps/web/src/features/agent-chat/chatSession.ts#L72-L92) chỉ nhánh theo `error.status`:
    - `error.status === 409` trả cứng `"Đề xuất đã thay đổi. Hãy tải lại trước khi chỉnh sửa."` -> sai hoàn toàn khi `createChatTurn` trả `409 CHAT_TURN_ACTIVE`, `CHAT_SESSION_CONFLICT`, `IDEMPOTENCY_CONFLICT` ([`chat.py`](../../../apps/ai-service/src/application/chat.py#L82-L107)).
    - `error.status === 422 || error.status === 400`, `429` và `502`/`503` nuốt hết `error.message` tiếng Việt (như `INVALID_INPUT`, `PLAN_INVALID`, `BUDGET_EXCEEDED`, `CHAT_UNAVAILABLE`, `PROVIDER_UNAVAILABLE`).
    - SSE `event: error` từ [`watchChatTurn`](../../../apps/web/src/lib/api/chat/endpoints.ts#L166-L173) gán `status: 0` cho mã khác `AUTHENTICATION_REQUIRED`, khiến `friendlyError` luôn rơi về `"Chưa thể hoàn thành yêu cầu. Hãy kiểm tra kết nối rồi thử lại."`.
- **Thiết kế sửa:**
  1. Tách helper `safeServerMessage(raw: unknown): string | null` dùng chung cho `friendlyTurnError`, `friendlyError` và `friendlyApplyError` (không lặp regex lọc `traceback|exception|select ... from|error:\s|https?://|^\s*at\s+` và giới hạn độ dài `<= 400`).
  2. Thêm `export class ChatSessionError extends Error` để đánh dấu lỗi đã qua chuẩn hóa ở `chatSession`.
  3. Cập nhật `friendlyError(error: unknown)` xét `error.code` trước `error.status` (tương đồng `friendlyApplyError`):
     - `error.status === 401 || error.code === "AUTHENTICATION_REQUIRED"`: `"Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại để tiếp tục."`
     - `error.status === 403 || error.status === 404 || ["TARGET_ACCESS_DENIED", "CHAT_TURN_NOT_FOUND", "PLAN_NOT_FOUND"].includes(error.code ?? "")`: giữ câu quyền/tài nguyên của `deny()` (`"Không thể tiếp tục cuộc trò chuyện này. Hãy kiểm tra quyền truy cập và mở lại dự án."`).
     - `["CHAT_TURN_ACTIVE", "CHAT_SESSION_CONFLICT", "IDEMPOTENCY_CONFLICT"].includes(error.code ?? "")`: trả `safeServerMessage(error.message)` nếu có, fallback theo từng mã.
     - `["VERSION_CONFLICT", "PLAN_MISMATCH", "CONTEXT_STALE"].includes(error.code ?? "")`: trả `safeServerMessage(error.message)` hoặc `"Đề xuất hoặc dữ liệu dự án đã thay đổi. Hãy tải lại trước khi chỉnh sửa."`.
     - `error.status === 410 || ["PLAN_EXPIRED", "CHAT_INPUT_EXPIRED"].includes(error.code ?? "")`: trả `safeServerMessage(error.message)` hoặc `"Lượt trò chuyện hoặc đề xuất đã hết hạn. Hãy gửi yêu cầu mới."`.
     - `error.status === 429 || error.code === "RATE_LIMITED" || error.code === "BUDGET_EXCEEDED"`: trả `safeServerMessage(error.message)` hoặc `"Bạn đang gửi yêu cầu quá nhanh. Hãy chờ một chút rồi thử lại."`.
     - `error.status === 400 || error.status === 422 || ["INVALID_INPUT", "PLAN_INVALID", "CONTEXT_TOO_LARGE"].includes(error.code ?? "")`: trả `safeServerMessage(error.message)` hoặc `"Chưa gửi được nội dung này. Hãy kiểm tra và điều chỉnh yêu cầu."`.
     - Trường hợp `error.status >= 500 || error.code !== null` (gồm SSE `event: error` có `status: 0` nhưng `error.code` khác `null`, tách biệt với lỗi rớt mạng ở [`client.ts`](../../../apps/web/src/lib/api/client.ts#L220) vốn có `code: null`): trả `safeServerMessage(error.message)` nếu hợp lệ; fallback `"Chưa thể hoàn thành yêu cầu. Hãy kiểm tra kết nối rồi thử lại."`.
  4. Tại [`planRequest`](../../../apps/web/src/features/agent-chat/chatSession.ts#L892): ném `new ChatSessionError(friendlyError(error))` thay cho `new Error(...)`.

#### 1.2 Hiển thị lỗi cụ thể trên thẻ đề xuất khi `revise` hoặc `reload` thất bại
- **File:** [`apps/web/src/features/agent-chat/ChatPlanCard.tsx`](../../../apps/web/src/features/agent-chat/ChatPlanCard.tsx#L185-L197)
- **Vấn đề hiện tại:** `submit("revise")` và `submit("reload")` luôn gán chuỗi cứng, bỏ qua message từ `onRevise`/`onReload`.
- **Thiết kế sửa:**
  - Nếu `error instanceof ChatSessionError` (hoặc `error instanceof ApiError` đã có message sạch) và `error.message.trim()`, dùng `error.message` cho cả `revise`, `reload`, `apply`.
  - Mọi `Error` thô không thuộc loại an toàn (ví dụ `new Error("private diagnostics")` trong [`ChatPlanCard.test.tsx`](../../../apps/web/src/features/agent-chat/ChatPlanCard.test.tsx#L212)) vẫn phải rơi về chuỗi cứng `"Chưa lưu được chỉnh sửa. Bản nháp vẫn được giữ để bạn kiểm tra."` / `"Chưa tải lại được đề xuất. Bạn có thể thử lại."` để giữ nguyên test bảo mật hiện có.

#### 1.3 Ánh xạ mã lỗi SSE ở `watchChatTurn`
- **File:** [`apps/web/src/lib/api/chat/endpoints.ts`](../../../apps/web/src/lib/api/chat/endpoints.ts#L166-L173)
- **Thiết kế sửa:** Ánh xạ status rõ cho các mã định danh phiên/quyền từ SSE (`AUTHENTICATION_REQUIRED -> 401`, `TARGET_ACCESS_DENIED -> 403`, `CHAT_TURN_NOT_FOUND -> 404`, các mã khác giữ `0` nhưng luôn mang `code: error.code` và `message: error.message`).

---

### Đợt 2 — AI Service: kiểm `missing` ở tool pool và bảo toàn `422 CONTEXT_TOO_LARGE`

#### 2.1 Bắt đủ `status == "missing"` tại `ChatContextToolPool._fetch`
- **File:** [`apps/ai-service/src/context/chat_tools.py`](../../../apps/ai-service/src/context/chat_tools.py#L87-L92)
- **Thiết kế sửa:** Sửa dòng `#L91` thành `if document.status in {"missing", "unavailable"}:` (hoặc kiểm `document.status not in {"available", "partial"}` sau nhánh `"stale"`), khớp với [`chat_context_http.py`](../../../apps/ai-service/src/infrastructure/chat_context_http.py#L126) và [`workflow/chat.py`](../../../apps/ai-service/src/workflow/chat.py#L226).

#### 2.2 Tách `422 CONTEXT_TOO_LARGE` trong `InternalContextAdapter._request`
- **File:** [`apps/ai-service/src/infrastructure/context_http.py`](../../../apps/ai-service/src/infrastructure/context_http.py#L62-L68)
- **Ràng buộc tương thích bắt buộc:** [`test_chat_context_http.py`](../../../apps/ai-service/tests/test_chat_context_http.py#L99) kiểm chứng response `httpx.Response(422)` không có body phải trả `("CONTEXT_UNAVAILABLE", retryable=False)`.
- **Thiết kế sửa:**
  - Khi `response.status_code == 422`: đọc có giới hạn (`<= min(self.settings.max_context_bytes, 16384)` bytes), parse JSON an toàn; nếu `payload.get("error", {}).get("code") == "CONTEXT_TOO_LARGE"`, ném:
    - `ServiceError("CONTEXT_TOO_LARGE", "Dữ liệu đọc quá lớn cho một lượt. Vui lòng thu gọn phạm vi hoặc giảm số mục mỗi trang.", 422, retryable=False)` (không truyền chuỗi thô bên ngoài).
  - Nếu đọc/parse body không ra `CONTEXT_TOO_LARGE` (gồm response 422 rỗng của test cũ), giữ `raise failure("CONTEXT_UNAVAILABLE", retryable=False)`.

#### 2.3 Xử lý `public_error` (theo Phương án A hoặc B đã chọn ở Mục 2)
- **Files:** [`apps/ai-service/src/errors.py`](../../../apps/ai-service/src/errors.py#L37-L56), và nếu chọn Phương án B thì thêm [`apps/core-service/infrastructure/ai.py`](../../../apps/core-service/infrastructure/ai.py#L385-L394).
- **Lưu ý:** Không thay đổi hành vi `AUTH_UNAVAILABLE -> INTERNAL_ERROR (500)` với `details["reason"] = "AUTH_UNAVAILABLE"` vì [`test_identity_session_auth.py`](../../../apps/ai-service/tests/test_identity_session_auth.py#L350-L351) đang khóa hành vi đó.

---

### Đợt 3 — Đồng bộ cờ `has_more` khi `team > 100` thành viên (Tùy chọn)

- **Files:**
  1. [`apps/core-service/apps/projects/queries/ai_context.py`](../../../apps/core-service/apps/projects/queries/ai_context.py#L134-L178): ghi nhận `has_more = active.count() > 100` (hoặc kiểm tra slice `[:101]`).
  2. [`apps/core-service/apps/projects/serializers/ai_context.py`](../../../apps/core-service/apps/projects/serializers/ai_context.py#L208-L223): thêm `has_more = serializers.BooleanField(required=False, default=False)` trên `TeamContextSerializer`, và đặt `document["data"]["has_more"] = True` nếu `to_representation` cắt bớt danh sách `members` để giữ dưới `65.536` byte (`#L374`).
  3. [`apps/ai-service/src/models/chat_context_data.py`](../../../apps/ai-service/src/models/chat_context_data.py#L81-L87): thêm `has_more: StrictBool = False` trên `TeamData` (mặc định `False` để tương thích với `MockChatContextAdapter` và các fixture hiện có).
  4. Kiểm chứng nhánh `if domain != "sprints" and doc.data.get("has_more") is True:` trong [`chat_plans.py`](../../../apps/ai-service/src/application/chat_plans.py#L332) phát hiện đúng `team` bị cắt ở dự án lớn.

---

### Đợt 4 — Giữ `error.message` cho toast ở Notification & Settings (Tùy chọn)

- **Files:**
  - [`NotificationBell.tsx`](../../../apps/web/src/features/notifications/components/NotificationBell.tsx#L68), [`NotificationBell.tsx`](../../../apps/web/src/features/notifications/components/NotificationBell.tsx#L98)
  - [`NotificationsPage.tsx`](../../../apps/web/src/features/notifications/components/NotificationsPage.tsx#L127-L146)
  - [`SettingsIntegrationsPage.tsx`](../../../apps/web/src/features/notifications/components/SettingsIntegrationsPage.tsx#L160)
  - [`SettingsProfilePage.tsx`](../../../apps/web/src/features/notifications/components/SettingsProfilePage.tsx#L106)
  - [`NotificationPreferencesPanel.tsx`](../../../apps/web/src/features/notifications/components/NotificationPreferencesPanel.tsx#L31)
- **Thiết kế sửa:** Bổ sung helper nhỏ dùng chung `toastApiError(error, fallback)` (tương tự `IdentityProfilePage` / `IdentitySecurityPage`) chỉ hiển thị `error.message.trim()` khi `error instanceof ApiError` và thông điệp không trống.

---

## 5. Ma trận kiểm thử và lệnh xác minh môi trường

### 5.1 Test mới / cập nhật cần có
- `apps/web/src/features/agent-chat/chatSession.test.ts`:
  - `send()` nhận `409 CHAT_TURN_ACTIVE` / `CHAT_SESSION_CONFLICT` giữ nguyên message phiên/lượt (không in `"Đề xuất đã thay đổi..."`).
  - `send()` / `revise()` nhận `422 PLAN_INVALID`, `429 BUDGET_EXCEEDED`, `502`/`503` hiển thị đúng `error.message` tiếng Việt sạch.
  - `watchChatTurn` nhận SSE `event: error` (`status: 0` + `code` + `message`) vẫn hiển thị `message` thay vì lỗi mất kết nối.
- `apps/web/src/features/agent-chat/ChatPlanCard.test.tsx`:
  - Giữ test `new Error("private diagnostics")` không lộ chi tiết thô; thêm test `onRevise` / `onReload` ném `ChatSessionError` hiển thị đúng message an toàn trên card.
- `apps/ai-service/tests/test_chat_context.py`: thêm case `status="missing"` bị `ChatContextToolPool` chặn với `CONTEXT_UNAVAILABLE`.
- `apps/ai-service/tests/test_chat_context_http.py`: thêm case HTTP `422` kèm body `CONTEXT_TOO_LARGE` trả `422 CONTEXT_TOO_LARGE`, vẫn pass case `422` rỗng cũ.
- *(Nếu làm Đợt 3)* `apps/core-service/tests/contract/test_ai_chat_context.py` + `apps/ai-service/tests/test_chat_plans.py`: test project có `> 100` active members trả `team.has_more=True` và bị `ChatPlanService` chặn `PLAN_INVALID`.

### 5.2 Lưu ý môi trường chạy kiểm tra tại local
- **`apps/ai-service`:** Thư mục `apps/ai-service/.venv` thuộc quyền `root` (liên kết `/usr/local/bin/python3.12`), không dùng trực tiếp trên host. Dùng `uv sync --frozen --offline` với biến `UV_PROJECT_ENVIRONMENT` trỏ ra thư mục tạm/scratch ngoài repo (đã có sẵn CPython `3.12.15` trong `~/.local/share/uv/python`):
  - `ruff check src tests && ruff format --check src tests`
  - `pytest -rs -v` (không đặt `TEST_DATABASE_URL` sẽ bỏ qua 2 test PostgreSQL thực; đặt `TEST_DATABASE_URL` nếu muốn chạy đủ 100%).
- **`apps/web`:** Không dùng `corepack pnpm` (lệch phiên bản `12.21.0` vs `10.26.0`); chạy trực tiếp nhị phân trong `apps/web`:
  - `./node_modules/.bin/tsc --noEmit`
  - `./node_modules/.bin/vitest run`
  - `./node_modules/.bin/tsc -b && ./node_modules/.bin/vite build`
- **`apps/core-service` (nếu có sửa ở Đợt 2.3B hoặc Đợt 3):**
  - `.venv/bin/ruff check . && .venv/bin/ruff format --check .`
  - `.venv/bin/pytest tests/unit tests/contract tests/integration/work tests/test_architecture_boundaries.py -q`
- **Cập nhật container live sau khi hoàn tất:**
  - `docker compose up -d --build ai-service core-service` và kiểm `/healthz` (`apps/web` chạy ngoài Docker Compose).
  - Chạy `node .gitnexus/run.cjs detect-changes --scope all --repo .` trước khi kết thúc.
