# UTask — Full System Test Plan (v1.0)

> **Cập nhật phạm vi (cleanup UI/E2E):** chủ dự án đã quyết định chỉ duy trì **UI Automation / Browser E2E (Playwright)** cho đợt T0–T3. Các dòng TC gắn nhãn `API` hoặc `API + E2E` trong tài liệu này **không còn được triển khai thành test API tự động trong `tests/e2e`**; nhãn tầng vẫn chỉ là đề xuất. Bộ Postman/Newman và test Backend sẵn có không thuộc quyết định này. Xem [UTask_UI_E2E_Test_Suite_Cleanup_Report.md](../reports/UTask_UI_E2E_Test_Suite_Cleanup_Report.md).

> **Trạng thái:** ĐỀ XUẤT / CHƯA THỰC THI. Đây là test plan mở rộng cho **toàn bộ hệ thống**, không thay thế test plan BTL hiện có.  
> **Baseline được đối chiếu:** GitHub `TriNguyenThanh/UTask`, `dev@40027d95c31a45e487c57114f2b7846721050bdd` (02/12/2026). Khi chạy trên branch khác, phải rà lại HEAD, diff, OpenAPI và trạng thái feature flags trước khi quyết định pass/fail.  
> **Thời điểm lập plan:** 06/12/2026. Chưa chạy lại test trong phiên lập kế hoạch này.

## 1. Tài liệu gốc và giới hạn bằng chứng

- `AGENTS.md`, `docs/system/README.md`, `docs/system/business-and-permissions.md`, `docs/system/workflows.md` và `docs/web/utask-role-analysis.md`.
- `docs/web/backend-api-handoff-guide.md`; `contracts/api/{identity,classroom,work}-service.yaml` và hợp đồng Integration/AI liên quan (đối chiếu từng case khi triển khai).
- `apps/web/src/app/router/router.tsx`, `docs/web/student-flow.md`, `docs/web/teacher-flow.md`.
- Đã có `tests/test_plan.md` + `tests/utask_test_cases.xlsx`: BTL chọn **5 US**, **44 AC**, **70 TC**, không phải full-product coverage. Không sửa kết quả cũ khi chưa chạy lại.
- Đã có `tests/api/` (Postman/Newman, 7 nhóm), `tests/e2e/` (Python Playwright POM, 6 test gồm 1 XFAIL lịch sử), `tests/performance/` (k6 localhost), test BE Pytest, test FE Vitest và workflow `.github/workflows/system-verification.yml`.
- **Không coi tài liệu mô tả mục tiêu, nguồn mock, CI lịch sử hay endpoint có trong source là bằng chứng provider đã chạy live.** Cần gắn trạng thái cho từng TC: `READY_REAL`, `READY_MOCK_CONTRACT`, `WAITING_FE`, `WAITING_BE`, `WAITING_PROVIDER`, `NOT_VERIFIED`.

## 2. Mục tiêu và chiến lược

**Mục tiêu:** Đảm bảo các hành trình đa actor từ Guest → Teacher → Student → Leader/Member → Work → Teacher oversight → Admin vận hành đúng, dữ liệu thật nhất quán, phân quyền thực thi ở Backend, không có đường mock→database thật, có kiểm chứng usability và chất lượng phát hành.

**Tầng test:** FE Unit/Component (Vitest/RTL) → BE Unit/Integration (Pytest/Postgres/Redis) → API/Contract (Newman) → UI E2E (Playwright trên browser thật) → Provider E2E (gated) → Accessibility/Performance/Security. Không đẩy mọi trường hợp biên lên E2E; mỗi hành trình trọng yếu có ít nhất một E2E xuyên lớp, edge case đặt chủ yếu ở tầng API/IT.

**Mức ưu tiên:** `P0` = quyền, dữ liệu, luồng sống còn, không được fail; `P1` = nghiệp vụ phổ biến, phải đạt trước release đầy đủ; `P2` = mở rộng, UX/performance/điều kiện tùy môi trường. `WAITING_PROVIDER` không tính PASS và không tuyên bố E2E hoàn chỉnh.

## 3. Các hành trình xuyên vai trò phải test nguyên chuỗi

