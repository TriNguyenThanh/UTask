# Đặc tả User Story & Tiêu chí chấp nhận — Dự án UTask (Nhóm 15)

- **Đề tài:** *Kiểm thử UTask - Nền tảng quản lý dự án công nghệ thông tin áp dụng AI hỗ trợ phân chia task và quản lý tiến độ*
- **Lớp / Khóa:** `CQ.64.CNTT` · Khóa `K64` · **Nhóm 15**
- **Giảng viên hướng dẫn:** ThS. Nguyễn Vũ Thái

---

## 1. Quy ước mã định danh & Phân công 11 User Story (`95` AC)

| Nhóm mã | Thành viên phụ trách | MSSV | Phạm vi User Story phụ trách | Số US | Số AC |
| :---: | --- | :---: | --- | :---: | :---: |
| **`US1`** | Đặng Ngọc Hiếu | `6451071024` | `US1-01` Liên kết GitHub · `US1-02` AI đề xuất backlog · `US1-03` Tạo & phân công công việc · `US1-04` Tham gia nhóm đồ án | 4 | 43 |
| **`US2`** | Nguyễn Thành Trí | `6451071079` | `US2-01` Đăng nhập & RBAC · `US2-02` Tạo lớp học phần · `US2-03` Tham gia lớp học · `US2-04` Cập nhật trạng thái & tiến độ | 4 | 27 |
| **`US3`** | Lê Công Tài | `6451071067` | `US3-01` AI phân rã subtask · `US3-02` Đánh dấu công việc gặp trở ngại · `US3-03` Kết nối kho GitHub chính | 3 | 25 |
| **Tổng** | **3 thành viên** | — | **11 User Story nghiệp vụ trọng tâm** | **11** | **95** |

- **Mã User Story:** `US<nhóm>-<stt>` (`US1-01..US1-04`, `US2-01..US2-04`, `US3-01..US3-03`).
- **Mã tiêu chí chấp nhận (Acceptance Criteria):** `REQ-US<nhóm>-<stt>-<ac>` (ví dụ `REQ-US1-01-01`, `REQ-US2-01-01`, `REQ-US3-03-12`).
- **Mã ca kiểm thử (Test Case ID):** `TC_US<nhóm>_<stt>_<nnn>` (ánh xạ trực tiếp vào [utask_test_cases.xlsx](utask_test_cases.xlsx) và [test_plan.md](test_plan.md)).

---

## 2. Chi tiết 11 User Story & 95 Tiêu chí chấp nhận

### `US1-01`: Liên kết công việc với thay đổi mã nguồn trên GitHub (`13 AC`)
> *"Là một thành viên nhóm, tôi muốn liên kết công việc được thực hiện với các thay đổi mã nguồn trên GitHub, để nhóm có thể theo dõi và đối chiếu tiến độ công việc với kết quả phát triển thực tế."*

