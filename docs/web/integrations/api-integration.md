# Tích hợp API thật vào Web (Identity trước)

**Trạng thái: Một phần.** Đã nối Identity, Classroom, Work và AI (`VITE_REAL_SERVICES`
nhận `auth,classroom,work,ai`). Thông báo và Integration (GitHub) có mã nhưng mặc định tắt cờ.
Kế hoạch gốc theo từng Phase nằm trong lịch sử làm việc của đội; tài liệu này
chỉ ghi hiện trạng đã có mã nguồn và kiểm thử.

Đối chiếu với bàn giao Backend (Đợt 1–6 và ADR-006): xem mục
[Đối chiếu bàn giao Backend](#đối-chiếu-bàn-giao-backend-rà-soát-2026-12-06).

Mọi thay đổi tích hợp nằm trên nhánh `feat/web-real-api-integration`.

## Cách chạy với Identity thật

Tạo `apps/web/.env.local` (không commit):

```
VITE_ENABLE_MOCKS=true
VITE_REAL_SERVICES=auth,classroom   # chỉ "auth" nếu chưa cần Classroom thật
VITE_API_BASE_URL=
# VITE_API_PROXY_TARGET=https://utask-api.u-code.dev   (mặc định là staging)
```

- `VITE_REAL_SERVICES` là danh sách phân cách bằng dấu phẩy
  (`auth|classroom|work|ai|notifications|integrations`). Service có trong danh
  sách không còn handler MSW; lỗi của service thật **không bao giờ** rơi về
  mock. Tên lạ hoặc tổ hợp sai làm ứng dụng báo lỗi ngay khi khởi động:
  - bật bất kỳ service nào thì phải bật cả `auth`, vì token mock không được
    service thật chấp nhận;
  - `ai` thật phải đi cùng `work` thật. Nếu `work` thật mà `ai` vẫn mock thì mọi
    nút AI bị ẩn, vì đề xuất giả sẽ ghi vào dữ liệu Work thật.
- Dữ liệu demo nằm dưới `/api/work/api/v1`. `mocks/handlers.ts` chỉ nạp nhóm
  route demo mà service tương ứng chưa thật: `/courses` và `/teacher/` theo
  `classroom`; `/projects` và `/me/` theo `work`; `/notifications` theo
  `notifications`; `/my-work` chỉ bị bỏ khi cả `work` và `classroom` thật.
- Phần chưa có backend (GitHub, thông báo, Classroom…) vẫn do MSW trả. Cầu
  nối persona (`mocks/personaBridge.ts`) ánh xạ người dùng thật sang dữ liệu
  demo để các màn đó còn hiển thị được. Trang Tích hợp GitHub hiện "chưa khả
  dụng" khi `work` thật mà `integrations` chưa thật; khi `integrations` thật, trang đọc và
  gỡ liên kết tài khoản GitHub qua Integration (xem mục Phase 5 bên dưới).
- Dev server chuyển tiếp `/api` sang staging qua proxy cùng origin
  (`vite.config.ts`) vì CORS của staging không cho `http://localhost:5173`.
  Proxy bỏ `Origin`/`Referer` và ghi lại `Domain` của cookie; nếu không,
  `refresh` và `logout-all` bị 403 `PERMISSION_DENIED`.
- `.env.production` không được commit (bị `.gitignore`). Production đặt biến trên
  Vercel: `VITE_ENABLE_MOCKS=true` (phần chưa có backend vẫn dùng MSW) và
  `VITE_REAL_SERVICES=auth,classroom`; **không** đặt `VITE_API_BASE_URL`.
  `apps/web/vercel.json` rewrite `/api/(.*)` sang `https://utask-api.u-code.dev`
  (không dùng `/api/:path*`: mẫu này không khớp đường dẫn có `/` cuối như
  `/api/classroom/courses/`, Vercel trả 404 `NOT_FOUND`)
  để trình duyệt gọi cùng origin (không cần CORS), kèm fallback SPA về
  `index.html`. Rewrite không bỏ được `Origin`, nên `refresh`/`logout-all` chỉ
  chạy khi backend xử lý xong B2.

## Hiện trạng theo Phase

| Phase | Nội dung | Nhãn |
|---|---|---|
| 0 | Proxy dev, client envelope, cờ `VITE_REAL_SERVICES`, cầu nối persona, helper idempotency/phân trang | Đã triển khai |
| 1 | Đăng nhập, đăng xuất (thu hồi phiên hiện tại), `GET /users/me` | Đã triển khai |
| 2 | Khôi phục phiên khi tải lại, tự làm mới access token, CSRF | Đã triển khai |
| 3 | Hồ sơ, đổi mật khẩu, danh sách thiết bị, đăng xuất mọi thiết bị, đặt mật khẩu lần đầu, đổi email, vô hiệu hóa tài khoản, ảnh đại diện, đăng nhập/hủy liên kết Google | Một phần (đã smoke trình duyệt hồ sơ và thiết bị, trừ đổi mật khẩu thành công và đăng xuất mọi thiết bị; các luồng mới của Đợt A chỉ kiểm bằng MSW + test đơn vị, chưa smoke backend thật; Google và avatar cần cờ `IDENTITY_GOOGLE_ENABLED` / `IDENTITY_AVATAR_ENABLED`; email đổi địa chỉ chưa có đường gửi mã — xem BE-6) |
| 4 | Đăng ký, kích hoạt, quên/đặt lại mật khẩu | Đã triển khai ở mức form + request (đã smoke trình duyệt kích hoạt link sai và quên mật khẩu; end-to-end email chưa xác minh, chờ B3; chưa submit đăng ký thật) |
| 5 | Classroom phía sinh viên: danh sách lớp, chi tiết lớp/nhóm của tôi, tham gia lớp bằng mã | Một phần (đã smoke trình duyệt trên staging; xem giới hạn) |
| 6 | Classroom: sinh viên tạo nhóm, vào nhóm bằng mã, cấp/tắt mã mời, rời nhóm, chuyển Trưởng nhóm, loại thành viên | Đã triển khai (đã smoke trình duyệt: tạo nhóm, bật mã mời, chuyển Trưởng nhóm, rời nhóm; chưa smoke giao diện vào nhóm bằng mã và loại thành viên) |
| 7 | Classroom: giảng viên đọc lớp, tạo lớp, sửa lớp, trạng thái lớp, mã tham gia, chốt lập nhóm, thêm giảng viên | Một phần (đã smoke trình duyệt trên staging; xem giới hạn) |
| 8 | Classroom: danh sách sinh viên, nhập danh sách, cho sinh viên rời lớp, chỉnh nhóm, lịch sử | Một phần (đã smoke API thật và trình duyệt; xem giới hạn) |
| 9 | Work Project: danh sách dự án của tôi, vỏ dự án + trang Thông tin & thành viên, tạo dự án từ trang nhóm (Leader), sửa/lưu trữ/mở lại dự án, lấp `project` ở trang giảng viên | Một phần (đã smoke trình duyệt trên staging; xem giới hạn) |
| 10 | Work: Board và Backlog chỉ đọc (cột theo `State` của dự án, sprint, epic, panel chi tiết task) | Một phần (đã smoke trình duyệt trên staging với Leader và Teacher; xem giới hạn) |
| 11 | Work: ghi task cốt lõi (tạo issue, kéo thả/menu đổi cột, chặn/bỏ chặn, sửa trong panel, tạo và tick nhiệm vụ con) | Một phần (đã smoke trình duyệt trên staging với Leader và Teacher; xem giới hạn) |
| 12 | Work: epic (tạo/sửa/xóa), nhãn (quản lý + gán), liên kết task, lưu trữ/xóa/khôi phục task | Một phần (đã smoke API thật và giao diện Backlog trên staging; xem giới hạn) |
| 13 | Work: sprint (tạo/sửa/bắt đầu/kết thúc), thêm/bớt issue khỏi sprint (menu và kéo thả Backlog), tiến độ + burndown, tổng quan dự án, sửa capacity | Một phần (đã smoke API thật và giao diện tạo/bắt đầu sprint trên staging; xem giới hạn) |
| 14 | Work: bình luận, lịch sử hoạt động, tệp đính kèm, phản hồi của giảng viên cho dự án | Một phần (đã smoke API thật trên staging; giao diện chỉ có test thành phần; upload từ trình duyệt có thể bị CORS của R2 chặn, B30) |
| 14 (GitHub) | Work + Integration: tài khoản GitHub, chọn repository cho dự án, tab Code thật, xác nhận/gỡ liên kết GitHub của task | Một phần (mã và test đã có, bật bằng cờ `integrations`; chưa chạy với Integration thật, xem mục Phase 5) |
| 15 | Work: Trang chủ (My Work) và Sidebar dựng từ dự án thật, tiến độ dự án cho giảng viên | Một phần (đã kiểm API đọc trên staging; chưa smoke giao diện; xem giới hạn) |
| 16 | AI: nền (client, cờ `ai`, polling) và AI tách nhiệm vụ con (`task_decomposition`) | Một phần (smoke trình duyệt với AI thật trên local ngày 2026-12-07 đạt, ~3 giây; chưa xác minh trên staging) |
| 17 | AI: gợi ý backlog (`backlog_generation`) | Một phần (smoke trình duyệt với AI thật trên local ngày 2026-12-07 đạt, ~3 giây, chưa bấm tạo issue; chưa xác minh trên staging) |
| 18 | AI: phân tích rủi ro (`risk_analysis`, chỉ đọc) | Một phần (Đợt B: nút "AI phân tích rủi ro" ở Thông tin dự án và "AI rủi ro sprint" ở sprint đang chạy, `AiRiskDialog`; smoke trình duyệt với AI thật trên local đạt cho dự án và sprint, ~4–6 giây; chưa xác minh trên staging) |
| 19+ | Admin: danh sách và chi tiết người dùng, vai trò, phiên, tạo/xóa mềm, nhật ký kiểm toán (`/admin/*`) | Một phần (đã có test với MSW; chưa smoke trên staging; xem mục Phase 2) |

## Phiên và token (Phase 1–2)

- Đăng nhập: `POST /api/auth/login`. Access token giữ trong bộ nhớ; refresh
  token là cookie HttpOnly do backend đặt. Lỗi được dịch ở
  `features/auth/errorMessages.ts` (gồm `INVALID_CREDENTIALS`, khóa tài khoản,
  chưa kích hoạt, email chưa xác minh).
- Đăng xuất: `POST /api/auth/logout` kèm `X-CSRFToken`. Nếu access token hết
  hạn (401 khác `TOKEN_REVOKED`), làm mới token đúng một lần rồi gọi lại. Nếu làm mới thất bại thì bỏ qua lần gọi lại: `revoked: false`, phiên cục bộ vẫn bị xóa.
  2xx hoặc `401 TOKEN_REVOKED` coi như đã thu hồi; `403`, lỗi mạng và `5xx` thì
  chưa thu hồi. Trạng thái cục bộ luôn bị xóa; nếu máy chủ chưa thu hồi được
  thì hiện cảnh báo.
- Khôi phục phiên: khi tải trang, `AuthProvider` ở trạng thái `restoring` →
  `POST /refresh` → `GET /users/me`. Hẹn giờ làm mới trước hạn JWT 60 giây.
- Request nhận 401 có token: refresh một lần (dùng chung một promise) rồi gọi
  lại đúng một lần với cùng `Idempotency-Key`. Refresh thất bại → về đăng nhập.
- CSRF: `refresh`, `logout` và `logout-all` cần header `X-CSRFToken`. Frontend
  lấy cookie `csrftoken` bằng `GET /api/auth/csrf` (`lib/api/csrf.ts`); endpoint
  này trả `Cache-Control: no-store`. Phần còn lại của B2 là
  `CSRF_TRUSTED_ORIGINS` cho origin production.
- Mock dùng cookie qua `document.cookie` (`Path=/`) vì MSW 3 không lưu
  `Set-Cookie` trong Node.

## Hồ sơ và bảo mật (Phase 3)

Khi `isRealService("auth")`, hai route chọn component thật; ngược lại giữ trang
mock cũ (`routes/SettingsProfileRoute.tsx`, `SettingsSecurityRoute.tsx`).

- **Hồ sơ** (`IdentityProfilePage`): đọc `GET /users/me`; chỉ đọc: email,
  tên đăng nhập. MSSV có thể cập nhật, được chuẩn hóa chữ hoa và phải chưa gán cho
  tài khoản khác. Sửa được: họ, tên, SĐT, khóa, khoa, giới thiệu, múi giờ.
  `PATCH /users/me` chỉ gửi trường đã đổi (trường tùy chọn để trống gửi
  `null`). Máy chủ trả nguyên schema `CurrentUser` (`contracts/api/identity-service.yaml`)
  nên `usePatchMe` ghi thẳng vào cache và phiên, không đọc lại `GET /users/me`.
  Từ Đợt A hồ sơ còn có: **ảnh đại diện** (`IdentityAvatarField`: kiểm tra JPEG/PNG/WebP ≤ 5 MB
  ở phía client, rồi `POST …/avatar/presigned-url` → `PUT` thẳng lên kho lưu trữ → `POST …/avatar/confirm`;
  xóa bằng `DELETE …/avatar`; hình hiện ở hồ sơ và ở khung tài khoản cạnh thanh bên) và **đổi email**
  (`IdentityEmailChangeSection`: `POST …/email-change/request`, rồi nhập mã xác minh gửi `POST …/email-change/confirm`).
  Backend chỉ bật các đường dẫn ảnh khi `IDENTITY_AVATAR_ENABLED=true`; khi tắt, các đường dẫn trả 404 và web
  báo "chưa được bật" thay vì ẩn nút theo môi trường. Mã đổi email phải nhập tay vì chưa có link trong email (BE-6).
  `VALIDATION_ERROR` hiện theo từng trường. Không cập nhật lạc quan. Trường
  "lớp sinh hoạt" không có ở Identity nên bị bỏ ở chế độ thật.
- **Thiết bị** (`IdentitySecurityPage`): `GET /sessions` hiển thị tên thiết
  bị, IP, thời điểm đăng nhập (không có "vị trí" hay "hoạt động gần nhất" vì
  API không cung cấp). Thu hồi thiết bị khác bằng `DELETE`; lỗi hiện toast,
  danh sách không đổi. Thiết bị hiện tại không có nút thu hồi, dùng nút
  "Đăng xuất".
- **Bảo mật — tài khoản** (`IdentityAccountSections`): tài khoản `has_usable_password=false` thấy form
  **Đặt mật khẩu** (`POST /password-set`) thay cho form đổi mật khẩu; thành công thì backend thu hồi mọi phiên
  nên web kết thúc phiên cục bộ và chuyển `/login`, như đổi mật khẩu. Tài khoản có `linked_providers` chứa
  `"google"` thấy mục **Tài khoản liên kết** với nút hủy liên kết (`DELETE /oauth/google`), bị khóa cho tới khi
  có mật khẩu (backend cũng từ chối bằng `CANNOT_UNLINK_ONLY_AUTH_METHOD`). Mục **Vô hiệu hóa tài khoản**
  (`DELETE /users/me`) hỏi mật khẩu hiện tại nếu tài khoản có mật khẩu; tài khoản Google-only phải đã đăng nhập
  trong 15 phút gần nhất (`RECENT_LOGIN_REQUIRED`, backend trả thông báo tiếng Việt). Thành công thì phiên cục bộ bị xóa.
- **Đăng nhập Google**: nút "Tiếp tục với Google" ở `LoginForm` gọi `POST /oauth/google/start` với
  `redirect_uri = <origin web>/auth/google/callback`, nhớ `returnTo` trong `sessionStorage`, rồi chuyển hướng tới Google.
  Route công khai `/auth/google/callback` đọc `code`, `state` (hoặc `error`) và gọi `POST /oauth/google` đúng một lần
  (`code` dùng một lần). **`redirect_uri` phải khớp chính xác `IDENTITY_GOOGLE_CALLBACK_URI` của backend và URI đã đăng ký ở
  Google**, nếu không backend trả 400. Backend tắt tính năng thì `start` trả 404 và web báo "chưa được bật".
- **Đổi mật khẩu**: `POST /password-change`. Thành công: backend thu hồi mọi
  phiên nên frontend xóa phiên cục bộ rồi chuyển `/login` kèm thông báo (router
  state `notice`). Sai mật khẩu cũ hiện lỗi ở ô tương ứng; lỗi không thuộc
  trường nào (ví dụ 503) hiện dưới form. Luật độ mạnh mật khẩu do backend
  quyết định, frontend không sao chép.
- **Đăng xuất mọi thiết bị**: hộp thoại xác nhận → `POST /logout-all` → `/login`
  kèm số phiên đã thu hồi. Nếu gọi lỗi, hiện cảnh báo máy chủ chưa thu hồi.
- Cài đặt GitHub/thông báo vẫn là demo MSW (`Chưa triển khai` ở backend).

## Đăng ký, kích hoạt, khôi phục mật khẩu (Phase 4)

Các route công khai (`app/router/router.tsx`), luôn gọi API thật qua client;
ở chế độ mock chúng gọi handler MSW cùng hợp đồng.

| Route | Hành vi |
|---|---|
| `/register` | `POST /register` (`email, username, first_name, last_name, password1, password2`). Thành công (201) hiện "Đăng ký thành công, kiểm tra email"; không tự đăng nhập. `VALIDATION_ERROR` hiện theo trường |
| `/auth/activate?key=` | `POST /activate {key}`. Thiếu `key` → màn "Liên kết kích hoạt không hợp lệ". Mục tùy chọn "Tài khoản do giảng viên tạo? Đặt mật khẩu" gửi thêm `new_password1/2` khi có điền. Link sai/hết hạn (404 `RESOURCE_NOT_FOUND` hoặc `INVALID_ACTIVATION_TOKEN`) kèm ô "Gửi lại email kích hoạt" (`POST /activation/resend`). `ACCOUNT_ALREADY_ACTIVE` hiện màn đã kích hoạt + link đăng nhập. Thành công → `/login` kèm thông báo |
| `/forgot-password` | `POST /password-reset/request`. Luôn hiện "Nếu email tồn tại, bạn sẽ nhận được hướng dẫn." khi 2xx (không lộ email có tồn tại). 503/429 hiện lỗi và **không** báo đã gửi |
| `/auth/reset?uid=&token=` | `POST /password-reset/confirm`. Thiếu `uid` hoặc `token` → màn link không hợp lệ. Token sai/hết hạn (lỗi trường `token`/`uid`) → thông báo kèm link "Yêu cầu liên kết mới". Thành công → `/login` kèm thông báo |

Route cũ `/reset-password` đã bị xóa (không giữ alias); link email của backend
dùng `/auth/reset` và `/auth/activate`. Trang đăng nhập có link "Đăng ký".
Frontend chỉ kiểm tra tối thiểu (bắt buộc, ≥ 8 ký tự, khớp xác nhận); luật độ
mạnh mật khẩu do backend quyết định và lỗi hiện theo trường.

Link demo khi chạy mock: `/auth/activate?key=mock-activation-key` và
`/auth/reset?uid=mock&token=mock-reset-token`.

Chưa xác minh: email thật có tới hộp thư và đúng định dạng link không (B3);
`ACCOUNT_ALREADY_ACTIVE` chỉ thấy trong mã provisioning của backend, còn kích
hoạt lại link đã dùng thực tế có thể trả 404.

## Classroom phía sinh viên (Phase 5)

Bật bằng `VITE_REAL_SERVICES=auth,classroom`. Mã nằm ở `lib/api/classroom/`
(`dto.ts`, `endpoints.ts`, `adapters.ts`, `loaders.ts`) và
`lib/query/classroomHooks.ts`. `/courses` và `/courses/:courseId` chọn nguồn
dữ liệu bằng `isRealService("classroom")`; lỗi không rơi về mock.

| Màn | Nguồn thật | Ghi chú |
|---|---|---|
| `/courses` | `GET /classes/` + `GET /courses/` | Nhóm theo `Class.term`. `courseId` = `Class.id`; `courseCode` lấy từ `Course.code` (nối qua `Class.course`), thiếu thì dùng `Class.code`; `courseName` = `Class.name` |
| Nhóm của tôi | `GET /classes/{id}/groups/` rồi `GET /groups/{id}/members/` từng nhóm | Từ Phase 2 dùng `GET /classes/{id}/my-group/` (403 `ENROLLMENT_REQUIRED` nghĩa là không ghi danh; `data: null` nghĩa là chưa có nhóm); không còn dò từng nhóm. Dòng này ghi lại cách cũ chỉ để so sánh |
| Giảng viên | `GET /classes/{id}/teachers/` + `POST /auth/users/batch` | ACTIVE, PRIMARY trước. Lỗi tra cứu → để trống, không làm hỏng trang |
| Tham gia lớp | `POST /classes/join/ {code}` + `Idempotency-Key` | Khóa sinh mới mỗi lần mở hộp thoại; lỗi hiện `error.message` (mã sai, hết hạn 409…). Thành công → refetch danh sách |

Giới hạn khi chạy thật (mỗi mục là dữ liệu mà API hiện không cung cấp):

- Không có đề tài (`team.topic = null`): mục Đề tài hiện nút soạn đề tài từ Phase 4 (ở bản đầu mục này ẩn).
- Không có kỹ năng/trách nhiệm: hai cột ẩn khi không ai có dữ liệu.
- Trạng thái chờ duyệt lấy từ `my-join-requests?status=PENDING` (Phase 4); vẫn không có hạn đăng ký nhóm.
- Sinh viên không đọc được danh sách ghi danh (403) và không đọc được thành
  viên nhóm khác (404): `classSize = null` (ẩn "Sĩ số lớp"), `formation = null`
  (thay hai bảng "nhóm còn chỗ" và "bạn học chưa có nhóm" bằng thông báo).
- `repository`, `projectId`, `projectKey` = `null` (chưa nối Work/Integration).

Chưa xác minh: chạy thật với sinh viên đã ghi danh (chưa có tài khoản/mã lớp
trên staging); enum trạng thái suy ra từ ràng buộc DB vì OpenAPI không khai báo.

## Sinh viên thao tác nhóm (Phase 6)

Chỉ có ở `VITE_REAL_SERVICES` chứa `classroom`; chế độ mock giữ form cũ. Mọi
lệnh gửi `Idempotency-Key` mới (UUID) cho mỗi ý định: hộp thoại tạo nhóm/tham
gia nhóm sinh khóa khi mở, các lệnh có lý do sinh khóa khi bấm xác nhận. Không
cập nhật lạc quan; chỉ refetch sau thành công và cả khi gặp 409.

| Thao tác | API | Ghi chú |
|---|---|---|
| Tạo nhóm | `POST /groups/ {class_id, name}` | Chỉ nhập tên nhóm: cỡ nhóm cấu hình theo lớp; mô tả và kỹ năng cần tuyển chưa có API. Nút tạo bị vô hiệu khi lớp đã chốt nhóm hoặc không mở. Lỗi `name` hiện dưới ô nhập |
| Tham gia nhóm | `POST /groups/join/ {code}` | Nút "Tham gia nhóm bằng mã" ở màn chưa có nhóm. Lỗi (`ACCESS_CODE_EXPIRED`, `GROUP_FULL`, `ALREADY_IN_GROUP`…) hiện lời của server |
| Mã mời | `POST /groups/{id}/invite-code/ {version, enabled}` | Chỉ Trưởng nhóm thấy. Mã thô chỉ có trong kết quả lúc cấp: hiện một lần kèm nút sao chép và cảnh báo, không lưu; tải lại trang là mất. Trạng thái bật/tắt lấy từ `invite_expires_at` |
| Rời nhóm / Giải thể nhóm | `POST /groups/{id}/leave/ {version, reason[, dissolve_if_sole_member]}` | Thành viên thường: nút "Rời nhóm". Trưởng nhóm còn thành viên ACTIVE khác: nút "Rời nhóm" bị vô hiệu (backend trả `LEADER_SUCCESSOR_REQUIRED`), phải chuyển quyền trước. Trưởng nhóm là thành viên ACTIVE duy nhất: nút đổi thành "Giải thể nhóm", mở hộp thoại nêu hậu quả (nhóm bị lưu trữ, thu hồi mã mời, không hoàn tác) và xin lý do; chỉ sau khi xác nhận mới gửi `dissolve_if_sole_member: true`. Nhóm vừa có thêm người thì backend vẫn từ chối bằng `LEADER_SUCCESSOR_REQUIRED` (giao diện báo cần chuyển quyền); lớp đã chốt nhóm trả `GROUPING_LOCKED` (giữ nguyên chính sách). Thành công thì refetch và quay về màn chưa có nhóm |
| Chuyển Trưởng nhóm / Loại thành viên | `POST .../transfer-leader/`, `.../remove-member/ {version, reason, user_id}` | Chỉ Trưởng nhóm thấy nút, trên hàng của thành viên khác |

`version` = `Group.source_version` của nhóm đang hiển thị. `VERSION_CONFLICT`
hiện "Dữ liệu nhóm đã thay đổi, hãy thử lại." và refetch; lỗi khác giữ lời của
server. Lý do dùng `components/feedback/ReasonDialog` (chuyển từ
`features/projects`, đã có sẵn trước đó): bắt buộc 3–500 ký tự, chặt hơn mức tối
thiểu 1 ký tự của backend. UI chỉ ẩn nút theo vai trò; quyền do backend quyết
định.

`patchGroup` (đổi tên/lưu trữ nhóm) đã có hàm gọi và test nhưng chưa có giao
diện vì màn hiện tại không có chức năng đổi tên nhóm.

Chưa xác minh: chạy thật với staging (chưa có sinh viên đã ghi danh để thử).

## Giảng viên quản lý lớp (Phase 7)

Chỉ có ở `VITE_REAL_SERVICES` chứa `classroom`; chế độ mock giữ nguyên giao
diện demo (nút "Tạo lớp" bị vô hiệu, mục Cài đặt chỉ xem). Mỗi lệnh gửi
`Idempotency-Key` mới cho mỗi lần bấm, không cập nhật lạc quan, refetch sau
thành công và cả khi 409 (xóa cache `teacher/<user>` và `classroom`).

**Đọc (Teacher)**: `useTeacherCourses/Course/Students/Teams` chọn nguồn Classroom
khi `classroom` là dịch vụ thật.

| Màn | Nguồn | Ghi chú |
|---|---|---|
| Danh sách lớp | Từ Phase 2: `GET /teacher/classes/summary/` (đã lọc theo phân công giảng dạy). Cách cũ: `GET /classes/`, `GET /courses/` rồi mỗi lớp `enrollments/` + `groups/` | Cách cũ chỉ lấy `total_count`, mỗi lớp 2 request nhẹ. `Chưa có nhóm` để trống (`—`) vì cần thành viên của mọi nhóm |
| Chi tiết lớp | `GET /classes/{id}/`, `enrollments/`, `groups/`, `groups/{id}/members/`, `teachers/` + `POST /users/batch` | Tải một lần rồi dùng chung cho Tổng quan, Sinh viên, Nhóm (30 giây). Thành viên các nhóm đọc theo lô 5 request |
| Sinh viên / Nhóm | cùng dữ liệu trên | Tên, email, mã sinh viên lấy từ `profile` (B4a) |
| Giám sát, chi tiết nhóm | Từ Phase 2 đọc `/teacher/oversight/projects/` của Work | Trước đó trang nói rõ "chưa khả dụng", không hiện số 0 |

Các số liệu thuộc Work (`teamsWithoutProject`, `teamsWithSignals`, `overdue`,
`lastActivity`) là `null` ở chế độ thật: giao diện hiện "Chưa có dữ liệu" hoặc
`—`, tổng ở bàn làm việc để trống thay vì cộng thiếu. "Cần chú ý" ở bàn làm
việc bị ẩn. Mã tham gia thô không đọc lại được (backend chỉ lưu băm): lớp chỉ
hiện "Đang bật" khi `join_code_expires_at` còn hạn.

**Ghi**

| Thao tác | API | Ghi chú |
|---|---|---|
| Tạo lớp | (nếu môn mới) `POST /courses/ {code, name}` rồi `POST /classes/ {course_id, code, name, term, starts_on, ends_on, group_min_size, group_max_size}` | Chọn môn có sẵn hoặc tạo môn mới. Hai khóa idempotency riêng; khóa đổi khi người dùng sửa form. Lỗi theo trường hiện cạnh ô; thành công mở trang lớp. Người tạo thành giảng viên phụ trách chính |
| Sửa lớp | `PATCH /classes/{id}/ {version, name, term, starts_on, ends_on, group_min_size, group_max_size}` | Mã lớp và môn không đổi được. Form nạp lại khi `version` đổi |
| Trạng thái | `POST /classes/{id}/state/ {version, status}` | Đóng, mở lại, lưu trữ đều hỏi xác nhận; lưu trữ không mở lại được (`CLASS_ARCHIVED`) |
| Mã tham gia | `POST /classes/{id}/join-code/ {version, enabled}` | Mã thô hiện một lần kèm cảnh báo và nút sao chép, chỉ nằm trong state của thẻ. Thay mã hoặc tắt mã hỏi xác nhận. Hạn mặc định 7 ngày do backend đặt; giao diện chưa cho chọn hạn |
| Chốt lập nhóm | `POST /classes/{id}/lock-grouping/ {version}` | Từ Phase 4 có `unlock-grouping` (bắt buộc nhập lý do) và `force:true` khi gặp `GROUPING_PRECONDITIONS_UNMET`, nên hộp xác nhận không còn nói "không mở lại được" |
| Thêm giảng viên | `POST /classes/{id}/teachers/assign/ {version, user_id, role: CO_TEACHER, status: ACTIVE}` | Từ Phase 2 tìm giảng viên bằng `GET /users/search` (debounce 300 ms, tối thiểu 2 ký tự). Cách cũ: nhập UUID rồi tra bằng `POST /users/batch`. Người được thêm phải có role `TEACHER` và tài khoản đang hoạt động (`INVALID_TEACHER` nếu không) |

`version` = `Class.version` của lớp đang hiển thị. `VERSION_CONFLICT` hiện "Lớp
học đã thay đổi, hãy xem lại dữ liệu mới rồi thử lại."; lỗi khác (ví dụ
`PERMISSION_DENIED` khi không phải giảng viên của lớp) giữ lời của server.
Giao diện chỉ ẩn nút theo trạng thái; quyền do backend quyết định.