| Journey | Chuỗi thao tác / actor | Điểm assert không được bỏ qua |
|---|---|---|
| **J01 — Onboarding** | Guest → đăng ký → kích hoạt (khi yêu cầu) → login → sửa hồ sơ → logout → login lại | Cookie/CSRF/session, trạng thái tài khoản, không còn quyền sau logout |
| **J02 — Khởi tạo lớp** | Teacher → tạo lớp → phân công GV → import CSV/XLSX hoặc sinh mã → Student tham gia lớp | Enrollment ACTIVE, sĩ số, role phân công, chặn lớp đóng |
| **J03 — Lập nhóm** | Student chưa có nhóm → tạo nhóm / gửi yêu cầu / nhập mã → Leader duyệt → Member vào nhóm | Chỉ 1 nhóm/lớp; không quá sĩ số; quyền Leader/Member cập nhật |
| **J04 — Đề tài → dự án** | Leader soạn đề tài → submit → Teacher review → Leader sửa/nộp lại → tạo Work Project | Trạng thái version; quan hệ Group–Project; chỉ đúng actor được thao tác |
| **J05 — Vòng đời Scrum** | Leader tạo Epic/Task → gán Member → lập Sprint → Member block/update/comment → Leader unblock/close Sprint → Teacher oversight | Task persisted; tiến độ cập nhật; activity; không quyền vượt vai trò |
| **J06 — My Work** | User thuộc nhiều lớp/nhóm → hoàn thành task → chuyển sang My Work → đăng xuất, login tài khoản khác | Aggregate và cache đúng user/role; không lẫn dữ liệu |
| **J07 — AI** | Leader yêu cầu proposal → xem/sửa/bỏ chọn → xác nhận → Work bulk-apply → reload | Không áp dụng trước confirm; atomic/idempotent; mock không ghi vào Work real |
| **J08 — GitHub** | User OAuth → Leader gắn repo → Member liên kết PR/commit → confirm → tab Code/Issue Panel | Liên kết đúng repo/user, trạng thái và link hiển thị; provider gated |
| **J09 — Notifications** | Teacher/Leader thao tác có sự kiện → recipient thấy noti → đánh dấu đọc → click deep link | Đúng recipient, không trùng event, badge và quyền truy cập |
| **J10 — Admin** | Admin tạo user/role → khóa/mở tài khoản → revoke session → xem audit log | Quyền chỉ admin, hiệu lực phiên, log đúng; không mặc nhiên xem Work |
| **J11 — Mixed-role** | User vừa học vừa dạy, Leader ở A và Member ở B → đổi không gian liên tục | Danh sách lớp và nút tác vụ đúng quan hệ, không IDOR |
| **J12 — Resilience** | Giả lập 401/403/409/429/503, mất mạng, nhiều tab, refresh, duplicate click | Không tạo đôi, không swallow lỗi, UI không bị treo/hiển thị thành công giả |

## 4. Ma trận actor và bộ dữ liệu fixture

**Actor bắt buộc:** Guest; Student chưa ghi danh; Student đã ghi danh chưa có nhóm; Student chờ duyệt; Member; Leader; Teacher phụ trách; Teacher ngoài lớp; user `STUDENT+TEACHER`; `SYSTEM_ADMIN`; user suspended; outsider không thuộc project; hai tài khoản đăng nhập 2 browser context.

**Tập fixture tối thiểu (dữ liệu giả, cô lập):** 12+ users, 3 courses, 5 classes (OPEN/CLOSED/ARCHIVED/mixed-role), 6 groups (trống/đủ/chờ duyệt/leader swap), 4 projects (active/archived/cross-membership), 2 sprints, 20+ tasks đủ trạng thái, 1 task linked PR confirmed, 1 proposal AI stub, 1 GitHub provider stub, 1 event thông báo. Đặt tiền tố namespace theo lần chạy (`e2e_<runid>`), có script seed/cleanup chỉ trên DB test. Không dùng credentials thật hoặc reset dữ liệu của nhóm.

**Ma trận quyền quan trọng:**

| Actor / Resource | Class đang học | Class đang dạy | Group/Project của mình | Project khác | Admin |
|---|---|---|---|---|---|
| Student | Xem + hành động ghi danh hợp lệ | Không tự có quyền | Theo membership | Từ chối | Từ chối |
| Member | Theo enrollment | Không tự có quyền | Xem + mutation task được cho phép | Từ chối | Từ chối |
| Leader | Theo enrollment | Không tự có quyền | Quản lý backlog/sprint/settings theo scope | Từ chối | Từ chối |
| Teacher assigned | Không tự trở thành Student | Quản trị lớp phụ trách | Giám sát project lớp theo quyền | Từ chối | Từ chối |
| Mixed-role | Chỉ lớp có ACTIVE enrollment | Chỉ lớp có ACTIVE assignment | Theo membership của từng tài nguyên | Từ chối | Từ chối |
| SYSTEM_ADMIN | Không tự là Student | Theo quyền API Admin/Classroom | Không tự có quyền toàn bộ Work | Không tự có quyền | Quản trị tài khoản theo hợp đồng |

**Nguyên tắc:** assert cả UI guard **và HTTP API**. Không ấn định 403 thay cho 404 nếu hợp đồng cố ý che giấu sự tồn tại tài nguyên; assert theo `status`/`error.code` thật từng API.

## 5. Danh mục Test Case đầy đủ

Mỗi dòng là một TC cần triển khai/trace về requirement, endpoint, source, commit và evidence. Nhãn tầng test là **đề xuất**; không có nghĩa đã có test chạy. Quy tắc trạng thái lưu ở RTM: `NOT_STARTED | READY | RUNNING | PASS | FAIL | BLOCKED | NOT_APPLICABLE`, kèm `mode=MOCK|REAL|PROVIDER`.

### AUTH — Xác thực, phiên và bảo vệ tài khoản (12 TC)

