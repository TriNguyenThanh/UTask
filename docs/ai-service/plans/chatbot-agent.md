# Kế hoạch phát triển chatbot agent hỗ trợ dự án

**Trạng thái: Thiết kế mục tiêu.** Cập nhật ngày 05/12/2026 theo yêu cầu chỉ sử
dụng chức năng AI thông qua agent trong chatbox. Tài liệu này là nguồn chuẩn cho
phạm vi sản phẩm, trách nhiệm AI/Work và thứ tự chuyển đổi. Chi tiết giao diện
và việc thay các nút AI nằm trong [kế hoạch Web](../../web/ai-chatbot-plan.md).
Hiện trạng source được đối chiếu riêng ở mục 3; kế hoạch không xác nhận hệ thống
đã chạy đầu cuối hoặc đã được triển khai lên staging.

## 1 Mục tiêu và các quyết định đã chốt

Người dùng nhập yêu cầu bằng ngôn ngữ tự nhiên. Agent tự đọc dữ liệu được phép,
làm rõ thông tin còn thiếu, trả lời hoặc chuẩn bị kế hoạch thay đổi. Người dùng
xem trước và duyệt cả kế hoạch một lần; Work kiểm tra quyền, quy tắc nghiệp vụ
và thực hiện đúng nội dung đã duyệt.

**Chatbox là cửa vào duy nhất của các chức năng AI trên sản phẩm.** Tạo backlog,
phân rã task, phân tích rủi ro, đề xuất phân công hoặc lập Sprint đều bắt đầu
từ tin nhắn gửi cho agent. Giao diện không còn các nút hoặc hộp thoại riêng tự
gửi yêu cầu phân tích AI. Người dùng xem, yêu cầu sửa và xác nhận đề xuất ngay
trong khung chat; kết quả ghi dữ liệu phải được Work trả về.

Các quyết định về sản phẩm:

- Một phiên chat làm việc trong **một Project**. Khi mở từ Task hoặc Sprint,
  đối tượng đó là ngữ cảnh ban đầu trong cùng Project.
- Bản đầu hướng tới trợ lý dự án đầy đủ: tìm kiếm, tạo và sửa task, phân rã,
  phân công, lập Sprint, cập nhật hàng loạt, bình luận và báo cáo.
- Các thao tác tạo/sửa công việc thủ công thông thường vẫn có giao diện riêng.
  Yêu cầu chuyển sang chat áp dụng cho tính năng AI, không buộc người dùng phải
  dùng AI để quản lý công việc bằng tay.
- Các nút mở chat, gửi, dừng lượt, chọn câu trả lời làm rõ và duyệt kế hoạch
  nằm trong trải nghiệm hội thoại. Gợi ý câu hỏi chỉ điền nội dung để người
  dùng gửi; không âm thầm gọi API request v1 hoặc một luồng AI thứ hai.
- Agent phải hỏi lại khi thiếu thông tin tối thiểu, có dữ liệu mâu thuẫn hoặc
  chưa xác định duy nhất đối tượng. Không tự bịa dữ liệu để hoàn thành yêu cầu.
- **Không lưu lịch sử chat lâu dài.** Nội dung hội thoại chỉ tồn tại trong
  tab trình duyệt đang mở (RAM hoặc `sessionStorage` theo tab để giữ trạng thái
  khi tải lại trang); đóng tab, đăng xuất hoặc đổi Project sẽ xóa phiên và bắt
  đầu phiên mới.
- AI chỉ đọc và tạo đề xuất. Người dùng duyệt thay đổi; Work sở hữu việc ghi
  dữ liệu và kết quả thực thi. Quyền hiện hành của người dùng tiếp tục áp dụng.
- Giữ các thành phần API, dispatcher và Celery worker của AI cùng các kết nối
  Identity/Work/Integration theo chức năng cần dùng. Việc thay điểm thao tác
  trên giao diện không phải quyết định loại bỏ xử lý nền hoặc dữ liệu thật.

Ví dụ: người dùng nhắn “Lập backlog cho đăng nhập GitHub” → agent đọc Project,
hỏi lại nếu thiếu yêu cầu → hiển thị các task đề xuất → người dùng nhắn “bỏ mục
thứ ba” → agent tạo bản kế hoạch mới → người dùng duyệt bản đã xem → Work áp
dụng và trả biên nhận → chat hiển thị kết quả, Board/Backlog cập nhật.

Ranh giới kỹ thuật tiếp tục theo [kiến trúc AI](../architecture.md),
[kết nối service](../service-integration.md),
[vòng đời request](../request-lifecycle.md) và
[quyền sở hữu dữ liệu](../../system/data-ownership.md).

## 2 Những việc agent có thể hỗ trợ

