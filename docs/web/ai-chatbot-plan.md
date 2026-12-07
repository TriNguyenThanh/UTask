# Kế hoạch chuyển trải nghiệm AI trên Web sang chat

**Trạng thái: Một phần.** Cập nhật ngày 06/12/2026. Chatbox UAssistant đã
triển khai trong source `apps/web` theo [demo giao diện](demos/chatbot-agent/README.md).
Đã có nút mở, panel bên phải, hội thoại, phiên tạm, gửi/theo dõi/hủy lượt,
xem/sửa kế hoạch và xác nhận **Áp dụng** nối tới endpoint Work (`POST /api/work/projects/{project_id}/chat-plans/apply/` + `Idempotency-Key` + `GET .../receipt/`). Luồng xuyên container với Identity, context Work và LLM thật **Chưa xác minh**, nên chưa nghiệm thu production.
Các khả năng nghiệp vụ AI bên dưới là phạm vi sản phẩm, không phải cam kết
mọi ý định đã chạy thành công. Người dùng vẫn phải tự gửi yêu cầu trong chat.

Nguồn nghiệp vụ và backend chuẩn là
[kế hoạch chatbot phía AI Service](../ai-service/plans/chatbot-agent.md); tài
liệu này chỉ đặc tả migration phía Web và liên kết đến nguồn đó, không lặp lại
kiến trúc agent.

## 1. Hiện trạng đã kiểm tra

Phạm vi kiểm tra: source giao diện AI trong `apps/web`, route/schema chat AI,
tài liệu API Web và tài liệu vòng đời chat. Source được đối chiếu ngày
06/12/2026.

| Phạm vi | Hiện trạng trong source | Mục tiêu sau migration |
| --- | --- | --- |
| Cửa vào AI | Nút/dialog và caller request-analysis cũ đã gỡ khỏi Backlog và Issue panel. | Chỉ chatbox mở từ workspace Project là cửa vào AI. |
| Chat Web | Đã triển khai trong source: nút UAssistant, panel, history, phiên tạm theo người dùng/Project, API client chat, SSE với GET dự phòng, hủy và revision. | Nghiệm thu luồng thật với Identity, Work và LLM. |
| API chat AI | Chat routes được khởi tạo trong source tại [`chat_routes.py`](../../apps/ai-service/src/api/chat_routes.py) và contract [`ai-chat-v1.yaml`](../../contracts/api/ai-chat-v1.yaml). Không có cờ bật/tắt chat; mock chỉ dành cho development/test, còn chế độ REST yêu cầu xác thực Work. Runtime thật xuyên container **Chưa xác minh**. | Web tích hợp các endpoint chat và Work apply theo contract; nghiệm thu production cần context thật và E2E hoàn chỉnh. |
| Xác nhận ghi Work | Đã triển khai trong source: AI có `POST /api/ai/v1/internal/chat/plans/{plan_id}/verify`; Work có `POST /api/work/projects/{project_id}/chat-plans/apply/` và `GET .../receipt/` ([`ai_plans.py`](../../apps/core-service/apps/projects/services/ai_plans.py)); Web gửi `{plan_id, version, digest}` kèm `Idempotency-Key`, giữ khóa để thử lại, đối soát `AI_OPERATION_CONFLICT` qua `/receipt/` và làm mới cache dự án. | Nghiệm thu E2E xuyên container với Identity, Work, AI Service và LLM thật. |
| Mock | Handler request-analysis cũ đã gỡ; fixture chat ở AI chỉ phục vụ development/test. | Mock giao diện phải theo contract chat, không coi mock là nghiệm thu runtime. |