Đã làm sau Phase 7 (xem FE-10): sửa/lưu trữ/mở lại môn học (`PATCH /courses/{id}/`,
`POST /courses/{id}/archive/`, `POST /courses/{id}/unarchive/`).
Chưa làm trong Phase 7:
cho giảng viên nghỉ lớp
(`assign` với `status: LEFT`, làm ở Phase 2 mục C2.7) và đổi giảng viên chính; chọn hạn của mã tham
gia. Các thao tác thêm/nhập/điều chỉnh sinh viên và nhóm làm ở Phase 8.

Đã smoke: API thật trên staging (tạo môn, tạo lớp, sửa, xung đột phiên bản
`VERSION_CONFLICT`, cấp mã, sinh viên vào lớp bằng mã, đếm `total_count`,
thêm giảng viên, thêm sinh viên làm giảng viên bị `INVALID_TEACHER`, sinh viên
đổi trạng thái bị `PERMISSION_DENIED`, chốt lập nhóm, đóng, lưu trữ) và
trình duyệt Chromium (đăng nhập giảng viên, danh sách lớp, tạo môn + lớp từ
form, mã hiện một lần, lưu sửa, hộp chốt lập nhóm, tab Sinh viên/Nhóm/Giám
sát). Hai tài khoản giảng viên trên staging:
`bachnhahuyen28@gmail.com` (đã có role TEACHER) và `vinhxuanan28@gmail.com`
(gán thêm role TEACHER ở Phase 7). Dữ liệu smoke là các lớp `SMK…`/`UI…` đã
lưu trữ.