- **`REQ-US1-01-01`:** Thành viên đang hoạt động trong dự án có thể liên kết công việc với nhánh mã nguồn (`BRANCH`), lần ghi thay đổi (`COMMIT`) hoặc yêu cầu hợp nhất mã (`PULL_REQUEST`) thuộc kho mã nguồn GitHub chính của dự án.
- **`REQ-US1-01-02`:** Dự án phải được trưởng nhóm kết nối với một kho mã nguồn GitHub chính trước khi thành viên thực hiện liên kết.
- **`REQ-US1-01-03`:** Khi người dùng cung cấp thông tin tham chiếu hợp lệ, hệ thống kiểm tra nguồn dữ liệu và lưu liên kết vào đúng công việc.
- **`REQ-US1-01-04`:** Sau khi liên kết thành công, thông tin hoạt động mã nguồn và đường dẫn đến GitHub được hiển thị trong phần chi tiết công việc.
- **`REQ-US1-01-05`:** Nếu hoạt động mã nguồn thuộc kho GitHub khác với kho chính của dự án, hệ thống từ chối liên kết và không lưu dữ liệu.
- **`REQ-US1-01-06`:** Khi cùng một hoạt động được xử lý nhiều lần, hệ thống không tạo các bản ghi liên kết trùng lặp.
- **`REQ-US1-01-07`:** Thành viên không thuộc dự án không được xem hoặc tạo liên kết với công việc của dự án đó.
- **`REQ-US1-01-08`:** Người có quyền có thể hủy liên kết đã tạo nhầm; thao tác này chỉ xóa liên kết trong UTask và không xóa nội dung mã nguồn trên GitHub.
- **`REQ-US1-01-09`:** Khi một yêu cầu hợp nhất mã được hoàn thành trên GitHub, hệ thống không tự động đánh dấu công việc tương ứng là đã hoàn thành.
- **`REQ-US1-01-10`:** Hệ thống ghi nhận lịch sử các thao tác tạo và hủy liên kết để phục vụ kiểm tra.
- **`REQ-US1-01-11`:** Thành viên không cần kết nối tài khoản hoặc kho GitHub riêng để sử dụng chức năng liên kết công việc với kho chính của dự án.
- **`REQ-US1-01-12`:** Thành viên hoặc trưởng nhóm phải xác nhận trước khi một liên kết ở trạng thái chờ (`PENDING`) trở thành liên kết chính thức (`CONFIRMED`).
- **`REQ-US1-01-13`:** Cơ chế đồng bộ tham chiếu và biên nhận yêu cầu HTTP (`Idempotency-Key`) được xử lý bất biến (idempotent) và chỉ chấp nhận dữ liệu từ kho chính hợp lệ, không tạo bản ghi liên kết trùng lặp.

---

### `US1-02`: AI đề xuất danh sách công việc từ mô tả dự án (`12 AC`)
> *"Là một trưởng nhóm, tôi muốn sử dụng trí tuệ nhân tạo để đề xuất danh sách công việc từ mô tả dự án, để tiết kiệm thời gian lập kế hoạch và hạn chế bỏ sót nhiệm vụ."*

- **`REQ-US1-02-01`:** Trưởng nhóm có thể yêu cầu trợ lý AI (`UAssistant`) đề xuất công việc dựa trên ngữ cảnh dự án (mô tả, mục tiêu, thời hạn) cùng các yêu cầu, ràng buộc bổ sung qua hội thoại.
- **`REQ-US1-02-02`:** Khi xử lý yêu cầu thành công, hệ thống hiển thị kế hoạch công việc được đề xuất để trưởng nhóm xem xét.
- **`REQ-US1-02-03`:** Mỗi công việc được đề xuất phải có tiêu đề, mô tả và các thông tin lập kế hoạch tương ứng như mức ưu tiên, điểm ước lượng (`story_points`), thứ tự thực thi và tiêu chí hoàn thành.
- **`REQ-US1-02-04`:** Các công việc được đề xuất chỉ là bản nháp và không tự động xuất hiện trong danh sách công việc chính thức khi chưa xác nhận.
- **`REQ-US1-02-05`:** Trưởng nhóm có thể chỉnh sửa nội dung, lựa chọn hoặc loại bỏ từng công việc được đề xuất trước khi xác nhận.
- **`REQ-US1-02-06`:** Khi trưởng nhóm xác nhận áp dụng kế hoạch, hệ thống chỉ tạo những công việc đã được lựa chọn và kiểm tra lại quyền của người thực hiện.
- **`REQ-US1-02-07`:** Nếu trưởng nhóm hủy bỏ hoặc chưa xác nhận, hệ thống không tạo công việc chính thức từ các đề xuất.
- **`REQ-US1-02-08`:** Thành viên thông thường không có quyền phê duyệt áp dụng kế hoạch tạo danh sách công việc chung từ trí tuệ nhân tạo.
- **`REQ-US1-02-09`:** Các công việc được tạo từ đề xuất AI phải được ghi nhận nguồn gốc do trí tuệ nhân tạo hỗ trợ (`AI_ASSISTED`).
- **`REQ-US1-02-10`:** Nếu người dùng gửi lại cùng một yêu cầu xác nhận áp dụng kế hoạch đã xử lý thành công, hệ thống trả về biên nhận cũ và không tạo thêm công việc trùng lặp.
- **`REQ-US1-02-11`:** Dịch vụ AI tiếp nhận đầy đủ ngữ cảnh dự án (mô tả, mục tiêu, thời hạn) cùng các yêu cầu về công nghệ và ràng buộc do người dùng cung cấp trong hội thoại.
- **`REQ-US1-02-12`:** Kết quả đề xuất kế hoạch tuân thủ đúng cấu trúc lược đồ (schema) gồm loại hạng mục công việc, tiêu đề, mô tả, mức ưu tiên, điểm ước lượng (`story_points`), thứ tự thực thi không chu trình (`depends_on`) và tiêu chí hoàn thành.