| TC ID | Ưu tiên | Actor | Kịch bản + điều kiện chấp nhận | Tầng |
|---|---|---|---|---|
| `AUTH-01` | P0 | Guest | Đăng ký hợp lệ; xác minh trạng thái ACTIVE/PENDING theo chính sách | API + E2E |
| `AUTH-02` | P0 | Guest | Đăng nhập đúng, điều hướng theo quyền, reload khôi phục phiên | API + E2E |
| `AUTH-03` | P0 | Guest | Sai mật khẩu/khóa tài khoản: phản hồi đúng, không rò dữ liệu | API + E2E |
| `AUTH-04` | P0 | User | Access hết hạn → refresh một lần → retry request một lần, không nhân đôi mutation | API + IT |
| `AUTH-05` | P0 | User | CSRF cookie lạnh/lỗi 403; request ghi an toàn và không tải Swagger docs | API + FE |
| `AUTH-06` | P0 | User | Logout thường: server revoke + client cleanup; 401 hết hạn → refresh tối đa 1 lần | API + E2E |
| `AUTH-07` | P0 | User | Logout thất bại/403/mất mạng: dọn local nhưng không báo server revoked khi chưa biết | FE + API |
| `AUTH-08` | P0 | User | Logout-all và thu hồi thiết bị: session khác bị chặn; quyền không bị phục hồi | IT + E2E |
| `AUTH-09` | P0 | User | Hai tab: refresh cạnh tranh với logout không khôi phục phiên đã đăng xuất | FE + E2E |
| `AUTH-10` | P1 | Guest | Quên/đặt lại mật khẩu: mã hợp lệ, hết hạn, dùng lại, token sai | API + E2E |
| `AUTH-11` | P1 | User | Đổi mật khẩu: mật khẩu cũ sai, thu hồi các phiên liên quan | IT + E2E |
| `AUTH-12` | P1 | Guest | Link kích hoạt sai/hết hạn; gửi lại, email thật đánh dấu provider gated | API + E2E |

### ACCOUNT — Hồ sơ và tài khoản (6 TC)

| TC ID | Ưu tiên | Actor | Kịch bản + điều kiện chấp nhận | Tầng |
|---|---|---|---|---|
| `ACC-01` | P1 | User | Xem/sửa hồ sơ; validate email, MSSV, trường bắt buộc và cập nhật sau reload | FE + API |
| `ACC-02` | P1 | User | Thay avatar: định dạng/kích thước, tải lên và xóa; R2/CORS gated | FE + API |
| `ACC-03` | P0 | User | Session/cached data của tài khoản A không rò sang B khi logout/login | E2E + FE |
| `ACC-04` | P1 | User | Google-only đặt mật khẩu, phiên sau đổi bị thu hồi đúng hợp đồng | API + E2E |
| `ACC-05` | P1 | User | Yêu cầu đổi email và xác nhận, xử lý hết hạn; SMTP gated | API + E2E |
| `ACC-06` | P1 | User | Xóa/tạm ngừng tài khoản: xác nhận, bảo vệ dữ liệu, hết quyền phiên | API + E2E |

### CLASS — Lớp, môn, ghi danh (12 TC)

| TC ID | Ưu tiên | Actor | Kịch bản + điều kiện chấp nhận | Tầng |
|---|---|---|---|---|
| `CLASS-01` | P0 | Teacher | Tạo lớp với học kỳ, sĩ số, mã tham gia; tránh tạo trùng | API + E2E |
| `CLASS-02` | P0 | Teacher | Sửa/cập nhật lớp, trạng thái OPEN/CLOSED/ARCHIVED, guard ghi khi đóng | API + E2E |
| `CLASS-03` | P0 | Student | Tham gia lớp bằng mã hợp lệ → xuất hiện ở Courses/My Work | API + E2E |
| `CLASS-04` | P0 | Student | Mã sai/hết hạn/lớp đóng/đã ghi danh: lỗi nghiệp vụ chính xác | API + E2E |
| `CLASS-05` | P0 | Teacher | Danh sách lớp chỉ gồm lớp được phân công, không nhầm lớp đang học | API + E2E |
| `CLASS-06` | P0 | Mixed-role | Lớp đang học và lớp đang dạy hiển thị đúng trong 2 không gian | API + E2E |
| `CLASS-07` | P1 | Teacher | Import CSV hợp lệ, trùng MSSV/email, kết quả theo từng dòng | API + E2E |
| `CLASS-08` | P1 | Teacher | Import XLSX: sheet, unicode, số 0 đầu MSSV, header, giới hạn dung lượng/dòng | FE + E2E |
| `CLASS-09` | P1 | Teacher | Thêm/rút/khôi phục ghi danh, đổi trạng thái và kiểm quyền | API + E2E |
| `CLASS-10` | P1 | Teacher | Tìm và phân công giảng viên; CO_TEACHER, PRIMARY, LEFT | API + E2E |
| `CLASS-11` | P1 | Teacher | Khóa/mở chia nhóm; force khi có tiền điều kiện; lý do bắt buộc | API + E2E |
| `CLASS-12` | P1 | Teacher | Pagination/search/filter lớp và sinh viên; dữ liệu nhiều trang | API + FE |

### GROUP — Thành lập nhóm và thành viên (12 TC)

