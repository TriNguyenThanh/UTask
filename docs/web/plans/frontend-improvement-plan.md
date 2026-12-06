# Kế hoạch cải thiện frontend theo Audit v1.6

**Trạng thái tài liệu: Thiết kế mục tiêu (chưa triển khai).** Mọi mục dưới đây là
việc sẽ làm. Phần "Hiện trạng" của từng mục là bằng chứng đọc từ source tại
`dev@40027d9`. Phần "Việc phải làm" là đề xuất, chưa phải code đang chạy.

Khi được duyệt, tài liệu này được đưa vào `docs/web/frontend-improvement-plan.md`
ở commit đầu tiên của nhánh.

## 1. Nguồn và phạm vi

- **Nguồn ưu tiên và cách chia lane:**
  - `docs/web/UTask_Master_Audit_Handoff.md` (Audit v1.6). File này chưa được commit, nên ở đây chỉ ghi tên, không đặt link.
  - `docs/web/backend-api-handoff-guide.md`, là biên bản bàn giao của Backend.
- **Nguồn hợp đồng:**
  - `contracts/api/identity-service.yaml`
  - `contracts/api/classroom-service.yaml`
  - `contracts/api/work-service.yaml`
  - `contracts/api/integration-service-v1.yaml`
- **Phạm vi:**
  - Chỉ sửa `apps/web`, `docs/web` và test E2E liên quan trực tiếp (`tests/e2e`).
  - Việc cần Backend được ghi ở §5 để gửi team BE, không tự sửa ở đây.
- **Quyết định đã chốt với chủ dự án:**

| Chủ đề | Quyết định |
| --- | --- |
| Nhánh | Một nhánh mới tách từ `dev`. Mỗi vấn đề là một commit. Không push. |
| Backend | Chỉ làm FE. Việc cần BE thì ghi thành yêu cầu. |
| Đăng xuất khi access token hết hạn | Làm mới token một lần rồi gọi lại `POST /api/auth/logout`. |
| Work thật + AI mock | Không cho phép: ẩn mọi nút AI. |
| Định dạng nhập sinh viên | Đọc XLSX thật bằng thư viện. |
| Tính năng phụ thuộc provider | Làm đủ code và test với mock theo hợp đồng; chỉ bật khi `VITE_REAL_SERVICES` có service tương ứng. |

### 1.1 Chỗ kế hoạch này khác Audit

Các điểm sau là **đề xuất của người lập kế hoạch**, không có trong Audit:

1. **Đưa PR-03 (MyGroup) lên P0.** Audit xếp PR-03 là P1, nhưng chính Audit cũng gắn finding P0 AUD12-F02 vào PR-03.
   - Cơ chế lỗi: `apps/web/src/lib/api/classroom/loaders.ts:24-37` coi lỗi 404 khi đọc thành viên nghĩa là "không phải nhóm của tôi".
   - Hậu quả: Teacher hoặc tài khoản vừa Teacher vừa Student đọc được mọi nhóm, nên nhận nhầm nhóm đầu tiên là nhóm của mình.
2. **Nửa Teacher của PR-01/02 làm được ngay bằng FE.** Lý do: `GET /api/classroom/teacher/classes/summary/` đã lọc theo phân công giảng dạy (`apps/core-service/apps/courses/queries/summary.py:92-98`).
3. **Nửa Student của PR-01/02 cũng làm được bằng FE**, nhờ `GET /classes/{id}/my-group/`:
   - Trả `403 ENROLLMENT_REQUIRED` khi người gọi không có ghi danh đang hoạt động (`apps/core-service/apps/groups/permissions.py:7-14`).
   - Trả `200` (có thể `data:null`) khi có ghi danh.
   - Dựa vào đó tách được "lớp đang học" khỏi "lớp đang dạy".
   - Bộ lọc phía BE vẫn cần để giảm số request (§5, BE-01).
4. **W7 nghiêm trọng hơn mô tả trong Audit.** `AiBacklogButton` chỉ được ẩn/hiện bằng `real && realCanWrite && isLeader` (`apps/web/src/features/projects/routes/ProjectBacklogRoute.tsx:708-711`). Khi Work thật mà AI còn chạy MSW, đề xuất giả vẫn ghi vào Work thật. Vì vậy W7 là commit đầu của Phase 1 sau phần auth.
5. **Phase 4 (thành lập nhóm và vòng đời lớp) không thuộc 19 PR của Audit.** Phase này gom phần FE của Đợt 2 và Đợt 4 (Audit §2) cùng các API ở Audit §5.2 và §6.2 mục 4.

Kế hoạch **không** thêm phase nào ngoài Audit. Lint thật nằm trong PR-15 như Audit đã ghi.

## 2. Quy ước thực thi

### 2.1 Nhánh và commit

- Bước khởi đầu:
  - Lệnh: `git switch -c feat/frontend-improvement dev`.
  - Hiện `dev` = `origin/dev` = `40027d9`, trùng HEAD của nhánh `fix/web-auth-csrf-logout`.
  - Commit `C0`: chỉ thêm tài liệu kế hoạch này vào `docs/web/` và link tới nó từ `docs/web/README.md`.
  - Message: `docs(web): thêm kế hoạch cải thiện frontend theo Audit v1.6`.
- **Mỗi mục `Cx.y` dưới đây là đúng một commit.**
  - Commit gồm code, test và tài liệu bị ảnh hưởng của chính vấn đề đó. AGENTS.md yêu cầu thay đổi hành vi phải cập nhật docs cùng lúc.
  - Không gộp hai vấn đề vào một commit, không tách một vấn đề ra nhiều commit.
- Cách commit: dùng `commit.draft()`, chỉ lấy các dòng của vấn đề đó. Message theo conventional commits; phần mô tả viết tiếng Việt.
- **Không push.** Không tự mở PR.
- Không đổi line ending hàng loạt. File đang là CRLF thì giữ CRLF. Xem diff bằng `git -c core.autocrlf=true diff`.

### 2.2 Kiểm tra cho mỗi commit

Chạy trong `apps/web` trước khi commit:

1. `pnpm typecheck`
2. `pnpm vitest run <các file test của vấn đề và của nơi gọi nó>`
3. Kiểm tra message hiển thị cho người dùng theo AGENTS.md §CLIENT-MESSAGES:
   - Tiếng Việt tự nhiên.
   - Không lộ tên service hay chi tiết hợp đồng.
   - Phải xem cả lỗi nghiệp vụ lẫn lỗi validate.

Cuối mỗi phase chạy `pnpm test` và `pnpm build` một lần. Đây là mức tương đương DoD của Audit §8 khi làm trên một nhánh.

### 2.3 GitNexus

- AGENTS.md yêu cầu chạy `impact` trước khi sửa, nhưng repo chưa có `.gitnexus/`, và `npx gitnexus impact` báo "No indexed repositories found".
- Mỗi commit sẽ thử `node .gitnexus/run.cjs impact <symbol> --direction upstream --repo .`. Nếu vẫn chưa có index thì dùng `lsp references` cộng grep, và ghi rõ trong báo cáo bàn giao là đã thay thế.
- Không coi kết quả rỗng là an toàn.

### 2.4 Quy ước hợp đồng (Audit §6.3)

- Rẽ nhánh theo HTTP status và `error.code`, không theo `message`.
- Chỉ gửi `Idempotency-Key` cho các lệnh mà OpenAPI yêu cầu.
- Gặp `409 VERSION_CONFLICT` thì tải lại dữ liệu và báo cho người dùng.
- Service thật lỗi thì hiện lỗi, không lặng lẽ quay về MSW.
- Integration có envelope riêng; AI trả JSON trực tiếp.

## 3. Tổng quan

| Phase | Lane Audit | Nội dung | Số commit |
| --- | --- | --- | --- |
| — | — | C0: tài liệu kế hoạch | 1 |
| 1 | A | CSRF/đăng xuất, an toàn mock/real, liên kết GitHub trên Issue | 7 |
| 2 | B | MyGroup, My Work, Teacher summary/search/oversight, Admin MVP | 13 |
| 3 | C | Tách vai trò Student/Teacher, cache, nhập XLSX, thông báo kích hoạt | 5 |
| 4 | Đợt 2/4 BE | Thành lập nhóm, đề tài, vòng đời lớp | 12 |
| 5 | D | GitHub/Integration, Code/Settings/Comment dự án, AI apply, a11y, hiệu năng, lint/E2E, docs | 17 + số lỗi a11y tìm được ở C5.13 |

```mermaid
flowchart LR
  S[C0: nhánh + kế hoạch] --> P1[Phase 1 — Lane A]
  P1 --> P2[Phase 2 — Lane B]
  P2 --> P3[Phase 3 — Lane C]
  P2 --> P4[Phase 4 — Formation]
  P1 --> P5[Phase 5 — Lane D]
  P3 --> P5
  C21[C2.1 my-group] --> C31[C3.1 tách lớp học/dạy]
  C22[C2.2 My Work /me/] --> C33[C3.3 làm mới My Work]
  C16[C1.6 GitHub links] --> C56[C5.6 xác nhận link]
  C14[C1.4 cờ integrations] --> C52[C5.2 tài khoản GitHub]
```

Phase 3 chạy sau Phase 2 vì C3.1 dùng hàm `getMyGroup` của C2.1, và C3.3 cần query key mới của C2.2.

---

## 4. Chi tiết từng phase

### Phase 1 — Lane A: sửa đúng ngay (PR-04, PR-06, BUG-01)

**Mục tiêu:**
- Phiên đăng nhập dùng đúng endpoint.
- Không có đường nào để dữ liệu giả ghi vào service thật.
- Issue Panel hiện liên kết GitHub thật.

**Acceptance của cả phase:** E2E US-01 chuyển từ XFAIL sang PASS (Audit §4.1). Cần stack Docker để chạy, xem lưu ý ở C1.6.

#### C1.1 — W1: xin CSRF qua `GET /api/auth/csrf`

- **Hiện trạng:**
  - `apps/web/src/lib/api/csrf.ts:3` có `WARMUP_PATH = "/api/auth/docs/"`.
  - BE có view `GET /api/auth/csrf` (`apps/core-service/apps/authentication/views/auth.py:54`). View trả `{csrf_token}`, set cookie và `Cache-Control: no-store`.
  - Mock `apps/web/src/mocks/handlers/auth.ts:179-183` dùng route `/api/auth/docs/`.
- **Việc phải làm:**
  1. Đổi warmup sang `/api/auth/csrf`. Giữ cách đọc cookie `csrftoken` như cũ.
  2. Đổi handler MSW sang `/api/auth/csrf`. Set cookie bằng `document.cookie`, giống `setRefreshCookie` ở `auth.ts:32`, vì `Set-Cookie` không có tác dụng trong MSW.
  3. Cập nhật `docs/web/api-integration.md` (các dòng nói về warmup).
- **Test:** sửa `csrf.test.ts:26-33`. Thêm case cookie lạnh, rồi lệnh ghi đầu tiên vẫn có header `X-CSRFToken`.
- **Acceptance:** không còn request nào tới `/api/auth/docs/`.
- **Commit:** `fix(web): xin CSRF qua GET /api/auth/csrf`

#### C1.2 — W2: đăng xuất bằng một lệnh `POST /api/auth/logout`

- **Hiện trạng:**
  - `apps/web/src/features/auth/AuthProvider.tsx:210-228` đọc `listSessions` rồi gọi `revokeSession`.
  - BE yêu cầu Bearer, và thêm CSRF khi có cookie `refresh_token` (`authentication/views/devices.py:33-59`).
  - Phiên đã bị thu hồi thì BE trả `401 TOKEN_REVOKED` (`session_service.py:31-46`).
- **Việc phải làm:**
  1. Thêm `logout(client, csrfToken)` vào `lib/api/identity/endpoints.ts`: gửi body `{}` kèm header `X-CSRFToken`.
  2. Trong `AuthProvider`:
     - Access token hết hạn thì làm mới đúng một lần rồi gọi lại.
     - Coi là "đã thu hồi" khi nhận `200`, hoặc `401` có code `TOKEN_REVOKED`.
     - Mọi trường hợp đều chạy `clearAllDrafts()` và `clearSession("signed-out")`.
  3. Thêm handler MSW `POST /api/auth/logout`. Không còn phiên thì trả `401 TOKEN_REVOKED`.
  4. Giữ `listSessions` và `revokeSession` vì `IdentitySecurityPage` vẫn dùng.
  5. Cập nhật `docs/web/api-integration.md`, gồm cả mục B2.