Toàn bộ bảng dưới đây là phạm vi chức năng mục tiêu. Các thao tác ghi đều cần
bản xem trước và xác nhận áp dụng của người dùng.

| Nhóm chức năng | Ví dụ yêu cầu | Kết quả mong muốn |
| --- | --- | --- |
| Tìm kiếm và hỏi đáp | “Những việc của tôi sắp quá hạn?” | Lọc task theo người phụ trách, hạn, trạng thái; trả danh sách có liên kết và nêu phạm vi dữ liệu. |
| Tạo backlog | “Lập backlog cho chức năng đăng nhập bằng GitHub.” | Đề xuất task, tiêu chí nghiệm thu, ưu tiên, ước lượng và phụ thuộc để người dùng chỉnh sửa. |
| Phân rã task | “Chia task này thành các việc nhỏ.” | Đọc task cha và phụ thuộc; đề xuất subtask có mục tiêu và tiêu chí nghiệm thu. |
| Chỉnh sửa task | “Viết rõ tiêu chí nghiệm thu cho các task thanh toán.” | Hiển thị các trường trước và sau khi sửa trên đúng những task đã xác định. |
| Điều phối nhóm | “Đề xuất phân công backlog tuần này.” | Dùng thành viên, phân công và khối lượng hiện có; giải thích phương án và thông tin còn thiếu. |
| Quản lý Sprint | “Lập Sprint hai tuần cho chức năng checkout.” | Đề xuất mục tiêu, ngày và danh sách task; hỗ trợ bắt đầu hoặc kết thúc Sprint khi được yêu cầu rõ. |
| Cập nhật hàng loạt | “Đổi ưu tiên các task này thành cao.” | Chốt danh sách đối tượng và thay đổi cụ thể; cho xem, sửa hoặc bỏ từng mục trước khi duyệt. |
| Bình luận | “Tóm tắt vướng mắc và đăng vào task này.” | Soạn bình luận, hiển thị nơi đăng và người được nhắc tên trước khi gửi. |
| Báo cáo và rủi ro | “Sprint đang chậm ở đâu?” | Giải thích số liệu Work, dẫn nguồn và thời điểm, nêu giới hạn rồi đề xuất hướng xử lý. |
| Hoạt động GitHub | “Các PR gần đây liên quan gì đến tiến độ?” | Đọc context được Integration cho phép; phân biệt hoạt động repository với liên kết task đã xác nhận. |

Agent hiểu yêu cầu tiếp nối trong phiên như “bỏ mục thứ ba”, “giữ deadline”
hoặc “giao hai việc đầu cho Nam”. Khi tham chiếu không còn rõ, agent hỏi lại.
Đề xuất phân công không suy diễn kỹ năng hoặc năng lực cá nhân từ số commit.

Xóa dữ liệu, quản trị thành viên, thao tác ghi GitHub, viết code trong
repository, đọc tệp đính kèm và nhắc việc theo lịch thuộc hướng mở rộng sau bản
đầu. Phiên chat không thực hiện thay đổi xuyên Project.

## 3 Nền hiện có và khoảng trống

Phạm vi bằng chứng của bảng là source, cấu hình và contract ở worktree hiện
tại ngày 05/12/2026, có các thay đổi chưa commit. Đã đọc đường đi Web → AI →
Work và các test chat liên quan; lượt sửa tài liệu này không chạy test hay gọi
LLM/service thật. Các bằng chứng nghiệm thu trước đó tiếp tục theo
[checkpoint](../checkpoint.md), không suy ra đã nghiệm thu thay đổi hiện tại.
Context là ngữ cảnh nghiệp vụ được chọn cho yêu cầu; domain tool là công cụ
đọc dữ liệu theo phạm vi nghiệp vụ đã được cấp quyền.