| TC ID | Ưu tiên | Actor | Kịch bản + điều kiện chấp nhận | Tầng |
|---|---|---|---|---|
| `GROUP-01` | P0 | Student | Chưa có nhóm: tạo nhóm hợp lệ, trở thành Leader, hiện mã mời | API + E2E |
| `GROUP-02` | P0 | Student | Vào nhóm bằng mã: cùng lớp, ghi danh ACTIVE, nhóm chưa đầy | API + E2E |
| `GROUP-03` | P0 | Student | Mã sai/hết hạn/khác lớp/đủ sĩ số/đã có nhóm: từ chối, không tạo dữ liệu dở | API + IT |
| `GROUP-04` | P0 | Student | GET my-group trả đúng nhóm đang tham gia; null khi chưa có nhóm | API + E2E |
| `GROUP-05` | P0 | Teacher/Mixed-role | Có quyền đọc nhóm khác không bị nhận nhầm là my-group | API + E2E |
| `GROUP-06` | P1 | Student | Tìm nhóm đang tuyển, gửi/hủy yêu cầu gia nhập, thấy PENDING | API + E2E |
| `GROUP-07` | P1 | Leader | Duyệt/từ chối yêu cầu; không quá sĩ số, không duyệt trùng | API + IT |
| `GROUP-08` | P1 | Leader | Cấu hình tuyển thành viên/kỹ năng và thông tin nhóm | API + E2E |
| `GROUP-09` | P0 | Leader | Chuyển Leader; người cũ mất quyền quản lý, người mới có quyền | API + E2E |
| `GROUP-10` | P1 | Member | Rời nhóm/Leader rời nhóm; bắt buộc người kế nhiệm khi cần | API + IT |
| `GROUP-11` | P1 | Teacher | Điều chỉnh nhóm và lịch sử; đồng bộ membership sang Work | API + IT |
| `GROUP-12` | P0 | Concurrent | Hai người cùng lấy chỗ cuối: không vượt group_max_size | IT concurrency |

### TOPIC — Đề tài và phê duyệt (7 TC)

| TC ID | Ưu tiên | Actor | Kịch bản + điều kiện chấp nhận | Tầng |
|---|---|---|---|---|
| `TOPIC-01` | P1 | Leader | Tạo/sửa bản nháp đề tài, thông tin lưu sau reload | API + E2E |
| `TOPIC-02` | P1 | Leader | Nộp đề tài và chuyển trạng thái PENDING theo hợp đồng | API + E2E |
| `TOPIC-03` | P1 | Teacher assigned | Duyệt đề tài; chỉ Teacher phụ trách được quyết định | API + E2E |
| `TOPIC-04` | P1 | Teacher assigned | Yêu cầu sửa/từ chối kèm feedback; Leader thấy phản hồi | API + E2E |
| `TOPIC-05` | P1 | Leader | Sửa lại và nộp lại, version conflict trả 409 chính xác | API + IT |
| `TOPIC-06` | P1 | Student | Chưa có đề tài trả data:null, không hiển thị lỗi 404 giả | FE + API |
| `TOPIC-07` | P1 | Unauthorized | Member/Teacher lớp khác không duyệt đề tài | API security |

### PROJECT — Dự án và không gian làm việc (8 TC)

| TC ID | Ưu tiên | Actor | Kịch bản + điều kiện chấp nhận | Tầng |
|---|---|---|---|---|
| `PROJ-01` | P0 | Leader | Tạo dự án liên kết đúng nhóm, thành viên Work đồng bộ | API + E2E |
| `PROJ-02` | P0 | Member | Vào project/Backlog/Board bằng deep link sau đăng nhập | E2E |
| `PROJ-03` | P0 | Outsider | Không thể xem project khác nhóm qua URL hoặc gọi API trực tiếp | API security |
| `PROJ-04` | P0 | Leader/Member | Chỉ Leader mở/sửa Project Settings; Member bị từ chối | API + E2E |
| `PROJ-05` | P1 | Leader | Sửa dự án, archived/unarchive và tác động tới quyền ghi | API + E2E |
| `PROJ-06` | P1 | Member/Teacher | Project Info, thành viên, mục tiêu và phản hồi Teacher | API + E2E |
| `PROJ-07` | P1 | Teacher assigned | Xem project thuộc lớp phụ trách ở chế độ chỉ đọc nơi quy định | API + E2E |
| `PROJ-08` | P1 | Cross-service | Đổi thành viên Classroom → quyền Work cập nhật, không rò dữ liệu cũ | IT + E2E |

### WORK — Task, Backlog, Kanban, Sprint (15 TC)

| TC ID | Ưu tiên | Actor | Kịch bản + điều kiện chấp nhận | Tầng |
|---|---|---|---|---|
| `WORK-01` | P0 | Leader | Tạo task, gán đúng Member active, lưu qua reload | API + E2E |
| `WORK-02` | P0 | Member | Không tạo task khi thiếu quyền; Teacher chỉ đọc không ghi | API + E2E |
| `WORK-03` | P0 | Assigned Member | Chỉnh task được giao trong phạm vi cho phép; người khác bị chặn | API + E2E |
| `WORK-04` | P0 | Member | Block task cần lý do; bỏ block cập nhật Board, badge và lịch sử | API + E2E |
| `WORK-05` | P1 | Leader | Di chuyển cột bằng DnD/menu, thứ tự và trạng thái lưu sau reload | FE + E2E |
| `WORK-06` | P1 | Leader | Quản lý Epic/Labels/Relations, liên kết task hợp lệ | API + E2E |
| `WORK-07` | P1 | Leader | Tạo/bắt đầu/kết thúc Sprint, thêm/bớt task, validate ràng buộc | API + E2E |
| `WORK-08` | P1 | User | Progress/burndown/capacity tính lại đúng sau cập nhật task | API + E2E |
| `WORK-09` | P1 | Member | Comment/task activity, quyền sửa/xóa/hiển thị theo hợp đồng | API + E2E |
| `WORK-10` | P1 | Member | Subtask hoàn tất, phụ thuộc và điều kiện chuyển trạng thái | API + E2E |
| `WORK-11` | P1 | Leader | Tạo/chỉnh/xóa State Kanban, chuyển task khi xóa cột | API + IT |
| `WORK-12` | P1 | User | Attachment: type/size/presign/download/delete; R2 gated | API + E2E |
| `WORK-13` | P0 | Concurrent | Mutation trùng Idempotency-Key, retry/network và version conflict không tạo đôi | API + IT |
| `WORK-14` | P1 | User | Archive/delete/restore task, lọc và phân trang Backlog/Kanban | API + E2E |
| `WORK-15` | P1 | User | XSS trong mô tả, bình luận, reason; nội dung được escape | FE + security |

