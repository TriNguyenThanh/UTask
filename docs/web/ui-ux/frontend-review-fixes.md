# Báo cáo rà soát lại toàn bộ cải thiện frontend (Phase 1–5)

Ngày rà soát: 2026-12-05. Nhánh `feat/frontend-improvement`, phạm vi `apps/web` và `docs/web`.
Mốc trước khi làm: `40027d9`. Tài liệu này chỉ ghi các việc **đã sửa trong đợt rà soát cuối**
và các việc **chưa sửa**; kế hoạch gốc nằm ở [frontend-improvement-plan.md](../plans/frontend-improvement-plan.md).

## 1. Cách rà soát

| Vòng | Người rà | Phạm vi | Kết quả |
|---|---|---|---|
| Review cuối Phase 5 | Opus (`reviewer`) | Phase 5 | 9 phát hiện, đã sửa hết (commit `fix(web): address phase 5 review findings`) |
| Review cuối Phase 3–4 | Opus (`reviewer`) | Phase 3–4, đối chiếu cả hợp đồng và mã `apps/core-service` | 1 P1, 3 P2, nhiều P3 |
| Review chéo toàn bộ | Opus (`reviewer`) | Trùng lặp, mã chết, phân tầng, cờ real/mock, tài liệu | 2 P1, nhiều P2/P3 |
| Review Phase 1–2 | Opus (`reviewer`) | Phase 1–2 | **Không hoàn thành**: lỗi giới hạn tốc độ 429 sau ~13 phút, không có báo cáo |

Phase 1–2 vì thế chỉ được rà một phần: các điểm chéo (cờ real/mock, mã chết, tài liệu) nằm trong
review chéo; tôi tự kiểm thêm `loadMyGroup` (chỉ coi `403 ENROLLMENT_REQUIRED` là "không ghi danh"),
giới hạn nhập tệp (1 MB, 2000 dòng) và câu chữ báo lỗi nhập. **Chưa có review độc lập cho logic
CSRF/đăng xuất, quản trị người dùng, giám sát giảng viên và nhập XLSX.** Nên chạy lại review đó khi
hết giới hạn.

## 2. Đã sửa

