THÔNG BÁO: VIẾT USER STORY

Chào cả lớp,
Mỗi bạn vào Plane để viết User Story cho đề tài của nhóm mình.

Yêu cầu:
- Mỗi bạn viết ít nhất 5 User Story.
- Hạn chót: 10/10/2026.

Các User Story này sẽ được sử dụng tiếp trong Bài tập lớn Kiểm thử phần mềm.
- Mỗi Test Case của nhóm phải gắn với một User Story cụ thể.
- Tiêu chí chấp nhận (Acceptance Criteria) là căn cứ để xây dựng Test Case.
- Nếu User Story mơ hồ hoặc thiếu tiêu chí chấp nhận, sau này không thể viết Test Case đầy đủ → nhóm sẽ phải quay lại sửa.

Cách thực hiện
1. Mở Plane bằng trình duyệt:
https://plane-utc2.tail761165.ts.net/

2. Đăng nhập bằng tài khoản của mình (chọn đăng nhập bằng mật khẩu, không dùng link qua email):
- Email: <MSSV>@st.utc2.edu.vn
- Mật khẩu: Utc2@ + 4 số cuối MSSV
- Ví dụ: MSSV 6451071234 → mật khẩu Utc2@1234

3. Vào Project của nhóm mình → chọn Intake ở thanh bên trái.

4. Tạo User Story:
Mỗi User Story tạo thành một mục riêng, gồm đầy đủ 2 phần:
- Tiêu đề: Viết User Story theo mẫu:
      "Là một <vai trò>, tôi muốn <mục tiêu>, để <lợi ích>."
- Mô tả: Viết tiêu chí chấp nhận — các điều kiện để xác định User Story đã hoàn thành. Tiêu chí phải đủ rõ để người khác đọc vào có thể viết Test Case kiểm tra được.

5. Kiểm tra lại nội dung rồi bấm Tạo.
Trước hạn chót, các bạn vẫn có thể mở lại User Story để chỉnh sửa.

Lưu ý quan trọng
- Viết độc lập, không trao đổi với bạn khác trong lúc viết.
- Không sử dụng ChatGPT hoặc bất kỳ công cụ AI nào để viết hoặc chỉnh sửa User Story.
- Không sao chép từ tài liệu hoặc backlog có sẵn.
- Viết bằng tiếng Việt.
- Không ghi tên thật hoặc thông tin cá nhân vào User Story.
- Mỗi User Story là một mục riêng, phải có đầy đủ Tiêu đề + Tiêu chí chấp nhận.
- User Story thiếu tiêu chí chấp nhận được xem là chưa hoàn thành.

User Story:
- Là một thành viên nhóm, tôi muốn liên kết công việc được thực hiện với các thay đổi mã nguồn trên GitHub, để nhóm có thể theo dõi và đối chiếu tiến độ công việc với kết quả phát triển thực tế.
1. Thành viên đang hoạt động trong dự án có thể liên kết công việc với nhánh mã nguồn, lần ghi thay đổi hoặc yêu cầu hợp nhất mã thuộc kho mã nguồn GitHub chính của dự án.

2. Dự án phải được trưởng nhóm kết nối với một kho mã nguồn GitHub chính trước khi thành viên thực hiện liên kết.

3. Khi người dùng cung cấp thông tin tham chiếu hợp lệ, hệ thống kiểm tra nguồn dữ liệu và lưu liên kết vào đúng công việc.

4. Sau khi liên kết thành công, thông tin hoạt động mã nguồn và đường dẫn đến GitHub được hiển thị trong phần chi tiết công việc.

5. Nếu hoạt động mã nguồn thuộc kho GitHub khác với kho chính của dự án, hệ thống từ chối liên kết và không lưu dữ liệu.

6. Khi cùng một hoạt động được xử lý nhiều lần, hệ thống không tạo các bản ghi liên kết trùng lặp.

7. Thành viên không thuộc dự án không được xem hoặc tạo liên kết với công việc của dự án đó.

8. Người có quyền có thể hủy liên kết đã tạo nhầm; thao tác này chỉ xóa liên kết trong UTask và không xóa nội dung mã nguồn trên GitHub.

9. Khi một yêu cầu hợp nhất mã được hoàn thành trên GitHub, hệ thống không tự động đánh dấu công việc tương ứng là đã hoàn thành.

10. Hệ thống ghi nhận lịch sử các thao tác tạo và hủy liên kết để phục vụ kiểm tra.

- Là một trưởng nhóm, tôi muốn sử dụng trí tuệ nhân tạo để đề xuất danh sách công việc từ mô tả dự án, để tiết kiệm thời gian lập kế hoạch và hạn chế bỏ sót nhiệm vụ.
1. Trưởng nhóm có thể yêu cầu hệ thống đề xuất công việc dựa trên thông tin dự án, bao gồm mô tả, mục tiêu, công nghệ sử dụng và thời hạn thực hiện.

2. Khi xử lý yêu cầu thành công, hệ thống hiển thị danh sách công việc được đề xuất để trưởng nhóm xem xét.