---

### `US1-03`: Tạo và phân công công việc trong dự án (`11 AC`)
> *"Là một trưởng nhóm, tôi muốn tạo và phân công công việc cho các thành viên, để mọi người biết rõ nhiệm vụ và trách nhiệm của mình trong dự án."*

- **`REQ-US1-03-01`:** Chỉ trưởng nhóm (`LEADER`) đang hoạt động trong dự án mới được tạo công việc trong danh sách công việc chung.
- **`REQ-US1-03-02`:** Trưởng nhóm có thể nhập tiêu đề, mô tả, loại công việc, mức ưu tiên, thời hạn và điểm ước lượng để tạo công việc.
- **`REQ-US1-03-03`:** Khi tạo thành công, công việc được lưu trong đúng dự án và có mã định danh riêng, không trùng với công việc khác trong dự án đó.
- **`REQ-US1-03-04`:** Trưởng nhóm chỉ được phân công công việc cho các thành viên đang hoạt động trong cùng dự án.
- **`REQ-US1-03-05`:** Nếu người được phân công không thuộc dự án hoặc đã rời nhóm, hệ thống từ chối phân công và thông báo nguyên nhân.
- **`REQ-US1-03-06`:** Nếu thành viên thông thường cố gắng tạo công việc trong danh sách chung, hệ thống từ chối thao tác.
- **`REQ-US1-03-07`:** Sau khi tạo thành công, công việc hiển thị đúng thông tin và danh sách người được phân công.
- **`REQ-US1-03-08`:** Hệ thống ghi nhận người tạo, thời điểm tạo và lịch sử các thay đổi phân công.
- **`REQ-US1-03-09`:** Khi cùng một yêu cầu tạo công việc được gửi lại do thao tác lặp (`Idempotency-Key`), hệ thống không tạo thêm công việc trùng lặp.
- **`REQ-US1-03-10`:** Khi tạo công việc, người dùng bắt buộc phải nhập tiêu đề công việc và thời hạn (`due_date`); thiếu trường bắt buộc sẽ bị từ chối kèm thông báo lỗi trường tương ứng.
- **`REQ-US1-03-11`:** Thời hạn (`due_date`) của công việc không được nhỏ hơn ngày tạo công việc.

---

### `US1-04`: Sinh viên tham gia nhóm đồ án bằng mã mời (`7 AC`)
> *"Là một sinh viên, tôi muốn tham gia nhóm đồ án bằng mã mời, để có thể cộng tác với các thành viên trong cùng lớp học."*