| Thành phần | Hiện trạng | Phần cần bổ sung |
| --- | --- | --- |
| API chat | **Một phần:** [chat routes](../../../apps/ai-service/src/api/chat_routes.py) và [contract chat](../../../contracts/api/ai-chat-v1.yaml) đã có gửi/đọc/hủy lượt, SSE, đọc/sửa kế hoạch và xác minh kế hoạch nội bộ trong source. | Nối Web và Work; nghiệm thu phiên/quyền/dữ liệu thật. Không viết lại giao thức chat từ đầu. |
| Agent chat | **Một phần:** [application chat](../../../apps/ai-service/src/application/chat.py) chạy lượt tạm trong API; [runtime chat](../../../apps/ai-service/src/infrastructure/chat_runtime.py) trả `answer`, `clarification` hoặc `plan`. | Nghiệm thu hội thoại tiếp nối và toàn bộ năng lực mục 2 với dữ liệu thật. |
| Context chat | **Một phần:** [tool pool](../../../apps/ai-service/src/context/chat_tools.py) và [REST adapter](../../../apps/ai-service/src/infrastructure/chat_context_http.py) đọc chín domain Work theo Project; [bootstrap](../../../apps/ai-service/src/infrastructure/chat_bootstrap.py) chọn REST khi `MOCK_TEST=false`, fixture khi mock bật. Work mở rộng additive context route và kiểm `chat_context` theo Project. | Runtime Work/AI thật, Web và áp dụng kế hoạch chat vẫn cần nghiệm thu/hoàn thiện; chat REST hiện không đọc GitHub qua Integration. |
| Áp dụng tại Work | **Đã triển khai trong source:** endpoint `POST /api/work/projects/{project_id}/chat-plans/apply/` và `GET .../receipt/` tại [dịch vụ áp dụng](../../../apps/core-service/apps/projects/services/ai_plans.py), adapter `RemoteChatPlans` tại [adapter AI](../../../apps/core-service/infrastructure/ai.py) và [contract Work](../../../contracts/api/work-service.yaml) xác minh `plan_id`/`version`/`digest`, kiểm quyền/`source_versions` và thực thi nguyên tử 7 loại hành động trong một transaction cùng biên nhận chống gửi trùng. Runtime xuyên container với LLM thật **Chưa xác minh**. | Nghiệm thu E2E xuyên container với Identity, AI Service và LLM thật. |
| Web | **Đã triển khai trong source:** panel UAssistant theo [demo](../../web/demos/chatbot-agent/README.md) và nút **Áp dụng** trong [thẻ kế hoạch](../../../apps/web/src/features/agent-chat/ChatPlanCard.tsx) nối Work endpoint với `Idempotency-Key` và làm mới cache dự án. | Nghiệm thu E2E trên trình duyệt với backend thật. |
| Thực thi nền và lưu trữ | **Đã triển khai trong source:** chat dùng `asyncio.create_task()` trong API; [kế hoạch chat](../../../apps/ai-service/src/infrastructure/chat_plans.py) lưu PostgreSQL. Worker/dispatcher/completion cũ đã gỡ. | Nghiệm thu giới hạn RAM/TTL; nếu cần queue bền vững thì thiết kế và triển khai riêng, không coi là đã có. |
| Cấu hình triển khai | Chat luôn khởi tạo; [Settings](../../../apps/ai-service/src/config.py) chọn REST khi `MOCK_TEST=false`, fixture khi development/test bật mock. REST luôn cần Bearer và service key. | Nghiệm thu dữ liệu và quyền thật; recreate container khi đổi env. |

Hai thao tác cần chú ý khi thiết kế thử lại là
[tạo Sprint](../../../apps/core-service/apps/sprints/views/lifecycle.py) và
[tạo bình luận](../../../apps/core-service/apps/collaboration/services/comments.py):
chưa có cơ chế biên nhận tương đương ở các entry point này. Kế hoạch được duyệt
cần có biên nhận ở Work bao phủ cả hai để mất response không tạo dữ liệu trùng.

### Trạng thái gỡ pipeline cũ

Ngày 05/12/2026, pipeline request-analysis/verify-proposal, Core apply cũ,
Web caller và các process AI worker/dispatcher đã gỡ. Không còn cờ bật chat,
cờ tắt xác thực service hoặc cờ bật request cũ. Lịch sử migration và dữ liệu
cũ được giữ nguyên; không tự phục hồi hoặc di chuyển request đang có.

Chat chạy tạm trong API; không có hàng đợi chat bền vững. Gỡ pipeline không
đồng nghĩa đã nối Web chat hoặc Work apply kế hoạch. Hai phần đó vẫn là mục
tiêu cần triển khai và nghiệm thu riêng.

`MOCK_TEST=true` chỉ phục vụ demo và kiểm thử. Với `MOCK_TEST=false`, source
chọn adapter REST Work; mọi request luôn cần service key hợp lệ cùng Bearer
actor, phiên và quyền Work hiện hành. Chat REST không có tool GitHub vì chưa có
adapter chat qua Integration. Trong mock, tool GitHub chỉ được gắn khi
`AI_GITHUB_CONTEXT_ENABLED` và
`MOCK_TEST=true`. Không dùng fixture thay dữ liệu dự án để nghiệm thu chat thật.

## 4 Hỏi lại khi thiếu thông tin và ngăn bịa dữ liệu

### Kiểm tra thông tin tối thiểu

Mỗi thao tác phải có danh sách dữ liệu bắt buộc và quy tắc kiểm tra xác định,
bám theo contract và service nghiệp vụ. Prompt hướng dẫn agent không thay thế
việc kiểm tra này trong application và bộ kiểm tra kế hoạch.