### MYWORK — Dashboard và điều hướng (5 TC)

| TC ID | Ưu tiên | Actor | Kịch bản + điều kiện chấp nhận | Tầng |
|---|---|---|---|---|
| `MYWORK-01` | P0 | Student | Tổng hợp tasks/sprints đúng từ nhiều dự án và lớp | API + E2E |
| `MYWORK-02` | P1 | Student | Empty: chưa có lớp, chưa nhóm, chưa project, chưa task | FE + E2E |
| `MYWORK-03` | P0 | Student | Mutation task/group invalidate cache; My Work hiện dữ liệu mới | FE + E2E |
| `MYWORK-04` | P0 | Mixed-role | My Work không lẫn lớp đang dạy vào lớp đang học | FE + E2E |
| `MYWORK-05` | P1 | Student | Deep link từ task/alert đúng Board/Issue và back navigation | E2E |

### TEACH — Giảng viên và giám sát (6 TC)

| TC ID | Ưu tiên | Actor | Kịch bản + điều kiện chấp nhận | Tầng |
|---|---|---|---|---|
| `TEACH-01` | P0 | Teacher | Teacher Home, lớp, danh sách sinh viên và nhóm đúng phân công | API + E2E |
| `TEACH-02` | P1 | Teacher | Summary lớp và số liệu nhóm/sinh viên chính xác với dữ liệu lớn | API + E2E |
| `TEACH-03` | P1 | Teacher | Giám sát project, signals, inactive days và lỗi upstream 503 | API + E2E |
| `TEACH-04` | P1 | Teacher | Feedback và xem tiến độ nhóm, không có quyền sửa task trái phép | API + E2E |
| `TEACH-05` | P1 | Teacher | Lớp đóng/archived: nút ghi bị disable và Backend vẫn chặn | API + E2E |
| `TEACH-06` | P0 | Teacher khác lớp | Không xem dữ liệu học viên/nhóm của lớp không phụ trách | API security |

### NOTIF — Thông báo, đồng bộ bất đồng bộ (6 TC)

| TC ID | Ưu tiên | Actor | Kịch bản + điều kiện chấp nhận | Tầng |
|---|---|---|---|---|
| `NOTIF-01` | P1 | User | Nhận in-app notification sau sự kiện được hỗ trợ, đúng actor | IT + E2E |
| `NOTIF-02` | P1 | User | Danh sách, chưa đọc, mark read, mark all; badge đồng bộ | API + E2E |
| `NOTIF-03` | P1 | User | Click notification điều hướng đúng tài nguyên, keyboard tương đương mouse | FE + E2E |
| `NOTIF-04` | P0 | Outsider | Không xem thông báo khác tài khoản/khác project | API security |
| `NOTIF-05` | P1 | Infra | Event trùng/retry/out-of-order không tạo trùng thông báo | IT |
| `NOTIF-06` | P2 | SMTP gated | Email delivery/template/retry/bounce khi provider đã nghiệm thu | provider E2E |

### GITHUB — Tích hợp ngoài, repository, PR (8 TC)

| TC ID | Ưu tiên | Actor | Kịch bản + điều kiện chấp nhận | Tầng |
|---|---|---|---|---|
| `GH-01` | P1 | User | Liên kết GitHub bằng OAuth state/consent/callback; gated | contract + provider E2E |
| `GH-02` | P1 | User | Xem/ngắt liên kết GitHub và trạng thái REVOKED/UNLINKED | contract + E2E |
| `GH-03` | P1 | Leader | GitHub App installation/repository và liên kết đúng dự án; gated | contract + provider E2E |
| `GH-04` | P0 | Member | Task GitHub link Branch/Commit/PR được render đúng Issue Panel | API + E2E |
| `GH-05` | P1 | Member | Link PENDING/CONFIRMED, xác nhận/gỡ theo quyền | API + E2E |
| `GH-06` | P1 | User | Tab Code: 6 trạng thái provider và retry/reauth không báo thành công giả | FE + contract |
| `GH-07` | P1 | Infra | Webhook signature/idempotency, repo khác, replay, trạng thái revoked | IT + security |
| `GH-08` | P0 | User | Không để mock GitHub thao tác trên kết nối Work thật khi gated | FE + contract |

### AI — Đề xuất và áp dụng có xác nhận (8 TC)

| TC ID | Ưu tiên | Actor | Kịch bản + điều kiện chấp nhận | Tầng |
|---|---|---|---|---|
| `AI-01` | P1 | Leader | Generate backlog/decomposition từ ngữ cảnh hợp lệ và quyền đúng | contract + E2E |
| `AI-02` | P1 | Leader | Chờ/polling/failed/timeout/cancel waiting không nói đã hủy server | FE + contract |
| `AI-03` | P0 | Member | Member không áp dụng proposal; Leader có quyền xác nhận | API security + E2E |
| `AI-04` | P0 | Leader | Deselect/edit proposal rồi apply chỉ mục được chọn, không tạo đôi | API + E2E |
| `AI-05` | P0 | Leader | Bulk apply atomic; context version/stale/partial failure không ghi nửa chừng | IT + API |
| `AI-06` | P0 | Hybrid config | Work real + AI mock: chặn ở UI và mutation, không có DB write | FE + E2E |
| `AI-07` | P1 | AI | Malformed JSON, prompt injection và schema bất thường bị từ chối | unit + contract |
| `AI-08` | P1 | Infra | Provider disabled, thiếu key, rate limit: trạng thái hữu ích, không fallback giả | FE + contract |