- **`REQ-US1-04-01`:** Sinh viên phải đăng nhập và thuộc lớp học có nhóm muốn tham gia.
- **`REQ-US1-04-02`:** Khi sinh viên nhập mã mời hợp lệ của nhóm cùng lớp, hệ thống cho phép tham gia nếu đáp ứng các điều kiện về thành viên.
- **`REQ-US1-04-03`:** Khi tham gia thành công, sinh viên được ghi nhận là thành viên của nhóm và có thể truy cập thông tin dự án của nhóm đó.
- **`REQ-US1-04-04`:** Nếu mã mời không hợp lệ hoặc không tồn tại, hệ thống thông báo lỗi và không thêm sinh viên vào nhóm.
- **`REQ-US1-04-05`:** Nếu sinh viên đã thuộc một nhóm đang hoạt động trong cùng lớp, hệ thống từ chối yêu cầu tham gia nhóm khác.
- **`REQ-US1-04-06`:** Nếu nhóm đã đạt số thành viên tối đa do lớp quy định, hệ thống không cho phép thêm thành viên.
- **`REQ-US1-04-07`:** Nếu sinh viên đã là thành viên của nhóm, hệ thống không tạo thêm bản ghi thành viên trùng lặp.

---

### `US2-01`: Đăng nhập, phân quyền RBAC và đăng xuất (`6 AC`)
> *"Là một người dùng, tôi muốn đăng nhập vào UTask bằng tài khoản của mình, để truy cập các chức năng tương ứng với vai trò được cấp."*

- **`REQ-US2-01-01`:** Khi người dùng nhập đúng thông tin đăng nhập, hệ thống xác thực thành công và chuyển người dùng đến trang chính.
- **`REQ-US2-01-02`:** Khi thông tin đăng nhập không chính xác, hệ thống không cho phép đăng nhập và hiển thị thông báo lỗi.
- **`REQ-US2-01-03`:** Khi người dùng để trống trường bắt buộc, hệ thống không gửi yêu cầu đăng nhập và hiển thị thông báo yêu cầu nhập dữ liệu.
- **`REQ-US2-01-04`:** Sau khi đăng nhập thành công, hệ thống xác định đúng vai trò của người dùng gồm sinh viên, giảng viên hoặc quản trị viên.
- **`REQ-US2-01-05`:** Người dùng chỉ được truy cập các chức năng được phép đối với vai trò của mình.
- **`REQ-US2-01-06`:** Khi người dùng đăng xuất, phiên đăng nhập kết thúc và các chức năng yêu cầu xác thực không còn truy cập được.

---

### `US2-02`: Giảng viên tạo lớp học phần và cấp mã lớp (`7 AC`)
> *"Là một giảng viên, tôi muốn tạo lớp học trên UTask, để quản lý sinh viên và các dự án thuộc lớp học."*

- **`REQ-US2-02-01`:** Giảng viên đã đăng nhập có thể mở chức năng tạo lớp học.
- **`REQ-US2-02-02`:** Giảng viên phải nhập đầy đủ các thông tin bắt buộc của lớp học trước khi tạo.
- **`REQ-US2-02-03`:** Nếu thiếu thông tin bắt buộc, hệ thống không tạo lớp và hiển thị thông báo tại trường dữ liệu tương ứng.
- **`REQ-US2-02-04`:** Khi dữ liệu hợp lệ, hệ thống tạo lớp học thành công và lớp mới xuất hiện trong danh sách lớp của giảng viên.
- **`REQ-US2-02-05`:** Mỗi lớp học được hệ thống cấp một mã lớp dùng để sinh viên tham gia.
- **`REQ-US2-02-06`:** Sinh viên không được phép sử dụng chức năng tạo lớp học.
- **`REQ-US2-02-07`:** Giảng viên tạo lớp được xác định là giảng viên quản lý lớp đó.

---

### `US2-03`: Sinh viên tham gia lớp học phần bằng mã lớp (`7 AC`)
> *"Là một sinh viên, tôi muốn tham gia lớp học bằng mã lớp, để truy cập các dự án và hoạt động học tập của lớp."*