Agent đọc context được phép trước khi hỏi những dữ kiện đã có trong hệ thống.
Nếu một giá trị bắt buộc vẫn thiếu, mâu thuẫn, quá cũ hoặc chưa xác định duy
nhất, agent dừng việc hoàn thiện kế hoạch và chuyển sang **chờ làm rõ**.
Không thực hiện phần ghi của yêu cầu khi còn thông tin bắt buộc chưa được chốt.

| Thao tác | Thông tin phải được xác định trước khi lập kế hoạch hoàn chỉnh |
| --- | --- |
| Tạo task hoặc backlog | Project, mục tiêu/nội dung đủ rõ và các trường bắt buộc của thao tác tạo. |
| Phân rã task | Task cha duy nhất và mục tiêu phân rã; hỏi giới hạn cụ thể nếu yêu cầu phụ thuộc vào giới hạn đó. |
| Sửa hoặc chuyển trạng thái | Task hoặc tập task duy nhất, trường cần đổi, giá trị/trạng thái đích và phiên bản hiện hành. |
| Phân công | Task cụ thể, thành viên hợp lệ; tên trùng phải được người dùng phân biệt. |
| Đổi deadline | Tập task cụ thể và ngày mới rõ ràng; chuẩn hóa ngày tương đối theo `Asia/Ho_Chi_Minh`. |
| Lập hoặc thay đổi Sprint | Mục tiêu thao tác, Sprint hiện có hoặc dữ liệu tạo mới; ngày và phạm vi task khi thao tác yêu cầu. Khi kết thúc phải chốt cách xử lý việc còn dang dở. |
| Đăng bình luận | Đối tượng nhận bình luận, nội dung cuối và danh sách nhắc tên hợp lệ nếu có. |

Các trường kỹ thuật như ID và phiên bản phải lấy từ nguồn đã xác minh. Người
dùng không phải tự nhập UUID hoặc phiên bản nếu tool có thể lấy được chúng.

### Cách hỏi và tiếp tục

- Nêu đúng thông tin còn thiếu và lý do cần nó; gom các câu hỏi liên quan trong
  một lượt khi có thể.
- Gợi ý lựa chọn từ kết quả đọc thật; không tạo tên người, task hoặc Sprint để
  làm lựa chọn mẫu trong một câu hỏi nghiệp vụ.
- Câu trả lời làm rõ chỉ bổ sung dữ liệu. Nó không được coi là xác nhận áp dụng.
- Khi người dùng đổi ý, cập nhật yêu cầu và kiểm tra lại những dữ kiện chịu ảnh
  hưởng trước khi tạo bản kế hoạch mới.
- Lỗi kết nối hoặc quyền truy cập không được biến thành kết luận “không có dữ
  liệu”. Thông báo vấn đề và bước tiếp theo phù hợp.

Ví dụ:

> Người dùng: “Giao task đó cho Nam.”
>
> Agent: “Bạn muốn giao task nào? Mình cũng tìm thấy hai thành viên tên Nam;
> vui lòng chọn đúng người trong danh sách.”

Danh sách chọn trong giao diện phải chứa mã/tên đã đọc từ Work. Nếu đã biết
task hiện tại thì chỉ hỏi phần thành viên còn mơ hồ.

### Thông tin tùy chọn và nội dung đề xuất

Thông tin tùy chọn có thể để trống. Giá trị mặc định chỉ được dùng khi đã được
nghiệp vụ quy định và phải thể hiện trong bản xem trước. Không đặt thêm trường
bắt buộc chỉ để agent có đủ dữ liệu suy đoán.

Các nội dung được yêu cầu sáng tạo như backlog, tiêu chí nghiệm thu và ước
lượng phải ghi rõ là **đề xuất**. Phân biệt giá trị đã có, thông tin người dùng
cung cấp, mặc định nghiệp vụ và gợi ý AI. Đề xuất vẫn phải qua người dùng duyệt;
không trình bày nó như số liệu thực tế đã được xác minh.

## 5 Luồng hội thoại và áp dụng kế hoạch

```mermaid
flowchart TD
    U[Người dùng gửi yêu cầu trong chatbox] --> A[Agent đọc context được phép]
    A --> V{Đủ thông tin tối thiểu?}
    V -->|Chưa đủ hoặc mơ hồ| Q[Hỏi người dùng làm rõ]
    Q --> U
    V -->|Đủ| R{Dạng kết quả}
    R -->|Trả lời| T[Chat hiển thị câu trả lời và nguồn]
    R -->|Kế hoạch thay đổi| P[Người dùng xem sửa và duyệt trong chat]
    P --> W[Work xác minh và kiểm tra quyền]
    W --> C[Thực thi transaction và lưu receipt]
    C --> F[Chat hiển thị kết quả Work và cập nhật giao diện]
```

### Phân công trách nhiệm