## Giảng viên quản lý sinh viên, nhóm và lịch sử (Phase 8)

Cũng chỉ có ở `VITE_REAL_SERVICES` chứa `classroom`; chế độ mock giữ nút xem
trước bị vô hiệu như trước. Mỗi lệnh gửi `Idempotency-Key` sinh một lần cho mỗi
ý định của người dùng, dùng lại khi thử lại cùng nội dung, không cập nhật lạc
quan, và làm mới cache `classroom` + `teacher/<user>` khi thành công.

| Thao tác | API | Ghi chú |
|---|---|---|
| Thêm một sinh viên | `POST /classes/{id}/students/ {students:[{row_number, email?, student_id?, first_name?, last_name?}]}` | Hộp "Thêm sinh viên" gửi một dòng; kết quả từng dòng hiện ngay trong hộp. Email chưa có tài khoản sẽ được tạo tài khoản chờ kích hoạt (email kích hoạt do Identity gửi, B3) |
| Nhập danh sách | cùng API, mỗi lô tối đa 100 dòng | Chỉ gửi dòng không có lỗi định dạng; dòng trùng trong file vẫn gửi để backend đánh dấu `DUPLICATE_IN_LIST`. Các lô gửi tuần tự, mỗi lô một khóa idempotency tạo từ đầu lượt; lô lỗi dừng cả lượt, "Thử lại" chỉ gửi lại các lô chưa xong với đúng khóa cũ. Tóm tắt cộng gộp các lô, mỗi dòng có nhãn tiếng Việt theo `reason` |
| Loại sinh viên khỏi lớp | `POST /classes/{id}/enrollments/{enrollmentId}/exit/ {reason}` | Hộp lý do 3–500 ký tự; cảnh báo nếu sinh viên đang là Leader (server từ chối nếu chưa chỉ định Leader mới, B11) |
| Chuyển/xếp/bỏ khỏi nhóm | `POST /classes/{id}/adjust-member/ {user_id, target_group_id \| null, successor_user_id?, reason}` | Lý do bắt buộc. Leader rời nhóm phải chọn người kế nhiệm trong nhóm đó. `target_group_id: null` là bỏ khỏi nhóm |
| Chỉ định Leader | `POST /groups/{id}/transfer-leader/ {version, user_id, reason}` | `version` = `Group.source_version` của nhóm; Leader cũ thành thành viên thường |
| Tạo nhóm cho sinh viên | `POST /groups/ {class_id, name, leader_id}` | Giảng viên chọn một sinh viên chưa có nhóm làm Leader đầu tiên; không cần lý do |
| Lịch sử lớp | `GET /classes/{id}/activities/?page_size=50` | Thẻ "Lịch sử lớp" ở Tổng quan. Chỉ giảng viên của lớp hoặc admin đọc được |
| Lịch sử nhóm, chi tiết nhóm | `GET /groups/{id}/activities/`, dữ liệu nhóm đã tải | Trang nhóm hiện thành viên và lịch sử; project/tiến độ nói rõ là chưa có dữ liệu (cần Work) |

Lịch sử hiện nhãn tiếng Việt cho các `verb` đã biết (`class.*`, `enrollment.*`,
`group.*`, `group.member.*`); `verb` lạ hiện nguyên mã để không che sự kiện.
Tên người làm tra bằng `POST /users/batch`; người không tra được hiện "Không rõ".