### ADMIN — Quản trị hệ thống (7 TC)

| TC ID | Ưu tiên | Actor | Kịch bản + điều kiện chấp nhận | Tầng |
|---|---|---|---|---|
| `ADMIN-01` | P0 | SYSTEM_ADMIN | Đăng nhập và mở /admin/users; các role khác không vào được | API + E2E |
| `ADMIN-02` | P1 | SYSTEM_ADMIN | Danh sách, lọc, phân trang, chi tiết người dùng | API + E2E |
| `ADMIN-03` | P0 | SYSTEM_ADMIN | Cấp/gỡ role, không tự bỏ role admin nếu Backend cấm | API + IT |
| `ADMIN-04` | P1 | SYSTEM_ADMIN | Khóa/mở tài khoản; session/quyền bị thu hồi theo chính sách | API + E2E |
| `ADMIN-05` | P1 | SYSTEM_ADMIN | Create/soft delete user, cảnh báo và audit log | API + E2E |
| `ADMIN-06` | P1 | SYSTEM_ADMIN | Xem/thu hồi phiên người dùng theo quyền | API + E2E |
| `ADMIN-07` | P0 | SYSTEM_ADMIN | Không mặc nhiên được xem mọi dự án Work chỉ vì admin | API security |

### SEC — Phân quyền, dữ liệu và cấu hình (8 TC)

| TC ID | Ưu tiên | Actor | Kịch bản + điều kiện chấp nhận | Tầng |
|---|---|---|---|---|
| `SEC-01` | P0 | Guest | Mọi endpoint private trả 401 không lộ dữ liệu | API security |
| `SEC-02` | P0 | Mixed-role | Role thay đổi giữa phiên và server revoke phiên/giới hạn quyền đúng | IT + E2E |
| `SEC-03` | P0 | Multi-project | Leader project A, Member project B: settings và mutation đúng từng project | API + E2E |
| `SEC-04` | P0 | Outsider | Thay ID trên URL/body (IDOR): không đọc/sửa lớp, nhóm, project, task ngoài quyền | API security |
| `SEC-05` | P0 | Config | Mock-only, real-only, hybrid hợp lệ; service real lỗi không fallback MSW | FE + contract |
| `SEC-06` | P0 | Config | Production/staging không tự bật provider, không rò tokens, secret, debug info | config + security |
| `SEC-07` | P1 | API | Validation 400/422, optimistic version 409, rate limit 429, 503 có phản hồi phù hợp | API + FE |
| `SEC-08` | P1 | User | Cùng thao tác trên 2 tab, stale cache/optimistic update được xử lý | FE + E2E |

### UX — Trợ năng, tương thích và hiệu năng (8 TC)

| TC ID | Ưu tiên | Actor | Kịch bản + điều kiện chấp nhận | Tầng |
|---|---|---|---|---|
| `UX-01` | P1 | All roles | Responsive 375/768/1440: layout, drawer, dialog, bảng, overflow | visual + E2E |
| `UX-02` | P1 | All roles | Keyboard Tab/Enter/Escape/focus trap/focus restore trên form/modal | a11y + E2E |
| `UX-03` | P1 | All roles | axe scan WCAG 2.2 AA trên trang chính, chống lỗi critical/serious | a11y automated |
| `UX-04` | P1 | All roles | Loading/empty/error/offline/slow network không crash, không nút chết | FE + E2E |
| `UX-05` | P2 | All roles | Chrome/Firefox/WebKit smoke với dữ liệu ổn định | cross-browser |
| `UX-06` | P1 | All roles | Navigation, breadcrumb, refresh, Back/Forward, deep link, 404 | E2E |
| `UX-07` | P1 | Infra | k6 local load 20 VU, spike và error/p95 theo SLA đã chốt | performance |
| `UX-08` | P2 | All roles | Lighthouse/Core Web Vitals/bundle baseline; ngân sách do team chốt | performance |

**Tổng: 128 test cases thiết kế mới** trên 15 nhóm; P0: **53**, P1: **72**, P2: **3**. Không cộng máy móc với 70 TC cũ: cần ánh xạ và deduplicate để biết số trường hợp duy nhất.

## 6. Chế độ môi trường và kiểm thử tổ hợp (không bỏ qua)

| Mode | Mô tả | Yêu cầu |
|---|---|---|
| `M0 — full mock` | MSW bật, actor demo, không dùng Backend thật | Component/demo scenarios; không tuyên bố API E2E |
| `M1 — core real` | `auth,classroom,work` thật, provider AI/GitHub tắt hoặc stub cách ly | Chạy journey J01–J06, J09–J12 nếu feature FE sẵn sàng; không fallback mock cho đường real |
| `M2 — hybrid guarded` | Work real + AI mock | Nút AI và **tầng mutation** phải từ chối; xác minh DB không có task được tạo từ proposal mock |
| `M3 — provider contract` | Core thật, provider stubs đúng contract trên test stack | Test UI/client và lỗi provider; ghi `READY_MOCK_CONTRACT`, không PASS provider live |
| `M4 — provider live` | OAuth GitHub/AI/SMTP/R2 live trên môi trường đã nghiệm thu và dữ liệu test | Chạy riêng khi có quyền, credentials và allowlist; không đòi trong CI chung |