- **Web** giữ hội thoại trong phiên, gửi yêu cầu, hiển thị nguồn dữ liệu và bản
  xem trước, chuyển xác nhận của người dùng tới Work.
- **AI application** xác thực, quản lý lượt chạy, kiểm tra dữ liệu tối thiểu,
  chuẩn hóa kết quả và lưu kế hoạch có cấu trúc khi đủ điều kiện.
- **Dispatcher và worker** thực hiện việc giao/chạy tác vụ nền của AI theo
  contract xử lý đã chốt. Giữ ranh giới API → điều phối → thực thi; cách truyền
  đầu vào chat tạm là hạng mục cần chốt ở mục 6. Nhánh chat trong API hiện tại
  chỉ là nền đã có cho demo, không phải bằng chứng đã nối Celery cho chat.
- **ADK workflow và agent** hiểu yêu cầu, chọn domain tools, hỏi làm rõ hoặc đề
  xuất trong giới hạn. Một agent điều phối là mặc định cho bản đầu.
- **Context Layer** gọi các adapter REST được giới hạn; Work/Integration xác
  minh quyền và cung cấp dữ liệu hiện hành. Các chỉ số nguồn được tính ở Work.
- **Work** xác minh bản kế hoạch đã duyệt, kiểm tra quyền và ghi dữ liệu thông
  qua service nghiệp vụ; lưu receipt (biên nhận kết quả) cùng thay đổi.

Khi mở rộng tool, bổ sung tối thiểu mã task, tên hiển thị thành viên được phép,
người phụ trách, trạng thái hợp lệ, phiên bản và quyền theo action. Lấy dữ liệu
theo bộ lọc và phân trang; không coi một trang hoặc context bị cắt là toàn bộ
Project. Giữ rõ đơn vị capacity/workload, không quy đổi giờ và điểm ước lượng
khi chưa có quy tắc nghiệp vụ.

### Duyệt đúng bản kế hoạch

Kế hoạch chứa các action (thao tác) được định kiểu, đối tượng đích, giá trị
trước/sau, phụ thuộc giữa các bước và phiên bản nguồn. Người dùng được sửa hoặc bỏ mục;
mỗi thay đổi tạo một bản kế hoạch mới và phải kiểm tra lại tính đầy đủ.

Xác nhận áp dụng gắn với người dùng, Project, phiên bản kế hoạch và nội dung
cụ thể đã xem. Khi xác nhận, Work gọi AI để xác minh bản kế hoạch bất biến.
Model không được tự tạo trạng thái “đã được người dùng duyệt”.

Nút duyệt trong chat gửi hành động xác nhận có cấu trúc của người dùng tới
Work, gắn `plan_id`, `version`, `digest` và khóa chống gửi trùng. Một câu “đồng
ý” trong history hoặc kết quả LLM không thay thế xác nhận đó. Nếu hỗ trợ người
dùng nhắn để duyệt, giao diện vẫn phải chốt đúng bản kế hoạch và chuyển qua
cùng cơ chế xác nhận; model không tự gọi công cụ ghi dữ liệu.

Với bản đầu chỉ ghi dữ liệu Work trong một Project, thực hiện cả kế hoạch
trong một transaction (giao dịch nguyên tử): một bước lỗi thì không áp dụng kế
hoạch. Lời gọi AI và các lời gọi mạng khác diễn ra trước transaction. Work kiểm tra lại quyền và
phiên bản hiện hành trong transaction, xử lý các ID được tạo ở bước trước và
thứ tự phụ thuộc. Các bước nối tiếp trên cùng đối tượng phải dùng phiên bản
nội bộ sau thay đổi tương ứng, tránh tự gây xung đột.

Receipt là biên nhận kết quả, đi cùng cơ chế idempotency để gửi lại không thực
hiện trùng. Khi có xung đột dữ liệu, trả kết quả cần xem lại; agent đọc lại và
tạo kế hoạch mới để người dùng duyệt. Chỉ nói “đã tạo/đã cập nhật” khi có receipt
thành công từ Work. Mất response sau commit phải tra receipt trước khi thử lại.

## 6 Chat tạm thời và dữ liệu cần lưu

### Nội dung hội thoại

Web giữ các lượt gần đây, `session_id`, tham chiếu đối tượng và ID lượt/kế
hoạch đang theo dõi trong bộ nhớ của phiên đang mở, và được phép lưu tạm vào
`sessionStorage` theo phạm vi tab (khóa theo tài khoản và Project) để khôi phục
khi tải lại trang (F5), kèm bước nối lại trạng thái lượt chạy hoặc kế hoạch còn
hạn từ AI. Không ghi chat vào `localStorage` hoặc `IndexedDB`. Đóng tab, đăng
xuất, hết phiên hoặc đổi Project phải xóa dữ liệu chat khỏi bộ nhớ và
`sessionStorage`; khi tải lại trang nếu tài khoản hoặc Project không khớp phải
xóa ngay. Không có danh sách lịch sử dài hạn để mở lại cuộc chat cũ sau khi đóng
tab.