- **Test:**
  - Sửa khối logout trong `AuthProvider.test.tsx` (dòng 82-166 và 340) và `useSignOut.test.tsx`.
  - Các case cần có: hết hạn → làm mới → thành công; `TOKEN_REVOKED`; `403` CSRF; lỗi mạng (phải dọn local).
- **Acceptance:** đăng xuất chỉ gửi một request (hai request nếu phải làm mới token). Phiên local luôn được dọn.
- **Commit:** `fix(web): đăng xuất bằng một lệnh POST /api/auth/logout`

#### C1.3 — W7: chặn nút AI khi AI và Work khác chế độ

- **Hiện trạng:**
  - `ProjectBacklogRoute.tsx:687,708-711` gate bằng `real && realCanWrite && isLeader`.
  - `IssuePanelHost.tsx:105-112` gate bằng `real && canEditRealIssue`.
  - Không chỗ nào kiểm `isRealService("ai")`.
- **Việc phải làm:**
  1. Thêm một hàm duy nhất trong `lib/config/services.ts`: chỉ cho dùng AI khi `isRealService("ai") === isRealService("work")`.
  2. Dùng hàm đó ở cả hai nơi gate. Đây là quyết định "forbid" đã chốt.
  3. Cập nhật `docs/web/api-integration.md` (mục AI).
- **Test:** `RealAi.test.tsx` thêm case Work thật + AI mock → không có nút AI ở Backlog và Issue Panel.
- **Commit:** `fix(web): ẩn nút AI khi AI chạy khác chế độ với Work`

#### C1.4 — PR-06: khai báo `integrations` và kiểm tra tổ hợp cờ

- **Hiện trạng:**
  - `lib/config/services.ts:1-3` chưa có `integrations`.
  - `parseRealServices` chỉ kiểm tên hợp lệ, không kiểm tổ hợp.
  - `apps/web/.env.example` ghi danh sách service cũ (thiếu `notifications`).
- **Việc phải làm (Đề xuất):**
  1. Thêm `integrations` vào `RealService`.
  2. Thêm kiểm tra tổ hợp, sai thì báo lỗi ngay khi khởi động:
     - Bất kỳ service nào thật thì `auth` phải thật. Cần xác minh lại `personaBridge` trước khi chốt.
     - `ai` thật thì `work` phải thật.
  3. Cập nhật `apps/web/.env.example` và `docs/web/api-integration.md`.
- **Test:** `services.test.ts` thêm các tổ hợp hợp lệ và không hợp lệ.
- **Commit:** `feat(web): khai báo integrations và kiểm tra tổ hợp VITE_REAL_SERVICES`

#### C1.5 — PR-06: không nạp handler MSW của service đã chạy thật

- **Hiện trạng:**
  - `apps/web/src/mocks/handlers.ts:14-18` chỉ bỏ handler của `auth` và `ai`. Handler `myWork`, `studentFlow`, `teacherFlow` luôn được nạp.
  - Có route chỉ tồn tại trong demo, ví dụ:
    - `/api/work/projects/{id}/settings` (`lib/api/studentFlow.ts:88`)
    - `/api/work/api/v1/me/settings`
    - `/api/work/api/v1/me/github/disconnect`
- **Việc phải làm:**
  1. Kiểm kê từng handler theo service sở hữu.
  2. Khi một service bật thật, bỏ toàn bộ handler của service đó.
  3. Với mỗi màn đang gọi route chỉ có trong demo khi service thật:
     - Nếu đã có màn "chưa khả dụng" thì dùng lại.
     - Nếu chưa có thì ẩn lối vào.
     - Không gọi route không tồn tại.
  4. Giữ chính sách cho phép MSW ở production (`enableMocking.ts:4-10`, bản demo Vercel chủ ý). Có hiện nhãn "dữ liệu demo" hay không do chủ dự án quyết (§6).
- **Test:** test cho `createMockHandlers` theo từng tổ hợp cờ. Mỗi màn bị ảnh hưởng có một test.
- **Acceptance:** khi service thật lỗi, không có request nào được MSW trả lời thay.
- **Commit:** `fix(web): bỏ handler MSW của service đã bật API thật`

#### C1.6 — BUG-01: hiện liên kết GitHub trên Issue Panel

- **Hiện trạng:**
  - `toIssueDetail` gán cứng `gitLinks: []` (`lib/api/work/workspaceAdapters.ts:181-197`).
  - `TaskDto` chưa có `github_links`. `getTask` mặc định expand `state,epic,labels,assignees,subtasks,relations` (`features/projects/hooks/useRealIssueDetail.ts:21-40`).
  - Hợp đồng có `ExpandedTask.github_links` (`work-service.yaml:8723`) và `TaskGitHubLinkSummary` (`:11971`).
  - `IssuePanel.tsx:61-82,520-526` đã có chỗ hiển thị.
- **Việc phải làm:**
  1. Thêm `github_links` vào DTO và vào expand của `getTask`.
  2. Map `link_type` sang `kind` theo bảng:

     | `link_type` | `kind` |
     | --- | --- |
     | `BRANCH` | `branch` |
     | `COMMIT` | `commit` |
     | `PULL_REQUEST` | `pr` |

  3. Thêm `url` và `status` vào `IssueDetail.gitLinks` (`features/projects/types.ts:151-160`).
  4. Label phải chứa phần cuối của URL (ví dụ `pull/42`), vì page object `tests/e2e/pages/issue_panel_page.py:30-35` tìm theo text này.
  5. Gỡ `xfail` ở `tests/e2e/test_user_stories_e2e.py:276-283`.
- **Test:**
  - Sửa `workspaceAdapters.test.ts:216`.
  - Thêm case cho từng loại link và link không có URL.
