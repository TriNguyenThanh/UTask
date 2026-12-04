# Luồng sinh viên (Student Flow) — hiện trạng triển khai

Tài liệu này mô tả hiện trạng của luồng sinh viên trong `apps/web` sau đợt
tối ưu hóa Student Flow (2026-10). Mỗi mục ghi nhãn theo bằng chứng: **Đã triển
khai** (có mã nguồn + kiểm thử), **Demo MSW** (chạy được với mock, chưa có
backend), **Chưa triển khai** (nút bị vô hiệu hóa hoặc chưa có).


## Phân quyền route sinh viên (C2.1)

- **Đã triển khai**: `/courses` và `/courses/:courseId/team` được bọc bởi `RequireStudentSpace` —
  tài khoản không có vai trò STUDENT nhận trang Forbidden thay vì dữ liệu trống.
- **Đã triển khai**: `GET /api/classroom/classes/{id}/my-group/` thay thế hoàn toàn logic dò
  nhóm cũ (vòng lặp `MAX_GROUPS_PROBED`). Kết quả:
  - `200 data:null` → sinh viên chưa có nhóm.
  - `200 data:{...}` → nhóm của sinh viên kèm `my_role`.
  - `403 ENROLLMENT_REQUIRED` → lớp giảng dạy hoặc không ghi danh; lọc khỏi danh sách lớp học.
  - `404` → lớp không tồn tại; ném lỗi lên router.
- **Đã triển khai**: `loadCourseEnrollments` lọc lớp dạy bằng kết quả `"not-enrolled"`,
  tốn 1 request mỗi lớp cho tới khi BE thêm bộ lọc (BE-01).
- **Đã triển khai**: `loadCourseDetail` ném 404 khi người dùng không ghi danh vào lớp.
- **Demo MSW**: Handler `/api/classroom/classes/:classId/my-group/` trong `createStudentFlowHandlers`
  dùng graph quan hệ (`enrolledCoursesFor`, `assignmentFor`, `membersOfTeam`) để trả đúng
  vai trò và danh sách thành viên theo tài khoản đang đăng nhập.

## Bàn làm việc từ /me/ (C2.2)

- **Đã triển khai**: `loadMyWorkOverview` nay gọi `GET /api/work/me/overview/` và
  `GET /api/work/me/tasks/` song song thay vì fan-out theo từng dự án.
- **Đã triển khai**: `useRealOverview` chỉ cần `isRealService("work")` (không cần Classroom thật);
  danh sách môn học vẫn từ Classroom (thật hoặc MSW) để có semester và tên môn.
- **Đã triển khai**: `summary.openPullRequests` đổi kiểu thành `number | null`; chế độ thật gán `null` (BE-10 pending).
- **Đã triển khai**: `useRefetchingMutation`, `useJoinClass` và `useGroupMutation` invalidate cả `myWorkKeys.all` sau khi ghi thành công hoặc 409.
- **Demo MSW**: Handler `/api/work/me/overview/` và `/api/work/me/tasks/` được thêm vào `workHandlers` (test fixture) để hỗ trợ test với `work` thật.
## Điều hướng

- **Đã triển khai**: Task trên Bàn làm việc liên kết
  `/projects/:projectId/board?issue=:key` (TaskRow). Thẻ sprint liên kết Board
  theo `sprint.projectId`; nhóm chưa có workspace thì nút bị vô hiệu hóa kèm
  giải thích (CourseSprintCard). Banner ưu tiên liên kết đến trang thành lập
  nhóm, board sprint hoặc danh sách việc quá hạn (PriorityBanner). Chủ đề đã
  duyệt trong trang nhóm liên kết backlog workspace (CourseTeamRoute).
- **Đã triển khai**: Drawer di động tự đóng khi đổi route (AuthenticatedLayout).

## Dữ liệu & cache

- **Đã triển khai**: API client nhận object, tự stringify một lần; các mutation
  (tạo nhóm, lưu AI key, cập nhật hồ sơ) truyền object thẳng, bỏ double
  `JSON.stringify`. `useCreateTeam` invalidate overview + danh sách project;
  `useDisconnectGitHub` invalidate trạng thái GitHub.

## Mock theo quan hệ membership

- **Demo MSW**: Nguồn chuẩn của mock là graph quan hệ
  `mocks/data/relationships.ts`: ghi lại sinh viên đăng ký môn nào, thuộc
  nhóm nào với vai trò gì (leader/member), yêu cầu tham gia nhóm nào đang
  chờ duyệt, và nhóm nào sở hữu project nào. Mọi quyền tra từ cặp
  (user, tài nguyên): mở course/course detail, project workspace,
  settings (chỉ leader của project đó), thông báo theo project truy cập
  được. Không tài khoản demo nào có "role toàn cục" — cùng một tài khoản
  có thể là leader ở project này, member ở project kia, và truy cập
  settings sẽ được phép ở nơi này, cấm (403) ở nơi khác.