Backend chỉ xử lý nguyên văn tin nhắn, phần lịch sử được gửi kèm và câu trả lời
hội thoại trong bộ nhớ tạm của lần xử lý. Không ghi chúng vào database, log,
trace, kết quả job hoặc sự kiện bền vững. Context từ service khác tiếp tục
được đọc khi cần; câu trả lời cũ không phải bằng chứng về dữ liệu hay quyền.

### Dữ liệu thực thi

AI được giữ thông tin tối thiểu phục vụ lượt chạy và kế hoạch: owner, Project,
trạng thái, ngân sách, khóa chống trùng, dữ liệu hành động có cấu trúc, phiên
bản và hạn dùng của kế hoạch. Work giữ receipt và lịch sử thay đổi nghiệp vụ.
Tiêu đề/mô tả task hoặc nội dung bình luận đã duyệt là dữ liệu của hành động,
không phải bản sao toàn bộ transcript. Dữ liệu cấu trúc không được dùng làm
nơi chứa lại lịch sử chat.

Nguồn chuẩn cho kết quả ghi là Work. AI chỉ tiếp nhận tham chiếu hoặc kết quả
đã xác minh qua adapter; không tin một thông báo “thành công” do trình duyệt
gửi lên. Mở phiên mới có thể tra trạng thái thao tác bằng request/operation ID
hợp lệ nếu còn quyền, nhưng không phục hồi hội thoại cũ.

Chính sách trên áp dụng cho luồng chat mới. API request v1 hiện lưu payload và
response theo [vòng đời request](../request-lifecycle.md); không tự đưa tin nhắn
chat vào persistence đó rồi coi là đã đáp ứng yêu cầu không lưu lịch sử.

### Khoảng trống cần giải quyết trước triển khai

Pipeline Celery hiện giao UUID request và đọc dữ liệu từ persistence. Cần đặc
tả cơ chế chuyển đầu vào chat tạm từ API sang bộ phận thực thi (executor), thời
điểm xóa và hành vi khi mất bộ nhớ trước khi nối luồng chat vào pipeline. Không đưa raw chat vào
payload bền vững hoặc dùng lại Redis có snapshot/AOF (cơ chế ghi dữ liệu xuống
đĩa) rồi giả định dữ liệu chỉ ở bộ nhớ. Nếu đầu vào tạm mất, lượt xử lý phải báo
không hoàn thành và yêu cầu gửi lại; không dựng lại yêu cầu bằng suy đoán.

Hạng mục này cần chốt trước khi thay executor chat bằng dispatcher/Celery.
Đặc tả phải chỉ rõ nơi giữ đầu vào tạm, quyền lấy đầu vào của worker, tham
chiếu gửi qua broker, TTL, xóa khi hoàn tất/hủy và kết quả khi API/worker mất
process. Chỉ gửi ID qua queue chưa chứng minh transcript không bị lưu bền
vững. Không thêm kho dữ liệu/công nghệ mới khi chưa có quyết định kiến trúc.

Trước khi triển khai phải chốt TTL (thời hạn tồn tại) cho đầu vào tạm, hạn dùng
kế hoạch, thời hạn lưu metadata/receipt và kiểm tra việc xóa. Các giá trị này
thuộc cấu hình đã được đặc tả, không do mô hình tự quyết định. Chờ người dùng làm rõ hoặc duyệt
không giữ worker chạy hay gia hạn một vòng suy luận vô hạn.

## 7 Giao diện và giao thức cần bổ sung

- Khung chat bên Project/Task có thể mở rộng, hiển thị câu hỏi làm rõ, thẻ lựa
  chọn đối tượng, nguồn dẫn, bản so sánh và kết quả thực thi.
- Một lượt xử lý đang chạy trong mỗi phiên; chống gửi trùng và giới hạn tổng
  số lượt theo user. Có nút hủy xử lý và phân biệt hủy với đóng panel.
- Giới hạn số lượt và dung lượng lịch sử gửi kèm theo cấu hình. Nếu không đủ
  ngữ cảnh để xác định tham chiếu, hỏi lại; không âm thầm suy diễn phần bị bỏ.
- Giao thức lượt chat trả được ba dạng: câu trả lời, yêu cầu làm rõ, kế hoạch
  có cấu trúc. Làm rõ và duyệt áp dụng là hai thao tác riêng.