- **Acceptance:** E2E US-01 PASS. Cần stack Docker và seed `tests/e2e/seed_e2e_fixtures.py:281-296`. Nếu máy không chạy được stack thì ghi "Chưa xác minh" và để CI chạy.
- **Việc thuộc C5.6, không làm ở đây:** phân biệt link `PENDING` với `CONFIRMED` và các thao tác xác nhận.
- **Commit:** `fix(web): hiển thị liên kết GitHub của task trên Issue Panel`

#### C1.7 — W5: ẩn bộ lọc "Có Pull Request" khi dữ liệu thật chưa có

- **Hiện trạng:**
  - `toIssue` gán `hasPullRequest: false` (`workspaceAdapters.ts:86`). Ở chế độ Work thật, bật chip `pr` sẽ lọc mất toàn bộ issue.
  - Chip được hiện ở `ProjectBoardRoute.tsx:51` và `ProjectBacklogRoute.tsx:414`.
- **Việc phải làm:**
  1. Work thật thì bỏ `pr` khỏi `BOARD_FLAGS` và `BACKLOG_FLAGS`.
  2. Bật lại trên Board ở C5.14, khi Board dùng `/kanban/` có trường `has_pull_request` (`apps/core-service/apps/projects/queries/board.py:249`).
  3. Backlog cần BE bổ sung trường (§5, BE-06).
- **Test:** test hiển thị chip theo chế độ.
- **Commit:** `fix(web): ẩn bộ lọc Pull Request khi Work thật chưa cấp dữ liệu`

---

### Phase 2 — Lane B: tích hợp API Core (PR-03, PR-07, PR-09, PR-13a/b)

**Mục tiêu:** thay các đường tạm (dò 50 nhóm, fan-out theo từng dự án, nhập UUID, màn placeholder) bằng API Core đã bàn giao.

#### C2.1 — PR-03 + AUD12-F02: đọc nhóm của tôi qua `/my-group/`

- **Hiện trạng:**
  - `loadMyGroup` dò tối đa `MAX_GROUPS_PROBED=50` nhóm và coi 404 là "không phải nhóm của tôi" (`lib/api/classroom/loaders.ts`).
  - Hợp đồng `GET /classes/{id}/my-group/` (`classroom-service.yaml:1029`) có các kết quả:

    | Kết quả | Ý nghĩa |
    | --- | --- |
    | `200 data:null` | Có ghi danh nhưng chưa có nhóm |
    | `200 MyGroup` | Có `my_role`, `leader_id`, `members` (`groups/queries/groups.py:79-110`) |
    | `403 ENROLLMENT_REQUIRED` | Không có ghi danh đang hoạt động |
    | `404` | Không đọc được lớp |

- **Việc phải làm:**
  1. Thêm `getMyGroup` và `MyGroupDto` vào `lib/api/classroom/endpoints.ts` và `dto.ts`.
  2. Viết lại `loadMyGroup`: chỉ gọi một request, rẽ nhánh theo bảng trên.
  3. Sửa `adapters.ts` (`membershipOf` dùng `my_role`).
  4. Xóa hằng `MAX_GROUPS_PROBED` và `PROBE_BATCH`.
  5. Cập nhật handler MSW classroom và `docs/web/student-flow.md`.
- **Test:**
  - Sửa test loaders.
  - Thêm case: tài khoản vừa Teacher vừa Student không nhận nhầm nhóm; `data:null`; `403`; `404`.
- **Acceptance:** mỗi lớp chỉ có một request nhóm.
- **Commit:** `feat(web): đọc nhóm của tôi qua GET /classes/{id}/my-group/`

#### C2.2 — PR-07: My Work dùng `/me/overview/` và `/me/tasks/`

- **Hiện trạng:**
  - `features/my-work/queries.ts:19` bắt Work và Classroom cùng thật.
  - `lib/api/work/myWork.ts:160-178` fan-out: `listProjects`, rồi với mỗi dự án gọi `listTasks`, `listSprints` và `getSprintProgress`.
  - Chú thích ở dòng 156-158 ghi "Work không có API việc của tôi", nay đã lỗi thời.
- **Việc phải làm:**
  1. Thêm `getMyOverview` và `listMyTasks` vào `lib/api/work/endpoints*`, cùng DTO `MyOverview`, `MyTask`.
  2. Map sang `MyWorkOverview` (`features/my-work/types.ts:137`):
     - `summary` lấy từ `task_counts`.
     - `sprints` lấy từ `projects[].active_sprint` và `progress`.
     - `tasks` lấy từ `/me/tasks/`.
  3. Bỏ điều kiện bắt Classroom phải thật. Danh sách môn vẫn lấy từ Classroom, thật hay MSW đều được.
  4. Hợp đồng không có số PR mở, nên ẩn chỉ số này ở chế độ thật thay vì hiện 0.
  5. Xóa đường fan-out cũ (`loadSlice`, `inBatches`) cùng test của nó.
  6. Cập nhật `docs/web/student-flow.md`.
- **Test:** test adapter và `MyWorkRoute` với Work thật + Classroom MSW.
- **Commit:** `feat(web): My Work dùng GET /me/overview/ và /me/tasks/`

#### C2.3 — PR-07: trạng thái trống và lời gọi hành động trên My Work

- **Việc phải làm:** mỗi trạng thái có thông điệp và nút dẫn tới đúng màn:

  | Trạng thái | Nút dẫn tới |
  | --- | --- |
  | Chưa có lớp | Tham gia lớp |
  | Có lớp, chưa có nhóm | Tạo hoặc gia nhập nhóm |
  | Có nhóm, chưa có dự án | Nhóm đang chờ dự án |
  | Không có task | (chỉ thông điệp) |

  Dùng lại các component trạng thái trống sẵn có.
- **Test:** một case cho mỗi trạng thái.
- **Commit:** `feat(web): lời gọi hành động cho trạng thái trống của My Work`

#### C2.4 — PR-09/PR-16 (nửa Teacher của PR-01): danh sách lớp dùng `/teacher/classes/summary/`

- **Hiện trạng:** `teacherLoaders.ts:62-81` gọi `listClasses`. API này trả cả lớp đang học lẫn lớp đang dạy, rồi mỗi lớp lại gọi 2 request đếm.
- **Việc phải làm:**
  1. Thêm `listTeacherClassSummaries` và `ClassSummaryDto`. Shape theo `classroom-service.yaml:5314-5377`.
  2. Map sang `TeacherCourseSummary`. `studentsWithoutTeam` và `teamsWithoutProject` nay đã có số thật.
  3. Xóa `countActiveEnrollments` và `countActiveGroups` nếu không còn nơi gọi.
