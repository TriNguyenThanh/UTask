# Kế hoạch chuyển trải nghiệm AI trên Web sang chat

**Trạng thái: Thiết kế mục tiêu.** Cập nhật ngày 05/12/2026. Đây là kế hoạch
migration giao diện `apps/web`, không phải mô tả trạng thái đã nghiệm thu. Mọi
chức năng AI trong Project — hỏi đáp, tạo backlog, phân rã task, phân công, lập
Sprint, cập nhật hàng loạt, bình luận và phân tích rủi ro — sẽ có một cửa vào là
chatbox. Các nút AI, hộp thoại và thanh công cụ AI riêng sẽ được chuyển thành
gợi ý nhập chat hoặc gỡ bỏ. Người dùng vẫn phải tự gửi yêu cầu trong chat.

Nguồn nghiệp vụ và backend chuẩn là
[kế hoạch chatbot phía AI Service](../ai-service/plans/chatbot-agent.md); tài
liệu này chỉ đặc tả migration phía Web và liên kết đến nguồn đó, không lặp lại
kiến trúc agent.

## 1. Hiện trạng đã kiểm tra

Phạm vi kiểm tra: source giao diện AI trong `apps/web`, route/schema chat AI,
tài liệu API Web và tài liệu vòng đời chat. Source được đối chiếu ngày
05/12/2026.

| Phạm vi | Hiện trạng trong source | Mục tiêu sau migration |
| --- | --- | --- |
| Cửa vào AI | Nút/dialog và caller request-analysis cũ đã gỡ khỏi Backlog và Issue panel. | Chỉ chatbox mở từ workspace Project là cửa vào AI. |
| Chat Web | Chưa có chatbox, quản lý phiên hay client chat trong `apps/web`. | Có panel chat dùng chung trong workspace Project, giữ nguyên ngữ cảnh khi đổi tab hoặc mở Task/Sprint. |
| API chat AI | Chat routes được khởi tạo trong source tại [`chat_routes.py`](../../apps/ai-service/src/api/chat_routes.py) và contract [`ai-chat-v1.yaml`](../../contracts/api/ai-chat-v1.yaml). Không có cờ bật/tắt chat; mock chỉ dành cho development/test, còn chế độ REST yêu cầu xác thực Work. Runtime thật chưa xác minh và Work apply kế hoạch chat chưa triển khai. | Web tích hợp các endpoint chat theo contract; nghiệm thu production cần context thật và tích hợp Work hoàn chỉnh. |
| Xác nhận ghi Work | AI có route xác minh kế hoạch nội bộ; xác minh không phải người dùng duyệt và không áp dụng dữ liệu. Chưa có contract Work đã chốt cho việc nhận và áp dụng toàn bộ chat plan. | Chỉ gửi xác nhận có cấu trúc đến Work sau thao tác duyệt rõ ràng của người dùng; Work kiểm tra quyền, dữ liệu hiện hành và thực thi theo contract được chốt. |
| Mock | Handler request-analysis cũ đã gỡ; fixture chat ở AI chỉ phục vụ development/test. | Mock giao diện phải theo contract chat, không coi mock là nghiệm thu runtime. |