- **`REQ-US2-03-01`:** Sinh viên đã đăng nhập có thể nhập mã lớp để yêu cầu tham gia lớp học.
- **`REQ-US2-03-02`:** Khi mã lớp tồn tại và còn hiệu lực, hệ thống cho phép sinh viên tham gia lớp.
- **`REQ-US2-03-03`:** Sau khi tham gia thành công, lớp học xuất hiện trong danh sách lớp của sinh viên.
- **`REQ-US2-03-04`:** Khi mã lớp không tồn tại hoặc không hợp lệ, hệ thống không thêm sinh viên vào lớp và hiển thị thông báo lỗi.
- **`REQ-US2-03-05`:** Một sinh viên không được xuất hiện nhiều lần trong cùng một lớp học.
- **`REQ-US2-03-06`:** Nếu sinh viên đã thuộc lớp và tiếp tục sử dụng cùng mã lớp, hệ thống thông báo rằng sinh viên đã tham gia lớp.
- **`REQ-US2-03-07`:** Sinh viên chỉ có thể xem nội dung của lớp sau khi đã tham gia lớp thành công.

---

### `US2-04`: Cập nhật trạng thái công việc (Kanban) và tiến độ dự án (`7 AC`)
> *"Là một sinh viên được giao công việc, tôi muốn cập nhật trạng thái công việc của mình, để các thành viên trong nhóm biết tiến độ thực hiện."*

- **`REQ-US2-04-01`:** Sinh viên có thể xem các công việc được giao cho mình.
- **`REQ-US2-04-02`:** Sinh viên được giao công việc có thể thay đổi trạng thái công việc.
- **`REQ-US2-04-03`:** Hệ thống hỗ trợ tối thiểu các trạng thái `Chưa bắt đầu`, `Đang thực hiện` và `Hoàn thành`.
- **`REQ-US2-04-04`:** Sau khi cập nhật thành công, trạng thái mới phải được hiển thị khi tải lại trang.
- **`REQ-US2-04-05`:** Thành viên không có quyền chỉnh sửa công việc không được phép thay đổi trạng thái của công việc đó.
- **`REQ-US2-04-06`:** Mỗi lần thay đổi trạng thái phải được hệ thống ghi nhận cùng thời điểm thay đổi.
- **`REQ-US2-04-07`:** Khi trạng thái công việc thay đổi, tiến độ tổng thể của dự án được cập nhật tương ứng.

---

### `US3-01`: AI phân rã công việc phức tạp thành công việc con (`5 AC`)
> *"Là một thành viên nhóm, tôi muốn AI phân rã một công việc phức tạp thành các công việc con (subtask) nhỏ hơn, để dễ ước lượng và thực hiện."*

- **`REQ-US3-01-01`:** Thành viên chỉ được yêu cầu phân rã công việc thuộc dự án của nhóm mình.
- **`REQ-US3-01-02`:** Dịch vụ AI sử dụng mô tả, tiêu chí hoàn thành và quan hệ phụ thuộc của công việc cha để đề xuất phân rã.
- **`REQ-US3-01-03`:** Mỗi công việc con được đề xuất có tiêu đề, mô tả hoặc tiêu chí kết quả cần đạt (khi phù hợp) và thứ tự thực thi phụ thuộc (nếu có).
- **`REQ-US3-01-04`:** Thành viên có thể xem, trao đổi chỉnh sửa đề xuất trên trợ lý AI hoặc tạo công việc con thủ công trong phạm vi trường dữ liệu được phép, nhưng không thể dùng AI hay API tạo công việc con để vượt quyền quản lý và phân công của trưởng nhóm.
- **`REQ-US3-01-05`:** Công việc cha không tự động thay đổi trạng thái sau khi tạo công việc con.

---

### `US3-02`: Đánh dấu và xử lý công việc đang gặp trở ngại (`8 AC`)
> *"Là một thành viên nhóm, tôi muốn đánh dấu công việc đang gặp trở ngại và ghi rõ nguyên nhân, để trưởng nhóm có thể theo dõi và hỗ trợ giải quyết kịp thời."*

