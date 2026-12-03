# Kế hoạch phát triển chatbot agent hỗ trợ dự án

**Trạng thái: Thiết kế mục tiêu.** Cập nhật ngày 03/12/2026. Kế hoạch chuyển
trải nghiệm AI từ gửi một yêu cầu độc lập sang hội thoại hỗ trợ công việc trong
Project. Các khả năng mới bên dưới cần được đặc tả, triển khai và nghiệm thu;
không phải hợp đồng API đã có.

## 1 Mục tiêu và các quyết định đã chốt

Người dùng nhập yêu cầu bằng ngôn ngữ tự nhiên. Agent tự đọc dữ liệu được phép,
làm rõ thông tin còn thiếu, trả lời hoặc chuẩn bị kế hoạch thay đổi. Người dùng
xem trước và duyệt cả kế hoạch một lần; Work kiểm tra quyền, quy tắc nghiệp vụ
và thực hiện đúng nội dung đã duyệt.

Các quyết định về sản phẩm:

- Một phiên chat làm việc trong **một Project**. Khi mở từ Task hoặc Sprint,
  đối tượng đó là ngữ cảnh ban đầu trong cùng Project.
- Bản đầu hướng tới trợ lý dự án đầy đủ: tìm kiếm, tạo và sửa task, phân rã,
  phân công, lập Sprint, cập nhật hàng loạt, bình luận và báo cáo.
- Agent phải hỏi lại khi thiếu thông tin tối thiểu, có dữ liệu mâu thuẫn hoặc
  chưa xác định duy nhất đối tượng. Không tự bịa dữ liệu để hoàn thành yêu cầu.
- **Không lưu lịch sử chat lâu dài.** Nội dung hội thoại chỉ tồn tại trong
  tab trình duyệt đang mở (RAM hoặc `sessionStorage` theo tab để giữ trạng thái
  khi tải lại trang); đóng tab, đăng xuất hoặc đổi Project sẽ xóa phiên và bắt
  đầu phiên mới.
- AI chỉ đọc và tạo đề xuất. Người dùng duyệt thay đổi; Work sở hữu việc ghi
  dữ liệu và kết quả thực thi. Quyền hiện hành của người dùng tiếp tục áp dụng.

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

Phạm vi bằng chứng của bảng là source tại các đường dẫn được dẫn dưới đây;
trạng thái nghiệm thu môi trường tiếp tục theo [checkpoint](../checkpoint.md).
Context là ngữ cảnh nghiệp vụ được chọn cho yêu cầu; domain tool là công cụ
đọc dữ liệu theo phạm vi nghiệp vụ đã được cấp quyền.

| Thành phần | Hiện trạng | Phần cần bổ sung |
| --- | --- | --- |
| API AI | **Một phần:** [routes hiện tại](../../../apps/ai-service/src/api/routes.py) nhận request và cung cấp GET trạng thái. | Giao thức lượt chat, trả lời làm rõ, bản kế hoạch và hủy lượt xử lý. |
| Agent | **Một phần:** [runtime ADK](../../../apps/ai-service/src/infrastructure/providers.py) cấp domain tools, tạo session trong bộ nhớ cho từng request và lấy proposal đã validate. | Hội thoại trong phiên, tham chiếu đối tượng giữa các lượt, các dạng kết quả trả lời/làm rõ/kế hoạch. |
| Context | **Một phần:** [tool pool](../../../apps/ai-service/src/context/tools.py) có Task, Project, Team, Progress và GitHub theo điều kiện. | Tìm kiếm có phân trang, đọc nhiều đối tượng trong Project, bình luận, phiên bản và quyền theo thao tác. |
| Tìm task | **Một phần:** [bộ lọc Work](../../../apps/core-service/apps/tasks/filters.py) có tìm kiếm và lọc task. | Adapter và domain tool giới hạn đầu vào/đầu ra; không cho model gọi HTTP tùy ý. |
| Áp dụng thay đổi | **Một phần:** [Work apply](../../../apps/core-service/apps/tasks/services/ai_actions.py) có giao dịch, biên nhận và kiểm tra phiên bản; [adapter xác minh](../../../apps/core-service/infrastructure/ai.py) mới nhận BACKLOG/SUBTASK và gọi route verify chưa có trong routes AI. | Hoàn thiện xác minh đề xuất và các thao tác có kiểu rõ ràng cho kế hoạch nhiều bước. |
| Giao diện đề xuất | **Một phần:** [Web apply](../../../apps/web/src/lib/api/ai/applyProposal.ts) tạo từng mục qua API thường và có thể thành công một phần. | Khung chat, bản so sánh thay đổi, duyệt cả kế hoạch và hiển thị kết quả Work. |
| Đầu vào và lưu trữ | **Một phần:** [request persistence](../../../apps/ai-service/src/infrastructure/db/tables.py) lưu đầu vào/kết quả trong `payload`/`response`. | Chính sách riêng cho chat tạm thời; không tái sử dụng các trường này để lưu nguyên văn hội thoại. |

