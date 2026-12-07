# Kế hoạch nối AI Chatbox với AI Service có sẵn

**Trạng thái tài liệu: `Đề xuất`.** Chưa có dòng mã nào của kế hoạch này được viết. Phần "Hiện trạng" là bằng chứng
đã đọc ngày 2026-12-08; phần còn lại là thiết kế mục tiêu.

Tiền đề: [kế hoạch AI Chatbox](ai-assistant-chatbox-plan.md) (F1–F4 `Đã triển khai`) chỉ có bộ trả lời giả lập và
điều hướng theo luật. Kế hoạch này cho chatbox dùng **các API AI đã có**, không thêm endpoint, không sửa backend.

## 1. Hiện trạng (đã đọc)

### 1.1. AI Service (`docs/ai-service/api.md`, `apps/ai-service/src/api/routes.py`)

Chỉ có hai endpoint: `POST /api/ai/v1/requests` (bắt buộc `Idempotency-Key`) và `GET /api/ai/v1/requests/{id}`.
Chỉ ba `intent`:

| Intent | Đích | Kết quả | Ghi dữ liệu? |
|---|---|---|---|
| `risk_analysis` | `project` hoặc `sprint` | `overall_level`, `risks[]` (có căn cứ, việc nên làm), `limitations[]` | Không |
| `backlog_generation` | `project` | `items[]` | Không; người dùng Accept thì frontend tạo task bằng API Work |
| `task_decomposition` | `task` | `subtasks[]` | Không; như trên |

Giới hạn: mỗi người dùng tối đa 5 request/60 giây và 2 request đang chạy (`429 RATE_LIMITED`); bất đồng bộ
(202 rồi hỏi lại); không có chat tự do, streaming hay endpoint `apply`. Production và gateway `Chưa xác minh`.

### 1.2. Frontend đã gọi AI (`apps/web/src`)

- `lib/api/ai/endpoints.ts`: `runAiRequest(client, body, {idempotencyKey, signal})` gửi, hỏi lại mỗi 1,5 giây, chờ
  tối đa 45 giây, ném `ApiError` khi `failed`/quá hạn. `result` chỉ được ép kiểu, **không kiểm schema**.
- `lib/query/aiHooks.ts`: `useAiRequest<R>()`, `useApplyProposal()`.
- `features/projects/lib/aiErrors.ts`: `aiErrorMessage(error)` đã có câu tiếng Việt cho 429, hết phiên, không quyền, quá hạn.
- Ba hộp thoại, mỗi hộp **gắn liền với nút mở nó** (state `open`, form, kết quả đều nằm trong component):

| Nút | Vị trí | Điều kiện hiện | Ghi dữ liệu |
|---|---|---|---|
| `AiRiskButton` dự án | `ProjectInfoRoute.tsx:482` | `isAiAvailable()` | Không |
| `AiRiskButton` sprint | `RealSprintTools.tsx:357` | sprint `active` + `isAiAvailable()` | Không |
| `AiBacklogButton` | `ProjectBacklogRoute.tsx:684` | Work thật + `isLeader` + ghi được + `isAiAvailable()` | Có, sau Accept |
| `AiDecomposeButton` | `IssuePanelHost.tsx:108` | Work thật + quyền sửa issue + `isAiAvailable()` | Có, sau Accept |

- `isAiAvailable()` = AI và Work **cùng thật hoặc cùng giả** (`lib/config/services.ts:41`).
- Chatbox hiện không gọi bất kỳ API AI nào; `AiPageContext` có `projectId` nhưng **chưa có `sprintId` hay `taskId`**.

## 2. Phạm vi và nguyên tắc

- Vẫn chỉ sửa `apps/web/**` và `docs/web/**`. Không thêm endpoint, không sửa backend/AI Service/`contracts/`/Docker/`.env`.
- Ràng buộc "không gọi LLM thật" của kế hoạch cũ được **thay** bằng: chỉ gọi AI qua `runAiRequest` hiện có, theo đúng
  ba intent, và chỉ khi `isAiAvailable()` đúng.
