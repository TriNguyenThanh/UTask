# Kế hoạch hoàn thiện frontend theo khoảng trống API (rà soát 2026-12-06)

**Trạng thái tài liệu: Một phần.** Đợt A (Authentication) đã triển khai trong mã web, kiểm bằng
MSW + test đơn vị (xem mục 1); các đợt B trở đi vẫn là **Thiết kế mục tiêu (chưa triển khai)**.
Phần "Hiện trạng" là bằng chứng đọc từ mã nguồn và hợp đồng tại thời điểm rà soát
2026-12-06; phần "Việc phải làm" của các đợt còn lại là đề xuất, chưa phải mã đang chạy.

Nguồn đối chiếu và bằng chứng từng mục: [Đối chiếu bàn giao Backend](../integrations/api-integration.md#đối-chiếu-bàn-giao-backend-rà-soát-2026-12-06)
trong tài liệu tích hợp API, [biên bản bàn giao Backend](../handoff/backend-api-handoff-guide.md),
và `contracts/api/*.yaml`.

Thứ tự ưu tiên theo yêu cầu: **Authentication → AI → Attachment → GitHub**, sau đó là
phần còn lại.

## 0. Nguyên tắc chung

- Chỉ dựng giao diện cho API đã có trong `contracts/api/*.yaml` hoặc đã có URL trong
  `apps/core-service`. Các mục ở [Nhóm C](#5-không-làm-trong-đợt-này-backend-chưa-bàn-giao)
  không được dựng giao diện, kể cả dạng "tạm thời" hay "ẩn sau cờ".
- Tính năng phụ thuộc cờ backend (`IDENTITY_AVATAR_ENABLED`, `IDENTITY_GOOGLE_ENABLED`,
  `WORK_GITHUB_CONNECTION_ENABLED`) phải **tự phát hiện** qua phản hồi API (404/501 hoặc
  trường trong `GET /users/me`), không hardcode theo môi trường, và ẩn gọn khi tắt.
- Không rơi ngầm về MSW: service thật lỗi thì hiện trạng thái lỗi rõ ràng.
- Mỗi đợt kết thúc bằng: `pnpm typecheck`, `pnpm test`, `pnpm build` trong `apps/web`,
  và smoke trình duyệt trên môi trường local với gateway `http://localhost:8080`.
- Thông báo cho người dùng viết tiếng Việt tự nhiên, không lộ mã lỗi nội bộ; chỉ phân
  nhánh theo HTTP status và `error.code`.

## 1. Đợt A — Authentication (ưu tiên 1)

Mục tiêu: đóng nốt Đợt 6 của Identity và bỏ một lời gọi thừa của Đợt 1.

| Mã | Việc | API | Tệp dự kiến sửa |
|---|---|---|---|
| A1 | Bỏ `getMe` thừa sau `PATCH /users/me`, cập nhật cache thẳng từ phản hồi | `PATCH /api/auth/users/me` | `lib/api/identity/endpoints.ts` (trả `CurrentUserDto`), `lib/query/identityHooks.ts:21-35` |
| A2 | Đọc `linked_providers`, `has_usable_password` và hiển thị ở trang Bảo mật | `GET /api/auth/users/me` | `lib/api/identity/dto.ts`, `features/notifications/components/SettingsSecurityPage`-tương đương |
| A3 | Form "Đặt mật khẩu lần đầu" cho tài khoản chỉ có Google; sau `200` chuyển `/login` vì backend thu hồi phiên | `POST /api/auth/password-set` | `features/auth/`, trang Bảo mật |
| A4 | Luồng đổi email: gửi yêu cầu + màn xác nhận theo link | `POST /api/auth/users/me/email-change/request`, `.../confirm` | route công khai mới cạnh `/auth/activate`, trang Hồ sơ |
| A5 | Vô hiệu hóa tài khoản (xóa mềm) kèm hộp xác nhận nêu hậu quả | `DELETE /api/auth/users/me` | trang Bảo mật |
| A6 | Avatar: tải lên (presign → `PUT` R2 → confirm) và xóa; hiển thị `avatar_url` ở hồ sơ và header | `POST /api/auth/users/me/avatar/presigned-url`, `.../confirm`, `DELETE /api/auth/users/me/avatar` | `lib/api/identity/`, trang Hồ sơ, `components/layout` |
| A7 | Đăng nhập Google + route callback | `POST /api/auth/oauth/google/start`, `POST/DELETE /api/auth/oauth/google` | `features/auth/components/LoginForm.tsx`, router |

Điều kiện và rủi ro:

- A6 cần `IDENTITY_AVATAR_ENABLED=true` và CORS R2 (**B30**) đã mở cho origin web; nếu
  chưa, chỉ làm nút xóa avatar và phần hiển thị, hoãn phần tải lên.
- A7 cần `IDENTITY_GOOGLE_ENABLED=true` và redirect URI đã đăng ký.
- A4 phụ thuộc email thật (**B3**) để nghiệm thu đầu-cuối; phần gửi yêu cầu vẫn làm được.
- A3 phải chạy trước khi cho hủy liên kết Google, nếu không người dùng mất lối đăng nhập.

Nghiệm thu: đăng nhập Google tạo phiên hợp lệ; tài khoản Google-only đặt được mật khẩu
rồi đăng nhập lại bằng mật khẩu; đổi email nhận được thư và xác nhận đổi thành công;
avatar hiện sau khi tải lên và biến mất sau khi xóa; hồ sơ lưu bằng đúng một request.

**Trạng thái Đợt A: Đã triển khai (MSW + test đơn vị), Chưa xác minh với backend thật.**

- A1–A3, A5: đã nối, không phụ thuộc cờ; chưa smoke với backend thật.
- A4: đã nối nhưng web phải cho nhập **mã xác minh bằng tay** (không có route xác nhận theo
  link) vì notification-service chưa gửi email đổi email (**BE-6**, xem
  [tài liệu tích hợp API](../integrations/api-integration.md)); nghiệm thu "nhận được thư" chưa đạt.
- A6: nút tải lên/xóa và hình ở hồ sơ + thanh bên; cần `IDENTITY_AVATAR_ENABLED=true` và CORS R2 (**B30**);
  khi tắt, web báo "chưa được bật" theo phản hồi 404.
- A7: nút Google + route `/auth/google/callback`; cần `IDENTITY_GOOGLE_ENABLED=true` và
  `IDENTITY_GOOGLE_CALLBACK_URI` đúng bằng `<origin web>/auth/google/callback`.
- Chưa làm smoke trình duyệt với gateway local cho các luồng này.

## 2. Đợt B — AI (ưu tiên 2)

Mục tiêu: đưa AI thật từ "chạy được qua API" lên "dùng được trên giao diện", và bổ sung
intent còn thiếu.

| Mã | Việc | API | Ghi chú |
|---|---|---|---|
| B-1 | Smoke trình duyệt hai luồng đã có với AI thật: "AI gợi ý backlog" và "AI tách nhiệm vụ con" | `POST /api/ai/v1/requests`, `GET .../{id}` | cần `VITE_REAL_SERVICES` có `ai` và `work`; ghi lại thời gian chờ thật |
| B-2 | Màn "AI phân tích rủi ro" (chỉ đọc): mức rủi ro, bằng chứng, `limitations` | `intent: "risk_analysis"`, `target: project\|sprint` | DTO đã có ở `lib/api/ai/dto.ts:62-78`; đặt nút ở trang Thông tin dự án và thanh Sprint |
| B-3 | Xử lý giới hạn tần suất rõ ràng: 5 yêu cầu/phút, 2 yêu cầu đang chạy | `429 RATE_LIMITED` (kèm `Retry-After`) | hiện thông báo chờ, không tự thử lại |
| B-4 | Hiển thị trạng thái khi AI không khả dụng thay vì lỗi thô | lỗi `{error:{code,message,...}}` của AI | liên quan DEF-T4-01 (503 HTML của gateway) |

Không làm trong đợt này: áp dụng đề xuất hàng loạt (`bulk-apply-ai`) — xem
[Nhóm C](#5-không-làm-trong-đợt-này-backend-chưa-bàn-giao). Giữ nguyên
`lib/api/ai/applyProposal.ts` tạo tuần tự cho tới khi AI Service có endpoint verify.

Nghiệm thu: ba intent chạy được từ trình duyệt với AI thật trên local; đóng hộp thoại
giữa chừng không làm hỏng trạng thái; vượt giới hạn hiện thông báo nghiệp vụ.

Trạng thái Đợt B (2026-12-07):

- B-1: `Đã triển khai`, smoke trình duyệt (Chromium + Vite dev, gateway local `http://localhost:8080`, AI thật,
  tài khoản Leader): "AI gợi ý backlog" ra đề xuất sau ~3 giây, "AI tách nhiệm vụ con" ~3 giây (chưa bấm
  "Tạo" để không ghi dữ liệu). Chưa xác minh trên staging (**B32**).
- B-2: `Đã triển khai`, nút "AI phân tích rủi ro" ở Thông tin dự án và "AI rủi ro sprint" ở sprint đang chạy;
  smoke trình duyệt với AI thật: dự án ~4–5 giây, sprint ~4–6 giây, mức "Rủi ro trung bình", hiện
  `limitations` và ngữ cảnh nhóm thiếu một phần. Chỉ gửi `input: {}`; chưa có giao diện chọn `focus` và
  `analysis_window`.
- B-3: `Đã triển khai` (MSW + test; chưa tạo 429 trên trình duyệt). Mã lỗi đúng là `RATE_LIMITED`.
  429 kèm thời gian chờ → "Thử lại sau N giây"; 429 không kèm thời gian chờ (`BUDGET_EXCEEDED`, không thử
  lại được) → "AI đã đạt giới hạn xử lý cho yêu cầu này".
- B-4: `Đã triển khai` (test đơn vị): 502/503/504 không có `error.code` (trang HTML của gateway) hiện
  "AI tạm thời không khả dụng". Chưa tái hiện 503 HTML thật trên trình duyệt.
- Thời gian chờ thật ở trên là dữ liệu local một lần đo, không phải cam kết.

## 3. Đợt C — Tệp đính kèm (ưu tiên 3)

| Mã | Việc | API |
|---|---|---|
| C-1 | Khối "Tài liệu dự án" ở `/projects/:id/info`: danh sách, tải lên, tải xuống, xóa | `GET/POST /api/work/projects/{id}/attachments/`, `POST .../presigned-url/`, `GET .../{aid}/download/`, `DELETE .../{aid}/` |
| C-2 | Dùng lại nguyên bộ quy tắc của đính kèm cấp task: 7 loại tệp, ≤ 25 MB, link tải lấy mới trước khi mở | `lib/api/work/endpoints.collab.ts` |
| C-3 | Smoke trình duyệt cho đính kèm cấp task (hiện mới smoke API) | — |

Chặn: **B30** (CORS R2). Trước khi làm phải kiểm `OPTIONS` tới URL presign từ origin web.
Nếu bucket chưa mở CORS thì chỉ làm phần danh sách và tải xuống, ẩn nút tải lên kèm lý do.

Nghiệm thu: tải lên từ trình duyệt thành công, tệp hiện trong danh sách, tải xuống mở
đúng nội dung, xóa cập nhật danh sách; tệp sai loại hoặc quá cỡ bị chặn ở client.

Trạng thái Đợt C (2026-12-07):

- C-1, C-2: `Đã triển khai` (MSW + test). Đính kèm cấp task và cấp dự án dùng chung một bộ hàm
  (`AttachmentTarget` trong `lib/api/work/endpoints.collab.ts`) và một thành phần `RealAttachments`; khối "Tài liệu
  dự án" nằm ở `/projects/:id/info`, thành viên tải lên/xóa được, giảng viên và dự án đã lưu trữ chỉ xem và tải.
- Smoke trình duyệt với backend local (Leader): danh sách, tải xuống (liên kết R2 có hạn, nội dung đúng) và xóa
  chạy đúng. **Tải lên từ trình duyệt thất bại**: `OPTIONS` tới URL presign R2 trả 403 không có `access-control-*`
  (B30 vẫn còn), web hiện "Không tải được tệp lên kho lưu trữ. Hãy thử lại." và danh sách không đổi. Tải lên qua
  API (presign → `PUT` từ máy chủ → xác nhận) thành công. Chưa ẩn nút tải lên vì web không biết trước CORS; nút
  sẽ hoạt động ngay khi backend mở CORS cho origin web.
- C-3: `Một phần`: đính kèm cấp task mới có test MSW và smoke API; chưa smoke trình duyệt riêng (cùng thành phần
  với cấp dự án, cùng bị B30 chặn tải lên).

## 4. Đợt D — GitHub (ưu tiên 4)

Mã đã có sẵn từ Phase 5 nhưng mới test với MSW. Đợt này là bật thật và bổ sung phần thiếu.

| Mã | Việc | API |
|---|---|---|
| D-1 | Chạy Integration Service thật trên local, bật cờ `integrations`, nghiệm thu liên kết tài khoản GitHub và callback | `GET/DELETE /api/integrations/api/v1/github/...` |
| D-2 | Nghiệm thu chọn repository cho dự án và theo dõi `PENDING` | `POST /api/work/projects/{id}/github/repository/` |
| D-3 | Nghiệm thu tab Code với sáu trạng thái | `GET /api/work/projects/{id}/github/activity/` |
| D-4 | Nghiệm thu xác nhận/gỡ liên kết PR-commit-branch trên panel issue | `GET/POST/DELETE /api/work/tasks/{id}/github-links/`, `POST .../confirm/` |
| D-5 | **Mới:** khai báo `github_username` của thành viên và yêu cầu xác minh trong bảng thành viên | `PATCH /api/work/projects/{id}/members/{uid}/github/`, `POST .../request-verification/` |
| D-6 | Bật lại chip lọc "Có Pull Request" trên Backlog sau khi có dữ liệu thật | — |

Trạng thái (rà soát nguồn Backend và bổ sung test, chưa commit):

| Mã | Mã nguồn | Test MSW | Chạy với GitHub thật |
|---|---|---|---|
| D-1 | `Đã triển khai` | `Đã triển khai`: thêm lỗi 403/429 khi bắt đầu liên kết, lỗi thu hồi, callback `PENDING_APPROVAL`, callback khi tắt `integrations` | `Chưa xác minh` (bị chặn, xem dưới) |
| D-2 | `Đã triển khai`, đã sửa sai lệch với Backend (xem dưới) | `Đã triển khai`: thêm `VERSION_CONFLICT`, `OPERATION_CONFLICT`, 503, ngắt kết nối lỗi, `PENDING` khóa nút, dự án lưu trữ, thành viên bị chặn | `Chưa xác minh` |
| D-3 | `Đã triển khai` | `Đã triển khai` (sáu trạng thái, lỗi và thử lại, tắt `integrations`) | `Chưa xác minh` |
| D-4 | `Đã triển khai` | `Đã triển khai`: thêm dự án lưu trữ (không có nút), lỗi 404 khi gỡ, lỗi tải danh sách | `Chưa xác minh` |
| D-6 | `Chưa triển khai` | — | cần dữ liệu PR thật trên Backlog |

**Sai lệch đã sửa (D-2).** Đối chiếu nguồn `apps/core-service/apps/integrations/services/operations.py` và
`views/repositories.py`:

- Backend so `expected_connection_generation` với `command_generation` (lớn nhất giữa thế hệ lệnh và
  `connection_generation`), không phải `connection_generation`. Mã cũ gửi sai giá trị và sẽ bị `409 VERSION_CONFLICT`.
  Web nay gửi `command_generation`.
- `DELETE /projects/{id}/github/repository/` bắt buộc body `{operation_id, expected_connection_generation}`
  (`DisconnectRepositorySerializer`); mã cũ không gửi body nên sẽ bị 400. Web nay gửi body này.
- `contracts/api/work-service.yaml` không mô tả body của lệnh `DELETE` này: lệch hợp đồng, cần Backend bổ sung (B33).
- Mã lỗi thật là `VERSION_CONFLICT`, `OPERATION_CONFLICT` (409) và `INTEGRATION_UNAVAILABLE` (503); mock cũ tự đặt
  `CONNECTION_GENERATION_MISMATCH` đã bỏ.

**Điều kiện để nghiệm thu với GitHub thật (đang chặn, cần người dùng/Backend):**

- `.env` đang đặt `WORK_GITHUB_CONNECTION_ENABLED=false`; cần `true` rồi tạo lại container `core-service`.
- Chưa có Integration Service chạy (profile `integration-service`; môi trường WSL này không có lệnh `docker`, `Chưa xác minh` trạng thái container trên Windows).
- `.env` có `INTEGRATION_GITHUB_REDIRECT_URI` đang trỏ `/api/integrations/healthz`, còn biến tên gần giống
  `INTEGRATION_GITHUB_REDIRECT_URL` (không được ánh xạ vào service) mới có đường dẫn đúng. Cần
  `INTEGRATION_GITHUB_REDIRECT_URI=<origin web>/settings/integrations/github/callback`. Cùng đó,
  `INTEGRATION_GITHUB_SETUP_URI` đang là `.../github/setup`, web chưa có tuyến này (chỉ có `/callback`); cần trỏ về
  `/callback`, và URL callback/setup khai báo trong GitHub App phải trùng.
- Người dùng tự đăng nhập GitHub và cấp quyền trên trình duyệt của mình; không dùng tài khoản hay token của ai khác.

## 5. Không làm trong đợt này (Backend chưa bàn giao)

| Mã | Nội dung | Lý do |
|---|---|---|
| BE-1 | Áp dụng đề xuất AI hàng loạt | AI Service thiếu `POST /api/ai/v1/internal/requests/{id}/verify-proposal`; kết quả AI thiếu `local_id`/`ai_revision` (B31) |
| BE-2 | Khóa AI riêng của dự án (BYOK) | không có endpoint (B14) |
| BE-3 | Đợt 7 Work: đổi task cha, bulk task, velocity, snapshot sprint, xóa dự án, tìm kiếm toàn cục, export, checklist, watchers, worklogs | không có path trong `contracts/api/work-service.yaml` |
| BE-4 | Đợt 7 Classroom P2: điểm danh, điểm số/rubric, thông báo lớp, tài liệu môn | không có path trong `contracts/api/classroom-service.yaml` |
| BE-5 | Hạn đăng ký nhóm | `ClassDto` chưa có `formation_deadline` (B6) |
| BE-6 | Bật thông báo thật | notification-service chưa chạy trên local (DEF-T4-01) |

## 6. Việc nhỏ gom theo đợt

Làm kèm đợt gần nhất chạm tới cùng khu vực mã:

- **Kèm Đợt A:** không có.
- **Kèm Đợt B:** không có.
- **Kèm Đợt C:** mở lại hai ô `title` và `acceptance_criteria` cho người được giao
  (`features/projects/lib/issueForm.ts:92-110`), vì backend đã cho phép từ Đợt 1; cập
  nhật JSDoc ở `IssueEditForm.tsx`.
- **Kèm Đợt D:** không có.
- **Độc lập, Classroom:** màn sửa/lưu trữ/mở lại môn học
  (`PATCH /api/classroom/courses/{id}/`, `archive/`, `unarchive/`) và sửa chú thích sai
  ở `lib/api/classroom/dto.ts:63` ("không có `GET /courses/{id}/`" — hợp đồng đã có từ Đợt 1).

Trạng thái bổ sung (2026-12-07): `Đã triển khai` (MSW + test) việc "Kèm Đợt C" ở trên: người được giao sửa được
`title` và `acceptance_criteria` (`issueForm.ts`, `IssueFormFields.tsx`).

Trạng thái bổ sung (2026-12-07): việc "Độc lập, Classroom" `Đã triển khai` (MSW + test, chưa smoke với Classroom thật):
nút "Quản lý môn học" ở `/teacher/courses` mở `CourseCatalogDialog` (xem cả môn đã lưu trữ; sửa mã/tên, lưu trữ, mở
lại chỉ hiện ở môn do mình tạo; backend vẫn kiểm quyền, trả 403 nếu không phải người tạo hoặc quản trị viên). Danh sách
chọn môn khi tạo lớp chỉ lấy môn chưa lưu trữ (`GET /courses/?archived=false`). Chú thích sai ở `dto.ts` đã sửa.
Chưa xác minh: quản trị viên hệ thống không có giao diện này (trang `/teacher` dành cho giảng viên); backend có chặn tạo
lớp trên môn đã lưu trữ hay không (`Chưa xác minh`, chỉ ẩn ở giao diện).

## 7. Yêu cầu gửi Backend

| Mã | Nội dung cần backend trả lời hoặc làm |
|---|---|
| B30 | Mở CORS bucket R2 cho origin web (method `PUT`, header `Content-Type`) và xác nhận trên trình duyệt; chặn Đợt C và A6 |
| B31 | Thống nhất hợp đồng verify/apply cho `bulk-apply-ai`: AI Service cần endpoint verify, kết quả cần `local_id`, `ai_revision`, `context_version` dạng số |
| B32 | Cấu hình JWT AI trên staging (đã chạy được trên local, chưa xác minh staging) |
| B3 | Xác nhận SMTP thật và định dạng link kích hoạt / đặt lại mật khẩu / đổi email |
| B14 | Có kế hoạch cho khóa AI của dự án không; nếu không, gỡ mục đó khỏi giao diện Cài đặt |
| Cờ | Xác nhận môi trường nào bật `IDENTITY_AVATAR_ENABLED`, `IDENTITY_GOOGLE_ENABLED`, `WORK_GITHUB_CONNECTION_ENABLED` |
| B33 | Bổ sung body của `DELETE /projects/{id}/github/repository/` (`operation_id`, `expected_connection_generation`) vào `work-service.yaml` và ghi rõ giá trị là `command_generation`; web đã làm theo nguồn Backend |
| Đợt 7 | Thời điểm bàn giao Work nâng cao và Classroom P2 |