- **Test:** danh sách chỉ gồm lớp đang dạy khi tài khoản có cả hai vai trò. Chỉ một request.
- **Commit:** `feat(web): danh sách lớp giảng viên dùng GET /teacher/classes/summary/`

#### C2.5 — PR-09: tìm giảng viên theo tên hoặc email khi phân công

- **Hiện trạng:** `ClassTeachersCard.tsx:17-33,97` bắt nhập UUID.
- **Việc phải làm:**
  1. Thêm `searchUsers(q, role, limit)` gọi `GET /api/auth/users/search`.
  2. Đổi ô nhập thành autocomplete: tối thiểu 2 ký tự, debounce, lọc `role=TEACHER`.
  3. Xử lý `403` và `429` bằng thông điệp tiếng Việt.
- **Test:** tìm, chọn, phân công; các lỗi `403` và `429`.
- **Commit:** `feat(web): tìm giảng viên theo tên hoặc email khi phân công`

#### C2.6 — PR-09: khóa thao tác theo trạng thái lớp CLOSED/ARCHIVED

- **Việc phải làm:**
  1. Form và nút sửa lớp, phân công, thêm sinh viên bị vô hiệu kèm lý do khi lớp không còn `OPEN`.
  2. Xử lý `409 CLASS_NOT_OPEN` khi trạng thái phía server khác với dữ liệu đang hiển thị.
- **Test:** từng nút theo từng trạng thái; case `409`.
- **Commit:** `feat(web): khóa thao tác lớp khi lớp đã đóng hoặc lưu trữ`

#### C2.7 — PR-09: gỡ đồng giảng viên và chuyển giảng viên chính

- **Hiện trạng:** `TeacherInput` có `role: PRIMARY|CO_TEACHER` và `status: ACTIVE|LEFT` (`classroom-service.yaml:7628-7663`). FE mới chỉ gửi `CO_TEACHER/ACTIVE`.
- **Việc phải làm:**
  1. Gỡ = gửi `status: LEFT`.
  2. Chuyển giảng viên chính = gửi `role: PRIMARY`.
  3. **Trước khi code:** đọc service BE để xác minh khi chuyển PRIMARY thì người cũ có tự hạ vai trò không. Trạng thái hiện tại: Chưa xác minh. Nếu hành vi không rõ thì chỉ làm phần gỡ và ghi yêu cầu BE.
- **Commit:** `feat(web): gỡ đồng giảng viên và chuyển giảng viên chính`

#### C2.8 — PR-13a: giám sát tiến độ dùng `/teacher/oversight/projects/`

- **Hiện trạng:**
  - `TeacherCourseOversightRoute.tsx:304` hiện `WorkDataUnavailable` khi chạy thật.
  - `useTeacherOversight` luôn gọi demo.
- **Việc phải làm:**
  1. Thêm endpoint với tham số `class_id` và `inactive_days`.
  2. Map `summary`, `projects[]` và `signals[]` (có `severity`) sang view hiện có.
  3. Thêm trạng thái lỗi riêng cho `503 CLASSROOM_UNAVAILABLE`.
  4. Cập nhật `docs/web/teacher-flow.md`.
- **Test:** dữ liệu có tín hiệu; dữ liệu rỗng; `403`; `503`.
- **Commit:** `feat(web): giám sát tiến độ dùng GET /teacher/oversight/projects/`

#### C2.9 → C2.13 — PR-13b: Admin MVP

- **Hiện trạng:**
  - Không có route `/admin`.
  - `features/auth/utils.ts:31-32` đưa tài khoản chỉ có `SYSTEM_ADMIN` về `/settings/profile`.
- **Hợp đồng:** `identity-service.yaml`:
  - `GET/POST /admin/users` (dòng 370 và 622)
  - `/admin/users/{id}` với `roles`, `sessions`, `status`, `unlock-login`
  - `GET /admin/audit-logs` (dòng 237)
- **Danh sách commit:**

| Mã | Commit | Nội dung |
| --- | --- | --- |
| C2.9 | `feat(web): khu quản trị và danh sách người dùng` | `RequireSystemAdmin`, route `/admin/users`, mục điều hướng; trang mặc định của Admin chuyển sang `/admin/users`; lọc `search/role/status/deleted`; phân trang `page/limit` |
| C2.10 | `feat(web): đổi trạng thái, vai trò và mở khóa đăng nhập của người dùng` | Trang chi tiết; `PATCH status`; `POST/DELETE roles`; `unlock-login` |
| C2.11 | `feat(web): quản trị viên xem và thu hồi phiên của người dùng` | `GET sessions?include_revoked`; thu hồi một phiên; thu hồi tất cả |
| C2.12 | `feat(web): quản trị viên tạo và xóa mềm người dùng` | `POST /admin/users`; `DELETE /admin/users/{id}` có xác nhận |
| C2.13 | `feat(web): nhật ký kiểm toán trong khu quản trị` | `GET /admin/audit-logs` lọc theo `action/actor/target/thời gian` |

- **Test mỗi commit:**
  - Có negative test: Student và Teacher vào `/admin/*` thì nhận Forbidden.
  - Có test lỗi `403` từ BE.
- **Docs:** viết mục Admin trong `docs/web/README.md` ở C2.9, các commit sau bổ sung vào cùng mục.

---

### Phase 3 — Lane C: vai trò, cache, nhập sinh viên (PR-01/02, PR-05, PR-08, phần FE của PR-00)

#### C3.1 — PR-02 (nửa Student của PR-01): tách lớp đang học khỏi lớp đang dạy

- **Hiện trạng:**
  - `loadCourseEnrollments` dùng `listClasses`, API trả cả lớp học lẫn lớp dạy.
  - Hậu quả: Teacher có thêm vai trò Student thấy lớp đang dạy trong `/courses` và trong My Work.
