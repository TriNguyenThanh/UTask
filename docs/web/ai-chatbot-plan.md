# Kế hoạch triển khai Chatbot Agent trên Web

**Trạng thái: Thiết kế mục tiêu.** Cập nhật ngày 03/12/2026. Tài liệu này đặc tả
phần giao diện và luồng tích hợp phía `apps/web` cho trợ lý hội thoại AI; các
màn hình và handler được mô tả dưới đây **Chưa triển khai** trong mã nguồn
`apps/web`. Hiện trạng AI v1 đã tích hợp (`task_decomposition`,
`backlog_generation`) tiếp tục theo [tài liệu tích hợp API](api-integration.md#ai-service-phase-1617).

Thiết kế phía Web đối chiếu trực tiếp với
[kế hoạch chatbot phía AI Service](../ai-service/plans/chatbot-agent.md),
[vòng đời lượt chat](../ai-service/request-lifecycle.md#lượt-chat-tạm-thời) và
hợp đồng [`ai-chat-v1.yaml`](../../contracts/api/ai-chat-v1.yaml).

---

## 1. Bố cục giao diện: Floating Launcher và Right Panel

Khung chat hoạt động trong ngữ cảnh **một Project** (từ workspace Project hoặc
chi tiết Task/Sprint thuộc Project đó), tách biệt với các hộp thoại AI v1 rời rạc:

| Trạng thái hiển thị | Hành vi giao diện | Ghi chú |
| --- | --- | --- |
| **Mặc định (thu gọn)** | Hiển thị một **floating element** (nút mở trợ lý AI) cố định ở **góc dưới bên phải** màn hình làm việc của Project. | Khi đang có lượt AI chạy ngầm hoặc có kết quả mới chưa xem, nút nổi hiển thị chỉ báo trạng thái tương ứng. |
| **Mở khung chat** | Khi người dùng ấn vào floating element, mở ra một **panel trượt từ cạnh phải** (right-side panel) chứa luồng hội thoại với agent. | Giữ được ngữ cảnh đang xem trên Board/Backlog/Issue; người dùng vẫn nhìn và đối chiếu được công việc trong Project. |
| **Nút ẩn / hiện panel** | Trên thanh tiêu đề của panel có **nút ẩn/thu gọn** để thu panel về lại floating element ở góc dưới bên phải (và ấn lại nút nổi để hiện lại panel). | **Phân biệt ẩn với hủy:** ẩn panel chỉ ngừng hiển thị, không xóa phiên chat và không hủy lượt xử lý đang chạy; thao tác dừng lượt phải dùng nút **Hủy** riêng. |
| **Phiên mới** | Thanh tiêu đề panel có nút bắt đầu cuộc trò chuyện mới để tạo `session_id` mới và xóa danh sách tin nhắn đang mở khi người dùng muốn đổi chủ đề hoặc làm sạch ngữ cảnh. | Không ghi đè dữ liệu Project khi tạo phiên mới. |

### Ngữ cảnh ban đầu (`initial_target`)

- Mở từ trang chung của Project (Board, Backlog, Info): gửi `project_id`, không
  gửi `initial_target`.
- Mở khi đang chọn hoặc xem chi tiết một Task hoặc Sprint: tự động gắn
  `initial_target: { type: "task" | "sprint", id }` vào lượt gửi để người dùng
  có thể hỏi trực tiếp về đối tượng đang mở mà không cần nhập ID.

---

## 2. Trạng thái phiên tạm và khôi phục khi F5 (`sessionStorage`)

Bám theo quy ước lưu tạm phía trình duyệt trong
[kế hoạch chatbot AI](../ai-service/plans/chatbot-agent.md#nội-dung-hội-thoại):

- **Giữ trạng thái trong tab bằng `sessionStorage`:** Web giữ hội thoại trong
  state bộ nhớ và được phép lưu bản sao tạm vào `sessionStorage` theo phạm vi
  tab, khóa theo cặp `(user_id, project_id)`. Dữ liệu lưu tạm gồm:
  `session_id`, `initial_target`, `history`, `active_turn_id`, `active_plan_id`
  và trạng thái ẩn/hiện panel.
- **Không dùng lưu trữ dài hạn:** Tuyệt đối **không** ghi tin nhắn hay lịch sử
  chat vào `localStorage` hoặc `IndexedDB`.
- **Khôi phục sau khi tải lại trang (F5):**
  1. Kiểm tra `user_id` và `project_id` đang đăng nhập/mở; nếu không khớp bản
     lưu trong `sessionStorage` thì xóa ngay.
  2. Khôi phục `history` và trạng thái mở/ẩn panel.
  3. Nếu trước khi F5 có `active_turn_id` đang ở trạng thái chờ/chạy, nối lại
     kênh SSE `GET /api/ai/v1/chat/turns/{turn_id}/events` (hoặc polling
     `GET /api/ai/v1/chat/turns/{turn_id}` trong hạn giữ 15 phút của backend).
  4. Nếu có `active_plan_id` đang xem trước, gọi
     `GET /api/ai/v1/chat/plans/{plan_id}` để tải lại bản kế hoạch còn hạn
     (TTL 30 phút).
- **Xóa sạch khi thoát ngữ cảnh:** Đóng tab trình duyệt, đăng xuất, hết phiên
  đăng nhập hoặc chuyển sang Project khác phải xóa toàn bộ state và khóa
  `sessionStorage` của phiên chat.

---

## 3. Pipeline giao tiếp API và SSE

Các đường dẫn gọi qua Gateway theo tiền tố `AI_ROOT = "/api/ai/v1"`
([`endpoints.ts`](../../apps/web/src/lib/api/ai/endpoints.ts)). Phần API chat phía
`ai-service` **Đã triển khai trong mã nguồn** và chỉ cho phép bật trong môi
trường `development`/`test` với `AI_CHAT_ENABLED=true` và `MOCK_TEST=true`.
Runtime thực tế **Chưa xác minh**; phần áp dụng kế hoạch sang Work và UI Web
**Chưa triển khai**.

### 3.1. Gửi lượt chat và giới hạn lịch sử

- **Endpoint:** `POST /api/ai/v1/chat/turns` (header bắt buộc
  `Authorization: Bearer <access_token>` và `Idempotency-Key`).
- **Kiểm tra trước khi gửi:**
  - Chỉ cho phép 1 lượt đang chạy trong mỗi `session_id`; vô hiệu hóa gửi mới
    khi lượt hiện tại đang `queued` hoặc `running` (tránh lỗi `409 CHAT_TURN_ACTIVE`).
  - Mỗi tin nhắn tối đa `16.000` ký tự; phần `history` gửi kèm mặc định tối đa
    `20` tin nhắn và `24.000` ký tự. Nếu cuộc hội thoại dài vượt ngưỡng, Web tự
    cắt bớt các tin nhắn cũ nhất ở đầu `history` trước khi gửi (không tự suy
    diễn phần bị cắt; nếu thiếu ngữ cảnh, agent sẽ hỏi lại) hoặc gợi ý người
    dùng bắt đầu phiên mới để tránh lỗi `422 INVALID_INPUT`.
- **Phản hồi khởi tạo:** Nhận `202 Accepted` kèm `turn_id` và header
  `Location: /api/ai/v1/chat/turns/{turn_id}` (hoặc `200 OK` nếu trùng
  `Idempotency-Key` đã hoàn tất). Nếu vượt giới hạn tần suất (`429 RATE_LIMITED`),
  hiển thị bộ đếm chờ theo `details.retry_after_seconds`.

### 3.2. Nhận tiến độ thời gian thực bằng SSE (`fetch` streaming)

- **Endpoint:** `GET /api/ai/v1/chat/turns/{turn_id}/events`
- **Cơ chế kết nối bắt buộc:** Dùng `fetch` đọc `ReadableStream` (`text/event-stream`)
  kèm header `Authorization: Bearer <access_token>` và `AbortController` để
  ngắt kết nối sạch khi hủy hoặc đóng tab. **Không** dùng `EventSource` mặc
  định của trình duyệt và **không** truyền JWT qua query string.
- **Xử lý sự kiện trên stream:**
  - `event: status`: cập nhật trạng thái (`queued`, `running`, `succeeded`,
    `failed`, `cancelled`, `expired`) và render kết quả khi hoàn tất.
  - `: heartbeat`: giữ kết nối qua proxy Nginx (cứ mỗi 1 giây, tránh đứt ở
    ngưỡng `proxy_read_timeout 60s`).
  - Trước khi đọc stream, xử lý lỗi HTTP dạng JSON khi xác thực, quyền hoặc
    lượt không hợp lệ: `401`, `403`, `404 CHAT_TURN_NOT_FOUND`.
  - Sau khi stream đã mở, `event: error` chứa `code` và `message` khi bước
    kiểm tra lại phiên, quyền hoặc lượt thất bại; client kết thúc đọc stream
    và hiển thị lỗi tương ứng.
- **Reconnect / Dự phòng:** Nếu stream SSE đứt tạm thời do mạng, Web gọi
  `GET /api/ai/v1/chat/turns/{turn_id}` để kiểm tra trạng thái hiện tại trước
  khi mở lại stream (nếu lượt vẫn đang chạy).

### 3.3. Hủy lượt xử lý, hiển thị kết quả và duyệt kế hoạch

- **Hủy lượt đang chạy:** Bấm nút Hủy gọi
  `POST /api/ai/v1/chat/turns/{turn_id}/cancel` để dừng agent và xóa kết quả
  tạm của lượt đó.
- **Hiển thị 3 dạng kết quả (`result.kind`):**
  1. `answer`: hiển thị câu trả lời, danh sách nguồn dữ liệu (`sources`) và thời
     điểm đọc (`as_of`), đồng thời hiện cảnh báo nếu backend đang dùng dữ liệu
     minh họa (`warning`).
  2. `clarification`: hiển thị các câu hỏi làm rõ (`questions`) và nút chọn
     nhanh theo `options` từ context của lượt hiện tại. Demo đang dùng fixture;
     đọc context thật là thiết kế mục tiêu. Chọn đáp án sẽ gửi thành lượt
     chat kế tiếp, không kích hoạt ghi dữ liệu.
  3. `plan`: hiển thị bảng so sánh Trước → Sau (`snapshots` + `actions`, hạn
     dùng 30 phút):
     - Cho phép chỉnh sửa/bỏ bớt action bằng cách gọi
       `POST /api/ai/v1/chat/plans/{plan_id}/revisions` để lấy `plan_id`,
       `version` và `digest` mới.
     - Nút **Duyệt (Approve)** gửi `{ plan_id, version, digest }` +
       `Idempotency-Key` sang Work *(Chưa triển khai ở Work và Web)*.

---

## 4. Tổ chức mã nguồn Web và tiêu chí kiểm thử

Tạm thời bản đầu tập trung vào hội thoại văn bản, hỏi làm rõ và bản xem trước
kế hoạch; chức năng upload/đọc tệp đính kèm không nằm trong phạm vi đợt này
(đồng bộ với [kế hoạch chatbot AI](../ai-service/plans/chatbot-agent.md#2-những-việc-agent-có-thể-hỗ-trợ)).

### 4.1. Vị trí dự kiến trong `apps/web`

- **Cổng cấu hình dịch vụ:** Bám cờ `isRealService("ai")` tại
  [`services.ts`](../../apps/web/src/lib/config/services.ts) (tắt cờ thì dùng
  MSW handler phục vụ kiểm thử UI).
- **Lớp API & SSE client:** Đặt trong `src/lib/api/ai/` (`chatEndpoints.ts`,
  `chatSse.ts`, `chatDto.ts`) cùng bộ test Vitest cạnh file.
- **Quản lý phiên & trạng thái chat:** Hook `sessionStorage` + state chat trong
  `src/features/projects/hooks/` (gắn với ngữ cảnh Project hiện hành, tự dọn
  khi đổi tài khoản hoặc đổi Project).
- **Thành phần giao diện:** Floating launcher ở góc dưới bên phải và right-side
  chat panel đặt trong `src/features/projects/components/ai/` (tái dùng trong
  layout workspace Project để giữ nguyên phiên khi chuyển giữa tab Board,
  Backlog, Info hoặc mở chi tiết Task/Sprint).

### 4.2. Kịch bản kiểm thử bắt buộc khi triển khai

- Floating element mặc định hiển thị ở góc dưới bên phải trong Project; bấm mở
  ra panel bên phải; nút ẩn/hiện thu panel về lại nút nổi mà **không** ngắt
  lượt đang chạy hay xóa `history`.
- Gửi lượt chat gọi đúng `POST /api/ai/v1/chat/turns` kèm `Idempotency-Key` và
  `Authorization: Bearer`; đọc SSE bằng `fetch` streaming, xử lý heartbeat và
  tự nối lại bằng `GET /turns/{id}` khi mất stream.
- Bấm Hủy gọi đúng `POST /api/ai/v1/chat/turns/{id}/cancel` và dừng cập nhật
  kết quả; phân biệt rõ Hủy với ẩn panel.
- F5 trong cùng tab/tài khoản/Project khôi phục đúng `history`, trạng thái
  ẩn/hiện và nối lại `active_turn_id`/`active_plan_id` từ `sessionStorage`; đóng
  tab, đăng xuất hoặc chuyển Project xóa sạch `sessionStorage`, không ghi gì
  vào `localStorage`/`IndexedDB`.
- Khi `history` dài vượt ngưỡng cấu hình, UI tự cắt bớt tin cũ ở đầu hoặc nhắc
  mở phiên mới, không để kẹt lỗi lặp `422`.