- **Chatbox không gửi chữ người dùng gõ cho AI.** Chỉ gửi `intent` + `target` (và `input` rỗng cho rủi ro). Nhờ vậy
  không có đường tiêm lệnh từ khung chat, và không có dữ liệu mới rời trình duyệt so với nút hiện tại.
- **Chatbox không ghi dữ liệu.** Mọi thao tác tạo task vẫn qua hộp thoại Accept có sẵn (AI chỉ đề xuất, người dùng xác nhận).
- Dùng lại, không viết bản thứ hai: `runAiRequest`, `aiErrorMessage`, `useAiRequest`, các khối hiển thị kết quả rủi ro.

## 3. Thiết kế

### G1 — Phân tích rủi ro ngay trong chat (chỉ đọc)

Đây là intent duy nhất hợp với chat: không ghi, không cần form, chỉ cần đích.

1. **Intent mới `aiRisk`** trong `intentMatcher`/`destinations`: "phân tích rủi ro", "dự án có rủi ro gì", "sprint này
   có trễ không". Phân biệt với `projectRisk` (điều hướng tới khu vực rủi ro, đã có) bằng động từ: hỏi/nhờ phân tích
   → chạy AI; "mở/đi tới rủi ro" → điều hướng như cũ.
2. **Đích**: `projectId` lấy từ `AiPageContext` (đã xác minh). Câu nhắc "sprint" thì cần sprint đang chạy: thêm
   `sprintId` (chỉ khi sprint `active`) vào `AiPageContext` do `RealProjectLayout`/trang backlog đăng ký; không có thì
   hạ về phạm vi dự án và nói rõ. Không ở trong dự án → `needs_context` như các đích khác.
3. **Điều kiện**: `isAiAvailable()` sai → `unavailable` ("Tính năng AI chưa bật trong phiên bản này."); đang xem dự án
   demo → cũng `unavailable` (AI thật ghi vào Work giả là sai). Quyền đối tượng do AI Service kiểm
   (`TARGET_ACCESS_DENIED` → câu có sẵn trong `aiErrorMessage`); frontend không tự đoán thêm.
4. **Vòng đời**: dùng đúng cơ chế phiếu ở mục 5.5 của kế hoạch cũ. `AiRequestTicket` đã có `AbortController`, `userId`,
   `conversationId`; bộ trả lời giả lập được thay bằng `runAiRequest` cho riêng intent này. Kết quả về muộn của phiếu
   cũ, hội thoại đã xóa hay đổi tài khoản vẫn bị bỏ theo luật hiện có. Hủy chỉ dừng chờ ở trình duyệt (request vẫn
   chạy ở server); lời nhắc này đã có ở nút "Ngừng chờ" của hộp thoại, chat dùng cùng câu.
5. **Tin nhắn mới** `kind: "aiRisk"` lưu `{ target, result, context, at }`. Hiển thị bằng component dùng chung tách từ
   `AiRiskDialog` (`LevelBadge`, `RiskCard`, `evidenceLabels`, `AiContextNotes`) để hai nơi không lệch nhau. Mọi chuỗi
   do AI sinh được render dạng văn bản (React tự escape), không HTML.
6. **Kiểm schema khi nhận**: vì `result` chỉ bị ép kiểu, chat có hàm kiểm nhỏ (`overall_level` thuộc tập cho phép,
   `risks` là mảng có `title`/`reason` chuỗi…). Sai → tin lỗi "AI trả về kết quả chưa hợp lệ, bạn thử lại nhé",
   không hiện nửa vời. Không sửa `runAiRequest`.
7. **Trạng thái và lỗi**: tin "đang phân tích" có nút "Ngừng chờ", thông báo qua vùng `role="status"` hiện có; lỗi
   đi qua `aiErrorMessage` (429 kèm số giây chờ, hết phiên, quá hạn 45 giây…). Có nút "Thử lại" như tin `error` hiện nay.