Đã smoke API thật trên staging (lớp tạm đã lưu trữ): nhập 3 tài khoản có sẵn
(`EXISTING`), email giảng viên (`FLAGGED_ROLE_CONFLICT`), dòng chỉ MSSV
(`STUDENT_ID_NOT_FOUND`), dòng trùng (`DUPLICATE_IN_LIST`), nhập lại cùng người
(`ALREADY_ENROLLED`), 101 dòng bị từ chối `VALIDATION_ERROR`, tạo nhóm với
`leader_id`, xếp thành viên, chuyển Leader có người kế nhiệm, Leader duy nhất bị
`LEADER_SUCCESSOR_REQUIRED` (B11), loại sinh viên, lịch sử mới nhất trước,
`page_size=50` được tôn trọng, sinh viên đọc lịch sử lớp bị 403, người đã rời
nhóm đọc lịch sử nhóm bị 404. Đã smoke trình duyệt Chromium (đăng nhập giảng
viên, danh sách sinh viên, hộp loại Leader bị server từ chối, thêm một sinh
viên đã bị loại, nhập file có 2 dòng với tóm tắt và nhãn lý do, hộp điều chỉnh
nhóm, trang nhóm và thẻ lịch sử). **Chưa smoke trình duyệt** cho di chuyển thật
một thành viên, chỉ định Leader, tạo nhóm và nhập quá 100 dòng (các luồng này có
test giao diện với MSW và đã kiểm tra API thật ở trên).

Ghi chú lịch sử Phase 8: lúc đó chưa có duyệt yêu cầu gia nhập và khôi phục ghi danh.
Hai luồng này được bổ sung ở mục Phase 3 bên dưới. Phân trang lịch sử quá 50 dòng
vẫn ngoài phạm vi đợt bổ sung này.

## Work Project (Phase 9)

Chạy khi `VITE_REAL_SERVICES` có `work`. Kế hoạch chi tiết:
[work-api-intergration-plan.md](work-api-intergration-plan.md). Kế hoạch các phần
Work còn lại (Phase 10–15, không gồm AI): [work-full-integration-plan.md](work-full-integration-plan.md).

| Việc | API | Ghi chú |
|---|---|---|
| Danh sách dự án | `GET /api/work/projects/?status=all` (tải hết, `page_size=100`) | Tab Đang hoạt động/Đã lưu trữ lọc phía client. `meta.scope.partial` hiện banner cảnh báo (giảng viên có thể thiếu dự án của lớp mình phụ trách) |
| Vỏ dự án, Thông tin & thành viên | `GET /projects/{id}/`, `GET /projects/{id}/members/?status=ACTIVE` | Tên lớp/môn/nhóm tra thêm từ Classroom, lỗi thì để trống. Người ngoài dự án nhận 404 → "Không tìm thấy dự án". Backlog, Board, Code, Cài đặt hiện "chưa khả dụng" |
| Tạo dự án | `POST /projects/` + `Idempotency-Key` | Chỉ Leader, nút ở trang nhóm. `identifier` `^[A-Z0-9]{2,10}$` duy nhất toàn hệ thống (`DUPLICATE_IDENTIFIER` → lỗi ở ô mã). Gửi lại cùng khóa khi bấm thử lại |
| Sửa dự án | `PATCH /projects/{id}/` + `expected_version` | Chỉ Leader, chỉ gửi trường đổi. `VERSION_CONFLICT` tải lại dữ liệu |
| Lưu trữ / mở lại | `POST /projects/{id}/archive/`, `/unarchive/` + `expected_version` | Không gửi `Idempotency-Key` (backend không dedupe). `version` lấy từ phản hồi |
| Giảng viên | Nhóm → dự án qua `GET /projects/` | `TeacherTeam.project` và `teamsWithoutProject` chỉ có khi `partial` không bật; ngược lại giữ "chưa có dữ liệu" |

Đã smoke trình duyệt trên staging (STUDENT Leader và TEACHER): `/projects` rỗng,
tạo dự án từ trang nhóm, chuyển hướng sang `/projects/{id}/info`, danh sách có
dự án, sửa tên, lưu trữ rồi mở lại, `/projects/{id}/board` hiện "chưa khả dụng",
tạo trùng `identifier` hiện lỗi ở ô mã, giảng viên thấy "Chế độ chỉ xem" không
có nút sửa/lưu trữ và thấy tên dự án ở trang nhóm. Quan sát: `GET
/projects/{id}/members/` mất khoảng 5 giây trên staging (lệnh ghi chờ tải lại
xong mới hết "Đang lưu…"); `weekly_capacity` của Leader mới tạo là 0. Chưa
smoke: 503 `CLASSROOM_UNAVAILABLE`, `partial`, dự án của lớp đã `ARCHIVED`,
nhiều dự án một nhóm, tạo dự án khi `CONCURRENT_MUTATION_IN_PROGRESS`.

Chưa làm trong Phase 9: Board, Backlog, Sprint, Task, Comment, Dashboard,
GitHub, AI (B14). Sidebar và My Work chạy thật từ Phase 15 (B20), nên
`CourseEnrollment.projectId` giờ có người tiêu thụ; dự án smoke chỉ lưu trữ
được vì Work không có API xóa (B18).

## Work Board và Backlog chỉ đọc (Phase 10)

Chạy khi `VITE_REAL_SERVICES` có `work`. Kế hoạch: [work-full-integration-plan.md](work-full-integration-plan.md).
Mã ở `lib/api/work/` (`endpoints.{projects,tasks,sprints}.ts`, `workspaceAdapters.ts`,
`loaders.ts` → `loadWorkspace`) và hook `useWorkspaceReal`, `useTaskReal` trong
`lib/query/workHooks.ts`. Board/Backlog dùng lại component demo qua
`ProjectWorkspaceContext`; `RealWorkspaceBoundary` nạp dữ liệu thật. Mọi thao
tác ghi tắt (`canWrite=false`) cho đến Phase 11; thanh AI và liên kết AI key ẩn.

Quyết định: cột Board là các `State` của dự án theo `sequence` (cột `CANCELLED` ẩn);
`rank` là số `sort_order`; Board/Backlog đọc `GET /projects/{id}/tasks/?expand=…`;
quan hệ task↔sprint dựng từ `tasks?sprint_id=<id>` cho sprint chưa `COMPLETED`;
mô tả hiển thị `description_stripped`, không render `description_html`.

Đã smoke trình duyệt trên staging (Leader, Teacher): Board có đủ 5 cột theo state,
thẻ đúng cột, Backlog tách sprint/Product Backlog, lọc theo epic, panel `?issue=`
hiện trạng thái thật của task. Tải workspace mất khoảng 8–11 giây (phần lớn do
`members` chậm, B21).

Giới hạn đã biết:

- Ưu tiên `URGENT` hiển thị là "Cao"; chỉ hiện người được giao đầu tiên; Backlog không có `hasPullRequest` nên bộ lọc "Có Pull Request" bị ẩn ở Backlog; Board thật lấy cờ này từ endpoint kanban (xem mục Phase 5).
- Người được giao hiện "?" khi `display_name` rỗng (B21).
- Bình luận và lịch sử trong panel do hook cộng tác nối vào. Liên kết GitHub lấy từ `github_links` của chi tiết task (`expand=github_links`): nhánh, commit, Pull Request; liên kết có URL http(s) mở ở tab mới, nhãn kèm đường dẫn sau `owner/repo` (ví dụ `pull/42`).
- Task đã xong trong sprint `COMPLETED` hiện như nằm ngoài sprint (D4).
- Dòng Backlog hiện trạng thái suy ra từ nhóm state ("Cần làm" cho cả Backlog và To Do); Board và panel hiện đúng tên state.

## Work ghi task cốt lõi (Phase 11)

Trạng thái: **Một phần**. Mã: `lib/api/work/endpoints.tasks.ts` (`createTask`, `createSubtask`, `patchTask`, `transitionTask`, `blockTask`, `unblockTask`, `listTaskOrderInState`), hook `lib/query/workWriteHooks.ts`, `features/projects/lib/transitionNeighbours.ts`.

- Quyền: Leader ghi mọi task; giảng viên và dự án lưu trữ không có nút ghi. Backend chưa chặn thành viên thường tạo nhãn (`metadata.py`), UI chỉ cho Leader. **Lệch hợp đồng:** từ Đợt 1 backend cho người được giao sửa cả ba trường `title`, `description_html`, `acceptance_criteria` (`apps/core-service/apps/tasks/services/mutations.py:77`), nhưng web vẫn khóa hai ô `title` và `acceptance_criteria` (`features/projects/lib/issueForm.ts:92-110`).
- `Idempotency-Key` chỉ ở tạo issue và tạo nhiệm vụ con; PATCH, transition, block, unblock không gửi. Block/unblock là `PATCH`.
- Đổi cột: server tính vị trí trên **cột đầy đủ** (gồm nhiệm vụ con và task ngoài sprint đang chạy), nên neighbor không lấy từ cột Board đang hiện. Client gọi `GET tasks?state_id=&fields=id,sort_order` rồi `planNeighbours` chọn hàng xóm liền kề; chuyển cột từ menu thì xếp cuối cột.
- Cập nhật lạc quan, hoàn tác và tải lại khi lỗi. Thành công chỉ ghi `version` và `sort_order` thật, không tải lại workspace.
- `VERSION_CONFLICT` ở form sửa: hiện "Dữ liệu đã được cập nhật bởi thao tác khác…" và nạp lại form theo bản mới.
- `description_html` gửi đúng text nhập, không render HTML.

Giới hạn:

- Backlog vẫn chỉ đọc: thêm/bớt sprint thuộc Phase 13, thứ tự trong section Backlog chưa có ngữ nghĩa neighbor hợp lệ.
- Chưa có nút chặn trong panel, dùng menu thẻ trên Board. Menu chặn ẩn với task COMPLETED/CANCELLED.
- Tick nhiệm vụ con chuyển sang state COMPLETED đầu tiên; bỏ tick chuyển sang state UNSTARTED đầu tiên (đặt cuối cột).
- Tạo issue từ Board khi có Sprint đang chạy: mặc định có ô "Thêm vào Sprint đang chạy" kèm "Lý do thêm vào Sprint" (bắt buộc, vì backend đòi `scope_change_reason` với sprint `ACTIVE`). Backend không có lệnh "tạo trong sprint" nên đây là hai lệnh: `POST /projects/{id}/tasks/` rồi `POST /sprints/{id}/tasks/` (`action: ADD`, hook `useAddTaskToSprint`). Lệnh thêm lỗi thì issue vẫn đã tạo, nằm ở Product Backlog; web báo rõ và không gửi lại lệnh tạo. Bỏ chọn ô thì issue vào Product Backlog như trước. Sprint đang chạy nhưng chưa có issue: Board hiện "Sprint chưa có issue" kèm link "Mở Backlog", thay vì "Không có issue khớp bộ lọc". Đã smoke trên staging (Leader, sprint đang chạy, issue hiện ngay trên Board; đã dọn dẹp).
- Kiểm tra trên: `tsc`, 70 file test cả khi có và không có `.env.local` (test đầu tiên của `RealWorkspace` có lần chậm khi cả bộ chạy song song), build. ESLint không chạy được (thiếu module).
- Smoke trình duyệt (staging): Leader tạo issue, đổi cột bằng menu và tải lại, chặn/bỏ chặn, sửa tiêu đề trong panel, tạo nhiệm vụ con; Teacher không có nút tạo issue hay menu thao tác. Chưa smoke: kéo thả bằng chuột, thành viên không phải Leader, `VERSION_CONFLICT` trên staging, tick nhiệm vụ con.

## Work epic, nhãn, liên kết, lưu trữ/xóa (Phase 12)

Trạng thái: **Một phần**. Mã: `lib/api/work/endpoints.tasks.ts` (epic, nhãn, `setTaskLabels`, `createRelation`/`deleteRelation`, `changeTaskLifecycle`, `listTasksInScope`), hook `lib/query/workMetaHooks.ts`, giao diện `EpicDialog`, `LabelManagerDialog`, `IssueExtras`, `RealBacklogTools`.