Hai thao tác cần chú ý khi thiết kế thử lại là
[tạo Sprint](../../../apps/core-service/apps/sprints/views/lifecycle.py) và
[tạo bình luận](../../../apps/core-service/apps/collaboration/services/comments.py):
chưa có cơ chế biên nhận tương đương ở các entry point này. Kế hoạch được duyệt
cần có biên nhận ở Work bao phủ cả hai để mất response không tạo dữ liệu trùng.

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
    U[Người dùng nhập yêu cầu] --> A[Đọc context được phép]
    A --> V{Đủ thông tin tối thiểu?}
    V -->|Chưa đủ hoặc mơ hồ| Q[Hỏi người dùng làm rõ]
    Q --> U
    V -->|Đủ| R[Trả lời hoặc lập kế hoạch]
    R --> P[Người dùng xem sửa và duyệt]
    P --> W[Work xác minh và kiểm tra quyền]
    W --> C[Thực thi transaction và lưu receipt]
    C --> F[Hiển thị kết quả thực tế]
```

### Phân công trách nhiệm

- **Web** giữ hội thoại trong phiên, gửi yêu cầu, hiển thị nguồn dữ liệu và bản
  xem trước, chuyển xác nhận của người dùng tới Work.
- **AI application** xác thực, quản lý lượt chạy, kiểm tra dữ liệu tối thiểu,
  chuẩn hóa kết quả và lưu kế hoạch có cấu trúc khi đủ điều kiện.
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
  nội bộ AI và API áp dụng của Work. Đặc tả schema/URL riêng khi triển khai,
  giữ tương thích API request v1 hiện có.
- SSE (Server Sent Events, kênh cập nhật một chiều) gửi trạng thái an toàn và
  kết quả. Dùng streaming fetch có Bearer, không đặt JWT trong query string.
  Hỗ trợ reconnect bằng trạng thái/ID; không lưu transcript để replay.
- Chỉ lưu sự kiện tiến độ có cấu trúc khi cần phục hồi; loại tin nhắn, prompt,
  raw context và suy luận nội bộ khỏi sự kiện. Rà Nginx buffering, heartbeat,
  timeout và quyền truy cập stream trước khi bật.

Hủy trước khi có thay đổi nghiệp vụ phải ngăn việc tiếp tục tạo hoặc duyệt kế
hoạch. Work đã commit thì trả receipt thực tế; nút hủy không được báo rằng dữ
liệu đã được hoàn tác. Đóng panel chỉ ngừng hiển thị; không đồng nghĩa rollback.

## 8 Lộ trình triển khai và điều kiện hoàn thành

| Bước | Công việc | Điều kiện hoàn thành |
| --- | --- | --- |
| 1. Chốt contract và dữ liệu | Quy tắc thông tin tối thiểu, action, làm rõ/duyệt, đầu vào tạm, xác minh/apply, hạn lưu và quyền. | Contract được hai phía thống nhất; giải quyết xong cơ chế truyền chat không lưu lịch sử và thiếu API verify. |
| 2. Nền chat tạm thời | State trong phiên Web, lượt xử lý, làm rõ, tham chiếu giữa lượt, giới hạn và hủy. | Nối tiếp đúng yêu cầu; F5 cùng tab/Project khôi phục từ `sessionStorage`, đóng tab/đăng xuất/đổi Project xóa sạch; đầu vào mất không bị dựng lại. |
| 3. Tools và năng lực | Tìm/đọc dữ liệu Project; tái sử dụng ba workflow; thêm lập kế hoạch Task/Sprint/Comment. | Mỗi chức năng trong bảng mục 2 có tool/context và schema phù hợp, dẫn nguồn và tôn trọng quyền. |
| 4. Duyệt và áp dụng | Bản xem trước, sửa/chọn mục, xác minh kế hoạch, transaction Work và receipt. | Chỉ bản đã duyệt được áp dụng; gửi lại không tạo trùng; xung đột hoặc lỗi một bước không ghi một phần. |
| 5. Giao diện và nghiệm thu | SSE, trạng thái phục hồi, cập nhật Board/Backlog/Sprint, evaluation và chạy liên service. | Đủ phạm vi bản đầu hoạt động đầu cuối; phân biệt kết quả fake với môi trường thật. |

Triển khai theo thứ tự migration cần thiết, backend/contract, Web rồi bật tính
năng theo cấu hình. Thay đổi biến đi qua [pipeline môi trường](../../system/infrastructure/environment.md).
Đo thời gian chờ/chạy, độ trễ tool, số lần gọi model/tool, token, câu hỏi làm
rõ, lỗi quyền, xung đột và tỷ lệ apply thành công. Log dùng ID và metadata được
phép; không ghi nội dung chat để đo các chỉ số này.

## 9 Kịch bản kiểm thử và nghiệm thu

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