Source đối chiếu: [Backlog](../../apps/web/src/features/projects/routes/ProjectBacklogRoute.tsx),
[Issue panel](../../apps/web/src/features/projects/components/IssuePanelHost.tsx),
[cấu hình service Web](../../apps/web/src/lib/config/services.ts) và
[hiện trạng tích hợp AI](api-integration.md#ai-service-phase-1617).

## 2. Quyết định sản phẩm và ranh giới

- Một chatbox duy nhất cung cấp toàn bộ chức năng AI trong Project. Không duy trì nút AI, dialog AI hoặc thanh AI riêng cho backlog, task, Sprint hay rủi ro.
- Nút mở chat được đặt trong workspace Project; panel bên phải dùng được từ Backlog, Board, Info và khi đang xem Task/Sprint thuộc Project đó.
- Gợi ý thao tác theo ngữ cảnh có thể điền trước nội dung trong composer (ô nhập chat). Gợi ý không gửi request, không gọi `/requests` v1 và không thay người dùng xác nhận ý định; người dùng xem/sửa rồi bấm Gửi trong chat.
- CRUD thủ công thông thường giữ nguyên: tạo/sửa task, Sprint và bình luận qua giao diện hiện có không chuyển thành yêu cầu AI. Trong chat vẫn cần thao tác Gửi, Hủy lượt, sửa kế hoạch và Duyệt rõ ràng.
- AI chỉ tạo câu trả lời hoặc kế hoạch đề xuất. Nội dung history, câu trả lời của model và chọn nhanh không phải bằng chứng người dùng đồng ý ghi dữ liệu.
- Không dùng fallback gọi tuần tự API CRUD cho từng action được duyệt. Việc áp dụng kế hoạch phải đi qua một contract Work có cấu trúc và cơ chế áp dụng của Work; không giả định URL hay schema Work trước khi contract được chốt.
- Pipeline request cũ cùng worker/dispatcher AI đã gỡ theo phạm vi được xác nhận. Chat hiện chạy tạm trong API; Work và Integration giữ trách nhiệm riêng. Mock/fixture không phải bằng chứng runtime thật.

## 3. Bố cục và trạng thái panel

Chat làm việc trong đúng một Project. Khi mở từ workspace gửi `project_id`; khi
mở từ Task hoặc Sprint gửi thêm `initial_target` theo schema chat. Nút mở panel
luôn truy cập cùng cuộc hội thoại của Project hiện tại.

| Trạng thái | Hành vi mục tiêu |
| --- | --- |
| Thu gọn | Hiển thị nút nổi mở chat cố định ở góc dưới bên phải workspace Project. Có thể báo lượt đang chạy hoặc kết quả mới chưa xem. |
| Đang mở | Panel trượt từ cạnh phải, giữ ngữ cảnh màn hình hiện tại và hiển thị hội thoại, trạng thái lượt cùng bản xem trước kế hoạch. |
| Ẩn panel | Nút Ẩn thu panel về nút mở. Không xóa hội thoại, không hủy lượt và không thay đổi kế hoạch. |
| Hủy lượt | Nút Hủy riêng dừng lượt đang chạy theo API chat. Hủy không đồng nghĩa hoàn tác dữ liệu Work đã commit. |
| Phiên mới | Nút Phiên mới tạo `session_id` mới và làm sạch hội thoại đang hiển thị; không thay đổi dữ liệu Project. Không cần API xóa phiên vì contract hiện không khai báo endpoint này. |

## 4. Phiên tạm, F5 và dọn dữ liệu

Giữ chính sách theo tab của kế hoạch backend tại
[mục nội dung hội thoại](../ai-service/plans/chatbot-agent.md#nội-dung-hội-thoại):

- State trong bộ nhớ là nguồn đang hoạt động; có thể lưu bản tạm trong
  `sessionStorage` theo tab, khóa theo `(user_id, project_id)`. Chỉ lưu các
  trường UI cần phục hồi như `session_id`, `initial_target`, `history`,
  `active_turn_id`, `active_plan_id` và trạng thái ẩn/hiện.
- Không lưu chat vào `localStorage` hoặc `IndexedDB`; không gửi history như
  bằng chứng quyền hoặc xác nhận.
- Khi tải lại cùng tab, tài khoản và Project: khôi phục panel/history; nếu có
  lượt đang chạy thì đọc trạng thái qua GET rồi nối SSE nếu lượt còn hiệu lực.
  Tải kế hoạch còn hạn bằng `GET /api/ai/v1/chat/plans/{plan_id}`. Nếu lượt đã
  hết hạn hoặc process mất dữ liệu tạm, báo trạng thái không còn tiếp tục được;
  không tự dựng lại lượt bằng nội dung cũ.
- Phiên mới xóa state hội thoại đang mở trong tab. Đăng xuất, hết phiên đăng
  nhập hoặc chuyển Project phải xóa state và khóa `sessionStorage` của chat cũ.
  Đóng tab tự kết thúc vùng lưu trữ theo chính sách `sessionStorage` của trình
  duyệt.

## 5. Luồng Web theo contract chat

Contract API hiện có là [`AI Chat v1`](../../contracts/api/ai-chat-v1.yaml).
Các đường dẫn dưới đây là của contract AI đã kiểm tra, không phải đường dẫn áp
dụng kế hoạch Work.

1. **Gửi:** `POST /api/ai/v1/chat/turns` với Bearer, `Idempotency-Key`,
   `project_id`, `session_id`, `message`, `history` tùy chọn và
   `initial_target` tùy chọn. Web ngăn gửi lượt mới khi lượt hiện tại còn
   `queued` hoặc `running`; giới hạn message/history phải theo schema và cấu
   hình backend, không suy rộng ngưỡng khác.
2. **Theo dõi:** với lượt `queued`/`running`, đọc
   `GET /api/ai/v1/chat/turns/{turn_id}/events` bằng `fetch` streaming có
   Bearer; không dùng EventSource mặc định hoặc đưa JWT vào query string. Khi
   mất stream, đọc `GET /api/ai/v1/chat/turns/{turn_id}` rồi nối lại nếu còn
   chạy. Hủy gọi `POST /api/ai/v1/chat/turns/{turn_id}/cancel`.
3. **Hiển thị kết quả:** schema hiện có ba loại `answer`, `clarification` và
   `plan`. Câu hỏi làm rõ hoặc gợi ý chọn nhanh chỉ trở thành lượt tiếp theo
   sau khi người dùng gửi. Không gọi API ghi Work từ kết quả làm rõ.
4. **Xem và sửa kế hoạch:** tải `plan_id` hiện hành; hiển thị action cùng
   snapshot Trước → Sau theo dữ liệu được trả về. Sửa/bỏ action gọi
   `POST /api/ai/v1/chat/plans/{plan_id}/revisions`; mỗi revision là bản mới
   bất biến với `plan_id`, `version`, `digest` riêng. Mọi nút Duyệt phải gắn
   đúng ba giá trị của revision đang hiển thị; không dùng ID/digest từ history
   hoặc revision cũ.
5. **Duyệt và áp dụng:** sau khi người dùng bấm Duyệt trên preview hiện hành,
   Web gửi tham chiếu kế hoạch có cấu trúc (`plan_id`, `version`, `digest`) đến
   Work theo contract áp dụng được thống nhất. URL, schema request/response,
   khóa lặp và receipt Work hiện **Chưa xác minh/chưa chốt**; phải được chốt
   trước tích hợp ghi. Work kiểm tra lại quyền, phiên bản nguồn và tính toàn
   vẹn, rồi trả kết quả/receipt. Route verify nội bộ AI không thay thế bước
   xác nhận người dùng hoặc thao tác apply ở Work.

## 6. Checklist migration và phụ thuộc

1. **Chốt contract apply Work và context thật của AI** trước khi nghiệm thu
   production: xác định request/response, idempotency, receipt, quy tắc quyền,
   stale plan/version, lỗi một phần và nguồn context. Không tự đặt URL/schema
   trong Web khi contract còn thiếu.
2. **Dựng khung panel và phiên Web** theo mục 3–4. UI có thể phát triển song
   song backend bằng mock/fixture chỉ trong demo/test; việc này không chứng minh
   context, auth hoặc apply thật hoạt động.
3. **Nối các lượt chat** theo contract ở mục 5: gửi, theo dõi, reconnect, hủy,
   ba dạng kết quả và vòng đời revision. Không gọi `/api/ai/v1/requests` từ
   thao tác AI trên UI mới.
4. **Chuyển các entry point AI riêng:** bỏ `AiBacklogButton`,
   `AiDecomposeButton` và thanh công cụ AI rời; nếu giữ hành động theo ngữ cảnh,
   chỉ dùng nó để prefill composer. Người dùng vẫn phải tự gửi từ chat. Giữ các
   thao tác CRUD thủ công độc lập.
5. **Nối duyệt Work** sau khi contract được chốt; xóa đường apply AI tuần tự qua
   API CRUD khi chuyển luồng. Không suy ra apply thành công chỉ từ trạng thái
   lượt chat `succeeded`.
6. **Nghiệm thu production** chỉ sau khi xác minh context thật, kiểm tra quyền
   hiện hành, áp dụng Work theo contract và receipt thực tế. Dispatcher/Celery
   thuộc pipeline AI hiện hành; migration UI không thay đổi vòng đời worker.

## 7. Tiêu chí nghiệm thu giao diện

- Trong Project chỉ có một cửa vào AI là chatbox; không còn nút, dialog hay
  toolbar AI độc lập. Các nút tạo/sửa thủ công thông thường vẫn hoạt động theo
  giao diện CRUD hiện có.
- Từ gợi ý theo ngữ cảnh, Web chỉ điền composer; trước khi người dùng bấm Gửi
  không có request AI. Khi gửi, AI feature gọi endpoint chat, không gọi
  `/api/ai/v1/requests`.
- Ẩn panel không hủy lượt hoặc mất history; Hủy gọi đúng endpoint hủy và không
  tuyên bố đã hoàn tác Work. Phiên mới tách `session_id` và làm sạch hội thoại
  đang hiển thị.
- F5 trong cùng tab/tài khoản/Project khôi phục UI và nối lại lượt/kế hoạch còn
  hạn; lượt hết hạn được báo rõ, không tự gửi lại. Đăng xuất và đổi Project
  xóa state chat cũ. Không ghi `localStorage`/`IndexedDB`.
- Kế hoạch sửa tạo revision mới; Duyệt gửi đúng `plan_id`, `version`, `digest`
  của preview hiện tại đến contract Work đã chốt. Sửa payload sau duyệt, duyệt
  revision cũ, gửi lặp hoặc mất response phải được xử lý theo contract Work;
  không chạy fallback CRUD từng action.
- Kiểm thử E2E quan sát request: thao tác AI tạo/sửa kế hoạch đi qua chat API;
  chỉ sau thao tác Duyệt mới gọi API xác nhận có cấu trúc của Work. Kiểm tra
  riêng không xuất hiện request AI v1 cũ hoặc chuỗi tạo item qua API CRUD làm
  cơ chế apply.

## Tài liệu đối chiếu

- [Kế hoạch chatbot và quyết định backend](../ai-service/plans/chatbot-agent.md)
- [Vòng đời lượt chat](../ai-service/request-lifecycle.md#lượt-chat-tạm-thời)
- [Contract AI Chat v1](../../contracts/api/ai-chat-v1.yaml)
- [Tích hợp API Web: hiện trạng AI v1](api-integration.md#ai-service-phase-1617)