| # | Mức | Vấn đề | Cách sửa | Commit |
|---|---|---|---|---|
| 1 | P1 | `PATCH /groups/{id}/` (lưu cấu hình tuyển thành viên) thiếu `Idempotency-Key` mà hợp đồng bắt buộc (`classroom-service.yaml` ~L2609), server trả 400 nên **không bao giờ lưu được**. Test cũ ghim đúng hành vi sai ("without idempotency headers") | `updateRecruitment` gửi khóa; form dùng khóa ổn định theo nội dung (gửi lại giữ khóa, đổi nội dung cấp khóa mới); mock handler bắt buộc khóa; đảo lại test | `fix(web): send idempotency key and respect locked grouping…` |
| 2 | P1 | Handler demo `my-group` nằm trên tiền tố `/api/classroom/` nên bộ lọc `isReplacedByRealService` không gỡ; với `VITE_REAL_SERVICES=auth,classroom`, id lớp thật bị MSW trả 403 → danh sách môn trống, chi tiết lớp 404 | Bộ lọc gỡ mọi handler trên `/api/classroom/` khi `classroom` thật; thêm assert vào `handlers.test.ts` | `fix(web): drop mock class routes…` |
| 3 | P1 | `useMyWorkOverview` chỉ cần `work` thật nhưng bộ lọc handler và tài liệu nói cần cả `work` và `classroom`; với `auth,work` gọi API Classroom không có mock, Trang chủ trộn dữ liệu thật và demo | Tổng quan thật cần cả hai service, khớp bộ lọc và tài liệu | cùng commit #2 |
| 4 | P2 | Sinh viên vẫn bấm được "Xin gia nhập" và Trưởng nhóm "Duyệt gia nhập" sau khi lớp chốt lập nhóm (server trả `GROUPING_LOCKED`) | Truyền `selfCreateAllowed` (đã có sẵn) xuống thành `canJoin`/`canApprove`; nút bị khóa kèm giải thích; thêm test | commit #1 |
| 5 | P2 | Sinh viên có yêu cầu chờ duyệt bị xử lý ở nơi khác thấy **trang trống** | Thêm trạng thái rỗng có nút "Tải lại" | commit #1 |
| 6 | P2 | Ba form (tuyển, duyệt yêu cầu, hồ sơ nhóm) lồng nhầm vào hàng flex chứa mã mời và nút "Rời nhóm" | Đóng hàng flex trước, đặt khối thành phần riêng | commit #1 |
| 7 | P3 | Câu lỗi `ALREADY_IN_GROUP` nói về "sinh viên" dù người đọc là chính họ; lỗi duyệt đề tài của giảng viên dùng câu "bạn không thể thay đổi nhóm"; test dùng câu chữ có thể pass vô nghĩa | Thêm `CLASS_NOT_OPEN`, `PERMISSION_DENIED`, câu trung tính cho `ALREADY_IN_GROUP`; test so khớp đúng câu đã dịch, bỏ assert không thể fail | commit #1 |
| 8 | P2 | Hai bộ câu lỗi cho cùng mã Classroom ngay trong một thẻ (`ClassStateCard`): `VERSION_CONFLICT`, `CLASS_NOT_OPEN` ra hai câu khác nhau | `lifecycleErrorMessage` dùng lại hằng số của `classErrors`; sửa test | commit #3 |
| 9 | P2 | Mã chết: `usePatchAdminUser` + `patchAdminUser` + `AdminUserPatch`, `useUserLookup`, `accountSettingsForScenario`, `buildClassSummary`; `studentFlow.ts` mất dòng cuối | Xóa; trả lại ký tự xuống dòng cuối tệp | commit #3 |
| 10 | P3 | 38 tệp nguồn/test bị commit nhầm quyền thực thi (`100755`) | `update-index --chmod=-x`, một commit riêng | `chore(web): restore file modes…` |
| 11 | P3 | Nút "Khôi phục ghi danh" trùng tên truy cập khi sinh viên không có tên hiển thị; thông báo giới hạn nhập tệp nhắc "giới hạn của backend" | Dùng chung phương án thay thế (`email` hoặc "sinh viên này"); đổi câu thông báo sang lời tự nhiên; sửa 3 test ghim câu cũ | commit #3 |
| 12 | P2 | `api-integration.md` còn ~12 dòng mô tả hành vi đã bị thay (my-group dò từng nhóm, Admin "chưa triển khai", UUID người dùng, `openPullRequests` luôn 0, B9/B20 còn mở…); `README.md` link tới `admin-flow.md` không tồn tại | Sửa từng dòng, ghi rõ "từ Phase N dùng…"; thay link bằng trỏ về mục Phase 2 | `docs(web): correct stale rows…` |
| 13 | P2 | (Phase 5) Tab Mã nguồn và Cài đặt không có trên thanh điều hướng | Thêm; tab Cài đặt theo `myRole === "LEADER"` để khớp route guard (trước đó tôi dùng `canEdit`, sẽ ẩn tab với dự án lưu trữ dù route vẫn cho vào) | `fix(web): address phase 5 review findings` và commit #3 |

## 3. Devil's advocate: các lập luận đã thử và kết luận