- API đọc trạng thái và hủy lượt chạy; API quản lý bản kế hoạch; API xác minh
  nội bộ AI đã có source cho bản mock theo [contract chat](../../../contracts/api/ai-chat-v1.yaml).
  API áp dụng và tra biên nhận kế hoạch chat ở Work cần được đặc tả riêng;
  không dùng các URL apply v1 như thể đã nhận kế hoạch chat.
- SSE (Server Sent Events, kênh cập nhật một chiều) gửi trạng thái an toàn và
  kết quả. Dùng streaming fetch có Bearer, không đặt JWT trong query string.
  Hỗ trợ reconnect bằng trạng thái/ID; không lưu transcript để replay.
- Chỉ lưu sự kiện tiến độ có cấu trúc khi cần phục hồi; loại tin nhắn, prompt,
  raw context và suy luận nội bộ khỏi sự kiện. Rà Nginx buffering, heartbeat,
  timeout và quyền truy cập stream trước khi bật.

Hủy trước khi có thay đổi nghiệp vụ phải ngăn việc tiếp tục tạo hoặc duyệt kế
hoạch. Work đã commit thì trả receipt thực tế; nút hủy không được báo rằng dữ
liệu đã được hoàn tác. Đóng panel chỉ ngừng hiển thị; không đồng nghĩa rollback.

### Chuyển các điểm gọi AI hiện tại sang chat

Chi tiết file Web và thao tác UI được quản lý tại
[kế hoạch Web](../../web/ai-chatbot-plan.md). Chuyển đổi phải hoàn thành cả hai
phía. Nút/hộp thoại và đường request cũ đã gỡ; phần chat thay thế còn phải
triển khai/nghiệm thu. Backend tiếp tục dùng workflow/domain tool chat theo
ngân sách và kiểm quyền; không mở lại một cửa gọi AI riêng cho Web.

Đường request cũ đã gỡ trong source và hợp đồng; migration/dữ liệu đã có
được giữ. Chat hiện chạy tạm trong API. Phần còn lại là nối giao diện chat,
Work apply kế hoạch và nghiệm thu runtime; không mở lại caller cũ.

## 8 Lộ trình triển khai và điều kiện hoàn thành

| Bước | Công việc | Điều kiện hoàn thành |
| --- | --- | --- |
| 1. Chốt phần chuyển đổi | Pipeline và caller cũ đã gỡ. Chốt contract xác nhận/apply/receipt Work và giới hạn thực thi lượt chat tạm. | Có ma trận chức năng cũ → yêu cầu trong chat, danh sách capability và quyền; không còn blocker contract cho phần bắt đầu triển khai. Không phải làm lại các route chat đã có. |
| 2. Hoàn thiện dữ liệu thật và thực thi | AI đã có adapter REST chat và cấu hình chọn theo `MOCK_TEST`; tiếp tục kiểm tra Work/AI thật và hoàn thiện xác minh plan/apply nguyên tử cùng receipt tại Work. Chat hiện chạy tạm trong API; queue bền vững chưa triển khai. | Không phụ thuộc fixture; không mất kiểm quyền/phiên; lỗi truyền đầu vào không lưu hoặc dựng lại transcript; mọi ghi dữ liệu qua Work. |
| 3. Hoàn thiện năng lực agent | Tái sử dụng phân tích/backlog/phân rã qua domain tools; bổ sung các hành động Task/Sprint/Comment theo contract; kiểm tra kế hoạch trước khi cho duyệt. | Các chức năng mục 2 đều bắt đầu bằng tin nhắn, biết hỏi lại và dẫn nguồn. Không mở lại endpoint AI độc lập cho UI. |
| 4. Nối Web chat và xác nhận | Tích hợp launcher/panel, session tạm, ba dạng kết quả, SSE, chỉnh kế hoạch, duyệt qua Work và cập nhật dữ liệu hiển thị. Web có thể phát triển với mock contract song song bước 2–3. | Duyệt đúng phiên bản; mất response tra receipt; F5/ẩn/hủy/đổi Project có hành vi rõ ràng. Mock UI không được báo như nghiệm thu thật. |
| 5. Thay điểm vào cũ và chuyển cấu hình | Đã gỡ các nút/dialog, caller và apply tuần tự AI cũ. Tiếp tục nối điểm vào chat và cập nhật docs/contract theo thay đổi thực tế. | Trên UI chỉ chat khởi phát AI; thao tác thủ công vẫn dùng được. Chat vẫn thực thi trong API sau khi gỡ pipeline cũ. |
| 6. Nghiệm thu và bật môi trường thật | Chạy kịch bản mục 9 với Web/Identity/Work/AI thật; thêm Integration theo chức năng GitHub; kiểm provider, SSE/gateway, quyền, transaction và không lưu transcript. | Toàn bộ phạm vi bản đầu chạy đầu cuối, có bằng chứng phân biệt mock và thật; chỉ sau đó mới công bố hoàn tất chuyển đổi. |

