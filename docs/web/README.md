# Web Application

**Trạng thái tài liệu: Một phần đã triển khai; xem [student-flow.md](workflows/student-flow.md)
cho hiện trạng chi tiết của luồng sinh viên.**

Web Application là giao diện cho người học, giảng viên và các vai trò được hệ
thống cho phép. Ứng dụng gọi API qua API Gateway; không truy cập database hoặc
gọi nhà cung cấp GitHub/LLM trực tiếp.

Các luồng giao diện mục tiêu gồm xác thực, lớp/nhóm, project, backlog, sprint,
task, kết nối GitHub, xem tiến độ, duyệt gợi ý AI và notification. Gợi ý AI chỉ
được áp dụng sau khi người dùng xác nhận qua API của service sở hữu dữ liệu.

API client, cấu trúc feature và thư viện giao diện cần được đối chiếu với hợp
đồng và ứng dụng trước khi mô tả là đã triển khai.

Xem thêm:

- [Luồng sinh viên (Student Flow)](workflows/student-flow.md) — hiện trạng từng màn
  hình, phần demo MSW so với phần chưa có backend.
- [Luồng giảng viên (Teacher Flow)](workflows/teacher-flow.md) — phạm vi, ma trận quyền,
  API readiness, kế hoạch và kết quả Phase 1: các màn đọc lớp (Home, danh sách
  lớp, tổng quan, sinh viên, nhóm) chạy trên dữ liệu Demo MSW; chưa có thao tác
  ghi, workspace Teacher hay backend. Giao diện theo thiết kế Stitch và màn Giám sát
  (tín hiệu theo quy tắc cố định): xem mục 14 của tài liệu này; dashboard nhóm và workspace chỉ xem cho giảng viên: mục 15; form tạo lớp, import CSV, nháp phản hồi, xem trước điều chỉnh nhóm và tín hiệu rủi ro (mức giao diện, chưa có hợp đồng ghi): mục 16.
- [Board và Backlog: kéo thả](workflows/kanban-board.md) — cách đổi trạng thái, thứ tự và
  Sprint của issue (Demo MSW), quyền theo vai trò, trợ năng, nhu cầu gửi Project
  Service.
- [Tích hợp API thật](integrations/api-integration.md) — cách chạy với Identity thật, hiện
  trạng từng Phase, việc cần backend.
- [Kế hoạch chuyển trải nghiệm AI trên Web sang chat](ai-chatbot-plan.md) —
  **Một phần**, cập nhật 06/12/2026: source đã có UAssistant theo demo, panel,
  hội thoại, phiên tạm, SSE/GET dự phòng, hủy lượt, sửa kế hoạch và nút **Áp dụng**
  nối tới Work (`chat-plans/apply/` và `receipt/`). Luồng xuyên container với
  Identity, Work và LLM thật **Chưa xác minh**. CRUD thủ công vẫn giữ nguyên.
- [Demo chatbot độc lập](demos/chatbot-agent/README.md) — nguồn tham chiếu giao diện
  cho UAssistant; vẫn chạy riêng bằng HTML để thử API chat. Demo không phải
  giao diện production; hướng dẫn và giới hạn kiểm chứng nằm cùng demo.
- [Lộ trình frontend](plans/frontend-roadmap.md) — hiện trạng backend và frontend,
  các mảng công việc, thứ tự các đợt từ mock sang tích hợp thật.
- [Phân tích vai trò](ui-ux/utask-role-analysis.md) — nguồn nghiệp vụ về vai trò,
  ma trận quyền và user story.
- [Đánh giá UI/UX](ui-ux/ux-audit.md) — báo cáo hiện trạng trải nghiệm (2026-10-21):
  luồng chính, kết quả axe/đo DOM/responsive, danh sách phát hiện có mức độ và
  lộ trình khắc phục.
- [Kế hoạch cải thiện frontend](plans/frontend-improvement-plan.md) — kế hoạch theo
  Audit v1.6 (Phase 1–5 đã làm trong mã; phần GitHub bật bằng cờ `integrations` và chưa chạy với backend thật, xem [api-integration.md](integrations/api-integration.md)).
- [Kế hoạch hoàn thiện frontend theo khoảng trống API](plans/frontend-completion-plan.md) —
  rà soát 2026-12-06: phân loại API backend đã sẵn sàng mà web chưa nối, API backend chưa
  bàn giao, và thứ tự làm Authentication → AI → Đính kèm → GitHub.
- [Biên bản bàn giao Backend cho Team Web](handoff/backend-api-handoff-guide.md) — nguồn
  chính thức về Đợt 0–7 và các thay đổi hợp đồng.
- [Báo cáo kiểm thử giao diện](testing/reports/) — kết quả E2E T0–T5 và danh sách lỗi mở.
- Hướng dẫn chạy ứng dụng và tài khoản demo: `apps/web/README.md`.
- Khu quản trị `/admin` (danh sách người dùng, chi tiết tài khoản, vai trò, phiên, nhật ký kiểm toán):
  xem mục Phase 2 trong [api-integration.md](integrations/api-integration.md).
## Notification với backend thật

Adapter Notification, badge, phân trang, trạng thái đọc và tùy chọn email đã
có source/test; bật bằng cách thêm `notifications` vào `VITE_REAL_SERVICES`
rồi build lại. Hợp đồng và thứ tự rollout tại
[hướng dẫn tích hợp Notification](../notification-service/implementation.md);
phạm vi đã kiểm chứng và phần tiếp tục tại
[checkpoint](../notification-service/checkpoint-2026-10-22.md).