- **Việc phải làm:**
  1. Dùng kết quả `getMyGroup` từ C2.1: lớp nào trả `403 ENROLLMENT_REQUIRED` thì bỏ khỏi danh sách của Student.
  2. Ghi chú trong code rằng cách này tốn N request và sẽ thay bằng bộ lọc BE khi có (BE-01).
- **Test:** tài khoản có cả hai vai trò, một lớp học và một lớp dạy: `/courses` chỉ hiện lớp học.
- **Commit:** `fix(web): chỉ hiện lớp đang học trong khu sinh viên`

#### C3.2 — PR-02: chặn khu vực sinh viên với tài khoản không có vai trò Student

- **Hiện trạng:** `app/router/router.tsx` chỉ có `RequireTeacherSpace`.
- **Việc phải làm:**
  1. Thêm `RequireStudentSpace` (dùng `isStudentAccount`) bọc `/courses` và `/courses/:courseId/team`.
  2. Không chặn `/my-work` và `/projects`, vì Teacher vẫn mở dự án để giám sát.
- **Test:** Teacher-only và Admin-only vào `/courses` thì nhận Forbidden; tài khoản có cả hai vai trò vào được.
- **Commit:** `feat(web): chặn khu sinh viên với tài khoản không phải sinh viên`

#### C3.3 — PR-05: làm mới My Work sau thao tác Work hoặc Classroom

- **Hiện trạng:** `myWorkKeys = ["my-work", ...]` không bị mutation thật nào invalidate. Chỉ hook demo `studentFlowHooks.ts:78,346` làm việc này.
- **Việc phải làm:**
  1. Ở `useRefetchingMutation` (`workWriteHooks.ts`), `workSprintHooks` và các hook mutation của `classroomHooks`/`teacherClassHooks`: invalidate thêm `myWorkKeys.all`.
  2. Query key của My Work có `user.id` để không lẫn dữ liệu giữa hai tài khoản.
- **Test:** tạo task hoặc đổi nhóm, rồi mở My Work: dữ liệu mới. Đổi tài khoản không thấy cache của tài khoản trước.
- **Commit:** `fix(web): làm mới My Work sau khi sửa task hoặc nhóm`

#### C3.4 — PR-08: đọc file XLSX khi nhập sinh viên

- **Hiện trạng:**
  - `TeacherStudentImportRoute.tsx:257` có `accept=".csv,text/csv,.xlsx"`.
  - File được đọc bằng `readAsText`, nên XLSX ra dữ liệu rác.
- **Việc phải làm:**
  1. Thêm thư viện SheetJS bản `0.20.x` từ `cdn.sheetjs.com`. Bản `xlsx@0.18.5` trên npm có lỗ hổng đã công bố (CVE-2023-30533, CVE-2024-22363). Phải xác nhận lại phiên bản lúc cài.
  2. Nạp thư viện bằng `import()` động để không làm nặng bundle chính.
  3. Đọc sheet đầu tiên thành hàng, rồi dùng chung bước kiểm cột và giới hạn của `csvImport.ts` (1 MB, 2000 dòng).
  4. File hỏng hoặc có mật khẩu thì báo lỗi tiếng Việt.
- **Test:** file XLSX mẫu tạo ngay trong test bằng thư viện; file hỏng; vượt giới hạn dòng.
- **Check thêm:** `pnpm build`, để xem chunk tách riêng và lockfile hợp lệ.
- **Commit:** `feat(web): đọc file XLSX khi nhập danh sách sinh viên`

#### C3.5 — PR-08 / phần FE của PR-00: thông báo kích hoạt theo kết quả nhập

- **Hiện trạng:**
  - Copy ở `TeacherStudentImportRoute.tsx:33-34,232` luôn nói tài khoản "chờ kích hoạt qua email".
  - Thực tế BE mặc định `IDENTITY_REQUIRE_EMAIL_ACTIVATION=false` (`config/settings/base.py:469`): tài khoản được tạo ACTIVE.
  - Mỗi dòng kết quả có `account_status` (`ACTIVE|PENDING_ACTIVATION`) và `account_result` (`apps/core-service/apps/courses/services/enrollments.py:169-185`).
- **Việc phải làm:**
  1. Bỏ copy cố định.
  2. Tóm tắt theo kết quả từng dòng: bao nhiêu tài khoản tạo mới chờ kích hoạt, bao nhiêu tạo mới đã hoạt động, bao nhiêu đã có sẵn.
  3. Không nhắc tới mật khẩu.
- **Test:** cả ba loại kết quả.
- **Commit:** `fix(web): thông báo tài khoản theo kết quả nhập sinh viên`

**Phần BE của PR-00:** chính sách mặc định và SMTP thuộc yêu cầu BE-04.

---

### Phase 4 — Thành lập nhóm và vòng đời lớp (Đợt 2/4, Audit §5.2)

**Mục tiêu:** thay các nút `DisabledAction` trong `CourseTeamRoute.tsx` (nút "Xin gia nhập" và nút hủy yêu cầu) và bổ sung lệnh vòng đời cho Teacher.

**Hợp đồng chung:**
- Tất cả nằm trong `classroom-service.yaml`.
- Lệnh `POST` nào hợp đồng yêu cầu `Idempotency-Key` thì gửi.
- Các mã lỗi `409 VERSION_CONFLICT`, `409 CLASS_NOT_OPEN`, `409 SOLE_LEADER_DISSOLVE_REQUIRED` xử lý ngay trong commit có lệnh tương ứng.