**Quan trọng:** `tests/e2e/test_user_stories_e2e.py::test_us02_ai_backlog_cancel_and_selective_confirm` đang stub `POST /api/ai/v1/requests` nhưng apply vào Work thật. Nếu chính sách mới là cấm Work real + AI mock, phải **thiết kế lại test này** (test deny trong hybrid hoặc dùng contract stub đặt trong môi trường test hợp lệ, có phê duyệt) thay vì nới guard cho test cũ PASS. Không dùng cùng một `VITE_REAL_SERVICES` làm bằng chứng provider sẵn sàng.

## 7. 6 đợt triển khai test (khác Phase 1–5 của roadmap FE)

| Test wave | Phạm vi | Ưu tiên thực hiện | Exit nhỏ |
|---|---|---|---|
| **T0 — Inventory + baseline** | Chụp SHA, feature flags, đối chiếu existing tests, role/route/API coverage, known bugs | Ngay | Có RTM mapping và gap list, không sửa prod code |
| **T1 — Auth + Role + Security** | AUTH, ACC, SEC, mixed-role/IDOR, PROJECT Settings guard | Đầu tiên | P0 auth/security PASS, không bypass |
| **T2 — Classroom → Group → Topic** | CLASS, GROUP, TOPIC, Teacher imports và multi-actor | Tiếp theo | J02–J04 chạy xuyên lớp với DB test |
| **T3 — Work → MyWork → Teacher** | PROJECT, WORK, MYWORK, TEACH, NOTIF | Tiếp theo | J05–J06/J09, dữ liệu persist và cập nhật đa tài khoản |
| **T4 — Admin + Provider-gated** | ADMIN, GitHub, AI, account mail | Sau khi FE/contract sẵn | Contract PASS riêng, live chưa verified được ghi rõ |
| **T5 — UX + Hardening + Release** | UX, a11y, cross-browser, k6 local, regression full | Cuối mỗi release | Không còn P0/P1 open, tổng hợp evidence |

**Quy tắc orchestration:** Một wave được chia thành PR nhỏ (theo module / journey), không sửa sản phẩm để cố làm test xanh; nếu phát hiện BUG, lập defect có reproduction, yêu cầu owner xác nhận sửa. Không chạy tất cả 130+ TC E2E trong một lần hoặc một loop không giám sát.

## 8. Công cụ, lệnh chạy trên máy (đọc README trước, không ngầm tự cấu hình)

```powershell
# Tại repo root. Kiểm tra branch + trạng thái trước khi thực thi.
git status --short
git rev-parse HEAD

# FE typecheck, unit/component tests, build
cd apps/web
corepack pnpm typecheck
corepack pnpm test
corepack pnpm build
cd ../..

# API Newman (cần Docker stack + fixture; xem tests/api/README.md)
powershell -ExecutionPolicy Bypass -File tests/api/run_api_tests.ps1

# Python Playwright Chromium (cần backend local + Vite; xem tests/e2e/README.md)
powershell -ExecutionPolicy Bypass -File tests/e2e/run_e2e_tests.ps1

# k6: CHỈ chạy local và khi có chủ đích, không tự bắn tải lên staging/prod
powershell -ExecutionPolicy Bypass -File tests/performance/run_performance_tests.ps1
```

- BE tests: theo `tests/README.md`, `apps/core-service` `uv run pytest` với test DB cô lập và `apps/ai-service` deterministic suite; không chạy test phá hủy trên DB thật.
- FE `pnpm lint` tại baseline đang là `tsc --noEmit` (chưa phải ESLint thật). Nếu branch có C5.15, kiểm tra lệnh thực tế.
- Existing `tests/e2e/` có BUG-01 `xfail(strict=True)` lịch sử; nếu lỗi đã sửa trong branch đang test, gỡ `xfail` và test lại; nếu chưa thì hiển thị XFAIL rõ, không đếm PASS.
- Kết quả lịch sử trong `tests/test_plan.md` không phải kết quả của branch hiện tại. Không sao chép PASS, coverage hoặc số liệu performance từ báo cáo cũ làm báo cáo mới.

## 9. Mẫu TC, RTM, bug và bằng chứng

**Test case formal:** `TC ID`, `requirement/US`, `actor`, `initial state/seed`, `mode`, `preconditions`, `steps`, `expected UI`, `expected API`, `expected DB/event`, `priority`, `test-layer`, `automation target`, `status`, `actual`, `evidence`, `bug ID`, `last-run SHA`.

**Ví dụ đầy đủ — `GROUP-05`**

- Given user A có role `TEACHER+STUDENT`, phụ trách lớp X nhưng chỉ ghi danh ACTIVE ở lớp Y; X có nhóm G-X do người khác tạo.
- When A mở khu Student của X hoặc trực tiếp gọi API `/classes/X/my-group/`.
- Then API trả lỗi enrollment phù hợp contract; UI không nhận G-X là nhóm của A. Ở Y, API trả `null` hoặc nhóm của A đúng membership; không nhầm quyền Teacher thành enrollment.
- Verify backend response, network trace và UI; test độc lập với việc API list groups có cho Teacher đọc nhóm G-X.