8. **Hạn mức dùng chung**: 5 lượt/60 giây và 2 lượt đang chạy tính theo người dùng, chia sẻ với các hộp thoại. Chat
   chặn gửi lượt AI thứ hai khi lượt đầu còn chạy (đã có luật "một phiếu sống mỗi hội thoại") và hiện câu 429 khi vượt.
9. **Nút phụ**: dưới kết quả có "Mở trang rủi ro dự án" (dùng `projectRisk` + focus có sẵn) để xem trong ngữ cảnh đầy đủ.

### G2 — Backlog và tách nhiệm vụ con: dẫn tới đúng nút, không chạy trong chat

Hai intent này **ghi dữ liệu sau Accept**, cần form (mô tả, mục tiêu, ràng buộc) và chọn/sửa từng mục. Dựng lại trong chat
là bản thứ hai của hộp thoại, kéo theo luật quyền (Leader mới thấy backlog) và xử lý tạo từng phần lỗi. Quyết định:

- "AI gợi ý backlog" → điều hướng `/projects/:id/backlog` và **focus vào nút "AI gợi ý backlog"** bằng cơ chế
  `focusTargets` đã có (thêm `id` + `tabIndex`, thêm mục allowlist `ai-backlog`, điều kiện render: Leader + ghi được +
  `isAiAvailable()`, kiểm trước khi điều hướng như `project-archive`). Người dùng tự bấm nút.
- "AI tách nhiệm vụ con cho NEX-3" → `?issue=NEX-3` (đã có) + focus nút "AI tách nhiệm vụ con" trong panel issue.
  Panel nạp chậm và chỉ hiện khi có quyền sửa; cần kiểm với watcher (đã có hạn 5 giây và tin báo khi không thấy).
- Không có yêu cầu AI nào tốn hạn mức được gửi từ chat cho hai intent này.

Tách thành hai đợt con để G1 không chờ: G2a backlog (một nút, một route), G2b tách nhiệm vụ con (panel + mã công việc).

### G3 — Hoàn thiện

Cập nhật kế hoạch cũ (mục 1.1, 8, 11) và `docs/web/README.md`; smoke với dịch vụ thật.

## 4. Thay đổi mã dự kiến

| Việc | Tệp |
|---|---|
| Tách khối hiển thị rủi ro dùng chung | `features/projects/components/ai/AiRiskDialog.tsx` → mới `AiRiskResult.tsx` (hộp thoại import lại) |
| Intent `aiRisk`, câu hỏi/mệnh lệnh | `navigation/intentMatcher.ts`, `destinations.ts`, `resolver.ts` |
| Chạy AI theo phiếu, tin `aiRisk` | `hooks/useAiChat.ts`, `types.ts`, `lib/chatMessages.ts`, `mocks/mockChatAdapter.ts` (nhánh thật) |
| Kiểm schema kết quả rủi ro | `lib/aiRiskResult.ts` (mới) |
| Hiển thị trong chat | `components/AiRiskMessage.tsx` (mới), `AiMessageList.tsx` |
| `sprintId` trong ngữ cảnh | `context/pageContext.ts`, nơi đăng ký ngữ cảnh dự án |
| Focus nút AI (G2) | `navigation/focusTargets.ts`, `AiBacklogDialog.tsx`/`AiProposalDialog.tsx` (`id`, `tabIndex`) |

Quy tắc phong cách giữ nguyên: hook gọi vô điều kiện, import tĩnh, không ép kiểu truy cập thành viên, tiếng Việt tự nhiên
cho người dùng, không lộ chi tiết nội bộ (đã có `aiErrorMessage`).

## 5. Kiểm thử