| Mã | Vấn đề | Endpoint | Commit |
| --- | --- | --- | --- |
| C4.1 | Nhóm đang tuyển | `GET /classes/{id}/open-groups/` (`search`, `skill`) | `feat(web): danh sách nhóm đang tuyển thành viên` |
| C4.2 | Sinh viên chưa có nhóm | `GET /classes/{id}/unassigned-students/` | `feat(web): danh sách sinh viên chưa có nhóm` |
| C4.3 | Gửi/hủy yêu cầu gia nhập; trạng thái "đang chờ" lấy từ `my-join-requests?status=PENDING` | `POST /groups/{id}/join-requests/`, `.../{rid}/cancel/`, `GET /classes/{id}/my-join-requests/` | `feat(web): gửi và hủy yêu cầu gia nhập nhóm` |
| C4.4 | Trưởng nhóm duyệt/từ chối | `GET /groups/{id}/join-requests/`, `.../approve/`, `.../reject/` (`review_note`) | `feat(web): trưởng nhóm duyệt yêu cầu gia nhập` |
| C4.5 | Cấu hình tuyển thành viên | `PATCH /groups/{id}/` (`is_recruiting`, `recruitment_note`, `needed_skills`) | `feat(web): trưởng nhóm cấu hình tuyển thành viên` |
| C4.6 | Kỹ năng và trách nhiệm của thành viên | `PATCH /groups/{id}/members/me/` | `feat(web): thành viên cập nhật kỹ năng và trách nhiệm` |
| C4.7 | Soạn/nộp đề tài; chưa có đề tài thì API trả `data:null`, không phải 404 | `GET/PUT /groups/{id}/topic/`, `.../submit/` | `feat(web): soạn và nộp đề tài nhóm` |
| C4.8 | Giảng viên duyệt đề tài | `POST /groups/{id}/topic/review/` (`decision`, `feedback`, `version`) | `feat(web): giảng viên duyệt đề tài nhóm` |
| C4.9 | Khóa chia nhóm: gặp `409 GROUPING_PRECONDITIONS_UNMET` thì hỏi xác nhận rồi gửi `force:true` | `POST /classes/{id}/lock-grouping/` | `feat(web): xác nhận khóa chia nhóm khi chưa đủ điều kiện` |
| C4.10 | Mở lại chia nhóm, bắt buộc nhập lý do | `POST /classes/{id}/unlock-grouping/` | `feat(web): mở lại chia nhóm kèm lý do` |
| C4.11 | Kích hoạt lại ghi danh | `POST /classes/{id}/enrollments/{eid}/reactivate/` | `feat(web): kích hoạt lại ghi danh của sinh viên` |
| C4.12 | Lưu trữ nhóm, `reason` bắt buộc | `PATCH /groups/{id}/` với `status=ARCHIVED` | `feat(web): lưu trữ nhóm kèm lý do` |

- **Ghi chú riêng:**
  - Ở C4.9, `lockGrouping` hiện không gửi `force` (`lib/api/classroom/endpoints.ts`).
  - Ở C4.4, cần thêm test bảo đảm nhóm đã đủ `group_max_size` thì không duyệt được.
- **Test mỗi commit:**
  - Luồng thành công.
  - Mỗi mã lỗi đã nêu cho lệnh đó.
  - Kiểm quyền: Member không thấy nút duyệt; Student không thấy nút duyệt đề tài.
- **Docs:** cập nhật `docs/web/student-flow.md` hoặc `teacher-flow.md` trong cùng commit.

---

### Phase 5 — Lane D: tính năng phụ thuộc provider và hoàn thiện

Các commit đánh dấu **[gated]** làm đủ code và test với mock theo hợp đồng, và chỉ bật khi `VITE_REAL_SERVICES` có service tương ứng.

#### PR-11/12: GitHub và Integration

| Mã | Vấn đề | Việc phải làm | Commit |
| --- | --- | --- | --- |
| C5.1 | W4 | Bỏ nút đăng nhập GitHub (`LoginForm.tsx:97-111`) theo ADR-004; giữ Google SSO gated | `fix(web): bỏ nút đăng nhập bằng GitHub` |
| C5.2 | W3, PR-11 | Client Integration `GET/DELETE /api/integrations/api/v1/github/account` (envelope riêng; trạng thái `UNLINKED/LINKED/REVOKED` và `authorization_status`); thay `useAccountSettings`/`useDisconnectGitHub` (`SettingsIntegrationsPage.tsx:146-147`) khi `integrations` thật; xử lý lỗi provider không khả dụng | `feat(web): đọc và ngắt kết nối tài khoản GitHub qua Integration` |
| C5.3 | PR-12 [gated] | `authorizations/start` → chuyển sang GitHub → route callback trên web → `authorizations/complete` (`code`, `state`) | `feat(web): liên kết tài khoản GitHub qua OAuth` |
| C5.4 | PR-12 [gated] | `installations/start/complete`, danh sách installation và repository; gắn repo cho dự án bằng `POST /projects/{id}/github/repository/` (`expected_connection_generation`) | `feat(web): chọn repository GitHub cho dự án` |
| C5.5 | PR-13c [gated] | Tab Code dùng `GET /projects/{id}/github/activity/`, thay `WorkModuleNotIntegrated` (`ProjectCodeRoute.tsx:903`); hiển thị đủ 6 trạng thái `DISCONNECTED/PENDING/CONNECTED/PARTIAL/STALE/REAUTH_REQUIRED` | `feat(web): tab Code dùng hoạt động GitHub của dự án` |
| C5.6 | BUG-01 phần 2 [gated] | Issue Panel phân biệt link `PENDING` với `CONFIRMED`; xác nhận bằng `POST .../confirm/`, gỡ bằng `DELETE`, theo quyền | `feat(web): xác nhận và gỡ liên kết GitHub của task` |

#### PR-13c: Project Settings và Comment

| Mã | Vấn đề | Việc phải làm | Commit |
| --- | --- | --- | --- |
| C5.7 | W8 | Work thật vẫn bắt quyền Leader ở route guard, dùng `shell.myRole`; hiện `RequireProjectManagePermission.tsx:16` cho qua hết | `fix(web): chỉ trưởng nhóm vào được cài đặt dự án ở chế độ thật` |
| C5.8 | PR-13c | Project Settings thật với phần có hợp đồng Work (states, labels, thành viên), thay `ProjectSettingsRoute.tsx:324`. **Trước khi code:** chốt phạm vi theo `work-service.yaml`; phần không có hợp đồng (khóa AI của dự án) chuyển thành BE-08 | `feat(web): cài đặt dự án dùng API Work thật` |
| C5.9 | W6 | Khối "Phản hồi dự án" trong `/projects/:id/info`, dùng `useComments({projectId})` có sẵn trong `workCollabHooks.ts`, kèm quyền đăng | `feat(web): phản hồi dự án trên trang thông tin` |

#### PR-17: AI

