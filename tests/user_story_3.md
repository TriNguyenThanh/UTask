1. Là thành viên nhóm, tôi muốn AI phân rã một task phức tạp thành các subtask nhỏ hơn để dễ ước lượng và thực hiện.
– Member chỉ yêu cầu phân rã task thuộc project của nhóm mình.

– AI sử dụng mô tả, acceptance criteria và dependency của task cha.

– Mỗi subtask đề xuất có tiêu đề, kết quả cần đạt và dependency nếu có.

– Member được sửa hoặc loại bỏ đề xuất nhưng không thể dùng AI để vượt quyền phân công.

– Task cha không tự đổi trạng thái sau khi tạo subtask.

2. Là trưởng nhóm, tôi muốn AI đề xuất backlog từ mô tả project hoặc chức năng để nhóm có điểm bắt đầu cho việc lập kế hoạch.
– AI nhận context gồm mô tả project, mục tiêu, tech stack, deadline và ràng buộc do người dùng cung cấp.

– Kết quả tuân theo schema gồm loại Work Item, tiêu đề, mô tả, priority, ước lượng, dependency và acceptance criteria.

– Kết quả chỉ là bản nháp; Leader có thể sửa, chọn hoặc loại bỏ từng đề xuất.

– Task chỉ được tạo sau khi Leader xác nhận và backend kiểm tra lại quyền.

– Hệ thống đánh dấu task có nguồn đề xuất từ AI và ngăn xác nhận lặp tạo dữ liệu trùng.

3. Là một thành viên nhóm, tôi muốn đánh dấu công việc đang gặp trở ngại và ghi rõ nguyên nhân, để trưởng nhóm có thể theo dõi và hỗ trợ giải quyết kịp thời.
- Thành viên chỉ được đánh dấu công việc được giao cho mình. Trưởng nhóm có thể đánh dấu công việc thuộc dự án mình quản lý.

- Người thực hiện phải nhập lý do. Nếu lý do để trống hoặc chỉ chứa khoảng trắng, hệ thống yêu cầu bổ sung và không lưu thay đổi.

- Khi đánh dấu thành công, công việc hiển thị cảnh báo màu đỏ trên bảng công việc. Người có quyền xem công việc có thể đọc lý do đã ghi.

- Khi trở ngại được giải quyết, người có quyền có thể bỏ đánh dấu. Hệ thống gỡ cảnh báo màu đỏ khỏi công việc.

- Với mỗi lần đánh dấu hoặc bỏ đánh dấu, lịch sử công việc ghi nhận người thực hiện và thời điểm thay đổi.
4. Là thành viên nhóm, tôi muốn liên kết task với branch, commit hoặc Pull Request trong repository chính của project để truy vết công việc với thay đổi mã nguồn.
– Task phải thuộc project đang kết nối với repository chính.

– Branch, commit hoặc Pull Request được liên kết phải thuộc repository chính của project.

– Member không cần kết nối repository riêng để sử dụng chức năng liên kết.

– Member có thể liên kết thủ công branch, commit hoặc Pull Request với task.

– UTask có thể đề xuất liên kết dựa trên mã task xuất hiện trong tên branch, nội dung commit hoặc tiêu đề Pull Request.

– Member hoặc Leader phải xác nhận trước khi một liên kết được đề xuất trở thành liên kết chính thức.

– Hệ thống không cho phép liên kết task với branch, commit hoặc Pull Request thuộc repository khác.

– Webhook phải được kiểm tra repository nguồn trước khi xử lý.

– Webhook được xử lý idempotent để không tạo commit, Pull Request hoặc liên kết trùng.

– Người có quyền có thể hủy liên kết sai và hệ thống phải ghi activity log.

– Việc hủy liên kết không xóa branch, commit hoặc Pull Request trên GitHub.

– Pull Request được merge không tự động chuyển task sang trạng thái Done.
5. Là trưởng nhóm, tôi muốn kết nối một GitHub repository chính với project để UTask thu thập tập trung hoạt động phát triển của cả nhóm.
– Chỉ Team Leader của project mới được thiết lập, thay đổi hoặc ngắt kết nối GitHub repository.

– Leader phải có đủ quyền cấp phép trên repository được lựa chọn.

– Repository có thể thuộc tài khoản GitHub của Leader hoặc một GitHub Organization mà Leader có quyền quản trị hoặc cài đặt integration.

– Mỗi project chỉ kết nối một repository chính trong phạm vi MVP.

– Các Team Member không phải và không được kết nối repository riêng vào cùng project.

– Mọi branch, commit, Pull Request và trạng thái review của project được truy xuất từ repository chính đã kết nối.

– UTask lưu mã repository, tên repository, chủ sở hữu, nhánh mặc định, trạng thái kết nối và thời điểm đồng bộ gần nhất.

– Thông tin xác thực GitHub phải được mã hóa và không được xuất hiện trong log.

– UTask chỉ yêu cầu các quyền GitHub tối thiểu cần thiết để đọc metadata, nhận webhook và theo dõi hoạt động phát triển.

– Leader có thể ngắt kết nối hoặc kết nối lại repository.

– Khi quyền GitHub bị thu hồi, hệ thống phải hiển thị trạng thái mất kết nối và ngừng đồng bộ dữ liệu mới.

– Khi Leader thay đổi repository chính, hệ thống phải cảnh báo rằng các liên kết task với dữ liệu của repository cũ có thể không còn được cập nhật.

– Dữ liệu lịch sử từ repository cũ không bị xóa tự động khi thay đổi kết nối.

– Mọi thao tác kết nối, thay đổi hoặc ngắt kết nối repository phải được ghi activity log hoặc audit log.