- **Epic** (cột Epics ở Backlog): Leader tạo/sửa/xóa. Người phụ trách epic (không phải Leader) chỉ sửa tên, mô tả, trạng thái; form tắt ô người phụ trách và hai ô ngày. Client chặn `start_date > target_date` trước khi gửi (server trả 400 `VALIDATION_ERROR` với `details` rỗng). Epic không có `version` nên không có hộp "nạp lại sau xung đột".
- **Nhãn**: Leader quản lý (tạo/đổi tên/màu/xóa) từ "Quản lý nhãn" ở Backlog; màu phải `#RRGGBB`. Xóa nhãn gỡ khỏi mọi task nên mọi cache Work được làm mới. Gán/bỏ nhãn ở panel dùng `POST tasks/{id}/labels/` (`ADD`/`REMOVE`) kèm `expected_version`; Leader hoặc người được giao đều làm được.
- **Liên kết** (panel): `BLOCKS`, `BLOCKED_BY`, `DUPLICATE`, `RELATES_TO`, hiển thị theo góc nhìn task đang xem (`expand=relations` chỉ có ở `getTask`). Mã lỗi vòng chặn thật là `DAG_CYCLE_DETECTED` (409), hiện "Liên kết này tạo vòng chặn."; liên kết trùng là 409 `INVALID_OPERATION`.
- **Lưu trữ/xóa/khôi phục** (Leader): nút trong panel kèm `ConfirmDialog`, sau thành công panel đóng. Backlog có bộ chọn "Đang hoạt động / Đã lưu trữ / Đã xóa" (`status=archived|deleted`), Leader mở lại hoặc khôi phục từ đó. Xóa mềm cascade cả nhiệm vụ con; khôi phục con khi cha còn bị xóa trả `INVALID_OPERATION`, UI hiện nguyên văn.
- Không gửi `Idempotency-Key` ở mọi lệnh Phase 12 (backend không đăng ký receipt cho chúng).

Giới hạn:

- Không có giao diện đổi cha hoặc đổi `type` của task: backend không có URL cho `reparent_task` và `type` bất biến.
- Danh sách "Đã lưu trữ/Đã xóa" là danh sách phẳng (mã, tiêu đề), không mở được panel.
- Nhãn hiện trên thẻ (tối đa 3, phần dư gộp "+n") lấy từ `expand=labels` của danh sách task; chưa lọc theo nhãn.
- Epic lỗi không làm hỏng Board/Backlog: workspace đặt `partial` và hiện "Một phần dữ liệu chưa tải được (danh sách epic)."; states, tasks, sprints lỗi vẫn là lỗi cả trang.
- Đích liên kết chỉ chọn trong issue đã tải ở Board/Backlog (không gồm nhiệm vụ con).
- Kiểm tra: `tsc`, 74 file / 980 test cả khi có và không có `.env.local`, build; (Lúc đó ESLint chưa được cài; nay đã có, xem mục Phase 5.) Smoke staging: API thật cho epic (cả lỗi ngày), nhãn, gán nhãn, liên kết, vòng chặn, trùng, lưu trữ/mở lại/xóa/khôi phục; giao diện Backlog tạo epic (lỗi ngày rồi thành công), xóa epic, mở hộp nhãn, tab "Đã lưu trữ". Chưa smoke giao diện: gán nhãn và liên kết trong panel, xóa/lưu trữ từ panel, khôi phục từ tab, thành viên không phải Leader.

## Work sprint, tiến độ, tổng quan (Phase 13)

- Quyền: chỉ Leader tạo/sửa/bắt đầu/kết thúc sprint, đổi phạm vi sprint và sửa capacity. Thành viên và giảng viên chỉ xem. Dự án lưu trữ ẩn mọi nút ghi.
- Mọi lệnh ghi sprint đọc lại `version` của sprint ngay trước khi gửi (workspace không giữ `version` sprint). `start`, `tasks`, `close` gửi `Idempotency-Key`; tạo sprint, sửa sprint và capacity thì không.
- Bắt đầu cần đủ hai ngày và chưa có sprint đang chạy (nút tắt kèm lý do nếu thiếu ngày). Kết thúc chọn sprint nháp đích hoặc trả issue chưa xong về Product Backlog.
- Đổi sprint của issue dùng lại menu/kéo thả Backlog (`useIssueMover`). Backlog thật giờ ghi được. Đổi sprint là REMOVE rồi ADD, **không nguyên tử**; sprint đang chạy bắt buộc có lý do (`scope_change_reason`). Đổi sprint không đổi `version` của task.
- Tiến độ và burndown (theo điểm ước lượng) lấy từ server cho sprint đang chạy; đường lý tưởng tự vẽ phía client. Tổng quan dự án ở trang Thông tin; `GET .../dashboard/` **không nhận query param** (có param → 400 trên staging).
- Capacity sửa ngay trong bảng thành viên; chỉ Leader, dự án chưa lưu trữ. Bảng khối lượng có cột "Dùng capacity (ước lượng)" = điểm đã giao / capacity tuần, **tính phía client** (server không trả); "—" khi chưa đặt hoặc bằng 0. Đơn vị: capacity là giờ/tuần còn điểm là story point, nên chỉ để tham khảo.
- Giới hạn: workspace bỏ sprint đã hoàn thành; Backlog không có issue thì ẩn cả sprint và thanh công cụ sprint; chưa có giao diện lưu trữ/xóa sprint; kiểm tra thành viên phải còn hoạt động mới gán capacity (422 `MEMBER_NOT_ACTIVE`).
- Kiểm tra: `tsc`, 79 file / 1017 test cả khi có và không có `.env.local`, build; ESLint không chạy được. Smoke staging: API thật (tạo, bắt đầu thiếu ngày → 400 `INVALID_OPERATION`, thêm vào sprint đang chạy thiếu lý do → 422, có lý do → `is_scope_creep`, progress, burndown, dashboard, kết thúc có đích, capacity); giao diện tạo sprint và bắt đầu sprint (hiện tiến độ). Chưa smoke giao diện: menu đổi sprint, hộp kết thúc sprint, sửa capacity, thành viên không phải Leader (có test thành phần).

## Work cộng tác: bình luận, lịch sử, đính kèm (Phase 14)

- Phạm vi: **không gồm GitHub** (repository, liên kết, username, tab Code) — hoãn theo yêu cầu, giữ dữ liệu mock.
- Bình luận (panel issue, chế độ thật): gửi **text thuần** làm `content_html` (repo chưa có thư viện sanitize); không bao giờ gửi `is_teacher_feedback` (server tự gắn huy hiệu). Không dùng `Idempotency-Key`. Người nhắc (@) chọn từ thành viên, mention ngoài dự án → 422 và giữ nguyên nội dung. Chỉ tác giả sửa; tác giả hoặc Leader xóa. Dự án lưu trữ ẩn ô soạn.
- Lịch sử: `GET tasks/{id}/activities/`; giá trị cũ/mới là chuỗi thô, `parseActivityValue` thử JSON rồi trả nguyên văn. Chưa có lịch sử cấp dự án.
- Đính kèm: presign → `PUT` thẳng lên R2 bằng `fetch` (không gửi token) → confirm có `Idempotency-Key`. Client kiểm loại tệp (7 loại) và cỡ ≤ 25 MB trước. Link tải lấy mới ngay trước khi mở, không cache. 503 → "Kho lưu trữ chưa sẵn sàng", không tự thử lại; R2 từ chối → thông báo chọn lại tệp.
- Giảng viên: ô "Phản hồi cho nhóm" ở trang nhóm (Work thật) là bình luận cấp dự án (`POST /comments/` với `project_id`). Nhánh demo vẫn là bản nháp cục bộ.
- Kiểm tra: `tsc`, test cả khi có và không có `.env.local`, build; ESLint không chạy được. Smoke staging API thật: tạo/sửa/xóa bình luận, mention ngoài dự án → 422, activities, presign, `PUT` từ Node, confirm, link tải, xóa tệp. **Chưa smoke giao diện trình duyệt**; huy hiệu giảng viên và mention hợp lệ chưa thử trên staging (dự án smoke chỉ có 1 thành viên).

## Work Trang chủ, Sidebar, giảng viên (Phase 15)

- Điều kiện: chỉ khi **cả Work và Classroom** là thật (`VITE_REAL_SERVICES` có `work` và `classroom`); thiếu một trong hai vẫn dùng MSW.
- Tổng quan (`useMyWorkOverview`, dùng cho Trang chủ và Sidebar) dựng phía client: môn học lấy từ Classroom, việc của tôi lấy bằng fan-out `GET projects/{id}/tasks/?assignee_id=<tôi>` cho từng dự án chưa lưu trữ mà tôi là thành viên (đợt 5 song song), tiến độ sprint đang chạy lấy từ `sprints/{id}/progress/`. Một dự án lỗi bị bỏ qua và trang hiện "Một phần dữ liệu chưa tải được."; lỗi tiến độ sprint chỉ làm mất thẻ sprint đó.
- Sidebar: môn học có dự án chưa lưu trữ thì mở thẳng dự án (gắn theo `class_id`).
- Task chưa có hạn không thuộc bộ lọc Hôm nay/Tuần này/Quá hạn nên thêm tab "Chưa đặt hạn"; `MyTask.dueAt` có thể `null`. Hạn `due_date` chỉ có ngày, coi là hết ngày đó.
- Thẻ sprint: điểm lấy từ server; "sức khỏe" (đúng tiến độ/rủi ro/trễ) là **ước lượng phía client** (quá hạn chưa xong → trễ; chậm hơn thời gian trôi trên 20 điểm % → rủi ro). Không có tên giảng viên (Work không cấp) nên ẩn dòng GVHD.
- Giảng viên: trang nhóm có thẻ "Tiến độ dự án" (số task, % hoàn thành, quá hạn, đang bị chặn từ `dashboard`) và "Phản hồi cho nhóm" (bình luận cấp dự án). Các màn Board/Backlog đã chỉ đọc cho giảng viên từ Phase 10–13.
- Không có ở chế độ thật: khối GitHub của Trang chủ, số PR (`openPullRequests` là `null`, UI không hiện). Tab Code và Cài đặt dự án đã có bản thật ở mục Phase 5; tab Code vẫn hiện "chưa khả dụng" khi `work` thật mà `integrations` chưa thật.
- Kiểm tra: `tsc`, test cả khi có và không có `.env.local`, build; ESLint không chạy được. Staging chỉ có dự án smoke đã lưu trữ nên fan-out Trang chủ chưa chạy với dữ liệu sống; đã kiểm `tasks?assignee_id`, `dashboard` và `comments` đọc được bằng cả hai tài khoản. Chưa smoke giao diện.

## AI Service (Phase 16–17)