- *"Tab Cài đặt ẩn khi dự án lưu trữ thì tốt hơn."* Không: route guard chỉ kiểm tra Trưởng nhóm, và trang Cài đặt vẫn chỉ-đọc cho dự án lưu trữ. Ẩn tab khiến Trưởng nhóm không xem được cấu hình. Giữ theo vai trò.
- *"Bỏ cổng `canApprove` vì server đã chặn."* Không: server huỷ mọi yêu cầu chờ khi khóa nhóm, nhưng danh sách tuyển vẫn hiện nhóm; nút bấm được rồi báo lỗi 409 là trải nghiệm sai so với nút "Tạo nhóm mới" ngay trên cùng đã bị khóa. Giữ cổng.
- *"Để `useMyWorkOverview` chỉ cần `work`, bổ sung mock Classroom."* Không: thêm mock cho service thật vi phạm quy tắc "lỗi service thật không rơi về mock". Sửa theo hướng đòi cả hai là phương án nhỏ nhất và khớp tài liệu.
- *"Xóa cả `RealGitLinks` hoặc cả `GitLinkBadge` cho khỏi trùng."* Chưa làm (xem §4): xóa một bên đổi hành vi hiển thị khi `integrations` tắt, cần quyết định sản phẩm.
- *"Dùng cùng khóa idempotency cho mọi lần lưu cấu hình tuyển."* Không: cùng khóa với nội dung khác sẽ bị server từ chối hoặc trả lại kết quả cũ. Khóa phải gắn với nội dung (đã làm).

## 4. Chưa sửa (có chủ đích hoặc cần quyết định)

| Mức | Vấn đề | Lý do chưa sửa |
|---|---|---|
| P2 | `RealGitLinks` và `toIssueDetail.gitLinks`/`GitLinkBadge` hiển thị cùng dữ liệu; `expand=github_links` vẫn gọi khi `integrations` thật (tải rồi bỏ) | Gỡ một đường làm đổi hành vi khi cờ `integrations` tắt; cần chọn một đường. Đề xuất: giữ `RealGitLinks`, bỏ `github_links` khỏi `expand` khi `integrations` thật |
| P3 | `LifecycleReasonDialog` (tối thiểu 1 ký tự) và `ReasonDialog` (tối thiểu 3) cùng tồn tại | Gộp đổi quy tắc kiểm tra ở 3 hộp thoại; cần thống nhất độ dài tối thiểu |
| P3 | Hàm trợ giúp GitHub (`githubErrorMessage`, `githubReturn`) nằm trong `features/notifications` nhưng `features/projects` dùng | Chỉ là di chuyển tệp; chưa làm để tránh đụng nhiều import cuối đợt |
| P3 | `features/admin/hooks.ts` khác quy ước `lib/query/<domain>Hooks.ts`; `useLockGrouping`/`useUnlockGrouping` ở hai module; `useUserSearch` cứng `role: "TEACHER"`; `RequireStudentSpace` nằm trong `RequireTeacherSpace.tsx` | Đổi tên/di chuyển, không đổi hành vi |
| P3 | `loadMyWorkOverview(client, _userId, …)` còn tham số không dùng; test `lifecycleEndpoints.test.ts:52-68` kiểm hành vi do chính mock sinh ra | Không ảnh hưởng người dùng |
| P3 | `GroupTopic.test.tsx` lặp lại bảng `topicStatus`; nhiều test tập trung vào mock | Ít giá trị, không sai |
| — | Review độc lập Phase 1–2 chưa chạy được (429) | Chạy lại khi hết giới hạn |

## 5. Kiểm tra đã chạy sau lần sửa cuối

- `pnpm typecheck`: sạch. `eslint .`: sạch.
- `pnpm test --maxWorkers=3`: 122 file, 1360 test đạt.
- `pnpm build`: thành công.

## 6. Chưa kiểm chứng

- Chưa có smoke trình duyệt hay E2E trên backend thật (Docker không có trong WSL). Mọi test chạy trên jsdom với MSW.
- Các luồng GitHub chỉ được kiểm với mock; giả định `expected_connection_generation` lấy từ `connection_generation` chưa được xác nhận.
- Quét axe không phủ độ tương phản màu và bố cục theo khung nhìn 375/768/1440.
- GitNexus và LSP không dùng được trong môi trường này.
- `apps/web/.env.local` có `VITE_REAL_SERVICES=...,integration` sai chính tả; cần `integrations` (số nhiều) và thêm `auth`. Tôi không sửa tệp này.
- `docs/web/UTask_Master_Audit_Handoff.md` (chưa theo dõi) và `apps/web/tsconfig.json` (chỉ khác CRLF) được để nguyên, không commit.