| Mã | Vấn đề | Việc phải làm | Commit |
| --- | --- | --- | --- |
| C5.10 | PR-17 [gated] | Áp dụng đề xuất bằng `bulk-apply-ai` cho task và việc con, thay `applySequentially` (`lib/api/ai/applyProposal.ts`). **Điều kiện trước khi code:** phản hồi AI phải có `context_version`. Trạng thái hiện tại: Chưa xác minh. Nếu không có thì dừng commit này và gửi BE-07 | `feat(web): áp dụng đề xuất AI trong một lệnh` |
| C5.11 | PR-17 | Nút "Hủy" (`AiProposalDialog.tsx:215`, `AiRunStatus.tsx:20`) chỉ dừng chờ phía trình duyệt; sửa câu chữ cho đúng, không nói là đã hủy trên máy chủ | `fix(web): làm rõ nút dừng chờ AI` |

#### PR-10, PR-14, PR-16, PR-15, PR-18: chất lượng

| Mã | Vấn đề | Việc phải làm | Commit |
| --- | --- | --- | --- |
| C5.12 | PR-10 | Mục trong `NotificationsPage.tsx:256-268` là `<article>`: click thì điều hướng, còn phím chỉ đánh dấu đã đọc, và mục đã đọc không nhận focus. Đổi thành phần tử tương tác chuẩn, click và bàn phím cùng hành vi | `fix(web): trang thông báo dùng được bằng bàn phím` |
| C5.13 | PR-14 | Đầu commit quét axe và các viewport 375/768/1440 px. Mỗi lỗi tìm được là một commit riêng, mã C5.13a, b, …; danh sách chốt sau khi quét, kèm bằng chứng. Ứng viên đã biết: tiêu đề trang theo route, trả focus khi đóng dialog, kích thước vùng chạm | `fix(web): <lỗi a11y cụ thể>` |
| C5.14 | PR-16 | Board dùng `GET /projects/{id}/kanban/`, thay `loadWorkspace` cho Board (`workHooks.ts:79`); bật lại chip `pr` trên Board theo `has_pull_request`; ghi rõ `include_subtasks=false` | `perf(web): Board dùng GET /projects/{id}/kanban/` |
| C5.15 | PR-15 | Thêm ESLint thật (`typescript-eslint`, `react-hooks`); `lint` không còn là `tsc --noEmit` (`package.json`); sửa vi phạm, số lượng chưa biết nên có thể tách theo nhóm luật | `chore(web): thêm ESLint cho apps/web` |
| C5.16 | PR-15 | E2E thêm luồng Student/Teacher/Admin và trường hợp tắt mock (Audit §6.2 mục 8) | `test(e2e): luồng sinh viên, giảng viên và quản trị` |
| C5.17 | PR-18, W9 | Dọn copy và JSDoc kiểu demo; đồng bộ `docs/web/README.md`, `api-integration.md` và bảng cờ. Chỉ sửa trong `docs/web` và `apps/web`; các tài liệu `docs/system` còn nhắc service cũ thuộc phần BE, không sửa | `docs(web): đồng bộ tài liệu với trạng thái tích hợp` |

---

## 5. Yêu cầu gửi team Backend

| Mã | Yêu cầu | Bằng chứng | Ảnh hưởng FE |
| --- | --- | --- | --- |
| BE-01 | Thêm bộ lọc "lớp tôi đang học" cho `GET /classes/`. `ClassSectionFilter` chưa có | `courses/permissions.py:61-69` dùng union | C3.1 phải tốn N request |
| BE-02 | Xác nhận `visible_courses()` trả mọi Course cho TEACHER là có chủ ý | `courses/permissions.py:50-53` | Dropdown môn của Teacher |
| BE-03 | Sau C1.1, bỏ ràng buộc "docs phải set cookie CSRF" | `config/urls.py:30` | Không |
| BE-04 | Chốt chính sách mặc định `IDENTITY_REQUIRE_EMAIL_ACTIVATION` và nghiệm thu SMTP (PR-00) | `provisioning.py:97-122`, `base.py:469` | C3.5 đã tự thích ứng |
| BE-05 | Avatar: route có trong Core nhưng `identity-service.yaml` không có presign/confirm/delete | Kết quả quét hợp đồng | Chưa làm upload avatar |
| BE-06 | Thêm `has_pull_request` vào danh sách task (Backlog), hiện chỉ Kanban có | `projects/queries/board.py:249` | Chip `pr` của Backlog (C1.7) |
| BE-07 | Phản hồi AI phải có `context_version` để gọi `bulk-apply-ai` | `applyProposal.ts` | C5.10 |
| BE-08 | Hợp đồng thật cho phần Project Settings đang chỉ có trong demo, ví dụ khóa AI | `lib/api/studentFlow.ts:88` | C5.8 |
| BE-09 | Nếu việc chuyển giảng viên PRIMARY không tự hạ vai trò người cũ thì cần hợp đồng rõ | `TeacherInput` | C2.7 |
| BE-10 | `MyOverview` chưa có số PR mở | `work-service.yaml` `MyOverview` | C2.2 ẩn chỉ số này |

## 6. Rủi ro và điểm cần chủ dự án quyết

1. **Nhãn "dữ liệu demo" khi MSW chạy ở production** (C1.5): có thêm hay không. Mặc định là không thêm, vì bản Vercel là demo chủ ý.
2. **Quy tắc tổ hợp cờ** ở C1.4 có thể làm hỏng cấu hình `.env` hiện có của thành viên khác. Commit phải ghi rõ trong mô tả.
3. **C3.1 tốn N request** cho đến khi có BE-01. Với khoảng 10 lớp thì chấp nhận được. Trước đây là tối đa 50 lần dò nhóm cho mỗi lớp.
4. **Thư viện XLSX** cài từ tarball CDN. Phải ghim phiên bản và kiểm `pnpm install --frozen-lockfile` trên CI.
5. **E2E (C1.6, C5.16)** cần stack Docker. Nếu không chạy được trên máy thì báo "Chưa xác minh", không ghi là PASS.
6. **Các commit [gated]** chỉ được kiểm bằng mock theo hợp đồng. Provider live (GitHub App, AI) chưa nghiệm thu (Audit §7).
7. **Audit chưa được commit.** Nếu muốn tài liệu kế hoạch link tới Audit thì phải đưa Audit vào C0.