- Cờ: thêm `ai` vào `VITE_REAL_SERVICES` để gọi AI Service thật. Không có `ai` thì `src/mocks/handlers/ai.ts` trả gợi ý cố định (dùng được cùng Work thật). Chỉ hiện ở chế độ Work thật; AI demo cũ (`AiSubtaskAction`, thanh "Trợ lý AI Scrum Copilot") giữ nguyên cho chế độ mock.
- URL từ trình duyệt là `/api/ai/v1/requests`: nginx chuyển nguyên đường dẫn cho AI Service (trước đây cắt tiền tố nên URL cũ `/api/ai/api/ai/v1/...` nay trả 404 `{"detail":"Not Found"}`). Phản hồi AI **không** bọc `{success, data}`; lỗi là `{error:{code,message,details:{...},request_id,retryable}}`. `client.ts` đọc được cả hai dạng (Work: `details` là mảng, `message` ở ngoài; AI: `details` là object, `message` trong `error`, thời gian chờ ở `details.retry_after_seconds`).
- Luồng: `POST /requests` (bắt buộc `Idempotency-Key`) trả 200 khi xong trong 10 giây hoặc 202 kèm `status_url`; web hỏi lại mỗi 1,5 giây, tối đa 45 giây (server dừng cứng ở 30 giây). Đóng hộp thoại chỉ dừng chờ ở trình duyệt; request vẫn chạy ở server và vẫn tính vào giới hạn 2 yêu cầu đang chạy / 5 yêu cầu mỗi phút.
- AI tách nhiệm vụ con: nút "AI tách nhiệm vụ con" cạnh mục Nhiệm vụ con trong panel issue, cho Leader hoặc người được giao task (dự án chưa lưu trữ, không phải giảng viên). AI chỉ **đề xuất**; người dùng bỏ chọn/sửa tiêu đề rồi bấm Accept thì web tạo từng nhiệm vụ con qua `POST /tasks/{id}/subtasks/`, tuần tự, mỗi mục một `Idempotency-Key`. Dừng ở lỗi đầu tiên; "Thử lại phần còn lại" chỉ gửi các mục chưa tạo, giữ nguyên khóa. Người không phải Leader chỉ gửi title, mô tả, tiêu chí (backend tự giao cho họ, bỏ điểm); Leader gửi thêm `story_points = round(estimate_points)`.
- Không dùng `bulk-apply-ai` của Work: nó cần `VerifiedProposal` từ `ai_client().verify()`, mà adapter mặc định `WORK_AI_ADAPTER` là `UnavailableProposals` (luôn 503) và AI Service không có endpoint verify, kết quả cũng thiếu `local_id`, `ai_revision`, `context_version` kiểu số (xem B31). Logic apply gom trong `src/lib/api/ai/applyProposal.ts`; khi backend xong chỉ cần thay module này. Hệ quả: nhiệm vụ con tạo ra có `source=MANUAL`, không có `ai_proposal_id`.
- `dependencies` AI trả là chuỗi tự do, chỉ hiện dạng văn bản, không tạo liên kết task. Gợi ý không lưu khi đóng hộp thoại.
- AI gợi ý backlog (Phase 17): nút "AI gợi ý backlog" cạnh "Tạo sprint" ở trang Backlog, chỉ Leader, dự án chưa lưu trữ. Form điền sẵn mô tả (hoặc tên nếu mô tả trống) và mục tiêu từ dự án; công nghệ để trống vì `tech_stack` của Work là object tự do (B17). Mỗi danh sách một mục mỗi dòng, tối đa 30 mục (vượt thì chặn gửi); `deadline` = hết ngày `end_date` giờ Việt Nam (+07:00); khóa rỗng không gửi vì AI Service từ chối. Accept tạo từng issue qua `POST /projects/{id}/tasks/` (loại TASK, `priority` low/medium/high/critical → LOW/MEDIUM/HIGH/URGENT, điểm = làm tròn `estimate_points`), cùng cơ chế tuần tự/thử lại như tách nhiệm vụ con; issue tạo ra có `source=MANUAL`. Logic form ở `features/projects/lib/aiBacklogForm.ts`.
- Kiểm tra: `tsc`, test cả khi có và không có `.env.local` (97 file, 1147 test), build. ESLint không chạy được. Smoke trình duyệt (Chrome, Vite `VITE_REAL_SERVICES=auth,classroom,work`, AI qua MSW): Phase 16 hộp gợi ý hiện sau ~3 giây, Accept tạo 3 nhiệm vụ con thật; Phase 17 form điền sẵn mô tả, gợi ý hiện sau ~3 giây, Accept tạo 3 issue thật hiện trong Backlog trên dự án smoke staging; đã xóa sau khi kiểm. Lưu ý WSL: `node.exe` không thấy biến môi trường của WSL nếu thiếu `WSLENV=VITE_REAL_SERVICES:VITE_ENABLE_MOCKS`.

## Cài đặt dự án, GitHub và Board (Phase 5)

Mã giữ theo từng cờ. Phần GitHub chỉ bật khi `VITE_REAL_SERVICES` có cả `work` và `integrations`.

| Mục | Nội dung | Trạng thái |
|---|---|---|
| Board thật | Đọc `GET /projects/{id}/kanban/` (và trang tiếp theo của từng cột) thay vì tải toàn bộ task; thẻ có cờ Pull Request từ `has_pull_request`. Khóa cache riêng `workKeys.board`; mọi lệnh ghi làm mới `workKeys.all` | Đã triển khai (test với MSW; chưa smoke staging) |
| Cài đặt dự án | Trạng thái workflow (tạo/sửa/xóa kèm `target_state_id`), nhãn (dùng lại hộp quản lý nhãn), chỉ Leader. Khóa AI của dự án hiện "chưa khả dụng" | Một phần |
| Tài khoản GitHub | `GET/DELETE` liên kết tài khoản qua Integration; nối bằng OAuth, callback ở `/settings/integrations/github/callback` | Một phần (chỉ test với MSW) |
| Repository của dự án | Chọn repository qua cài đặt GitHub App rồi `POST` chọn repository cho Work (`operation_id` = `Idempotency-Key`); theo dõi `PENDING` tối đa 30 giây | Một phần (chỉ test với MSW) |
| Tab Code | `GET /projects/{id}/github/activity/`, đủ sáu trạng thái `DISCONNECTED/PENDING/CONNECTED/PARTIAL/STALE/REAUTH_REQUIRED`; chỉ mở liên kết http(s) | Một phần (chỉ test với MSW) |
| Liên kết GitHub của task | Panel issue phân biệt `PENDING` và `CONFIRMED` từ `GET /tasks/{id}/github-links/`; xác nhận bằng `POST .../confirm/`, gỡ bằng `DELETE`. Chỉ thành viên ghi được | Một phần (chỉ test với MSW) |
| Gợi ý AI hàng loạt (C5.10) | Chưa làm: AI không trả `local_id`, `ai_revision`, `context_version` dạng số nên không áp dụng hàng loạt được (B31/BE-07) | Chưa triển khai (chờ backend) |
| Trợ năng | Quét axe trên các trang chính chạy như test (`src/a11y`); không phủ độ tương phản màu và bố cục theo khung nhìn thật | Một phần |
| ESLint | `pnpm lint` chạy ESLint (typescript-eslint, react-hooks); `pnpm typecheck` vẫn là `tsc --noEmit` | Đã triển khai |
| Luồng người dùng | `src/app/UserJourneys.test.tsx`: Student, Teacher, Admin và đăng nhập sai, chạy trong jsdom với API giả. Chưa có trường hợp tắt mock (cờ `VITE_ENABLE_MOCKS` chỉ chi phối thao tác kéo thả demo) và chưa phải E2E trình duyệt trên Docker | Một phần |

Giới hạn và điều kiện cấu hình:

- Board chỉ chứa task của Sprint đang chạy, nên mã issue ngoài Sprint hiện "không tìm thấy" trên Board (Backlog vẫn thấy); `updatedAt` của issue trên Board là chuỗi rỗng vì endpoint kanban không trả. Liên kết `?issue=` tới task ngoài Sprint đang chạy (từ My Work, thông báo) được chuyển sang Backlog.
- `INTEGRATION_GITHUB_REDIRECT_URI` phải trỏ tới `<origin web>/settings/integrations/github/callback`; URL thiết lập (setup URL) của GitHub App cũng dùng đường dẫn này để nhận `installation_id`.
- `expected_connection_generation` phải là `command_generation` của repository (thế hệ lệnh lớn nhất, kể cả lệnh đang chờ), không phải `connection_generation`; đối chiếu `apps/core-service/apps/integrations/services/operations.py`. Lệnh ngắt kết nối (`DELETE`) bắt buộc body `{operation_id, expected_connection_generation}` dù `work-service.yaml` chưa mô tả (B33). `Đã triển khai` trong mã và MSW (mô phỏng theo nguồn Backend); `Chưa xác minh` với Backend và GitHub thật.
- Tab Code, tài khoản GitHub và chọn repository vẫn cần Integration chạy thật mới dùng được; cờ `integrations` mặc định tắt.

## Đối chiếu bàn giao Backend (rà soát 2026-12-06)

Nguồn đối chiếu: [biên bản bàn giao Backend](../handoff/backend-api-handoff-guide.md)
(Đợt 0–7 và mục hợp nhất Core theo ADR-006), ba tệp
`contracts/api/{identity,classroom,work}-service.yaml`, `contracts/api/ai-service-v1.yaml`,
mã `apps/core-service`, `apps/ai-service` và `apps/web/src`.

Phạm vi đã kiểm: đọc hợp đồng OpenAPI và tìm lời gọi tương ứng trong `apps/web/src`.
**Chưa xác minh** bằng chạy thật trên trình duyệt hoặc staging, trừ các mục ghi rõ ngày smoke.

Hợp nhất Core (ADR-006) **không đòi web sửa gì**: tiền tố `/api/auth/`, `/api/classroom/`,
`/api/work/`, cookie `refresh_token` và envelope 5 khóa giữ nguyên. Hai mã lỗi được đồng nhất
(`TOKEN_REVOKED` cho 401 đã thu hồi, `RATE_LIMIT_EXCEEDED` cho 429) đều đã có trong
`features/auth/errorMessages.ts` và `lib/api/client.ts`.

### A. Backend đã bàn giao và web đã nối

| Đợt | Nội dung | Bằng chứng phía web |
|---|---|---|
| 0 (W1) | CSRF qua `GET /api/auth/csrf` | `lib/api/csrf.ts:3` |
| 0 (W2) | Đăng xuất bằng một lệnh `POST /logout` | `lib/api/identity/endpoints.ts:63`, `features/auth/AuthProvider.tsx:209` |
| 0 (W3, W4) | Liên kết GitHub cá nhân thuộc Integration; bỏ nút đăng nhập GitHub | `lib/config/services.ts` có `integrations`; `LoginForm.tsx` không còn nút |
| 0 (W7, W8) | Nút AI kiểm cờ `ai`; chặn vào Cài đặt dự án nếu không phải Leader | `services.ts: isAiAvailable`, `RequireProjectManagePermission.tsx` |
| 1 | `409 CLASS_NOT_OPEN`, `PATCH /courses` từng phần (mức hợp đồng) | `lib/api/classroom/`, thông báo nghiệp vụ riêng cho `CLASS_NOT_OPEN` |
| 2 | `my-group`, `reactivate`, `unlock-grouping`, `force: true`, `users/search` | mục Phase 2 và Phase 3 ở trên |
| 3 | `me/overview`, `me/tasks`, `teacher/oversight/projects`, `classes/summary`, `/kanban/`, `activities`, `is_teacher_feedback` | mục Phase 2 và Phase 5 ở trên |
| 4 | `open-groups`, `unassigned-students`, `join-requests`, `members/me`, đề tài nhóm | mục Phase 3 ở trên |
| 6 | Khu quản trị `/admin/*` và nhật ký kiểm toán | `lib/api/identity/admin.ts`, `features/admin/` |

### B. Backend đã sẵn sàng nhưng web **chưa nối** (được phép làm ngay)