Nếu bước Work hoặc persistence cần đổi schema, đặc tả migration trước khi
triển khai; tài liệu này không thêm schema giả vào `contracts/`. Triển khai
contract/backend tương thích trước rồi nối Web và nghiệm thu môi trường thật;
pipeline cũ đã gỡ. `MOCK_TEST=false` chọn adapter REST nhưng
không tự chứng minh Work/AI runtime, LLM, Web hoặc Work apply đã nghiệm thu.
Thay đổi biến đi qua
[pipeline môi trường](../../system/infrastructure/environment.md); không hardcode
cờ trong Compose và không tự tắt key/context mà chat cần.
Đo thời gian chờ/chạy, độ trễ tool, số lần gọi model/tool, token, câu hỏi làm
rõ, lỗi quyền, xung đột và tỷ lệ apply thành công. Log dùng ID và metadata được
phép; không ghi nội dung chat để đo các chỉ số này.

## 9 Kịch bản kiểm thử và nghiệm thu

- Không còn nút AI riêng trên Backlog/Task hoặc toolbar AI demo phát sinh một
  luồng riêng. Gửi yêu cầu AI từ giao diện chỉ đi qua chat; thao tác CRUD thủ
  công và nút duyệt trong chat vẫn dùng được.
- Từ chat thực hiện đầy đủ một luồng tạo backlog, phân rã task, hỏi đáp tiến
  độ/rủi ro và các hành động mục 2. Theo dõi network để bảo đảm Web không gọi
  `POST /api/ai/v1/requests` hoặc dùng cơ chế tạo từng mục qua API CRUD làm
  đường dự phòng khi áp dụng kế hoạch AI.
- Xác minh chat tiếp tục hoạt động sau khi gỡ pipeline cũ; không gọi module
  worker/dispatcher hoặc endpoint request đã gỡ.
- Thiếu trường bắt buộc phải hỏi lại và chưa ghi dữ liệu; không tự sinh ID,
  người phụ trách, ngày hoặc trạng thái để bù phần thiếu.
- Nhiều task/người trùng tên, thông tin mâu thuẫn, ngày tương đối và yêu cầu
  tiếp nối phải phân giải đúng hoặc hỏi lại. Thiếu trường tùy chọn không làm
  phát sinh câu hỏi không cần thiết.
- Phân biệt thông tin thật với đề xuất; số liệu tổng hợp không được tính từ một
  trang danh sách rồi kết luận cho toàn Project.
- Câu trả lời làm rõ không kích hoạt apply; duyệt bản cũ hoặc sửa payload sau
  duyệt bị từ chối. Bỏ mục phụ thuộc phải kiểm tra lại kế hoạch.
- Thành viên không thực hiện quyền điều phối của trưởng nhóm qua chat; kiểm
  tra mất quyền giữa đọc, duyệt và apply, cũng như ID ngoài Project.
- Transaction rollback toàn kế hoạch khi một bước lỗi; xử lý đúng phiên bản
  và phụ thuộc. Gửi lặp hoặc mất response sau commit không tạo trùng cả task,
  Sprint và bình luận.
- F5 trong cùng tab/tài khoản/Project khôi phục đúng phiên từ `sessionStorage`
  và nối lại trạng thái lượt/kế hoạch còn hạn; đóng tab/đăng xuất/đổi Project
  xóa sạch `sessionStorage` và state. Kiểm tra `localStorage`/`IndexedDB`,
  request payload/response bền vững, log/trace, job và SSE không giữ transcript.
- Mất dữ liệu tạm, worker/API lỗi, lỗi provider và reconnect phải báo đúng kết
  quả; không lấy lỗi mạng làm bằng chứng dữ liệu không tồn tại hoặc đã thành công.
- Nội dung task, bình luận hoặc lịch sử phía client không được dùng để mở rộng
  quyền, giả danh xác nhận hay vượt giới hạn model/tool/token/thời gian.

Unit và contract tests dùng fake xác định để kiểm các nhánh; kiểm thử transaction
và receipt dùng PostgreSQL thật. Nghiệm thu quyền/context/apply liên service,
gateway/SSE và chất lượng LLM được báo riêng. Hoàn thành kiểm tra tài liệu hoặc
graph không thay thế các bước nghiệm thu chức năng này.

**Phạm vi lượt cập nhật tài liệu 05/12/2026:** viết lại kế hoạch và các chỉ dẫn
liên quan; không sửa code, env, Compose, contract thực thi hoặc khởi động lại
container. Các kiểm thử ở mục này là tiêu chí cho lần triển khai tiếp theo,
không phải kết quả đã chạy trong lượt cập nhật tài liệu.