Source đối chiếu: [host chat](../../apps/web/src/features/agent-chat/AgentChatWorkspace.tsx),
[phiên chat](../../apps/web/src/features/agent-chat/chatSession.ts),
[lưu tạm](../../apps/web/src/features/agent-chat/sessionStorage.ts),
[API chat](../../apps/web/src/lib/api/chat/endpoints.ts),
[workspace thật](../../apps/web/src/features/projects/components/RealProjectLayout.tsx),
[workspace hiện có](../../apps/web/src/features/projects/routes/ProjectWorkspaceLayout.tsx),
[thẻ đề xuất](../../apps/web/src/features/agent-chat/ChatPlanCard.tsx), [Backlog](../../apps/web/src/features/projects/routes/ProjectBacklogRoute.tsx),
[Issue panel](../../apps/web/src/features/projects/components/IssuePanelHost.tsx),
[cấu hình service Web](../../apps/web/src/lib/config/services.ts) và
[hiện trạng tích hợp AI](api-integration.md#ai-service-phase-1617).

## 2. Quyết định sản phẩm và ranh giới

- Một chatbox duy nhất cung cấp toàn bộ chức năng AI trong Project. Không duy trì nút AI, dialog AI hoặc thanh AI riêng cho backlog, task, Sprint hay rủi ro.
- Nút mở chat được đặt trong workspace Project; panel bên phải dùng được từ Backlog, Board, Info và khi đang xem Task/Sprint thuộc Project đó.
- Gợi ý thao tác theo ngữ cảnh có thể điền trước nội dung trong composer (ô nhập chat). Gợi ý không gửi request, không gọi `/requests` v1 và không thay người dùng xác nhận ý định; người dùng xem/sửa rồi bấm Gửi trong chat.
- CRUD thủ công thông thường giữ nguyên: tạo/sửa task, Sprint và bình luận qua giao diện hiện có không chuyển thành yêu cầu AI. Trong chat có thao tác Gửi, Hủy lượt, sửa kế hoạch và **Áp dụng** (chỉ mở khi bản nháp sạch/còn hạn và chưa được áp dụng).
- AI chỉ tạo câu trả lời hoặc kế hoạch đề xuất. Nội dung history, câu trả lời của model và chọn nhanh không phải bằng chứng người dùng đồng ý ghi dữ liệu.
- Không dùng fallback gọi tuần tự API CRUD cho từng action được duyệt. Việc áp dụng kế hoạch phải đi qua một contract Work có cấu trúc và cơ chế áp dụng của Work; không giả định URL hay schema Work trước khi contract được chốt.
- Pipeline request cũ cùng worker/dispatcher AI đã gỡ theo phạm vi được xác nhận. Chat hiện chạy tạm trong API; Work và Integration giữ trách nhiệm riêng. Mock/fixture không phải bằng chứng runtime thật.

## 3. Bố cục và trạng thái panel

Chat làm việc trong đúng một Project. Khi mở từ workspace gửi `project_id`; khi
mở từ Task hoặc Sprint gửi thêm `initial_target` theo schema chat. Nút mở panel
luôn truy cập cùng cuộc hội thoại của Project hiện tại.

| Trạng thái | Hành vi đã có trong source |
| --- | --- |
| Thu gọn | Hiển thị nút nổi mở chat cố định ở góc dưới bên phải workspace Project. Có báo lượt đang chạy. |
| Đang mở | Panel neo góc dưới-phải, giữ ngữ cảnh màn hình hiện tại và hiển thị hội thoại, trạng thái lượt cùng bản xem trước kế hoạch; header gọn với nút icon Phiên mới và nút icon đóng/ẩn, hỗ trợ kéo cạnh trái, cạnh trên, góc trên-trái hoặc dùng phím mũi tên trên thanh kéo để tùy chỉnh kích thước (nhấp đúp viền để đặt lại). |
| Ẩn panel | Nút Ẩn thu panel về nút mở. Không xóa hội thoại, không hủy lượt và không thay đổi kế hoạch. |
| Hủy lượt | Nút Hủy riêng gửi yêu cầu hủy lượt đang chạy theo API chat; giao diện theo kết quả server trả về. Hủy không đồng nghĩa hoàn tác dữ liệu Work đã commit. |
| Phiên mới | Nút Phiên mới tạo `session_id` mới và làm sạch hội thoại đang hiển thị; không thay đổi dữ liệu Project. Không cần API xóa phiên vì contract hiện không khai báo endpoint này. |

## 4. Phiên tạm, F5 và dọn dữ liệu

Giữ chính sách theo tab của kế hoạch backend tại
[mục nội dung hội thoại](../ai-service/plans/chatbot-agent.md#nội-dung-hội-thoại):

- **Đã triển khai trong source:** state trong bộ nhớ, bản tạm `sessionStorage`
  theo tab và khóa `(user_id, project_id)`. Bản tạm gồm mã phiên, nội dung nhập,
  tin nhắn, ngữ cảnh, lượt đang chạy, dữ liệu trực quan của câu trả lời (`visualizations`), tham chiếu kế hoạch và yêu cầu chưa nhận
  phản hồi. Không lưu toàn bộ payload kế hoạch; khi phục hồi phải tải lại kế hoạch.
  Nếu trình duyệt không cho lưu, giao diện báo chỉ giữ cuộc trò chuyện trong bộ nhớ.
- History gửi kèm hiện giới hạn 100 tin và 200.000 ký tự (lưu tạm tối đa 200 mục,
  64.000 ký tự mỗi tin và tổng 1.000.000 ký tự trong `sessionStorage`) ở lớp phiên,
  nằm trong trần schema backend (200 tin / 64.000 ký tự mỗi tin); giao diện
  báo khi phải lược tin cũ.
- Không lưu chat vào `localStorage` hoặc `IndexedDB`; không gửi history như
  bằng chứng quyền hoặc xác nhận.
- Khi tải lại cùng tab, tài khoản và Project: khôi phục panel/history; nếu có
  lượt đang chạy thì đọc trạng thái qua GET rồi nối SSE nếu lượt còn hiệu lực;
  mất/kết thúc stream thì chuyển sang GET định kỳ.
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
   mất stream, đọc `GET /api/ai/v1/chat/turns/{turn_id}` và theo dõi tiếp bằng
   GET định kỳ nếu còn chạy. Hủy gọi `POST /api/ai/v1/chat/turns/{turn_id}/cancel`.
3. **Hiển thị kết quả:** schema hiện có ba loại `answer`, `clarification` và
   `plan`. Văn bản trả lời của agent (`entry.role === "assistant"` không phải lỗi)
   được render qua bộ Markdown thuần React/JSX an toàn (`ChatMarkdown`: heading,
   danh sách, bảng, code block, blockquote, in đậm/nghiêng và chỉ mở liên kết
   `http`/`https`/`mailto`, không chuyển HTML thô thành DOM). Với câu trả lời
   thống kê, `answer` có thể kèm `visualizations` có cấu trúc (`kpi_grid`, `chart`
   SVG/Tailwind gồm `bar`/`horizontal_bar`/`donut`/`stacked_bar`, và `table`);
   panel UAssistant hỗ trợ kéo viền đổi kích thước (chiều rộng/chiều cao, lưu tạm theo phiên `sessionStorage` chứ không đưa vào `localStorage`) để xem dashboard nhiều biểu đồ hoặc thu gọn nhường chỗ cho bảng Kanban/Backlog. Câu hỏi làm rõ hoặc gợi ý chọn nhanh chỉ trở thành lượt tiếp theo
   sau khi người dùng gửi (prompt chọn gợi ý chỉ dùng nhãn hiển thị, không gắn giá trị ID nội bộ). Toàn bộ văn bản câu trả lời, bảng/biểu đồ và nhãn hiển thị của trợ lý đều đi qua lớp làm sạch để thay hoặc ẩn UUID kỹ thuật còn sót. Không gọi API ghi Work từ kết quả làm rõ.
4. **Xem và sửa kế hoạch — Đã triển khai trong source:** tải kế hoạch hiện
   hành; hiển thị hành động, bản xem trước gọn cho thao tác tạo mới (ẩn trường
   trống, phân giải tên trạng thái/chu kỳ/công việc/thành viên từ dữ liệu
   workspace — `RealProjectLayout` đồng bộ thêm nhãn từ workspace khi mở chat ở ngoài Board/Backlog — và dùng nhãn tiếng Việt trung tính khi chưa tra được thay cho mã ID rút gọn, đồng thời gỡ thẻ HTML định dạng cơ bản sang văn bản thuần an toàn) cùng
   so sánh Trước/Sau cho thao tác cập nhật, và thời hạn. Cho sửa tiêu đề
   công việc, tên chu kỳ, nội dung bình luận trong bản nháp; chỉ bấm **Lưu sửa**
   mới gọi `POST /api/ai/v1/chat/plans/{plan_id}/revisions`. Không bỏ hành động
   nếu còn phụ thuộc/tham chiếu hoặc nếu đó là hành động cuối. Phần Trước/Sau
   vẫn thuộc bản đã kiểm tra, không giả định bản nháp đã được backend xác nhận.
   Revision thành công thay thẻ hiện tại bằng kế hoạch mới; lỗi giữ bản nháp.
5. **Áp dụng — Đã triển khai trong source:** khi kế hoạch sạch (không có sửa đổi
   nháp chưa lưu), còn hạn và chưa áp dụng, nút **Áp dụng** được mở. Web gửi
   `POST /api/work/projects/{project_id}/chat-plans/apply/` với `{plan_id,
   version, digest}` và header `Idempotency-Key` bền vững trong
   `sessionStorage` (`pendingApply`) để thử lại an toàn khi mất kết nối/F5, đồng
   thời đối soát `AI_OPERATION_CONFLICT` bằng `GET .../chat-plans/{plan_id}/receipt/`.
   Work gọi nội bộ `POST /api/ai/v1/internal/chat/plans/{plan_id}/verify`, khóa dự
   án/mục tiêu, kiểm lại quyền và `source_versions`, thực thi nguyên tử toàn bộ
   hành động trong một transaction rồi trả biên nhận; khi commit hoặc gặp
   `VERSION_CONFLICT`, Web tự động invalidate cache Work/StudentFlow/MyWork. Khối
   test đơn vị/MSW và contract PostgreSQL (`FakeChatPlans`) đã chạy pass; nghiệm
   thu xuyên container với AI/LLM thật **Chưa xác minh**.

### Thông báo lỗi chat — Đã triển khai trong source

Web phân loại lỗi gửi/sửa/tải lại theo mã nghiệp vụ trước khi dùng trạng thái
HTTP, để lỗi lượt đang chạy, phiên không khớp và dữ liệu đã thay đổi có thông
báo phù hợp. Thông báo từ API chỉ được dùng sau khi bỏ khoảng trắng đầu/cuối,
kiểm tra không rỗng, không quá 400 ký tự và không chứa dấu hiệu chẩn đoán nội
bộ như traceback, exception, câu truy vấn SQL, URL hoặc dòng stack trace.
Thông báo không hợp lệ dùng câu dự phòng theo thao tác. Lỗi kết nối không có
mã nghiệp vụ giữ thông báo kết nối chung.

Lỗi HTTP/SSE giữ mã, nguyên nhân, khả năng thử lại và request ID; HTTP header
được ưu tiên hơn body cho request ID/thời gian chờ. `ApiError.retryable` là
`true`, `false` hoặc `null` (chưa biết), không ép chuỗi thành boolean.
SSE dùng `status_code` hợp lệ khi có; tương thích máy chủ cũ bằng ánh xạ các
mã hết phiên, mất quyền và không tìm thấy lượt thành 401/403/404.
Phiên chat xóa hội thoại và dữ liệu lưu tạm khi
gặp lỗi quyền/xác thực, không tiếp tục đọc GET. Các lỗi SSE khác có mã được
hiển thị sau chuẩn hóa trong khi Web vẫn đối soát cùng lượt bằng GET.

POST chưa rõ kết quả được thử lại với cùng đầu vào và khóa chống gửi trùng.
Lượt đã thất bại chỉ có nút Thử lại khi `retryable=true` rõ ràng: thao tác
này tạo khóa/lượt mới từ bản chụp đầu vào ban đầu (history, target, session,
Project), giữ một tin nhắn người dùng và không thêm lỗi cũ vào history.
`false` không có nút thử lại, thiếu metadata không tự cho gửi lại lượt đã
thất bại. Nút chờ hết `Retry-After` trước khi cho thao tác.

Bản chụp tùy chọn nằm trong dữ liệu `sessionStorage` phiên bản 1 và còn giữ
trong khi lượt queued/running, dù yêu cầu POST đã được nhận. Khi khôi phục,
kiểm tra Project, session và tin nhắn gốc; bỏ bản chụp sai, bị lược hoặc vượt
giới hạn. Không tự gửi lại/áp dụng sau F5. Thành công, hủy, hết hạn, gửi tin
mới, phiên mới, mất quyền hoặc dispose xóa bản chụp trong bộ nhớ; dữ liệu
đã lưu còn hợp lệ phục vụ thao tác thủ công sau tải lại trang.

Thẻ đề xuất hiển thị lỗi đã chuẩn hóa từ phiên chat hoặc thông báo API đã
qua bộ lọc trên cho thao tác lưu sửa, tải lại và áp dụng. Lỗi `Error` thô
dùng câu dự phòng; bản nháp vẫn giữ sau lỗi lưu sửa. Kiểm chứng bằng test đơn
vị và giao diện tại [chatSession.test.ts](../../apps/web/src/features/agent-chat/chatSession.test.ts),
[ChatPlanCard.test.tsx](../../apps/web/src/features/agent-chat/ChatPlanCard.test.tsx)
và [endpoints.test.ts](../../apps/web/src/lib/api/chat/endpoints.test.ts);
luồng API/LLM thật **Chưa xác minh**.

Mã nguyên nhân được ưu tiên khi chọn thông báo dự phòng: `BUDGET_EXCEEDED`
hướng dẫn thu gọn hoặc chia nhỏ yêu cầu và tắt gửi lại nguyên nội dung;
`RATE_LIMITED` hướng dẫn chờ hoặc giảm số lượt đang chạy. Lỗi dữ liệu cũ,
không lấy được dữ liệu, dữ liệu không hợp lệ và chưa kiểm chứng được phiên
có thông báo riêng. `AUTH_UNAVAILABLE` không làm mất hội thoại như khi phiên
đã hết hạn. Quy tắc HTTP và nguyên nhân tại
[kết nối AI](../ai-service/service-integration.md#lỗi-và-dữ-liệu).

## 6. Checklist migration và phụ thuộc

1. **Chốt contract apply Work và context thật của AI** trước khi nghiệm thu
   production: xác định request/response, idempotency, receipt, quy tắc quyền,
   stale plan/version, lỗi một phần và nguồn context. Không tự đặt URL/schema
   trong Web khi contract còn thiếu.
2. **Đã triển khai trong source:** khung panel và phiên Web theo mục 3–4.
   Test dùng dữ liệu giả không chứng minh context, auth hoặc apply thật hoạt động.
3. **Đã triển khai trong source:** nối các lượt chat theo contract ở mục 5:
   gửi, SSE/GET dự phòng, hủy,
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
   hiện hành, áp dụng Work theo contract và receipt thực tế. Chat chạy tạm trong
   process API; không có dispatcher/Celery worker của pipeline request cũ.

## 7. Tiêu chí nghiệm thu giao diện và phần còn chờ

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
- **Đã triển khai trong source:** kế hoạch sửa tạo revision mới; nút **Áp dụng**
  gửi đúng `plan_id`, `version`, `digest` của preview sạch hiện tại kèm
  `Idempotency-Key` đến contract Work (`contracts/api/work-service.yaml`), không
  chạy fallback CRUD từng action.
- **Chưa xác minh runtime thật:** kiểm thử E2E xuyên container với Identity/Work/AI
  Service và LLM thật; cần quan sát request xác nhận thao tác AI tạo/sửa kế hoạch đi qua chat API và chỉ sau thao tác **Áp dụng** mới gọi `POST /api/work/projects/{project_id}/chat-plans/apply/` (Work tự xác minh nội bộ với AI).

## Tài liệu đối chiếu

- [Kế hoạch chatbot và quyết định backend](../ai-service/plans/chatbot-agent.md)
- [Vòng đời lượt chat](../ai-service/request-lifecycle.md#đọc-trạng-thái-sse-và-hủy)
- [Contract AI Chat v1](../../contracts/api/ai-chat-v1.yaml)
- [Tích hợp API Web: hiện trạng chat AI](api-integration.md#ai-service-phase-1617)