| # | API đã có trong hợp đồng/mã backend | Hiện trạng web | Điều kiện bật |
|---|---|---|---|
| FE-1 | `PATCH /api/auth/users/me` trả đủ `CurrentUser` (Đợt 1) | Đã nối (Đợt A): `usePatchMe` không còn gọi `getMe` | không |
| FE-2 | `PATCH /api/work/tasks/{id}/` cho người được giao sửa `title`, `acceptance_criteria` (Đợt 1, `apps/core-service/apps/tasks/services/mutations.py:77`) | hai ô vẫn chỉ đọc (`features/projects/lib/issueForm.ts:92-110`) | không |
| FE-3 | `POST /api/auth/users/me/avatar/presigned-url`, `.../confirm`, `DELETE /api/auth/users/me/avatar` (`apps/core-service/apps/accounts/urls.py:84-101`) | Đã nối (Đợt A, MSW + test; chưa smoke backend thật): `lib/api/identity/endpoints.ts`, `IdentityAvatarField` | `IDENTITY_AVATAR_ENABLED=true` và CORS R2 (B30) |
| FE-4 | `POST /api/auth/oauth/google/start`, `POST/DELETE /api/auth/oauth/google` (`apps/core-service/apps/authentication/urls.py:71-81`) | Đã nối (Đợt A, MSW + test; chưa smoke backend thật): `LoginForm`, `GoogleCallbackRoute`, `IdentityAccountSections` | `IDENTITY_GOOGLE_ENABLED=true`, `IDENTITY_GOOGLE_CALLBACK_URI` khớp `<origin web>/auth/google/callback` |
| FE-5 | `POST /api/auth/password-set`, `linked_providers`, `has_usable_password` (Đợt 6) | Đã nối (Đợt A, MSW + test; chưa smoke backend thật) | không |
| FE-6 | `POST /api/auth/users/me/email-change/{request,confirm}`, `DELETE /api/auth/users/me` (Đợt 6) | Đã nối (Đợt A, MSW + test; chưa smoke backend thật); xác nhận đổi email nhập mã bằng tay | BE-6 cho email đổi địa chỉ |
| FE-7 | Đính kèm cấp dự án `GET/POST /api/work/projects/{id}/attachments/` + presign/download/delete (`contracts/api/work-service.yaml:1214-1532`) | Một phần (Đợt C): khối "Tài liệu dự án" ở `/projects/:id/info` dùng chung `RealAttachments` với đính kèm cấp task; danh sách, tải xuống, xóa đã smoke trình duyệt với backend local; tải lên từ trình duyệt bị chặn bởi B30 | B30 |
| FE-8 | `PATCH /api/work/projects/{id}/members/{uid}/github/` và `.../request-verification/` (`work-service.yaml:3115-3201`) | Đã nối (Đợt D, MSW + test; chưa smoke backend thật): cột GitHub trong bảng thành viên ở `/projects/:id/info` (`MemberGithubCell.tsx`). Thành viên tự khai báo tên của mình (backend từ chối khai hộ và từ chối đổi tên đã xác thực); Leader bấm "Nhắc xác minh", backend chỉ ghi nhận sự kiện, chưa gửi thông báo cho đến khi BE-6 xong | `WORK_GITHUB_CONNECTION_ENABLED=true`, BE-6 |
| FE-9 | AI `intent: "risk_analysis"` trên `POST /api/ai/v1/requests` | Đã nối (Đợt B, MSW + test): `features/projects/components/ai/AiRiskDialog.tsx`; chỉ hiện khi `ai` và `work` cùng thật hoặc cùng mock | cờ `ai` |
| FE-10 | `PATCH /api/classroom/courses/{id}/`, `archive/`, `unarchive/` (`classroom-service.yaml:2069-2296`) | Đã nối (MSW + test): `features/teacher/components/CourseCatalogDialog.tsx`, nút "Quản lý môn học" ở `/teacher/courses`; chưa smoke Classroom thật | không |
| FE-11 | Tab Code, chọn repository, liên kết GitHub của task (Đợt 5 phần Work) | mã đã có; test MSW đã bổ sung lỗi/quyền/tắt Integration; đã sửa `expected_connection_generation` sang `command_generation` và gửi body cho lệnh ngắt kết nối (Đợt D). Chưa chạy với GitHub thật | `WORK_GITHUB_CONNECTION_ENABLED=true` + Integration chạy thật + `INTEGRATION_GITHUB_REDIRECT_URI`/`SETUP_URI` đúng đường dẫn `/callback` |
| FE-12 | Thông báo: `contracts/api/notification-service-v1.yaml` và tuyến `/api/notifications/` trong `infra/nginx/nginx.conf:144` | web đã có nhánh `isRealService("notifications")` | cần notification-service chạy; bản local 2026-12-06 trả 503 (DEF-T4-01) |

### C. Backend **chưa bàn giao** — không dựng giao diện

| # | Nội dung | Bằng chứng thiếu |
|---|---|---|
| BE-1 | Áp dụng đề xuất AI hàng loạt (`bulk-apply-ai`) | AI Service không có `verify-proposal`; xem B31 |
| BE-2 | Khóa AI riêng của dự án (BYOK) | không có endpoint; xem B14 |
| BE-3 | Đợt 7 Work: `PATCH /tasks/{id}/parent/`, `POST /projects/{id}/tasks/bulk/`, `GET /projects/{id}/velocity/`, `GET /sprints/{id}/snapshot/`, `DELETE /projects/{id}/`, `GET /search/`, export, checklist, watchers, worklogs | không có path nào trong `contracts/api/work-service.yaml` |
| BE-4 | Đợt 7 Classroom P2: điểm danh, điểm số/rubric, thông báo lớp, tài liệu môn | không có path nào trong `contracts/api/classroom-service.yaml` |
| BE-5 | Hạn đăng ký nhóm (`formation_deadline`) trong `ClassDto` | xem B6 |
| BE-6 | Email chứa mã xác minh đổi email | `identity.email_change.requested` được core-service phát (`apps/core-service/apps/accounts/services/self_service.py:145`) nhưng notification-service chỉ nhận `identity.activation.requested` và `identity.password_reset.requested` (`apps/notification-service/notifications/services.py:21-22`), và `identity_content` (`mail.py:57-79`) không có nhánh cho mã đổi email. Chưa xác minh bằng chạy thực tế; theo mã nguồn thì người dùng không nhận được mã, và chưa có định dạng link web để mở |

## Việc cần backend (tổng hợp)

| Mã | Nội dung |
|---|---|
| B1 | Chưa có tài khoản TEACHER sẵn trên staging; Phase 7 phải gán role qua API Admin cho hai tài khoản sinh viên. Cần tài khoản giảng viên cố định và quy trình cấp role |
| B2 | `CSRF_TRUSTED_ORIGINS`/`SECURE_PROXY_SSL_HEADER`; nếu không, refresh từ origin production có `Origin` sẽ bị 403 |
| B3 | Xác nhận gửi email và định dạng link kích hoạt/đặt lại mật khẩu, `IDENTITY_FRONTEND_URL` |
| B4 | Schema Classroom: khai báo enum trong OpenAPI; khóa của `profile` (`display_name, email, student_id, avatar_url`); cấu trúc `Activity.changes` (khóa `students[]`/`results[]` của import đã xác định từ mã nguồn và đã kiểm trên staging ở Phase 8, nhưng chưa có trong OpenAPI); khóa lạ trong một dòng import bị đánh dấu lỗi ở dòng đó (`VALIDATION_ERROR`) chứ không từ chối cả yêu cầu |
| B5 | Một phần: C2.1 đã nối `/my-group/`; Phase 3 dùng `/open-groups/` và `/unassigned-students/` thay việc dò nhóm. Lớp trong `ClassDto` vẫn không nhúng số lượng ghi danh/nhóm hay thông tin môn học; giảng viên lấy số liệu tổng hợp từ `/teacher/classes/summary/` |
| B6 | Đề tài, yêu cầu gia nhập, kỹ năng/trách nhiệm đã có hợp đồng Classroom và được nối trong Phase 3 bên dưới. Hạn đăng ký nhóm vẫn chưa có trong `ClassDto`; không dùng danh sách khoảng trống cũ làm bằng chứng API hiện tại |
| B7 | Khoảng trống Work: xem B14–B21 |
| B8 | Ngữ nghĩa `preferences`; giá trị `refresh` trong body đăng nhập (frontend bỏ qua) |
| B9 | Tra cứu người dùng theo email — đã giải quyết bằng `GET /users/search` (Phase 2); giữ lại để tra lịch sử |
| Mới | Đăng nhập email chưa xác minh trả `VALIDATION_ERROR` "E-mail is not verified." thay vì `ACCOUNT_PENDING_ACTIVATION`; đăng ký mật khẩu nhận mọi tên miền trong khi OAuth sinh viên yêu cầu `.edu.vn` |
| Mới | (Đã giải quyết ở Đợt 1 và đã nối ở Đợt A) `PATCH /users/me` trả đủ `CurrentUser`, web không còn gọi thừa `getMe`. Chưa xác minh: hành vi xoay/phát hiện tái dùng refresh token khi nhiều tab |
| B11 | Giảng viên không đưa được Trưởng nhóm duy nhất của một nhóm ra khỏi nhóm hoặc lớp: `adjust-member` và `enrollments/{id}/exit/` trả 409 `LEADER_SUCCESSOR_REQUIRED`, mà người kế nhiệm phải là thành viên cùng nhóm (nếu không có thì 404). Hiện phải xếp thêm một người vào nhóm trước. Cần cho phép giải thể/bỏ nhóm một người hoặc cho nhóm không có Leader khi nó chỉ còn một người |
| B12 | Đã có `POST /classes/{id}/enrollments/{eid}/reactivate/` kèm lý do để khôi phục ghi danh; không khôi phục tư cách thành viên nhóm cũ. Giao diện bổ sung ở Phase 3 bên dưới |
| B13 | Lịch sử lớp/nhóm chỉ lấy trang đầu (50 dòng mới nhất); chưa có cách lọc theo loại sự kiện hay người làm. `Activity.changes` (B4f) chưa có hợp đồng nên giao diện chỉ hiện việc gì, ai, lúc nào |
| B14 | Work không có API cấu hình AI key (BYOK) → tab Cài đặt ở chế độ thật không nối được. Rà soát 2026-12-06: `apps/core-service` vẫn không có endpoint nào cho khóa AI của dự án |
| B15 | `Project` thiếu tên môn/lớp/nhóm và tóm tắt sprint/tiến độ; đề nghị nhúng `class {code,name}`, `group {name}`, `active_sprint {name,end_date,done_points,total_points}` để bỏ N+1 (danh sách dự án hiện gọi thêm `getClass`, `listClassGroups`, `members` cho từng dự án) |
| B16 | STUDENT gọi `GET /projects/?classroom_group_id=` bị 403; đề nghị cho thành viên lọc nhóm của chính mình. Frontend tải hết rồi lọc phía client |
| B17 | `tech_stack` là object tự do, chưa có cấu trúc hay tài liệu; frontend luôn gửi `{}` |
| B18 | Một nhóm có nhiều dự án nhưng không có khái niệm "dự án chính"; `identifier` duy nhất toàn hệ thống dễ trùng giữa các lớp; chưa có API xóa dự án |
| B19 | Liên kết Classroom↔Work (`GET /api/classroom/groups/{id}/projects/`) cập nhật bất đồng bộ qua Kafka; cần xác nhận consumer chạy trên staging và độ trễ tối đa. Phase 9 hỏi thẳng Work |
| B20 | (Đã giải quyết bằng `/me/overview/` và `/me/tasks/` ở Phase 2) Work trước đó chưa có API "việc của tôi" xuyên dự án; Trang chủ và Sidebar gom bằng N+1 lời gọi (Phase 15), chậm khi sinh viên có nhiều dự án. Cần endpoint tổng hợp nếu số dự án lớn |
| B21 | `GET /projects/{id}/members/` chậm (~5 giây trên staging); `ProjectMember.display_name` có thể rỗng khi `UserProjection` chưa đồng bộ, frontend tra lại qua `users/batch` |
| B30 | Preflight `OPTIONS` từ origin web tới URL presign R2 trả 403, không có header `access-control-*`; `PUT` từ Node thì qua. Nếu bucket chưa cho origin của web (method `PUT`, header `Content-Type`) thì upload từ trình duyệt sẽ bị chặn. Cần backend/ops cấu hình CORS bucket và xác nhận trên trình duyệt; nếu không, ẩn khối đính kèm |
| B31 | `bulk-apply-ai` của Work chưa dùng được đầu-cuối. Rà soát 2026-12-06: Work đã có adapter thật `RemoteProposals` gọi `POST /api/ai/v1/internal/requests/{id}/verify-proposal` (`apps/core-service/infrastructure/ai.py:175-230`), nhưng **AI Service không có route đó** (`apps/ai-service/src/api/routes.py` chỉ có `/healthz`, `POST /api/ai/v1/requests`, `GET /api/ai/v1/requests/{id}`) và `contracts/api/ai-service-v1.yaml` cũng chỉ khai báo 2 path. `WORK_AI_ADAPTER` mặc định vẫn là `UnavailableProposals` (503). Kết quả AI vẫn thiếu `local_id`/`ai_revision` cho từng mục, chỉ có `fingerprint` chuỗi (`apps/ai-service/src/models/responses.py:24`). Vẫn chặn; web giữ `applyProposal.ts` tạo tuần tự |
| B32 | AI staging chưa nhận access token Identity: `GET /api/ai/v1/requests/<id>` với access token thật trả 500 `INTERNAL_ERROR` (`details.reason=AUTH_UNAVAILABLE`, "Chưa thể xác minh identity.") ngày 2026-10-21 (token rác nay trả 401), nghĩa là AI chưa có issuer hoặc khóa xác minh khớp Identity. Nguyên nhân trong [docker-compose.staging.yml](../../../docker-compose.staging.yml): `AI_JWT_ISSUER` mặc định rỗng, `AI_JWT_AUDIENCE` mặc định `utask-ai` (Identity phát `aud=utask-platform`, `iss=https://identity.utask.internal`), `AI_JWT_PUBLIC_KEY`/`AI_JWT_JWKS_URL` rỗng; POST còn cần `AI_CREDENTIAL_KEY`. Backend đặt trong `.env` staging: `AI_JWT_ISSUER=https://identity.utask.internal`, `AI_JWT_AUDIENCE=utask-platform`, `AI_JWT_PUBLIC_KEY` = PEM từ `/api/auth/.well-known/jwks.json`, `AI_CREDENTIAL_KEY` = khóa Fernet. Không dùng `AI_JWT_JWKS_URL`: JWKS và token Identity không có `kid`, `PyJWKClient` bỏ khóa thiếu `kid` nên mọi token bị 401. Sau đó bật `ai` trong `VITE_REAL_SERVICES` để smoke thật |
| B33 | `contracts/api/work-service.yaml` không mô tả body của `DELETE /projects/{id}/github/repository/`, nhưng `DisconnectRepositorySerializer` (`apps/core-service/apps/integrations/views/repositories.py`) bắt buộc `operation_id` và `expected_connection_generation`; hợp đồng cũng chưa nói `expected_connection_generation` là `command_generation`. Web làm theo nguồn Backend. Cần bổ sung hợp đồng |