- **Demo MSW**: Tài khoản demo tiêu biểu là sinh viên SV01
  (`student@utask.test` / `demo1234`, Lê Minh Khoa 21020999) — thuộc 4
  lớp với 4 trạng thái khác nhau:

  | Môn học | Trạng thái | Hệ quả khi mở UI |
  |---|---|---|
  | IT3090 | Chưa có nhóm | Trang nhóm hiện "Thành lập Nhóm" |
  | SE330 | Leader Team NEXUS | Workspace NEXUS đủ quyền leader (settings, Tạo Epic, AI ước lượng) |
  | CS402 | Member Team DELI | Workspace DELI ẩn hành động leader; /settings trả 403 |
  | SE331 | Chờ duyệt Team PHOENIX | Trang nhóm hiện trạng thái "chờ duyệt" |

- **Demo MSW**: Hai tài khoản demo còn lại: `leader@utask.test` (leader
  NEXUS ở SE330, member DELI ở CS402) và `member@utask.test` (member DELI
  ở CS402, member NEXUS ở SE330). `database.ts` vẫn lưu trạng thái theo
  user: hồ sơ, nhóm đã tạo, thông báo đã đọc, trạng thái ngắt GitHub, cấu
  hình AI key. Tạo nhóm validate thành viên, hạn chót, tên, sĩ số; lần hai
  trả 409. AI key chỉ lưu provider + keyHint (không lưu key gốc).
- **Demo MSW**: Graph này nay còn ghi giảng viên phụ trách từng lớp, nhóm thuộc
  lớp nào và thành viên từng nhóm; tên, MSSV, email, sĩ số tối đa và mã tham gia
  nằm ở `mocks/data/directory.ts`. Roster nhóm, `classSize`, tên nhóm, tên giảng
  viên và danh sách "chưa có nhóm" của IT3090 được dẫn xuất từ đó, cùng nguồn với
  màn của giảng viên ([teacher-flow.md](teacher-flow.md#13-kết-quả-phase-1)).
- **Demo MSW**: Chính sách lỗi của mock: môn, project, issue, code, settings,
  tạo nhóm hoặc thông báo **ngoài quyền** trả 404 giống hệt "không tồn tại"; 403
  chỉ dành cho người đã mở được tài nguyên nhưng thiếu quyền hành động (Member
  mở settings project). Role giảng viên không mở được các endpoint Student.
  Thông báo cấp lớp chỉ hiện cho sinh viên ghi danh hoặc giảng viên phụ trách lớp
  đó; danh sách, đánh dấu đã đọc và đánh dấu tất cả dùng cùng một phạm vi.
- Mock không thay thế backend: service thật vẫn phải tự enforce quyền.
- Giản lược mock (cần biết khi so sánh với backend): NEXUS có 2 leader
  (tài khoản leader và SV01) để cả hai tài khoản đều demo được luồng
  leader; cờ `isMine`/`isMe` trên issue và contributor suy ra theo tài khoản
  đang đăng nhập (không còn là giá trị cứng). Giảng viên của lớp chứa nhóm cũng
  đọc được workspace ở chế độ chỉ xem (xem `teacher-flow.md` §15). Project DELI
  không có repository, nên trang Code hiện "Dự án chưa có repository".

## Trạng thái hiển thị

- **Đã triển khai**: Task `status === "done"` không lọc vào bucket quá hạn/hôm
  nay (taskFilters). Thẻ sprint guard chia 0, clamp 0–100%, hiển thị "Quá hạn N
  ngày". Footer GitHub theo trạng thái sync thật (connected/disconnected/
  error/loading) (MyWorkPage). Sidebar không còn chấm xanh tĩnh.

## Bật mock & khôi phục phiên

- **Đã triển khai**: MSW bật khi `VITE_ENABLE_MOCKS === "true"` (bất kể dev/
  build); production không đăng ký MSW. Phiên mock lưu refresh token theo key
  riêng của mock.

## Chưa có backend — nút vô hiệu hóa kèm giải thích

- Nộp đề tài, hủy yêu cầu tham gia nhóm, kết thúc sprint: chưa có endpoint.
- Board và Backlog: kéo thả, menu di chuyển, đổi trạng thái và cờ bị chặn chạy trên
  Demo MSW (chỉ khi `VITE_ENABLE_MOCKS=true`); xem [kanban-board.md](kanban-board.md).
  Tạo và sửa nội dung issue, lưu subtask, comment: chưa có endpoint.
- Phím tắt toàn cục, tự phân nhóm ngẫu nhiên, OAuth GitHub thật: chưa có.

## Kiểm thử

- `apps/web/src/features/student-flow/StudentFlowRegression.test.tsx` phủ:
  deep link task→board, liên kết thẻ sprint, tạo nhóm persist + 409, body
  JSON không double-stringify, 403/401 ở mock, thông báo/hồ sơ/ngắt GitHub
  theo từng user, AI key không lưu key gốc, task done không quá hạn, scope
  thông báo theo project truy cập được.
- `apps/web/src/features/student-flow/MultiMembershipAccess.test.tsx` phủ 8
  luồng của tài khoản SV01 trong MỘT phiên đăng nhập: Home hiện đủ 4 trạng
  thái membership, deep link workspace NEXUS (leader) và DELI (member), mở
  /settings được ở NEXUS nhưng 403 ở DELI, lật qua lại leader↔member qua
  sidebar không cần đăng nhập lại, mở lớp chưa có nhóm IT3090 ở chế độ
  thành lập nhóm, project ngoài phạm vi trả "Không tìm thấy dự án", và
  Home tổng hợp enrollment + task từ cả hai team.