- **`REQ-US3-02-01`:** Thành viên chỉ được đánh dấu gặp trở ngại đối với công việc được phân công cho mình; trưởng nhóm được thực hiện thao tác này với các công việc thuộc dự án.
- **`REQ-US3-02-02`:** Khi đánh dấu công việc gặp trở ngại, hệ thống bắt buộc người dùng nhập lý do.
- **`REQ-US3-02-03`:** Nếu lý do bị bỏ trống hoặc chỉ chứa khoảng trắng, hệ thống từ chối lưu và hiển thị thông báo yêu cầu bổ sung.
- **`REQ-US3-02-04`:** Khi báo cáo thành công, công việc được ghi nhận đang gặp trở ngại và lưu lại nội dung nguyên nhân.
- **`REQ-US3-02-05`:** Công việc gặp trở ngại được hiển thị nổi bật bằng dấu hiệu cảnh báo màu đỏ trên bảng theo dõi công việc.
- **`REQ-US3-02-06`:** Trưởng nhóm và những người có quyền xem công việc có thể đọc được nguyên nhân gặp trở ngại.
- **`REQ-US3-02-07`:** Khi trở ngại được giải quyết, người có quyền có thể bỏ đánh dấu; hệ thống xóa dấu hiệu cảnh báo và đưa công việc về trạng thái không bị trở ngại.
- **`REQ-US3-02-08`:** Hệ thống ghi lại người thực hiện và thời điểm thay đổi để phục vụ theo dõi lịch sử công việc.

---

### `US3-03`: Trưởng nhóm kết nối và quản lý kho GitHub chính của dự án (`12 AC`)
> *"Là một trưởng nhóm, tôi muốn kết nối một kho lưu trữ GitHub chính với dự án, để UTask thu thập tập trung hoạt động phát triển của cả nhóm."*

- **`REQ-US3-03-01`:** Chỉ trưởng nhóm (`LEADER`) của dự án mới được thiết lập, thay đổi hoặc ngắt kết nối kho GitHub chính.
- **`REQ-US3-03-02`:** Kho lưu trữ được lựa chọn phải nằm trong phạm vi cài đặt GitHub App đã được cấp quyền truy cập hợp lệ cho trưởng nhóm.
- **`REQ-US3-03-03`:** Kho lưu trữ có thể thuộc tài khoản GitHub cá nhân hoặc một GitHub Organization nằm trong phạm vi cài đặt ứng dụng mà trưởng nhóm có quyền kết nối.
- **`REQ-US3-03-04`:** Mỗi dự án chỉ kết nối một kho lưu trữ chính trong phạm vi hiện tại.
- **`REQ-US3-03-05`:** Các thành viên thông thường không phải và không được kết nối kho lưu trữ riêng vào cùng dự án.
- **`REQ-US3-03-06`:** Mọi nhánh, commit, Pull Request và trạng thái đánh giá của dự án được truy xuất từ kho lưu trữ chính đã kết nối.
- **`REQ-US3-03-07`:** UTask lưu mã kho, tên kho, chủ sở hữu, nhánh mặc định, trạng thái kết nối và thời điểm đồng bộ gần nhất.
- **`REQ-US3-03-08`:** Thông tin xác thực GitHub phải được bảo vệ/mã hóa và không xuất hiện trong nhật ký ứng dụng (log).
- **`REQ-US3-03-09`:** Trưởng nhóm có thể ngắt kết nối hoặc kết nối lại kho lưu trữ.
- **`REQ-US3-03-10`:** Khi quyền truy cập GitHub bị thu hồi hoặc hủy liên kết qua sự kiện cài đặt/thu hồi, hệ thống chuyển trạng thái sang mất kết nối (`DISCONNECTED`) và ngừng đồng bộ dữ liệu mới.
- **`REQ-US3-03-11`:** Dữ liệu lịch sử từ kho lưu trữ cũ không bị xóa tự động khi thay đổi kết nối.
- **`REQ-US3-03-12`:** Mọi thao tác kết nối, thay đổi hoặc ngắt kết nối kho lưu trữ phải được ghi nhật ký hoạt động (activity/audit log).