Cập nhật B32 (local, 2026-12-06): trên máy local, AI Service chạy cùng gateway
`http://localhost:8080` đã nhận access token Identity thật. `POST /api/ai/v1/requests`
với `intent: backlog_generation` do tài khoản Leader gửi trả `200` kèm `status: succeeded`
và 2 mục đề xuất (nhà cung cấp Gemini qua LiteLLM). Cấu hình nằm trong `.env` local, không
phải `infra/env/*.env`. **Chưa xác minh trên staging**. Ngày 2026-12-07 đã smoke trình duyệt
cả ba intent (`backlog_generation`, `task_decomposition`, `risk_analysis`) với AI thật trên local.

Rà soát Đợt B (local, 2026-12-07; API và smoke trình duyệt): `risk_analysis` cho `target`
dự án và sprint trả `200 succeeded` kèm `overall_level`, `risks[].evidence`, `limitations` và
ngữ cảnh `team: partial`. Giới hạn đã quan sát: (1) 429 `RATE_LIMITED` kèm header
`Retry-After` và `error.details = {reason: "REQUEST_RATE_LIMIT", retry_after_seconds}`; (2) 429
`RATE_LIMITED` **không** có thời gian chờ và `details.reason = "BUDGET_EXCEEDED"`, `retryable: false`:
một yêu cầu vượt giới hạn xử lý của AI, chờ không giúp ích; (3) một lần `502` trả từ `POST` khi gọi
liên tiếp, nguyên nhân chưa xác minh. Mã lỗi 429 của AI là `RATE_LIMITED`, không phải
`RATE_LIMIT_EXCEEDED` (mã này thuộc Identity/Work). Web (`features/projects/lib/aiErrors.ts`) phân nhánh
theo `error.code` và HTTP status, không chuyển thông báo của server cho người dùng; trang HTML 502/503/504
của gateway (không có `error.code`) hiện "AI tạm thời không khả dụng".

## Kiểm tra đã chạy

Từ `apps/web`: `tsc --noEmit`, `vitest run`, `tsc -b && vite build` đều đạt
(53 file test ở thời điểm đó; số liệu mới nhất ở mục Phase 5). Chạy `vitest` phải không có `apps/web/.env.local`, vì file này
bật `VITE_REAL_SERVICES` và làm hàng chục test mock thất bại.

Smoke trình duyệt thật (Chrome qua relay, staging, `VITE_REAL_SERVICES=auth,classroom`):

- Phase 1–2: đăng nhập, F5 khôi phục phiên (`refresh` rồi `users/me`), đăng
  xuất rồi F5 (`refresh` 401, về `/login`).
- Phase 3: lưu hồ sơ (`PATCH /users/me`), đổi mật khẩu với mật khẩu cũ sai
  (hiện "Mật khẩu hiện tại không đúng."), danh sách và thu hồi thiết bị.
- Phase 4: kích hoạt với key sai (404, báo liên kết không hợp lệ), quên mật khẩu
  (trả thông báo trung tính).
- Phase 5–6: vào lớp bằng mã sai (404) và đúng (201), tạo nhóm, bật mã mời,
  chuyển Trưởng nhóm, rời nhóm.
- Phase 7–8: giảng viên đọc bàn làm việc và danh sách sinh viên của lớp thật;
  nhập CSV (3 dòng: 1 dòng sai email bị chặn ở giao diện, 1 thêm vào lớp, 1 đã
  thuộc lớp); tạo lớp từ môn có sẵn; sửa tên lớp; tạo mã tham gia.
  Chưa smoke giao diện: hộp "Thêm sinh viên" từng người (Chrome ngắt debugger
  khi mở hộp thoại), chốt lập nhóm, đóng/lưu trữ lớp, thêm giảng viên, chỉnh
  nhóm, lịch sử, `VERSION_CONFLICT`, nhập trên 100 dòng.

Số đo lịch sử trước C2.1: khi chưa dùng `/my-group/`, danh sách lớp dò `groups/` rồi
`members/` theo lô tối đa 3 lớp; 4 lớp từng tải trong khoảng 4,5 giây trên staging.
C2.1 đã thay đường dò đó bằng một request `/my-group/` cho mỗi lớp. Phase 3 bổ sung
`my-join-requests/?status=PENDING` riêng cho lớp chưa có nhóm để thể hiện đúng yêu
cầu đang chờ duyệt. Các số đo cũ không mô tả hiệu năng của loader hiện tại.
Chưa smoke trình duyệt cho refresh khi 401 hoặc hết hạn 15 phút.

## Phase 2: Classroom, My Work, giám sát, quản trị và nhập XLSX

- **Nhóm của sinh viên:** `GET /api/classroom/classes/{id}/my-group/`. `403 ENROLLMENT_REQUIRED` nghĩa là
  không học lớp đó (lớp bị bỏ khỏi `/courses`); `200` với `data: null` là đã ghi danh nhưng chưa có nhóm.
  Mỗi lớp tốn một request nhóm; lớp chưa có nhóm gọi thêm danh sách yêu cầu chờ duyệt.
  `/courses` và trang nhóm chỉ dành cho tài khoản sinh viên (`RequireStudentSpace`).
- **My Work (`work` thật):** `GET /api/work/me/overview/` và `GET /api/work/me/tasks/`
  (`include_completed=false`, `page_size=100`, lấy mọi trang). Số Pull Request mở là `null` nên ô chỉ số bị ẩn.
  Ghi thành công ở Work, Classroom hoặc giảng viên làm mất hiệu lực dữ liệu My Work.
- **Lớp của giảng viên:** `GET /api/classroom/teacher/classes/summary/`, một request cho cả danh sách.
- **Giảng viên đồng hành:** tìm bằng `GET /api/auth/users/search?q&role=TEACHER&limit=10` (tối thiểu 2 ký tự,
  chờ 300 ms); gỡ bằng phân công `status: "LEFT"`. Lớp không còn mở thì khóa các lệnh. Chuyển giảng viên
  chính chưa làm vì backend không tự hạ giảng viên chính cũ.
- **Giám sát tiến độ (`work` thật):** `GET /api/work/teacher/oversight/projects/?class_id&inactive_days`;
  `503 CLASSROOM_UNAVAILABLE` hiện thông báo kèm nút thử lại.
- **Quản trị:** nhóm route `/admin/*` cần vai trò `SYSTEM_ADMIN` (`RequireSystemAdmin`); endpoint dưới
  `/api/auth/admin/` (người dùng, vai trò, phiên, `audit-logs`) trong `lib/api/identity/admin.ts`. Tài khoản
  chỉ có `SYSTEM_ADMIN` vào thẳng `/admin/users`. Handler MSW nạp khi `auth` không thật.
- **Nhập sinh viên:** nhận `.xlsx` (SheetJS 0.20.3), dùng chung bước kiểm tra dòng với CSV; sau khi nhập hiện
  tóm tắt theo `account_result` và `account_status`. Đọc `.xlsx` không chạy trên luồng chính: `xlsxContainerCheck.ts`
  kiểm tra cấu trúc zip trước (thiếu End-of-Central-Directory, bảng thư mục ngoài phạm vi, khai báo giải nén
  quá 64 MB hoặc hơn 4096 mục đều bị từ chối ngay), rồi `xlsxReader.ts` giao việc cho Web Worker
  (`xlsxWorker.ts`) với hạn 8 giây và `terminate()` khi quá hạn. Lý do: SheetJS 0.20.3 không kiểm tra
  EOCD nên file cắt dở hoặc luồng deflate không kết thúc làm vòng lặp giải nén chạy mãi, treo tab. Lỗi hiện
  bằng thông báo tiếng Việt thay vì giữ ở "Đang đọc file…".

## Phase 3: Thành lập nhóm, đề tài và vòng đời lớp

Các luồng mới dùng hợp đồng `contracts/api/classroom-service.yaml`, không thay đổi backend.
Giao diện thật chỉ bật khi `classroom` nằm trong `VITE_REAL_SERVICES`; bản demo hiện có giữ nguyên.

**Đã triển khai frontend**: typecheck, `pnpm test --maxWorkers=3` (112 file, 1.288 test)
và `pnpm build` đã đạt. Smoke trình duyệt với fixture đã kiểm tra gửi/hủy/duyệt yêu cầu,
lưu tuyển thành viên/hồ sơ, soạn/nộp/xét duyệt đề tài, chốt/mở lại nhóm, khôi phục ghi danh
và lưu trữ nhóm. Đây là kiểm tra thành phần với MSW, không phải nghiệm thu backend thật;
luồng đầu-cuối với backend hiện **Chưa xác minh**.

- **Tìm nhóm:** `GET /classes/{id}/open-groups/` hỗ trợ tìm theo tên và kỹ năng;
  `GET /classes/{id}/unassigned-students/` hiển thị bạn học chưa có nhóm.
- **Gia nhập:** gửi, hủy và duyệt/từ chối yêu cầu qua `join-requests/`.
  Trạng thái chờ duyệt của sinh viên lấy từ `my-join-requests/?status=PENDING`,
  không được coi là thành viên đã xác nhận.
- **Tuyển và hồ sơ:** trưởng nhóm sửa thông tin tuyển; mỗi thành viên sửa kỹ năng
  (tối đa 10 mục, mỗi mục 50 ký tự) và trách nhiệm (200 ký tự) qua `members/me/`.
- **Đề tài:** `GET/PUT /groups/{id}/topic/` đọc/lưu bản nháp; chưa có đề tài trả
  `data: null`. Trưởng nhóm nộp qua `submit/`; giảng viên duyệt, yêu cầu sửa hoặc
  từ chối qua `review/`. Các lệnh dùng phiên bản đang hiển thị, không ghi đè khi xung đột.
- **Vòng đời lớp:** sau `GROUPING_PRECONDITIONS_UNMET`, giảng viên xác nhận trước
  khi chốt nhóm với `force: true` và khóa chống trùng mới. Mở lại chia nhóm, khôi phục
  ghi danh và lưu trữ nhóm đều yêu cầu lý do. Khôi phục ghi danh không tự đưa sinh viên
  về nhóm cũ.
- **Cache và lỗi:** dùng lại cơ chế làm mới Classroom, My Work và dữ liệu giảng viên
  sau lệnh thành công hoặc xung đột. `VERSION_CONFLICT`, `CLASS_NOT_OPEN` và
  `SOLE_LEADER_DISSOLVE_REQUIRED` có thông báo nghiệp vụ riêng, không hiện lỗi nội bộ.
- **MSW:** mô phỏng hợp đồng mới bằng fixture trạng thái trong test; không thêm kho dữ
  liệu demo tách rời hoặc để API thật lỗi rồi quay về dữ liệu giả.