- **Đơn vị**: matcher phân biệt "phân tích rủi ro" (chạy AI) với "mở rủi ro" (điều hướng) và phủ định; hàm kiểm schema
  (đủ, thiếu trường, `overall_level` lạ); `aiErrorMessage` qua chat cho 429/401/quá hạn.
- **Tích hợp** (`AiChatAiRisk.test.tsx`, MSW của `mocks/handlers/ai.ts`, Work+AI cùng thật): hỏi rủi ro → tin chờ rồi
  thẻ kết quả; 429 → câu chờ N giây; hủy giữa chừng → không ghi tin; đổi hội thoại giữa chừng → ghi đúng hội thoại cũ;
  đổi tài khoản → bỏ; AI tắt hoặc dự án demo → `unavailable`, **không có request nào tới `/api/ai`**; ngoài dự án →
  `needs_context`; kết quả sai schema → tin lỗi.
- **G2**: Leader hỏi backlog → focus nút; MEMBER → `forbidden`, không đổi route; không có request AI nào phát ra.
- **Hồi quy**: toàn bộ vitest, `typecheck`, `lint`, `build`; hộp thoại rủi ro cũ vẫn qua test hiện có sau khi tách khối dùng chung.
- **Smoke** (G3): staging hoặc local có `MOCK_TEST=true` (fixture) rồi một lần với LLM thật, ghi rõ thời gian chờ, 429 và
  hủy. Phần này là `Chưa xác minh` cho đến khi chạy; docs AI Service cũng ghi production là `Chưa xác minh`.

## 6. Rủi ro

| Rủi ro | Cách xử lý |
|---|---|
| Hạn mức 5/60 giây dùng chung với hộp thoại | Chặn lượt song song trong chat, hiện câu chờ; không tự thử lại |
| Chờ tới 45 giây, người dùng rời trang | Phiếu gắn hội thoại, kết quả vẫn ghi vào hội thoại cũ; hủy chỉ dừng chờ phía trình duyệt |
| `result` không được kiểm schema ở `runAiRequest` | Kiểm trong chat trước khi lưu; không sửa client dùng chung |
| Nội dung AI sinh ra | Chỉ render văn bản; không Markdown/HTML; không có nút nào tự thực thi gợi ý |
| AI thật nhưng Work giả (hoặc ngược lại) | `isAiAvailable()` chặn từ resolver, không có request |
| Lệch với hộp thoại khi sửa một nơi | Một component hiển thị chung, test hộp thoại cũ giữ nguyên |
| Quyền | Không suy đoán ở frontend; AI Service trả `TARGET_ACCESS_DENIED` thì hiện câu có sẵn |

## 7. Quyết định cần người dùng chốt

1. **G1 chỉ gồm phân tích rủi ro** (đề xuất) — hay muốn cả backlog/tách nhiệm vụ con chạy trong chat? Đề xuất của tôi
   là không (mục G2), vì chúng ghi dữ liệu và đã có hộp thoại xác nhận.
2. **Phạm vi sprint**: có thêm `sprintId` vào ngữ cảnh trang để hỏi rủi ro sprint đang chạy, hay chỉ phạm vi dự án ở đợt đầu?
3. **Hỏi đáp tự do** ("tuần này ai trễ việc?") **vẫn nằm ngoài phạm vi**: AI Service chưa có intent đó. Cần backend thêm
   intent/endpoint; ghi blocker vào mục 7 của `docs/web/plans/frontend-completion-plan.md`, không tự thêm.

## 8. Thứ tự và tiêu chí xong

1. G1 (rủi ro dự án) → 2. G1b (`sprintId`, nếu chốt) → 3. G2a (backlog) → 4. G2b (tách nhiệm vụ con) → 5. G3.

Mỗi đợt xong khi: `pnpm typecheck`, `pnpm lint`, vitest toàn bộ, `pnpm build` sạch; test tích hợp ở mục 5 pass; báo cáo
phân biệt phần có test với phần chỉ smoke tay; không đụng backend; không tự commit.