3. Mỗi công việc được đề xuất phải có tiêu đề, mô tả và các thông tin lập kế hoạch tương ứng như mức ưu tiên, ước lượng, quan hệ phụ thuộc và tiêu chí hoàn thành.

4. Các công việc được đề xuất chỉ là bản nháp và không tự động xuất hiện trong danh sách công việc chính thức.

5. Trưởng nhóm có thể chỉnh sửa nội dung, lựa chọn hoặc loại bỏ từng công việc được đề xuất trước khi xác nhận.

6. Khi trưởng nhóm xác nhận, hệ thống chỉ tạo những công việc đã được lựa chọn và kiểm tra lại quyền của người thực hiện.

7. Nếu trưởng nhóm hủy bỏ hoặc chưa xác nhận, hệ thống không tạo công việc chính thức từ các đề xuất.

8. Thành viên thông thường không có quyền phê duyệt tạo danh sách công việc chung từ trí tuệ nhân tạo.

9. Các công việc được tạo từ đề xuất phải được ghi nhận nguồn gốc do trí tuệ nhân tạo hỗ trợ.

10. Nếu người dùng gửi lại cùng một yêu cầu xác nhận đã được xử lý thành công, hệ thống không tạo thêm công việc trùng lặp.

- Là một thành viên nhóm, tôi muốn đánh dấu công việc đang gặp trở ngại và ghi rõ nguyên nhân, để trưởng nhóm có thể theo dõi và hỗ trợ giải quyết kịp thời.
1. Thành viên chỉ được đánh dấu gặp trở ngại đối với công việc được phân công cho mình; trưởng nhóm được thực hiện thao tác này với các công việc thuộc dự án.

2. Khi đánh dấu công việc gặp trở ngại, hệ thống bắt buộc người dùng nhập lý do.

3. Nếu lý do bị bỏ trống hoặc chỉ chứa khoảng trắng, hệ thống từ chối lưu và hiển thị thông báo yêu cầu bổ sung.

4. Khi báo cáo thành công, công việc được ghi nhận đang gặp trở ngại và lưu lại nội dung nguyên nhân.

5. Công việc gặp trở ngại được hiển thị nổi bật bằng dấu hiệu cảnh báo màu đỏ trên bảng theo dõi công việc.

6. Trưởng nhóm và những người có quyền xem công việc có thể đọc được nguyên nhân gặp trở ngại.

7. Khi trở ngại được giải quyết, người có quyền có thể bỏ đánh dấu; hệ thống xóa dấu hiệu cảnh báo và đưa công việc về trạng thái không bị trở ngại.

8. Hệ thống ghi lại người thực hiện và thời điểm thay đổi để phục vụ theo dõi lịch sử công việc.


- Là một trưởng nhóm, tôi muốn tạo và phân công công việc cho các thành viên, để mọi người biết rõ nhiệm vụ và trách nhiệm của mình trong dự án.
1. Chỉ trưởng nhóm đang hoạt động trong dự án mới được tạo công việc trong danh sách công việc chung.

2. Trưởng nhóm có thể nhập tiêu đề, mô tả, loại công việc, mức ưu tiên, thời hạn và điểm ước lượng để tạo công việc.

3. Khi tạo thành công, công việc được lưu trong đúng dự án và có mã định danh riêng, không trùng với công việc khác trong dự án đó.

4. Trưởng nhóm chỉ được phân công công việc cho các thành viên đang hoạt động trong cùng dự án.

5. Nếu người được phân công không thuộc dự án hoặc đã rời nhóm, hệ thống từ chối phân công và thông báo nguyên nhân.

6. Nếu thành viên thông thường cố gắng tạo công việc trong danh sách chung, hệ thống từ chối thao tác.

7. Sau khi tạo thành công, công việc hiển thị đúng thông tin và danh sách người được phân công.

8. Hệ thống ghi nhận người tạo, thời điểm tạo và lịch sử các thay đổi phân công.

9. Khi cùng một yêu cầu tạo công việc được gửi lại do thao tác lặp, hệ thống không tạo thêm công việc trùng lặp.


- Là một sinh viên, tôi muốn tham gia nhóm đồ án bằng mã mời, để có thể cộng tác với các thành viên trong cùng lớp học.
1. Sinh viên phải đăng nhập và thuộc lớp học có nhóm muốn tham gia.

2. Khi sinh viên nhập mã mời hợp lệ của nhóm cùng lớp, hệ thống cho phép tham gia nếu đáp ứng các điều kiện về thành viên.

3. Khi tham gia thành công, sinh viên được ghi nhận là thành viên của nhóm và có thể truy cập thông tin dự án của nhóm đó.

4. Nếu mã mời không hợp lệ hoặc không tồn tại, hệ thống thông báo lỗi và không thêm sinh viên vào nhóm.

5. Nếu sinh viên đã thuộc một nhóm đang hoạt động trong cùng lớp, hệ thống từ chối yêu cầu tham gia nhóm khác.

6. Nếu nhóm đã đạt số thành viên tối đa do lớp quy định, hệ thống không cho phép thêm thành viên.

7. Nếu sinh viên đã là thành viên của nhóm, hệ thống không tạo thêm bản ghi thành viên trùng lặp.
