# UTask — Master Audit & Implementation Backlog v1.6

**Tích hợp biên bản bàn giao Backend × rà soát HEAD `dev` mới nhất**  
**Ngày kiểm tra:** 03/12/2026 (Asia/Ho_Chi_Minh)  
**HEAD kiểm chứng:** `dev@40027d95c31a45e487c57114f2b7846721050bdd` (commit ngày 02/12/2026, merge PR #91).  
**Baseline Audit v1.5:** `dev@6ac02761fe3e2dec20b21f98d5017eb87873238d` (24/11/2026).  
**Đầu vào:** tài liệu người dùng cung cấp `backend-api-handoff-guide.md` (462 dòng); [bản bàn giao cập nhật nằm trên dev](https://github.com/TriNguyenThanh/UTask/blob/40027d95c31a45e487c57114f2b7846721050bdd/docs/web/backend-api-handoff-guide.md) (477 dòng, bổ sung ADR-006); AUD-12 → AUD-15; Master Backlog v1.5; source, tree Git, OpenAPI/URL routes, và GitHub Actions của PR #91/HEAD `dev`.  
**Phạm vi:** Audit source/contract và bằng chứng CI; **chưa sửa source, chưa mở PR, chưa trực tiếp smoke staging**.

> **Quy ước trạng thái.** `BE LOCAL` = có triển khai trong source core và theo biên bản đã test local; `FE OPEN` = vẫn thấy code/UX cũ trên `apps/web`; `GATED` = cần môi trường/provider/feature flag; `CI PASS` = workflow được GitHub ghi nhận PASS; `RUNTIME UNKNOWN` = chưa có minh chứng staging/production. Không đồng nhất code hiện diện với tính năng đã nghiệm thu.

## 1. Kết luận tổng hợp

**Phán quyết:** Tiếp tục cải tiến frontend hiện có, **không rebuild**. Backend đã bàn giao phần lớn API cần thiết cho Student, Teacher, Work và Admin; điểm nghẽn hiện tại chuyển từ **“BE chưa có API”** sang **“FE chưa nối API, bảo toàn role/permission và chưa nghiệm thu staging”**. Bổ sung API integration vào backlog phải đi cùng test theo role và môi trường real.

| Hạng mục | Kết luận kiểm chứng | Tác động kế hoạch |
| --- | --- | --- |
| Git delta | HEAD `dev` tiến 45 commit so với baseline; **không có thay đổi file nào thuộc `apps/web/`** (so sánh blob SHA của cây Git đầy đủ). | Các finding FE v1.5 chưa được chứng minh đã sửa; ưu tiên theo tính sẵn sàng API mới. |
| Backend architecture | [ADR-006](https://github.com/TriNguyenThanh/UTask/blob/40027d95c31a45e487c57114f2b7846721050bdd/docs/system/adr/006-consolidate-core-monolith.md) hợp nhất Identity + Classroom + Work vào `apps/core-service`, `core_db`; Nginx vẫn phục vụ **`/api/auth/*`, `/api/classroom/*`, `/api/work/*`**. | FE không đổi gateway prefixes; cập nhật link BE source cũ sang `apps/core-service`. |
| Handoff Đợt 1–4, 6 | `BE LOCAL`; contracts tương ứng đã công bố trong repository. | Có thể tích hợp theo OpenAPI; **không** coi staging đã hoàn thành. |
| Handoff Đợt 5 | Phần Core Work `BE LOCAL`; provider AI/Integration và live capability vẫn `GATED`. | Viết adapter + UI status trước; không bật AI/GitHub real end-to-end khi chưa kiểm provider. |
| Handoff Đợt 7 | Chưa bàn giao. | Chưa cam kết FE tính năng yêu cầu endpoint tương lai. |
| Frontend CI | HEAD `dev` CI PASS: **104/104 test files, 1.185/1.185 Vitest**, typecheck, build. | Giữ baseline, thêm regression cho từng PR. |
| System verification mới | PR #91: **67 Newman requests / 288 assertions, 0 lỗi; Playwright 5 PASS + 1 XFAIL**; Core coverage job 113 PASS, **97,87% branch coverage trên 15 module được chọn**. | Gỡ finding “chưa hề có E2E toàn repo”; chuyển sang **mở rộng phạm vi, xử lý BUG-01 và xác nhận CI trên HEAD**. |
| Staging & k6 | `release-staging` ở HEAD bị skip; PR #91 performance smoke job skip. | `RUNTIME UNKNOWN`, không được báo production ready hoặc hiệu năng đạt SLA. |

### 1.1 Thay đổi quan trọng so với bản v1.5

1. **PR-03 đổi dependency:** API `GET /api/classroom/classes/{id}/my-group/` đã có trong Core. FE không cần chờ BE thiết kế endpoint mới, chỉ cần thay `loadMyGroup` hiện dò tối đa 50 nhóm; phân biệt `200 data:null` với lỗi 403/404.
2. **PR-09 đổi dependency:** `GET /api/auth/users/search?q=&role=TEACHER` đã có. Thay nhập UUID bằng autocomplete với debounce; FE vẫn chưa làm.
3. **PR-07/13/16 đổi dependency:** Work có `/me/overview/`, `/me/tasks/`, `/kanban/`, `/teacher/oversight/projects/`; Classroom có `classes/{id}/summary/` và thống kê lớp. Tránh FE fan-out N+1; đưa My Work và Teacher Oversight lên ưu tiên P1.
4. **PR-00 vẫn P0 có điều kiện vận hành:** `core-service/apps/accounts/services/provisioning.py` có nhánh an toàn `password=None`, `PENDING_ACTIVATION` khi `IDENTITY_REQUIRE_EMAIL_ACTIVATION=true`, nhưng nhánh **mặc định tắt flag** vẫn tạo account ACTIVE bằng `password=email`; chưa thể tuyên bố rủi ro credential đã xử lý tại deploy. Cần chốt rollout SMTP/activation và chính sách tài khoản cũ.
5. **PR-15 đã có một phần:** Bộ **Playwright E2E trong `tests/e2e/`** + CI workflow riêng đã hiện diện và PASS trên PR #91; **không** đồng nghĩa đã có đủ browser regression cho Student/Teacher/Admin, accessibility hay staging.
6. **Thêm finding BUG-01:** `workspaceAdapters.ts:197` gán `gitLinks: []` cố định; E2E `US-01` đang XFAIL có chủ đích. Đây là lỗi giao diện thực tế cần PR riêng, có test chuyển từ `xfail` thành `pass`.
7. **Phạm vi kiến trúc BE:** Những liên kết cũ tới `apps/identity-service/**`, `apps/classroom-service/**`, `apps/work-service/**` của v1.5 nay **lỗi thời** do ADR-006; hợp đồng Gateway và chính sách nghiệp vụ vẫn là căn cứ FE.

## 2. Ma trận bàn giao Backend đã tích hợp vào Audit

Nguồn chính: **tài liệu backend được gửi** (bảng Đợt 0–7, mục 1–4) và **bản đã cập nhật trên dev** với phụ lục ADR-006. “Đã xong” ở cột dưới luôn là **backend local** trừ khi nói rõ khác.

| Đợt | Backend đã bàn giao | FE cần làm | Mức sẵn sàng |
| --- | --- | --- | --- |
| 0 | API CSRF/logout/GitHub account; Work state/attachment/comment; Classroom teacher assign/rename group; Identity avatar/Google gated | W1–W9 và một số UI mới | FE làm ngay; một số provider/flags gated |
| 1 | PATCH profile đầy đủ; PATCH Course partial; unarchive Course; guard CLOSED/ARCHIVED; quyền task assignee | Bỏ GET me dư; điều khiển form theo status; mở quyền sửa issue đúng 3 trường | BE LOCAL; FE OPEN |
| 2 | `/classes/{id}/my-group/`; summary Class/Group; search teacher; lifecycle enroll/group; filters | Bỏ quét 50 nhóm, bỏ fan-out count; search autocomplete; xử lý 409/reason/force | BE LOCAL; FE OPEN |
| 3 | `/me/overview/`, `/me/tasks/`; Classroom class summary; Work teacher oversight, Kanban 19 fields, activities | Nối My Work/Teacher Oversight/Board/activity; giảm N+1 | BE LOCAL; FE OPEN |
| 4 | Open groups; unassigned students; join request/approve/reject/cancel; skills/responsibility; topic submit/review | Bật UI formation, nhóm tuyển người, yêu cầu gia nhập, đăng ký và duyệt đề tài | BE LOCAL; FE OPEN |
| 5 | Work `bulk-apply-ai`, `/github/activity/`, đồng bộ link candidates | Chuẩn bị real adapters, Code Tab, pending/verified status, bulk atomic apply | Work LOCAL; provider AI/Integration GATED |
| 6 | Admin APIs, profile/password-set, email change, avatar delete, activation flag | Xây `/admin/*`, Account Settings, Google/Email flow khi flag/hạ tầng sẵn sàng | BE LOCAL; email/SMTP/R2 GATED |
| 7 | Work advanced & Classroom P2 dự kiến | Chỉ thiết kế và chốt spec, chưa phát hành real UX | Chưa triển khai |

**ADR-006 không yêu cầu FE đổi URL:** `core-service/config/urls.py` vẫn đăng ký `/api/auth/`, `/api/classroom/`, `/api/work/`; `apps/core-service/apps/{accounts,authentication,courses,groups,projects,tasks}/urls.py` đã xác nhận các route cốt lõi. Các phân tích quyền phải kiểm lại ở Core, không dựa đường dẫn BE cũ.

## 3. Crosswalk W1–W9: lỗi Web được Backend chỉ rõ

Đối chiếu trực tiếp file FE ở `dev@40027d9`, mọi mục dưới đây vẫn **OPEN trong source FE**; đối với tác động runtime chưa test không gọi là FAIL đã tái hiện.

| Mã | Vấn đề và bằng chứng trên FE mới nhất | Hành động | Mapping |
| --- | --- | --- | --- |
| W1 | `lib/api/csrf.ts:3` vẫn warmup `GET /api/auth/docs/` | Chuyển sang `/api/auth/csrf`; test cookie/403 (docs route cũ có thể vẫn cấp cookie, đây là sai hướng tích hợp, không khẳng định login luôn hỏng). | PR-04 |
| W2 | `AuthProvider.tsx:210–227` vẫn liệt kê session rồi revoke | Gọi 1 `POST /api/auth/logout`, cleanup local cả khi session mất; test 401/403 và logout-all. | PR-04 |
| W3 | `SettingsIntegrationsPage.tsx:146–147` vẫn dùng `useAccountSettings/useDisconnectGitHub` của demo; `RealService` chưa có `integrations` | Chuyển client sang Integration `/api/integrations/api/v1/github/...`, callback theo consent; phân nhánh provider unavailable. | PR-11, PR-12 |
| W4 | `LoginForm.tsx` còn disabled GitHub login | Loại bỏ nút login GitHub theo ADR-004, giữ Google SSO gated, GitHub chỉ liên kết sau khi đăng nhập. | PR-11 |
| W5 | Bộ lọc “Có Pull Request” vẫn có đường UI nhưng data real chưa đầy đủ | Ẩn khi chưa có confirmed GitHub links, bật lại khi `has_pull_request` truthy từ BE. | PR-13, BUG-01 |
| W6 | Student project info chưa tích hợp đầy đủ project-level Teacher comments | Thêm khối “Phản hồi dự án” trong `/projects/:id/info`, GET/POST Work comments với permission. | PR-13 |
| W7 | AI controls chỉ dựa cờ Work trong một số real routes | Gate theo `isRealService("ai") || mocksEnabled` và API capability. | PR-06, PR-17 |
| W8 | Project Settings quyền Leader trong real mode chưa kiểm đủ ở route guard | Khôi phục `shell.myRole === "LEADER"` cộng backend 403/404; chớ tin kiểm frontend là security boundary. | PR-13 |
| W9 | Vẫn còn copy/demo descriptions và JSDoc cũ | Làm sạch text theo tính năng thật, giữ feature states rõ. | PR-18 |

## 4. Crosswalk 19 PR từ v1.5: cập nhật trạng thái và phụ thuộc

**Không có PR sửa source FE tương ứng** giữa hai SHA; trạng thái dưới đây là điều chỉnh kế hoạch theo hợp đồng mới, không tuyên bố hoàn thành.

| PR | Ưu tiên | Kết luận sau bàn giao | Đề xuất thực thi |
| --- | --- | --- | --- |
| PR-00 Credential onboarding | P0 | **BE PARTIAL/GATED**: activation an toàn có flag; default false vẫn email=password | Backend đổi default/chính sách và xác minh SMTP; FE sửa copy import; test tài khoản tồn đọng |
| PR-01 Read model actor-scoped | P0 | **OPEN**: Core `visible_classes()` vẫn union enrollment + teaching assignment | Chốt cách xác định enrolled vs assigned; test user vừa Teacher vừa Student |
| PR-02 Student/Teacher loader+guard | P0 | **FE OPEN**: loaders vẫn gọi `listClasses` union; router guard Teacher có, Student thiếu | Chỉnh read model/guard sau PR-01, negative permissions |
| PR-03 MyGroup | P1 | **BE READY/FE OPEN**: `/my-group/` đã có | Thay logic dò 50 nhóm, xử lý `200 data:null`, 403, 404; query invalidation |
| PR-04 CSRF/session | P1 | **BE READY/FE OPEN** | Làm PR độc lập đầu tiên: CSRF endpoint + logout wrapper + regression |
| PR-05 Cache Classroom/Work/My Work | P1 | **FE OPEN**: invalidate giữa 3 miền chưa liên thông | Invalidate query keys theo mutation và user; test hậu tạo task/thay nhóm |
| PR-06 Mock/real safety | P1 | **FE OPEN**: cờ thiếu `integrations`, prod MSW cấu hình lỏng | Định nghĩa demo/hybrid/full-real, fail-fast và real error; thêm AI gate |
| PR-07 Student onboarding/My Work | P1 | **BE READY/FE OPEN**: `/me/overview/`, `/me/tasks/` đã có | Nối API mới, CTA/empty state/role, bỏ yêu cầu cả Work+Classroom real |
| PR-08 Teacher import | P1 | **FE OPEN**: `.xlsx` picker dù xử lý CSV, copy activation không phản ánh flag | Chọn CSV-only hoặc parse XLSX thật; copy theo status/config; phối hợp PR-00 |
| PR-09 Teacher nav/assign | P1 | **BE READY/FE OPEN**: `/users/search` có, UI vẫn nhập UUID | Autocomplete, trạng thái CLOSED/ARCHIVED, co-teacher remove/transfer |
| PR-10 Notifications UX | P1 | **FE OPEN** | Test semantic keyboard/deep-link, realtime vs demo, role scope |
| PR-11 Integration account adapter | P1 | **BE contract available/FE OPEN**, provider/flag cần kiểm | Bỏ MSW endpoints; account read/disconnect và error states; tránh GitHub login |
| PR-12 GitHub OAuth/repo | P1 gated | **Provider/live GATED**, Work contract ready local | Consent callback, repo chooser; chỉ enable khi Integration verified |
| PR-13 Project/Teacher/Admin | P1 | **BE READY ở các nhóm local**, FE phần lớn placeholder; Code gated | Tách thành PR nhỏ: Oversight, Admin, Project Code/Settings, Teacher Comments |
| PR-14 A11y/design/mobile | P2 | **FE OPEN** | Nâng cấp design tokens, nav/touch/keyboard sau test baseline |
| PR-15 ESLint/E2E/release | P1 | **PARTIALLY COVERED**: Playwright+Newman system suite PASS; ESLint và full regression chưa có | Mở rộng E2E Student/Teacher/Admin, axe, bảo vệ mocks-off, staging; ESLint thật |
| PR-16 Pagination/fan-out/perf | P2 | **BE READY** cho summary/Kanban; **FE OPEN** request thừa | Chuyển sang server-side paging, search, đo browser/web vitals |
| PR-17 AI Cancel/apply | P2 gated | **Work bulk apply BE LOCAL**, provider AI gated, FE sequential | Bổ sung atomic apply khi BE/AI ready; sửa copy Cancel nếu chỉ abort chờ |
| PR-18 Docs & demo isolation | P2 | **BE docs đã cập nhật** ADR-006; FE README/docs mô tả cũ | Đồng bộ source-of-truth, test config matrix và flags |

### 4.1 Finding mới bổ sung: BUG-01 — GitHub links bị ẩn trên Issue Panel [P1]

- **Bằng chứng source:** [`apps/web/src/lib/api/work/workspaceAdapters.ts` dòng 176–197](https://github.com/TriNguyenThanh/UTask/blob/40027d95c31a45e487c57114f2b7846721050bdd/apps/web/src/lib/api/work/workspaceAdapters.ts#L176-L197) — `toIssueDetail()` luôn xuất `gitLinks: []`.
- **Bằng chứng automation:** [`tests/e2e/test_user_stories_e2e.py`](https://github.com/TriNguyenThanh/UTask/blob/40027d95c31a45e487c57114f2b7846721050bdd/tests/e2e/test_user_stories_e2e.py) có test `test_us01_issue_panel_displays_github_links_real_mode`, đánh dấu `xfail(strict=True)`; run PR #91 ghi **1 XFAIL**.
- **Cách sửa:** Nối confirmed `github_links` từ Work DTO sang IssueDetail; giữ `PENDING` phân biệt `CONFIRMED`, cho hiển thị/link click theo quyền; thêm unit test adapter. Chỉ bật UX dữ liệu remote webhook sau khi provider Integration ready.
- **Điều kiện đóng:** E2E US-01 chuyển **XFAIL → PASS** (bỏ `xfail`), không làm vỡ test Board/Backlog khác; permission và pending link được xử lý rõ.

### 4.2 Điểm đặc biệt liên quan bảo mật — PR-00 chưa thể hạ mức ưu tiên

Source [`apps/core-service/apps/accounts/services/provisioning.py`](https://github.com/TriNguyenThanh/UTask/blob/40027d95c31a45e487c57114f2b7846721050bdd/apps/core-service/apps/accounts/services/provisioning.py#L92-L124) cho thấy **hai nhánh**. Khi `IDENTITY_REQUIRE_EMAIL_ACTIVATION=true`, user được tạo PENDING và không có mật khẩu dùng được. Khi flag false, user ACTIVE + `password=email` + email verified. Biên bản Đợt 6 nói **flag mặc định false** cho tới khi hạ tầng email thực được nghiệm thu. Do đó phải xem đây là **rủi ro chính sách mặc định** và phối hợp BE/Infra, không ghi “Backend đã fix xong”. Tui không thử đăng nhập/xâm nhập tài khoản thật để tái hiện.

### 4.3 Điểm đặc biệt liên quan Role — PR-01/02 vẫn OPEN

[`apps/core-service/apps/courses/permissions.py`](https://github.com/TriNguyenThanh/UTask/blob/40027d95c31a45e487c57114f2b7846721050bdd/apps/core-service/apps/courses/permissions.py#L61-L69) vẫn dùng **union** `enrollments__status=ACTIVE` hoặc `teachers__status=ACTIVE` khi liệt kê lớp. Với mixed-role, FE dùng cùng `listClasses()` cho cả Student/Teacher loaders có thể phân loại nhầm. API `/my-group/` đã giải quyết xác định nhóm self, **không tự giải quyết** tách “lớp đang học”/“lớp đang dạy”. Đây là nguy cơ sai read model; chưa xác nhận là backend authorization bypass.

## 5. Kế hoạch thực thi mới — chia thành 4 lane

| Lane | PR/epic | Hạng mục ưu tiên | Phụ thuộc/đầu ra |
| --- | --- | --- | --- |
| A — correctness ngay | PR-04 + PR-06 + BUG-01 | CSRF/logout; config real/mock/AI; issue GitHub link mapping | FE độc lập, contract BE hiện có; regression CI |
| B — Core API integration | PR-03 + PR-07 + PR-09 + PR-13a/b | `/my-group/`, My Work, Teacher search + Oversight, Admin MVP | Local Core API; backend contract, role/permission tests |
| C — Role/security | PR-00 + PR-01/02 + PR-05 + PR-08 | Credential activation policy; mixed-role read model; cache lifecycle; import | BE/Infra quyết định flag, test fixture mixed-role |
| D — gated features + polish | PR-11/12 + PR-13c + PR-14/15/16/17/18 | GitHub consent/Code, AI, email/account, accessibility, perf/staging | Provider AI/Integration, Notification SMTP, R2, staging |

**Thứ tự không cứng nhắc:** Lane A triển khai ngay; Lane B có thể song song với Backend xử lý Lane C. Không ép tất cả màn FE phải chờ policy BE nếu API riêng đã ổn.

### 5.1 Đề xuất 8 PR đầu tiên có thể giao việc

| Thứ tự | PR đề xuất (tách nhỏ) | Scope FE | Acceptance tối thiểu |
| --- | --- | --- | --- |
| 1 | `fix/web-auth-csrf-logout` | `csrf.ts`, `AuthProvider.tsx`, Identity endpoints/tests | Không call `/docs/` khi xin CSRF; logout một request, cleanup và negative auth tests |
| 2 | `fix/web-feature-availability` | `services.ts`, `enableMocking.ts`, AI gate, `.env.example` | Khai báo Integration; real lỗi không tự trả mock; production không vô tình bật MSW |
| 3 | `fix/web-issue-github-links` | `workspaceAdapters.ts`, DTO/hooks, E2E US-01 | US-01 PASS không còn xfail; không hiển thị confirmed giả |
| 4 | `feat/web-classroom-my-group` | `classroom/endpoints.ts`, `loaders.ts`, adapters/hooks | Gọi 1 `/my-group/`; data:null/403/404 đúng, không dò 50 nhóm |
| 5 | `feat/web-my-work-overview` | `features/my-work/queries.ts`, `lib/api/work/myWork.ts`, query keys | Work real hoạt động dù Classroom real tắt; ít request; dữ liệu sau mutation cập nhật |
| 6 | `feat/web-teacher-search-summary` | `ClassTeachersCard.tsx`, `teacherLoaders.ts`, Teacher UI | Tìm theo email/tên, summary 1 API, 403/429 và teacher-only guard |
| 7 | `feat/web-teacher-oversight` | `TeacherCourseOversightRoute.tsx`, components/hooks | Không còn placeholder real, dùng signals và 503 error state; permission test |
| 8 | `feat/web-admin-mvp` | router guard, `/admin/users`, client Identity | System Admin CRUD/filter/audit; không lộ Admin route cho Student/Teacher |

### 5.2 Các API mới nên ưu tiên nối theo module

**Student/Classroom:** `GET /classes/{id}/my-group/`; `GET /classes/{id}/open-groups/`, `/unassigned-students/`; `GET /classes/{id}/my-join-requests/`; `POST /groups/{id}/join-requests/` và approve/reject/cancel; `GET/PUT /groups/{id}/topic/`, submit/review; `PATCH /groups/{id}/members/me/`. Chú ý `GET topic` trả `data:null` khi chưa có draft, không phải 404.

**Teacher/Classroom:** `GET /users/search?q=&role=TEACHER`; `GET /teacher/classes/summary/`, `GET /classes/{id}/summary/`; `POST /classes/{id}/enrollments/{eid}/reactivate/`; `POST /classes/{id}/unlock-grouping/`; PATCH group archive có `reason`; lock grouping trả `409 GROUPING_PRECONDITIONS_UNMET` có thể xác nhận `force:true`.

**Work:** `GET /me/overview/`, `/me/tasks/`; `GET /teacher/oversight/projects/`, `/projects/{id}/kanban/`, `/projects/{id}/activities/`; GET/POST project comments và Work states. `kanban` mặc định `include_subtasks=false`; UI cần nêu rõ khi hiển thị việc con.

**Identity/Admin:** `PATCH /users/me` trả đầy đủ profile; `POST /password-set` thu hồi toàn bộ phiên; `DELETE /users/me`, email change request/confirm, `GET /admin/audit-logs`, Admin user CRUD/status/sessions. Các luồng email thật phụ thuộc Notification SMTP; avatar upload phụ thuộc CORS R2.

**AI/GitHub:** Chuẩn bị `POST /projects/{id}/tasks/bulk-apply-ai/`, `POST /tasks/{id}/subtasks/bulk-apply-ai/`, `GET /projects/{id}/github/activity/`. Cần thử đủ trạng thái `DISCONNECTED/PENDING/CONNECTED/PARTIAL/STALE/REAUTH_REQUIRED`; chỉ bật provider real sau live acceptance. Subtask AI `source="AI_DECOMPOSED"`; không triển khai AI Action v1 đã hoãn.

## 6. Regression suite & chất lượng cần cập nhật

### 6.1 Bằng chứng test trên GitHub hiện có

| Chứng cứ | Kết quả được xác minh | Giới hạn diễn giải |
| --- | --- | --- |
| [HEAD dev CI run 46924977784](https://github.com/TriNguyenThanh/UTask/actions/runs/46924977784) | Web job **104 files/1.185 tests PASS**, typecheck/build PASS; CI summary PASS | `release-staging` skipped; không chứng minh browser role flows |
| [PR #91 System verification run 46868452344](https://github.com/TriNguyenThanh/UTask/actions/runs/46868452344) | Newman **67 requests, 288 assertions, 0 failed**; Playwright **5 passed, 1 xfailed** | US-01 xfail có chủ đích, vẫn là bug; chỉ phủ 5 user stories + login |
| PR #91 Core coverage job | **113 passed**, selected 15 modules **97,87%** | Đây là coverage **theo các module được chỉ định**, không phải 97,87% của toàn Core/repo |
| PR #91 AI deterministic suite | **616 passed** | Là deterministic CI; không thay live provider/LLM acceptance |
| PR #91 k6 | **skipped** | Chưa có đo SLA k6 trong workflow này |

### 6.2 Test còn thiếu cần thêm trước khi phát hành

1. **Role matrix:** Student-only / Teacher-only / both / SYSTEM_ADMIN, lớp chỉ học/chỉ dạy, membership LEFT/REMOVED, group chưa có thành viên, không vượt quyền qua UI hoặc BE.
2. **Auth/security:** cold CSRF + refresh + logout + logout-all; imported user no known password sau khi chọn policy; `ACCOUNT_PENDING_ACTIVATION` khi bật flag.
3. **My Work & teacher:** tạo task/chuyển nhóm rồi mở overview ngay; cache đúng user; 1/10/50 lớp không fan-out thừa; 503 Classroom/Work đúng error.
4. **Student formation:** open group, pending join request, approve/reject, leader cuối cùng, grouping lock/force/reason, topic revise/version conflict.
5. **Work/GitHub:** US-01 xfail thành PASS; links `PENDING` vs `CONFIRMED`, repo reconnect, Code Activity 6 statuses và provider unavailable.
6. **Admin/account:** account lockout/reset, soft-delete/restore, audit logs, email flow, Google-only password set (logout toàn bộ), session revocation.
7. **Accessibility:** 375/390/768/1440 px, focus restore, aria/tab semantics, zoom 200%, route titles, touch targets và axe.
8. **Staging/E2E:** xác minh deployed SHA, `VITE_REAL_SERVICES`, mocks off, Network tab không gọi MSW-only API, smoke đủ persona và các flags production; không test load trên staging/production (k6 script localhost-only).

### 6.3 Quy ước kỹ thuật bắt buộc từ Backend

- Identity/Classroom/Work envelope `{success,message,data,meta,error}`; Integration có envelope riêng; AI trả JSON trực tiếp. FE client phân nhánh tương ứng.
- Điều khiển logic theo **HTTP status + `error.code`**, không parse `message` tiếng Việt tự nhiên.
- `Idempotency-Key` chỉ gắn vào POST được OpenAPI yêu cầu; retry cùng payload giữ key, đổi form tạo key mới.
- Nhận `409 VERSION_CONFLICT` thì refetch và hướng dẫn giải quyết, không ghi đè thay đổi người khác.
- API real lỗi phải hiện error rõ; **không ngầm fallback MSW**.
- `409 CLASS_NOT_OPEN`, `409 GROUPING_PRECONDITIONS_UNMET`, `409 SOLE_LEADER_DISSOLVE_REQUIRED`, `503 CLASSROOM_UNAVAILABLE` cần UI error/confirm riêng.

## 7. Những gì không thể xác nhận ở lượt Audit này

- Không kiểm tra trực tiếp deployment staging/production, cloud environment variables, SMTP, OAuth consent thật, Cloudflare R2 CORS, AI/Integration provider live hoặc Kafka trên staging.
- Không tự chạy frontend/browser trong workspace của user; sử dụng **kết quả CI logs thực** cho Newman/Playwright/Vitest và static source để kết luận.
- Không quy kết tác giả của test suite từ tên commit hay giả định người phụ trách; chỉ xác nhận code/test đã tồn tại và CI kết quả.
- Không kết luận P0 mixed-role là lỗ hổng authorization backend nếu chưa có exploit/negative runtime; hiện là **read-model/UX correctness risk**.
- Không đánh đồng `docs` API cũ `apps/*-service` với source đang triển khai; cần tiếp tục dùng ADR-006 và `apps/core-service` cho backend.

## 8. Definition of Done cho mỗi PR

**Mỗi PR** cần: source diff trên đúng `dev` SHA, API contract đã đối chiếu, test mới/negative test tương ứng, `pnpm typecheck`/`pnpm test`/`pnpm build` và lint đúng nghĩa khi được thiết lập, screenshot hoặc Playwright artifact nếu là UI, mô tả error/feature flags/permissions, và bằng chứng commit deployed khi nghiệm thu staging. Không gán `DONE` chỉ vì API đã tồn tại trong BE local.

**Các mốc ưu tiên đề nghị:** (1) PR auth/config + BUG-01; (2) MyGroup/My Work/Teacher Search + Oversight; (3) mixed-role/credential policy/backend coordination; (4) Student formation và Admin UI; (5) GitHub/AI provider-gated, accessibility, release QA. Sau mỗi mốc, cập nhật matrix `BE LOCAL / FE INTEGRATED / CI PASS / STAGING PASS` theo cùng SHA.

## 9. Nguồn & liên kết bằng chứng

**Tài liệu người dùng:** `backend-api-handoff-guide.md` (bản bàn giao ngày 24/11/2026, 462 dòng; mục 1 W1–W9, mục 2 Đợt 1–7, mục 3 quy ước contract, mục 4 biên bản local).  
**Repository current:**

- [Bản bàn giao trên HEAD dev, bổ sung ADR-006](https://github.com/TriNguyenThanh/UTask/blob/40027d95c31a45e487c57114f2b7846721050bdd/docs/web/backend-api-handoff-guide.md)
- [ADR-006 Core Modular Monolith](https://github.com/TriNguyenThanh/UTask/blob/40027d95c31a45e487c57114f2b7846721050bdd/docs/system/adr/006-consolidate-core-monolith.md)
- [Core Identity provisioning](https://github.com/TriNguyenThanh/UTask/blob/40027d95c31a45e487c57114f2b7846721050bdd/apps/core-service/apps/accounts/services/provisioning.py) · [Core course visibility](https://github.com/TriNguyenThanh/UTask/blob/40027d95c31a45e487c57114f2b7846721050bdd/apps/core-service/apps/courses/permissions.py) · [Core Gateway urls](https://github.com/TriNguyenThanh/UTask/blob/40027d95c31a45e487c57114f2b7846721050bdd/apps/core-service/config/urls.py)
- [Web CSRF](https://github.com/TriNguyenThanh/UTask/blob/40027d95c31a45e487c57114f2b7846721050bdd/apps/web/src/lib/api/csrf.ts) · [AuthProvider](https://github.com/TriNguyenThanh/UTask/blob/40027d95c31a45e487c57114f2b7846721050bdd/apps/web/src/features/auth/AuthProvider.tsx) · [Service flags](https://github.com/TriNguyenThanh/UTask/blob/40027d95c31a45e487c57114f2b7846721050bdd/apps/web/src/lib/config/services.ts)
- [Classroom loader](https://github.com/TriNguyenThanh/UTask/blob/40027d95c31a45e487c57114f2b7846721050bdd/apps/web/src/lib/api/classroom/loaders.ts) · [Teacher loader](https://github.com/TriNguyenThanh/UTask/blob/40027d95c31a45e487c57114f2b7846721050bdd/apps/web/src/lib/api/classroom/teacherLoaders.ts) · [My Work queries](https://github.com/TriNguyenThanh/UTask/blob/40027d95c31a45e487c57114f2b7846721050bdd/apps/web/src/features/my-work/queries.ts)
- [Issue adapter BUG-01](https://github.com/TriNguyenThanh/UTask/blob/40027d95c31a45e487c57114f2b7846721050bdd/apps/web/src/lib/api/work/workspaceAdapters.ts) · [Playwright E2E](https://github.com/TriNguyenThanh/UTask/blob/40027d95c31a45e487c57114f2b7846721050bdd/tests/e2e/test_user_stories_e2e.py) · [System-verification workflow](https://github.com/TriNguyenThanh/UTask/blob/40027d95c31a45e487c57114f2b7846721050bdd/.github/workflows/system-verification.yml)
- [CI run của HEAD dev](https://github.com/TriNguyenThanh/UTask/actions/runs/46924977784) · [System verification PR #91](https://github.com/TriNguyenThanh/UTask/actions/runs/46868452344)

**Tài liệu tiền nhiệm:** `UTask_Frontend_Audit_Baseline_DEV_v1.0`, `UTask_AUD12_Role_Flow_Deep_Audit_DEV_v1.1`, `UTask_AUD13_UIUX_Audit_DEV_6ac0276_v1.2`, `UTask_AUD14_Runtime_Readiness_DEV_6ac0276_v1.3`, `UTask_AUD15_Remaining_Architecture_Integration_Security_QA_DEV_v1.4`, `UTask_Implementation_Backlog_Master_DEV_6ac0276_v1.5`. Các phát hiện UI nhỏ/87 regression cases vẫn giữ trong v1.5 và chỉ được đóng khi có evidence trên source/runtime mới.


## 10. Phụ lục truy vết đầy đủ — giữ nguyên dữ liệu lịch sử v1.5

Các bảng dưới đây **được giữ lại từ Master Backlog v1.5 để không mất 48 finding entries và 87 acceptance cases**. Đây là **baseline lịch sử**, không thay thế status mới ở mục 1–9. Đặc biệt: `AUD15-10` (“chưa có FE browser tests”) đã được **cập nhật thành có hệ thống Playwright E2E phạm vi hẹp**; các trường hợp liên quan `/my-group/`, `/me/overview/`, `/users/search` giờ **BE LOCAL / FE OPEN**; các `Expected` vẫn là yêu cầu kiểm thử, không phải kết quả PASS. Dùng crosswalk mới ở mục 4 để ưu tiên.

### 10.1 Finding register gốc (48 entries — theo v1.5)

Mỗi finding lịch sử ánh xạ sang **một hoặc vài PR sở hữu outcome**. Các mục `KEEP`, `Reclassified`, `Check runtime` không được đếm như bug mới. Không nhân đôi mức độ khi một phát hiện xuất hiện trong cả AUD-12 và AUD-13.

| Finding gốc | PR đích | Trạng thái sau gộp | Nội dung rút gọn |
| --- | --- | --- | --- |
| `AUD12-F01` | PR-01/02 | Open P0 | Student loader dùng list lớp union |
| `AUD12-F02` | PR-03 | Open P0 | Membership giả do quyền đọc |
| `AUD12-F03` | PR-01/02 | Open P0 | Teacher list có lớp chỉ học |
| `AUD12-F04` | PR-02 | Open P1 | Student route guard |
| `AUD12-F05` | PR-03/16 | Open P1 | Dò nhóm cắt 50 |
| `AUD12-F06` | PR-13 | Reclassified | Oversight real là unavailable, KHÔNG gọi demo real UI |
| `AUD12-F07` | PR-13 | Feature gap | Settings guard future; chưa xác nhận BE bypass |
| `AUD12-F08` | PR-15/02 | Coverage | Thiếu mixed-role regression |
| `AUD12-F09` | KEEP | Preserve | Cache theo user, role Work, sign-out |
| `U13-01` | PR-01/02/03 | Duplicate | Mixed-role |
| `U13-02` | PR-07 | Open | My Work empty CTA |
| `U13-03` | PR-09 | Open | Teacher sidebar settings |
| `U13-04` | PR-00/08 | Open | Import picker/copy |
| `U13-05` | PR-09 | Open | Co-teacher UUID |
| `U13-06` | PR-13 | Feature gap | Project Code/Settings real |
| `U13-07` | PR-13 | Reclassified | Oversight real unavailable |
| `U13-08` | PR-10 | Open | Notifications keyboard |
| `U13-09` | PR-14 | Open | document.title/h1 |
| `U13-10` | PR-14 | Open | 404 main nested |
| `U13-11` | PR-14 | Open | Semantic tokens |
| `U13-12` | PR-14 | Check runtime | Touch target |
| `U13-13` | PR-14/15 | Check browser | Mobile My Work |
| `U13-14` | PR-09/14 | Check browser | Teacher tabs active visibility |
| `U13-15` | PR-14 | Open | Sprint chevron |
| `U13-16` | PR-14 | Check browser | ARIA tabs |
| `U13-17` | PR-16 | Performance | Teacher roster large |
| `U13-18` | PR-18 | Open | Copy/demo boundary |
| `U13-19` | PR-14 | Open | Security button hierarchy |
| `U13-20` | PR-14/15 | Check browser | Mobile focus restore |
| `U13-21` | PR-14 | Demo only | Profile readonly label |
| `AUD15-01` | PR-11 | Open | Github Settings demo endpoint |
| `AUD15-02` | PR-04 | Open | CSRF warmup legacy |
| `AUD15-03` | PR-05 | Open | Classroom→MyWork invalidate |
| `AUD15-04` | PR-05 | Open | Work/AI→MyWork invalidate |
| `AUD15-05` | PR-06 | Open | Hybrid real/mock invalid config |
| `AUD15-06` | PR-04 | Runtime needed | Logout session not found |
| `AUD15-07` | PR-11/12 | Feature gate | GitHub OAuth source ≠ live readiness |
| `AUD15-08` | PR-11/18 | Open | Copy GitHub promises |
| `AUD15-09` | PR-15 | Open | lint is tsc |
| `AUD15-10` | PR-15 | Coverage | FE browser test missing |
| `AUD15-11` | PR-16 | Performance | 668k bundle |
| `AUD15-12` | PR-16 | Scalability | Pagination max pages |
| `AUD15-13` | PR-16 | Scalability | Teacher fanout |
| `AUD15-14` | PR-17 | Copy behavior | Cancel abort browser |
| `AUD15-15` | PR-18 | Docs drift | Readme old Work |
| `AUD15-16` | PR-06/15 | Release gate | MSW build flag |
| `AUD15-17` | PR-18 | Maintainability | Demo API coexist |
| `AUD15-18` | PR-15 | Blocked acceptance | Staging skipped; not deployed |

**Đã ánh xạ: 48 finding entries** = 9 AUD-12 + 21 AUD-13 + 18 AUD-15. AUD-14 là bằng chứng CI/browser-readiness và được dùng ở QA gates, không cộng thành defect độc lập.

### 10.2 Ma trận 87 acceptance cases v1.5 (chưa thực thi toàn bộ)

Những ca dưới đây là **đề xuất cần chạy sau khi có môi trường phù hợp**, không phải PASS ở `dev`. Dùng tài khoản thử độc lập, không dùng email/token/secret thật trong screenshot.

| ID | Actor | Preconditions/Action | Expected |
| --- | --- | --- | --- |
| `ROLE-01` | Student-only | Class A enrollment ACTIVE, B LEFT | /courses chỉ A; no B; đúng active |
| `ROLE-02` | Teacher-only | Class X assigned | /teacher X; /courses Student bị guard |
| `ROLE-03` | Admin-only | No STUDENT role | /my-work và /courses không hiển thị Student UI |
| `ROLE-04` | Mixed | Dạy X, học Y | Teacher list X, Student list Y; đúng học/dạy |
| `ROLE-05` | Mixed | Thu hồi assigned X, giữ enroll Y | X mất khỏi Teacher; Y vẫn ở Student |
| `ROLE-06` | Student | Thu hồi enroll ACTIVE | My Work/courses cập nhật, không cache cũ |
| `ROLE-07` | Teacher | Mở lớp không phân công | 403/404 và UI không render chi tiết |
| `ROLE-08` | Mixed | Teacher đọc group X nhưng không thuộc group | Không được nhận membership assigned |
| `ROLE-09` | Student Leader | Nhóm thuộc lớp Y | role leader đúng nhóm, action quản lý đúng |
| `ROLE-10` | Student Member | Nhóm thuộc lớp Y | không mở action Leader |
| `ROLE-11` | Student | Nhóm ACTIVE thứ 51 trở đi | Không bị kết luận nhầm “chưa có nhóm” |
| `ROLE-12` | Student | Member LEFT/PENDING | Không hiển thị nhóm ACTIVE giả |
| `SEC-01` | Teacher | Import NEW account | Không dùng email làm initial password; copy đúng server |
| `SEC-02` | Teacher | Import EXISTING/FAILED | Không cấp lại credential, retry đúng row |
| `AUTH-01` | Guest | Cold browser refresh cookie | /api/auth/csrf trước refresh, đúng CSRF header |
| `AUTH-02` | Any | Refresh 401 | Clear session/cache, về login |
| `AUTH-03` | Any | Refresh 500/offline | Không giả sign-out ngay; recovery rõ |
| `AUTH-04` | Any | Không tìm is_current session | Không báo server revocation đã thành công vô căn cứ |
| `AUTH-05` | Any | Logout và login khác user | Không lộ query/draft/route của user cũ |
| `CACHE-01` | Student | Join class | My Work hiện lớp mới ngay sau mutation |
| `CACHE-02` | Student | Create/join/leave team | My Work group/status đúng tức thì |
| `CACHE-03` | Leader | Create/complete task | KPI/task My Work cập nhật sau ghi |
| `CACHE-04` | Leader | Move task sprint/state | Dashboard/sprint/board/My Work khớp |
| `CACHE-05` | Leader | AI partial apply | Những item đã tạo hiện sau lỗi giữa chừng |
| `CACHE-06` | Any | Mutation 409 + đổi actor | Refetch cache đúng user/role, không data bleed |
| `CFG-01` | Dev | Full demo | MSW handler dùng đúng scenario |
| `CFG-02` | Local | Hybrid with real auth | Không gọi demo endpoint bị tắt |
| `CFG-03` | Prod real | VITE_ENABLE_MOCKS=false | Không register service worker MSW |
| `CFG-04` | Prod real | Misconfigured partial services | Fail-fast hoặc thông báo unavailable, không gọi mock vô ý |
| `CFG-05` | CI | Flags mismatch | Build/release gate fail đúng lỗi config |
| `UX-01` | Student | 0 courses | My Work CTA mở /courses |
| `UX-02` | Student | Join code | Có loading, success, failure copy rõ |
| `UX-03` | Student | Pending/No group | Empty/pending/forbidden states khác nhau |
| `TCH-01` | Teacher | Import .xlsx | Không cho chọn/không báo hỗ trợ giả |
| `TCH-02` | Teacher | Import CSV 100 dòng | Preview/result/partial retry đúng |
| `TCH-03` | Teacher | CSV invalid | Lỗi encoding/column/empty rõ |
| `TCH-04` | Teacher | Import mixed results | Copy CREATED/EXISTING/FAILED khớp BE |
| `TCH-05` | Teacher | Class nav | 5 mục sidebar+tab; active settings |
| `TCH-06` | Teacher | Co-teacher lookup | Search real/permission allowed, xác minh đúng user |
| `TCH-07` | Teacher | Assign invalid/co-teacher revoked | Không ghi sai, error 403/404/409 rõ |
| `TCH-08` | Teacher | 375px mobile | Nav active visible, không mất action |
| `NOTIF-01` | Any | List keyboard | Tab Enter Space, action semantic |
| `NOTIF-02` | Any | Read all/mark read | Counts đúng, không double navigate |
| `NOTIF-03` | Mixed | Class notification deep link | Đúng role target hoặc fallback |
| `NOTIF-04` | Any | Pagination 2+ pages | Host/path pinned, không trộn pages |
| `NOTIF-05` | Any | Tab hidden/visible | Polling không chạy hidden, retry khi lỗi |
| `GITHUB-01` | Any | FULL_REAL account | GET Integration; không gọi demo Work path |
| `GITHUB-02` | Any | Unlinked/revoked states | Copy phù hợp capability |
| `GITHUB-03` | Any | Disconnect | DELETE Integration, confirm, refresh account state |
| `GITHUB-04` | Any | Provider disabled | Tính năng unavailable thật, không fake connected |
| `GITHUB-05` | Any | OAuth start/callback | State/nonce cookie hợp lệ, không log code |
| `GITHUB-06` | Any | Expired OAuth state | Từ chối và hướng dẫn restart |
| `GITHUB-07` | Any | Installation | Install/complete đúng repo, pending approval đúng |
| `GITHUB-08` | Leader | Project repo link | BE permission, persisted source of truth |
| `GITHUB-09` | Member | Link denied | Không thấy action Leader, 403 BE |
| `GITHUB-10` | Teacher | Project read-only | Không đổi repository |
| `WORK-01` | Leader | Project Code real | Không dẫn tới placeholder bất ngờ |
| `WORK-02` | Leader | Project Settings real | Guard Leader từ Work BE |
| `WORK-03` | Teacher | Oversight real | Unavail đúng hoặc real data, không mock |
| `WORK-04` | Admin | Admin scope | Không render app Student giả |
| `WORK-05` | Member | Project readonly settings | Không thể mutate qua FE/BE |
| `A11Y-01` | Any | Navigation 375/768/1440 | Không overflow content, focus restore |
| `A11Y-02` | Any | Keyboard only | Không focus trap sai; links actionable |
| `A11Y-03` | Any | Contrast + zoom 200% | Không che text, cảnh báo rõ |
| `A11Y-04` | Any | Route title | title + h1 + one main |
| `A11Y-05` | Any | Buttons xs / coarse pointer | Touch target đủ thực dụng |
| `A11Y-06` | Leader | Backlog Sprint chevron | Hướng mở/đóng phân biệt |
| `A11Y-07` | Any | Filters | ARIA đúng hoặc dùng select/button |
| `QA-01` | CI | ESLint | Không phải tsc alias; rules mới enforced |
| `QA-02` | CI | Typecheck/Vitest | 104 test files và 1185 tests ở baseline; không được giảm |
| `QA-03` | Browser | Student/Teacher/Mixed | Playwright smoke đủ 3 persona |
| `QA-04` | Browser | 4 viewport | Screenshot + axe baseline |
| `QA-05` | Release | Prod artifact mocks off | Không có unintentional MSW |
| `QA-06` | Staging | Commit deployed known | SHA/cfg/artifact hash có bằng chứng |
| `QA-07` | Staging | Real end-to-end | API/network/console/screenshots accepted |
| `PERF-01` | Teacher | 1/10/50 classes | Request counts bounded |
| `PERF-02` | Teacher | 100/300 student roster | Pagination/search usable |
| `PERF-03` | Any | Long lists >5000 rows | Không fail bằng maxPages bất ngờ |
| `PERF-04` | Any | Bundles | Chỉ kết luận improved khi có đo |
| `PERF-05` | Any | Slow network | Web Vitals/LCP/INP recorded |
| `AI-01` | Leader | Cancel wait | Rõ server may continue |
| `AI-02` | Leader | Partial apply/retry | Same idempotency key, no duplicate |
| `AI-03` | Member | Decompose | Only actions permitted |
| `AI-04` | Any | 429/timeout | Thông báo phù hợp và retry |
| `DOC-01` | Dev | Work writes docs | Canonical docs matches real mutation |
| `DOC-02` | Dev | Feature statuses | Demo/Real/Partial/Blocked correct SHA |
| `DOC-03` | Dev | Local/staging setup | No unsupported full-real claims |

**Tổng test scenarios:** 87; có thể map lại sang 24 role tests (AUD-12), 28 UX smoke (AUD-13/14) và 32 AT tests (AUD-15), nhưng không cộng ba số vì có phần trùng nhau.

### 10.3 Bằng chứng bắt buộc khi đóng finding

- **Source:** link commit SHA/file/line hoặc PR diff; negative scenario không chỉ happy path.
- **Automated:** `pnpm lint` (sau PR-15), `pnpm typecheck`, `pnpm test`, `pnpm build`; BE pytest contract/integration khi liên service.
- **Browser:** screenshot 375/390/768/1440 (nếu là UX), console+network redacted, Tab/Enter/Space/Esc, screenshots a11y nếu liên quan.
- **Runtime:** service flags, đúng actor/test data, API status và response shape (không chụp token/password), commit deployed và environment.
- **Verdict:** `PASS`, `FAIL`, `BLOCKED`, `NOT_RUN` cùng timestamp/owner/evidence; không gán PASS dựa vào CI unit-only.


---

**Kết thúc Audit v1.6:** Đã đồng bộ tài liệu Backend và đối chiếu HEAD `dev` mới nhất; **chưa sửa source code**. Trạng thái tổng thể **READY TO IMPLEMENT (FE) / PARTIALLY READY (PROVIDERS) / STAGING NOT VERIFIED**.