**Defect:** `BUG ID`, `severity P0–P3`, `environment/SHA/mode`, `precondition/fixture`, `steps to reproduce`, `expected`, `actual`, `network/status/error.code`, `screenshot/video/trace` (mask secrets), `root cause if known`, `owner`, `state` (`OPEN/FIXED/VERIFIED`), `regression TC`.

**Bằng chứng:** CI run URL + commit SHA, JUnit/Vitest/Newman JSON/HTML, screenshot/trace/video Playwright, DB assertions có ID giả và scrub secrets; không ghi access token, cookie, refresh token hay email thật.

## 10. Quality gates và tiêu chí release

**Trước khi merge từng PR:** typecheck + impacted tests + build PASS; contract change được đối chiếu OpenAPI; role negative tests PASS; diff sạch, không thêm skip/xfail; không bỏ qua lỗi console/server. Nếu lỗi môi trường chưa khắc phục được → `BLOCKED`, không `PASS`.

**Trước khi release internal/staging:**

- **100% P0 thuộc tính năng phát hành phải PASS**, không còn P0/P1 defect đang mở; P1 coverage theo hợp đồng được duyệt, các trường hợp blocked phải có owner và quyết định release rõ ràng.
- 12 journeys có trạng thái riêng (`PASS / FAIL / BLOCKED / NOT_READY`), tối thiểu J01–J06, J09–J12 PASS trên stack phù hợp để tuyên bố **Core E2E**; J07–J08 chỉ PASS provider E2E sau nghiệm thu thật.
- Ma trận role × resource bao gồm cả negative test ở Backend và UI; multi-role và 2-browser-context bắt buộc.
- Không có đường Mock AI → Real Work write, không lộ phiên/cookie/tài khoản khi đổi user.
- UI kiểm thử ít nhất các viewport 375/768/1440px; high-severity accessibility được xử lý theo mức release đã chốt.
- k6 localhost 20 VU theo ngưỡng trong test plan BTL: p95 <500ms và lỗi <1%, nhưng **không suy diễn** con số này sang staging/production hoặc spike không cùng ngưỡng.
- Báo cáo phân biệt `UNIT`, `API`, `REAL E2E`, `MOCK CONTRACT`, `PROVIDER LIVE` và `CHƯA XÁC MINH`; ghi SHA/config/timestamp có thể tái lập.

## 11. Hướng dẫn giao OMP triển khai test theo từng đợt

**Task đầu tiên đề xuất:** `T0 — Inventory + baseline` (read-only, không sửa code). Agent phải:

1. Đọc toàn bộ `AGENTS.md`, docs index, test plan BTL, RTM/test_cases, user stories, frontend plan, routing, contracts, current source và CI jobs phù hợp; không suy đoán theo tên file.
2. Dùng SHA của **branch đang test**; xuất `tests/full-system/coverage-matrix.md` (đề xuất) đối chiếu mỗi journey/TC với test hiện có và thiếu; classify `CURRENTLY_AUTOMATED`, `PARTIAL`, `NOT_COVERED`, `BLOCKED_PROVIDER`, `BLOCKED_FE`, `NEEDS_CONTRACT_CONFIRMATION`.
3. Chạy baseline có thể chạy trong môi trường **chỉ đọc dữ liệu sản phẩm**, dùng DB test cô lập cho mutation; ghi rõ `NOT_RUN` nếu môi trường không đáp ứng; không sửa source, test hoặc cấu hình hạ tầng trong T0.
4. Đề xuất T1 theo PR nhỏ, 5–10 TC/PR; xác định fixture, page object, API assertion và quyền âm tương ứng.
5. Xuất báo cáo và dừng; không tự chuyển sang T1–T5, không commit/push/merge, không xóa/reset bất kỳ file không liên quan.

**Trước khi bắt đầu test code ở T1 trở đi:** Chủ dự án chốt quyền cho agent thêm test/fixture và nhánh riêng. Bắt buộc Sonnet implement → independent Opus read-only review (nếu configured) → chạy lại toàn bộ test liên quan → chủ dự án nghiệm thu. Nếu thiếu provider, không giả lập kết quả live.

## 12. Liên kết nguồn đã kiểm tra

- https://github.com/TriNguyenThanh/UTask/blob/40027d95c31a45e487c57114f2b7846721050bdd/tests/test_plan.md
- https://github.com/TriNguyenThanh/UTask/blob/40027d95c31a45e487c57114f2b7846721050bdd/tests/README.md
- https://github.com/TriNguyenThanh/UTask/blob/40027d95c31a45e487c57114f2b7846721050bdd/tests/e2e/test_user_stories_e2e.py
- https://github.com/TriNguyenThanh/UTask/blob/40027d95c31a45e487c57114f2b7846721050bdd/tests/api/README.md
- https://github.com/TriNguyenThanh/UTask/blob/40027d95c31a45e487c57114f2b7846721050bdd/docs/system/business-and-permissions.md
- https://github.com/TriNguyenThanh/UTask/blob/40027d95c31a45e487c57114f2b7846721050bdd/docs/web/backend-api-handoff-guide.md
- https://github.com/TriNguyenThanh/UTask/blob/40027d95c31a45e487c57114f2b7846721050bdd/apps/web/src/app/router/router.tsx
