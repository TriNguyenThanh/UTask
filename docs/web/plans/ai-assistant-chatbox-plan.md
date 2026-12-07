# Kế hoạch xây dựng AI Chatbox (frontend-only)

**Trạng thái tài liệu: Đang triển khai (bản thực thi).** Từng đợt được ghi ở cuối mục 9 khi xong.
Phần chưa có dòng `Đã triển khai` ở mục 9 vẫn là `Thiết kế mục tiêu`. Mục 2 là **bằng chứng đã
đọc** tại worktree (nhánh `feat/frontend-improvement`), ghi kèm đường dẫn và số dòng.

Nơi đặt: `docs/web/plans/ai-assistant-chatbox-plan.md` (tài liệu này), có mục trong
`docs/web/README.md`.

Nguồn tham chiếu: bản nháp "UTask AI Assistant — Frontend-Only Implementation Plan" do người
dùng cung cấp. Bản kế hoạch này giữ phần khả thi, **cắt bỏ hoặc đổi** những phần không khớp mã
hiện tại (mục 1.2).

## 1. Phạm vi

### 1.1. Mục tiêu

Một trợ lý hội thoại trong ứng dụng, chạy hoàn toàn ở frontend với bộ trả lời giả lập, có hai
chế độ hiển thị (gắn cạnh phải / bong bóng), giữ nguyên hội thoại khi chuyển trang, và **điều
hướng thông minh**: hiểu một số câu tiếng Việt theo luật, đối chiếu với danh mục đích đến
(registry), kiểm quyền ở frontend, rồi mở đúng màn hình — và khi đủ dữ liệu thì mở đúng tab,
đúng khu vực hoặc đúng công việc.

Giới hạn bắt buộc (giữ nguyên bản nháp): chỉ sửa `apps/web/**` và `docs/web/**`; không sửa
backend, AI Service, `contracts/`, Docker, `.env`; không gọi LLM thật; không thêm endpoint;
không phá AI Dialog hiện có; không tự commit.

### 1.2. Khác biệt so với bản nháp, kèm lý do

| Mục trong bản nháp | Quyết định | Lý do (bằng chứng) |
|---|---|---|
| Sidebar AI kéo giãn được chiều rộng | **Bỏ**. Chiều rộng cố định `25rem`, dưới `1536px` chuyển sang lớp phủ | Repo không có primitive resize; thêm kéo giãn là thêm state + bẫy trợ năng mà không phục vụ mục tiêu điều hướng |
| `Proposal Preview Card` trong khung chat | **Bỏ** | Đề xuất AI đã có mặt riêng: `features/projects/components/ai/AiProposalDialog.tsx`, `AiProposalList.tsx`, `AiBacklogDialog.tsx`, `AiDecomposeDialog.tsx`, `AiRiskDialog.tsx`. Dựng thêm một mặt thứ hai bằng dữ liệu giả sẽ trùng chức năng và dễ bị hiểu là AI thật |
| Đổi tên hội thoại | **Bỏ** | Hội thoại chỉ nằm trong bộ nhớ phiên (mục 4.4); đổi tên một thứ không được lưu là chức năng rỗng |
| Render Markdown / khối mã trong tin nhắn | **Bỏ** | Repo không có thư viện Markdown; bộ trả lời là mock có cấu trúc nên không cần parse. Tin nhắn render văn bản thuần + danh sách có sẵn kiểu dữ liệu, tránh hoàn toàn rủi ro chèn HTML |
| "Browser E2E cho navigation" là điều kiện nghiệm thu | **Đổi** thành test route thật bằng Vitest + smoke trình duyệt thủ công | `apps/web/package.json` chỉ có `vitest`; không có Playwright/Cypress. `test/render.tsx:85` có `renderAppRoutes(route, session)` dựng **bảng route thật kèm guard**, đủ để kiểm điều hướng và quyền |
| Message type `clarification` tách riêng | **Gộp** vào `choice` (chọn một trong nhiều đối tượng) | Hai loại cùng một giao diện danh sách lựa chọn |
| `localStorage` lưu "lựa chọn chế độ hiển thị nếu phù hợp" | **Chốt**: chỉ lưu `mode`, không lưu `isOpen`, không lưu nội dung hội thoại | Cùng quy ước với `utask.sidebar.pinned` (`AuthenticatedLayout.tsx:36-53`). Không lưu nội dung thì không phải xử lý xóa dữ liệu khi đổi tài khoản |
| Danh sách destination trong bản nháp | **Mở rộng và sửa** theo bảng route thật (mục 5.2) | Bản nháp thiếu `/courses/:courseId/team`, các trang con của lớp, `/settings/integrations`, khu `/admin`; và `projectCode` có điều kiện cờ riêng |
| "Context lấy từ route params và hooks hiện có" | **Đổi** sang cơ chế trang tự đăng ký ngữ cảnh (mục 6) | Chat shell nằm **trên** `<Outlet />` nên không gọi được `useProjectWorkspaceContext` / `useRealProjectContext` (hai context này nằm dưới Outlet: `ProjectWorkspaceLayout.tsx:55-63`, `RealProjectLayout.tsx:24-28`) |
| Phase F0 Audit | **Đã xong**, kết quả chính là tài liệu này | Mục 2 |

### 1.3. Sửa sau rà soát (bản 2)

| Mức | Vấn đề | Đã xử lý ở |
|---|---|---|
| P0 | Chưa có thiết kế cho yêu cầu bất đồng bộ khi đổi hội thoại / dự án / tài khoản | 5.5 (phiếu `requestId` + `conversationId` + `userId` + ảnh chụp ngữ cảnh), 4.3 (`pending` theo hội thoại) |
| P0 | Sheet mobile giữ focus khi AI điều hướng | 7.3 bước 2 và 4 (đóng lớp chặn trước khi focus, hội thoại giữ nguyên; không giật focus khỏi modal đang mở) |
| P0 | Dọn state bằng `state: null` làm mất state khác của router | 7.3 bước 8 (chỉ bỏ khóa `aiNavigation`) |
| P1 | Thẻ điều hướng không kiểm lại quyền khi bấm | 5.6 (giải lại tại thời điểm bấm), 4.3 (tin nhắn lưu ý định, không lưu kết quả) |
| P1 | Store ngữ cảnh ở mức module dễ rò giữa route/tài khoản | 6 (chủ sở hữu `ownerId`, chốt theo `pathname` và `userId`, `reset()` khi đổi tài khoản) |
| P1 | Matcher chưa xử lý phủ định | 5.4 (kiểm phủ định chạy trước, "Đừng mở Kanban" không điều hướng) |
| P1 | Ngưỡng `1280px` là ước lượng | 3.1 (tính `n × 256 + (n−1) × 16 + 48` → 3 cột cần board 848px → ngưỡng `1536px`, bắt buộc đo lại ở F4) |
| P1 | Quyền focus theo khu vực mô tả chưa đủ | 7.2 (`project-archive` cần LEADER, `project-risk` cần cờ AI, demo không có trang `/info`) |
| Ghi chú 1 | Nút "Hoàn tác" tạo lịch sử song song với Back | Bỏ khỏi phạm vi (5.1, F4, tiêu chí 5) |
| Ghi chú 2 | Vai trò TEACHER không đồng nghĩa thấy mọi lớp | 5.2 (bảng fail closed cho danh sách đang tải / thiếu trường / quyền bị thu hồi) + test ở F3 |
| P0 (bản 3) | Watcher không thể đóng chat "trước khi điều hướng" vì chỉ chạy sau khi route đổi | 7.3 (`useAiNavigation.go()` đóng lớp chặn + chờ nhả focus trap rồi mới `navigate`), 7.4 (watcher chỉ chờ – cuộn – focus – highlight – dọn state) |
| P0 (bản 3) | Luật áp dụng kết quả chưa so `requestId` | 5.5 luật 3 (`pending[conversationId] === requestId`) + bảng phạm vi hủy (chuyển/tạo hội thoại **không** hủy phiếu) |
| P0 (bản 3) | Chưa chốt cách gọi query hook theo chế độ thật/demo mà không vi phạm quy tắc Hooks | 5.7 (component nguồn riêng cho mỗi chế độ, store trung gian, chỉ mount khi chat mở) |
| P1 (bản 3) | Phép tính 3 cột ở 1440px bỏ sót padding 48px | 3.1 (3 cột cần board 848px → cửa sổ ≥ 1488px → chọn `2xl` = 1536px, vẫn bắt buộc đo ở F4) |

|Mức (bản 4)|Vấn đề|Đã xử lý ở|
|---|---|---|
|P1|Dò `[data-radix-focus-guard]` để biết Sheet đã nhả focus không đáng tin: phần tử này Radix dùng chung cho mọi lớp phủ|7.3 bước 3 (`requestClose()` xong khi `onCloseAutoFocus` của chính Sheet chạy; 600ms chỉ là lưới an toàn)|
|P1|Sao chép toàn bộ router state sang trang đích mang theo metadata của trang nguồn|7.1, 7.3 bước 4 (`buildAiNavigationState`: chỉ `aiNavigation`; chỉ thêm `issueOpenedInApp` khi deep link `?issue=` trong cùng route)|
|P1|Chat đóng giữa lúc xử lý vẫn có thể tự điều hướng|5.5 luật 5 (chỉ tự điều hướng khi chat đang mở; nếu không thì ra thẻ hành động), 5.7 (kho danh sách giữ bản chụp cuối khi chat đóng), test ở F3|
|Ghi chú|Focus watcher vẫn cuộn/highlight phía sau hộp thoại đang mở|7.4 bước 3 (hoãn cả cuộn, highlight và focus; hết hạn thì bỏ cả ba và báo)|

## 2. Bằng chứng mã nguồn (đọc 2026-12-07)

| Sự việc | Bằng chứng |
|---|---|
| Bảng route thật, có `lazy()` cho mọi trang | `src/app/router/router.tsx` |
| Khung ứng dụng, vùng cuộn chính, grid sidebar trái | `src/app/layouts/AuthenticatedLayout.tsx`; vùng cuộn là `<div ref={mainRef} … lg:overflow-y-auto>`, `<main id="main-content">` nằm trong đó |
| Sidebar trái dùng `z-30`, drawer mobile dùng `Sheet` | `AuthenticatedLayout.tsx` (`aside … z-30`), `components/ui/sheet` |
| Guard khu giảng viên / sinh viên / quản trị / cài đặt dự án | `app/router/RequireTeacherSpace.tsx` (`RequireTeacherSpace`, `RequireStudentSpace`, `HomeRedirect`), `app/router/RequireSystemAdmin.tsx`, `features/projects/routes/RequireProjectManagePermission.tsx` |
| Vai trò tài khoản ở client | `features/auth/utils.ts`: `canUseTeacherSpace`, `isStudentAccount`, `defaultLandingPath` — chú thích rõ "capability check only… grants NO access to any class" |
| Vai trò trong dự án (Work thật) | `features/projects/components/RealProjectLayout.tsx:76-84,142` — tab `Cài đặt` chỉ hiện khi `myRole === "LEADER"`, tab `Mã nguồn` chỉ hiện khi `isRealService("integrations")` |
| Ngữ cảnh dự án (demo + thật) | `ProjectWorkspaceLayout.tsx:34-48` (`projectId`, `workspace`, `viewer`, `readOnly`, `activeModule`, `archived`, `assignees`) |
| Deep link công việc đã có | `features/projects/hooks/useIssueParam.ts` — `?issue=KEY`, `openIssue`, `closeIssue`, cờ state `issueOpenedInApp`; host panel `features/projects/components/IssuePanelHost.tsx` |
| Khu vực có thể focus trên trang Thông tin | `features/projects/routes/ProjectInfoRoute.tsx`: `<section>` + `<h2>` cho "Thông tin dự án" (435), "Lưu trữ/Mở lại dự án" (455), "Rủi ro dự án" (479), "Thành viên" (498), "Phản hồi dự án" (554) — **chưa có `id`**, phải thêm |
| Vùng cuộn riêng trên Board | `features/projects/routes/ProjectBoardRoute.tsx:94` — cột Kanban cuộn trong `div ref={listRef} … overflow-y-auto` |
| Chuẩn đường dẫn nội bộ an toàn | `lib/navigation/safeInternalPath.ts` — `isSafeInternalPath` |
| Cờ service thật | `lib/config/services.ts` — `isRealService`, `isAiAvailable` |
| Dữ liệu dự án để tra tên → id | `lib/query/studentFlowHooks.ts:84` `useProjects()`, `lib/query/workHooks.ts:44-70` `useWorkProjects()`, `useWorkProject(projectId)` |
| Token giao diện | `src/styles/globals.css`: `--control-height: 2.75rem` (đúng 44px), `--sidebar-width`, `--radius`; khối `@media (prefers-reduced-motion: reduce)` tắt transition/animation toàn cục (dòng 137) |
| Hạ tầng test | `test/render.tsx` (`renderApp`, `renderAppRoutes`, các session mẫu), MSW ở `src/mocks`, `src/test/*Handlers.ts` |
| Điều kiện render của khối Lưu trữ và khối Rủi ro | `ProjectInfoRoute.tsx:454` `{isLeader ? (…)}`; `ProjectInfoRoute.tsx:478` `{isAiAvailable() ? (…)}` |
| Kích thước cột Kanban và vùng board | `ProjectBoardRoute.tsx:73` `min-w-64` cho `BoardColumn`; `ProjectBoardRoute.tsx:333` vùng board `overflow-x-auto p-6`, danh sách cột `flex … gap-4` |
| Số cột trạng thái mặc định (5) | `test/workHandlers.tasks.ts:32-40` `buildDefaultStates()` |
| `src/test/setup.ts` chưa có stub `window.matchMedia` | đọc toàn bộ file, chỉ có stub `ResizeObserver` |
| Danh sách dự án demo | `lib/query/studentFlowHooks.ts:84` `useProjects()` — không tham số, không `enabled` |
| Danh sách dự án Work thật | `lib/query/workHooks.ts:44` `useWorkProjects()` — không tham số, dùng `useUserId()` ném lỗi khi chưa đăng nhập |
| Danh sách lớp giảng viên | `lib/query/teacherFlowHooks.ts:55` `useTeacherCourses()` — tự chọn thật/mock trong `queryFn`, có `enabled: userId !== null`; item là `TeacherCourseSummary` (`lib/api/teacherFlow.ts:27-35`) |
| Bề rộng sidebar | `styles/globals.css:24-25` `--sidebar-width: 15rem`, `--sidebar-rail-width: 4rem` |

**Chưa xác minh:** chưa chạy thử giao diện nào của kế hoạch này; chưa đo hiệu năng; chưa kiểm
trên thiết bị thật.

## 3. Nguyên tắc thiết kế giao diện

Theo thứ tự ưu tiên của bộ quy tắc UI/UX (trợ năng → tương tác → hiệu năng → phong cách → bố cục
→ màu/chữ → chuyển động):

- **Trợ năng là điều kiện chặn.** Mọi nút có nhãn (`aria-label` cho nút chỉ có biểu tượng), giữ
  vòng focus (`focus-visible:ring-2` như phần còn lại của repo), không xóa outline.
- **Vùng chạm tối thiểu 44px**: `min-h-[var(--control-height)]` cho nút chính và nút nổi, khoảng
  cách giữa các nút ≥ 8px.
- **Thang z-index theo repo**, không dùng số tùy tiện: nội dung `z-0` → panel gắn cạnh `z-20` →
  sidebar trái `z-30` (đã có) → bong bóng và lớp phủ chat `z-40` → dialog/sheet Radix `z-50`.
  Hệ quả bắt buộc: **chat không bao giờ che dialog đang mở**.
- **Chuyển động có nghĩa, không trang trí.** Chỉ animate: mở/đóng panel (transform), tin nhắn
  mới, highlight sau điều hướng. Dùng `transform`/`opacity`, không animate `width`/`height`.
  `prefers-reduced-motion` đã xử lý toàn cục ở `globals.css:137`; riêng highlight phải kiểm tra
  lại bằng `matchMedia` và chuyển sang hiện tĩnh.
- **Thông báo động**: trạng thái "đang soạn trả lời" và kết quả điều hướng đưa vào **một** vùng
  `role="status" aria-atomic="true"` của chat, nội dung là câu đầy đủ ("Đã mở Bảng công việc dự
  án Thư viện"), không phải con số trần.
- **Biểu tượng** `lucide-react` (đã có), không emoji. **Không chữ dưới 12px**, nội dung chat
  `text-sm`. **Màu dùng token** (`bg-card`, `text-muted-foreground`, `bg-primary`…), không hex thô.

### 3.1. Kích thước và điểm gãy

| Điểm gãy | Chế độ gắn cạnh (docked) | Bong bóng (floating) |
|---|---|---|
| `≥ 1536px` | Cột phải cố định `25rem` (400px), đẩy nội dung, không chồng | Cửa sổ `380×560px` neo góc phải dưới, cách mép 16px |
| `1024–1535px` | Lớp phủ phải `25rem` + nền mờ, đóng bằng `Esc` hoặc bấm ra ngoài | Như trên |
| `< 1024px` | Toàn màn hình qua `Sheet side="right"`, `w-full` | Toàn màn hình (cùng component) |

Ngưỡng `1536px` (`2xl` của Tailwind) tính từ kích thước thật, không ước lượng: cột Kanban
`min-w-64` = 256px (`ProjectBoardRoute.tsx:73`), `gap-4` = 16px giữa các cột, vùng board `p-6`
= 24px mỗi bên (`ProjectBoardRoute.tsx:333`), sidebar trái ghim `--sidebar-width: 15rem` = 240px
(`globals.css:24`), khung chat 400px. Bề rộng board cần cho `n` cột trọn vẹn:
`n × 256 + (n − 1) × 16 + 48`.

| Số cột trọn vẹn | Bề rộng board cần | Bề rộng cửa sổ tối thiểu (sidebar ghim 240 + chat 400) |
|---|---|---|
| 2 | 576px | 1216px |
| 3 | 848px | **1488px** |
| 4 | 1120px | 1760px |

Vậy 1440px **không đủ** cho 3 cột (board chỉ còn 800px < 848px); mốc Tailwind gần nhất trên
1488px là `2xl` = 1536px (board còn 896px, dư 48px), nên chọn `1536px`. Dưới mức đó chat chuyển
sang lớp phủ và board giữ nguyên bề rộng; vùng board có `overflow-x-auto` nên không bao giờ tràn
trang, chỉ mất cột nhìn thấy. Bảng này **phải được đo lại** ở F4 bằng `getBoundingClientRect()`
của vùng board; số đo thắng số tính, lệch thì sửa ngưỡng theo số đo.

## 4. Kiến trúc frontend

### 4.1. Cây thư mục

```
apps/web/src/features/ai-assistant/
├─ AiAssistantMount.tsx          # điểm gắn duy nhất, lazy-load phần còn lại
├─ components/
│  ├─ AiChatLauncher.tsx         # nút nổi + phím tắt
│  ├─ AiChatShell.tsx            # khung chung: header + list + composer
│  ├─ AiChatDock.tsx             # chế độ gắn cạnh, dạng cột (từ 1536px)
│  ├─ AiChatSheet.tsx            # lớp phủ phải (1024–1535px) và toàn màn hình (<1024px)
│  ├─ AiChatBubble.tsx           # chế độ cửa sổ nổi
│  ├─ AiChatHeader.tsx
│  ├─ AiChatComposer.tsx
│  ├─ AiMessageList.tsx
│  ├─ AiConversationMenu.tsx     # tạo mới / chuyển / xóa (trong phiên)
│  ├─ AiContextBar.tsx
│  ├─ NavigationActionCard.tsx
│  ├─ AiChoiceMessage.tsx
│  └─ AiParagraphs.tsx
├─ navigation/
│  ├─ destinations.ts            # registry (dữ liệu thuần, không React)
│  ├─ intentMatcher.ts           # luật tiếng Việt → intent
│  ├─ resolver.ts                # intent + ngữ cảnh + quyền → kết quả
│  ├─ resolverEnv.ts             # đọc kho danh sách, cờ dịch vụ, tài khoản cho resolver
│  ├─ navigationState.ts         # router state của lần điều hướng do trợ lý phát
│  └─ focusTargets.ts            # allowlist khu vực focus
├─ context/
│  └─ pageContext.ts             # store ngữ cảnh trang + vòng đời (mục 6)
├─ lib/
│  ├─ normalizeVietnamese.ts     # bỏ dấu + chữ thường, dùng cho adapter và intentMatcher
│  └─ chatMessages.ts            # dựng tin nhắn (văn bản, thẻ, lựa chọn, trạng thái) và câu thông báo
├─ hooks/
│  ├─ useAiPresentation.ts       # mode / isOpen / điểm gãy / localStorage / đóng có xác nhận
│  ├─ useAiChat.ts               # hội thoại + phiếu yêu cầu (mục 5.5)
│  ├─ useAiNavigation.ts         # giải lại quyền + thực thi điều hướng
│  └─ useAiFocusWatcher.ts       # chờ phần tử, cuộn, focus, highlight (chạy trong Mount)
├─ data/
│  ├─ AiProjectDirectory.tsx     # 2 component nguồn + publish vào store (mục 5.7)
│  ├─ projectDirectory.ts        # store danh sách dự án
│  ├─ AiCourseDirectory.tsx      # nguồn lớp giảng viên (useTeacherCourses)
│  └─ courseDirectory.ts         # store danh sách lớp
├─ mocks/
│  ├─ chatFixtures.ts
│  └─ mockChatAdapter.ts
└─ types.ts
```

Không tạo `permissions.ts` riêng: luật quyền nằm ngay trong từng mục của registry
(`destinations.ts`) dưới dạng hàm thuần, đọc cùng chỗ với đích đến.

### 4.2. Điểm gắn

`AiAssistantMount` đặt trong `AuthenticatedLayout`, **ngoài** `<Outlet />` (cạnh `<footer>`), nên
không bị unmount khi đổi route. Thân chat nạp bằng `React.lazy` lần đầu người dùng mở. Thay đổi ở
`AuthenticatedLayout.tsx` giới hạn trong: thêm import, thêm một phần tử, và khi `mode === "docked"`
và `isOpen` thì thêm một cột vào `grid-template-columns` ở `≥1536px`.

### 4.3. Kiểu dữ liệu

```ts
type AiMode = "docked" | "floating";

interface AiConversation { id: string; title: string; messages: AiMessage[]; createdAt: string; }

interface AiChatState {
  userId: string | null;
  conversations: AiConversation[];
  activeId: string;
  pending: Record<string, string | undefined>;   // conversationId -> requestId đang chờ
}

type AiMessage =
  | { id: string; role: "user"; kind: "text"; text: string; at: string }
  | { id: string; role: "assistant"; kind: "text"; text: string; at: string }
  | { id: string; role: "assistant"; kind: "navigation"; text: string; intent: NavigationIntent; at: string }
  | { id: string; role: "assistant"; kind: "choice"; text: string; options: ChoiceOption[]; at: string }
  | { id: string; role: "assistant"; kind: "error"; text: string; retryOf: string; at: string }
  | { id: string; role: "system"; kind: "status"; text: string; at: string };

// Lưu trong tin nhắn là **ý định**, không phải kết quả đã giải (mục 5.6).
interface NavigationIntent { destinationId: DestinationId; rawParams: Record<string, string>; focusTarget?: FocusTargetId; }
```

`ResolvedDestination` (kết quả tạm thời của resolver, **không** lưu vào tin nhắn) chỉ chứa
`destinationId`, `params` đã kiểm, `focusTarget?` — **không bao giờ chứa URL**. URL do `resolver`
dựng từ registry, `encodeURIComponent` cho mọi tham số, và `isSafeInternalPath` chặn lần cuối.

### 4.4. Lưu trữ

- `localStorage["utask.ai.mode"]` = `"docked" | "floating"`. Hết. Không lưu `isOpen`, không lưu
  hội thoại.
- Hội thoại nằm trong `useReducer` của `AiAssistantMount`, mất khi tải lại trang — chấp nhận được
  với bản mock, và tránh hẳn việc rò dữ liệu người dùng trước sang người dùng sau.
- Đổi tài khoản trong cùng phiên: `useAiChat` đặt lại toàn bộ `conversations` và hủy phiếu đang
  chờ (mục 5.5); `pageContext.reset()` xóa ngữ cảnh trang.

## 5. Điều hướng thông minh

### 5.1. Ba nhánh xử lý

1. **Lệnh rõ ràng** ("mở bảng công việc", "đi tới my work"): resolver trả `ready` và chỉ một đích
   → điều hướng ngay kèm tin nhắn `Đang mở {label}.` **Không có nút "Hoàn tác"**: Back của trình
   duyệt đã làm đúng việc đó, thêm một lịch sử song song sẽ sai khi người dùng đã đi tiếp nhiều trang.
2. **Câu hỏi vị trí** ("trang thành viên ở đâu?"): **không** tự chuyển trang; trả lời + hiện
   `NavigationActionCard` có nút "Đi đến".
3. **Mơ hồ** (thiếu dự án, trùng tên): trả `choice` để người dùng chọn; không đoán ID.
4. **Phủ định** ("đừng mở Kanban"): không điều hướng, xem mục 5.4.

### 5.2. Registry đích đến (đối chiếu `app/router/router.tsx`)

| ID | Route | Điều kiện frontend |
|---|---|---|
| `myWork` | `/my-work` | đã đăng nhập |
| `courses` | `/courses` | `isStudentAccount` |
| `projects` | `/projects` | đã đăng nhập |
| `projectBacklog` | `/projects/:projectId/backlog` | có `projectId` đã xác minh |
| `projectBoard` | `/projects/:projectId/board` | như trên |
| `projectInfo` | `/projects/:projectId/info` | như trên |
| `projectCode` | `/projects/:projectId/code` | như trên **và** `isRealService("integrations")` |
| `projectSettings` | `/projects/:projectId/settings` | như trên **và** vai trò dự án `LEADER` (Work thật) / `viewer` có quyền quản lý (demo) |
| `teacherHome` | `/teacher` | `canUseTeacherSpace` |
| `teacherCourses` | `/teacher/courses` | `canUseTeacherSpace` |
| `teacherCourseOverview` | `/teacher/courses/:courseId` | `canUseTeacherSpace` + `courseId` từ ngữ cảnh hoặc danh sách lớp đã tải |
| `teacherCourseStudents` | `/teacher/courses/:courseId/students` | như trên |
| `teacherCourseTeams` | `/teacher/courses/:courseId/teams` | như trên |
| `teacherCourseOversight` | `/teacher/courses/:courseId/oversight` | như trên |
| `teacherCourseSettings` | `/teacher/courses/:courseId/settings` | như trên |
| `notifications` | `/notifications` | đã đăng nhập |
| `profileSettings` | `/settings/profile` | đã đăng nhập |
| `integrationSettings` | `/settings/integrations` | đã đăng nhập |
| `securitySettings` | `/settings/security` | đã đăng nhập |
| `adminUsers` | `/admin/users` | vai trò `SYSTEM_ADMIN` |
| `adminAuditLogs` | `/admin/audit-logs` | vai trò `SYSTEM_ADMIN` |

Không đưa vào registry: `/teacher/courses/:courseId/students/import`,
`/teacher/courses/:courseId/teams/:teamId` (trang thao tác sâu cần tham số người dùng chưa nói
tới) và `/settings/integrations/github/callback` (route callback OAuth).

**Fail closed cho khu giảng viên:** `canUseTeacherSpace` chỉ chứng minh tài khoản được vào khu
giảng viên, **không** chứng minh được phân công lớp nào (ghi rõ trong `features/auth/utils.ts`).
Luật dùng `courseId`:

| Tình huống | Xử lý |
|---|---|
| Đang ở trong lớp đó (ngữ cảnh có `courseId`) | dùng `courseId` đó |
| Tên lớp khớp **đúng một** mục trong danh sách lớp **đã tải xong** | dùng `courseId` của mục đó |
| Danh sách lớp đang tải (`isLoading`) hoặc lỗi tải | `needs_context`: `Mình đang tải danh sách lớp, bạn thử lại sau vài giây nhé.` — **không** đoán |
| Mục trong danh sách thiếu `courseId` hoặc thiếu tên | bỏ qua mục đó khi khớp; nếu không còn mục nào → `not_found` |
| Khớp nhiều mục | `needs_selection` |
| Người dùng gõ thẳng một id | **bỏ**, không bao giờ ghép id tự do vào URL |

Quyền có thể bị thu hồi giữa phiên (bị gỡ khỏi lớp, đổi vai trò). Vì vậy mọi thẻ hành động giải
lại quyền lúc bấm (mục 5.6), và điều hướng tới khu giảng viên vẫn đi qua guard thật
`RequireTeacherSpace`; chat không tự khẳng định đã mở được, chỉ nói `Đang mở {label}.`
Luật tương tự áp cho `projectId` với `useProjects` / `useWorkProjects`.

### 5.3. Trạng thái resolver

`ready` · `needs_context` (thiếu dự án/lớp) · `needs_selection` (nhiều kết quả) · `forbidden`
(không đủ quyền theo kiểm tra frontend) · `unavailable` (tính năng tắt theo cờ hoặc khu vực không
tồn tại cho vai trò hiện tại) · `not_found` · `stale_context` (ngữ cảnh đã đổi giữa lúc hỏi và
lúc bấm nút, xem mục 5.5).

Mỗi trạng thái có câu tiếng Việt cố định, không lộ chi tiết kỹ thuật:

| Trạng thái | Câu hiển thị |
|---|---|
| `needs_context` (dự án) | `Bạn đang không ở trong dự án nào. Mở một dự án rồi hỏi lại giúp mình.` |
| `needs_context` (lớp) | `Bạn đang không ở trong lớp nào. Mở một lớp rồi hỏi lại giúp mình.` |
| `needs_context` (danh sách chưa tải) | `Mình đang tải danh sách dự án, bạn thử lại sau vài giây nhé.` |
| `needs_selection` | `Có {n} dự án trùng tên. Bạn chọn giúp mình:` |
| `forbidden` | `Bạn không có quyền mở {label}.` |
| `unavailable` | `Phần {label} chưa bật trong phiên bản này.` |
| `not_found` | `Mình chưa hiểu yêu cầu này. Hiện mình giúp được: mở bàn làm việc, danh sách dự án, bảng công việc, backlog, thông tin dự án, thông báo và cài đặt tài khoản.` |
| `stale_context` | `Bạn đã chuyển sang {displayLabel hiện tại}. Mình không tự mở nữa, bạn bấm nút nếu vẫn muốn đi tới {label}.` |

### 5.4. Nhận dạng ý định (theo luật, không LLM)

- Chuẩn hóa: lowercase, bỏ dấu (khớp cả "bang cong viec" và "bảng công việc"), gộp khoảng trắng.
- Mỗi destination có danh sách từ khóa tiếng Việt + tiếng Anh thông dụng (`projectBoard`: "bảng
  công việc", "kanban", "board", "sprint board").
- Tách động từ lệnh ("mở", "đi tới", "vào", "chuyển tới") với từ hỏi ("ở đâu", "chỗ nào", "làm sao
  để xem") để chọn nhánh 1 hay nhánh 2.
- Nhận "dự án này", "lớp này", "dự án <tên>"; `<tên>` chỉ đối chiếu với danh sách đã tải
  (`useProjects` / `useWorkProjects`), khớp không dấu; nhiều kết quả → `needs_selection`.
- Nhận mã công việc dạng `[A-Z][A-Z0-9]+-\d+` cho deep link.
- Không khớp → nói thẳng là chưa hỗ trợ, kèm 3 gợi ý hợp lệ theo trang hiện tại.
- **Phủ định**: nếu chuỗi đã chuẩn hóa chứa một trong `dung mo`, `khong mo`, `khong can mo`,
  `thoi khong`, `huy mo`, `bo qua`, `dung chuyen` → `matchIntent` trả
  `{ negated: true, destinationId: null }`. Chat trả lời
  `Mình chưa rõ bạn muốn gì. Nếu cần, bạn nói "mở <tên trang>" nhé.` và **không bao giờ** điều
  hướng, kể cả khi vẫn khớp từ khóa đích đến ("Đừng mở Kanban").
- Kiểm phủ định chạy **trước** khi khớp từ khóa.

### 5.5. Vòng đời một yêu cầu (bất đồng bộ)

Adapter là async, trong lúc chờ người dùng có thể đổi hội thoại, đổi dự án, đổi trang hoặc đăng
xuất. Mọi lượt gửi tạo một phiếu:

```ts
export interface AiRequestTicket {
  requestId: string;          // crypto.randomUUID()
  conversationId: string;
  userId: string;             // useAuth().user.id lúc gửi
  context: AiPageContext | null;   // ảnh chụp ngữ cảnh lúc gửi (đã sao chép, không giữ tham chiếu)
  controller: AbortController;
}
```

Luật áp dụng kết quả, kiểm theo đúng thứ tự này; sai bất kỳ điều kiện nào thì **bỏ kết quả**,
không ghi tin nhắn, không điều hướng:

1. `ticket.userId === useAuth().user?.id` hiện tại. Sai → bỏ.
2. Hội thoại `ticket.conversationId` còn tồn tại. Sai (đã xóa) → bỏ.
3. `state.pending[ticket.conversationId] === ticket.requestId`. Sai → bỏ. Đây là chốt chặn cho
   phiếu cũ: mỗi hội thoại chỉ có **một** phiếu sống, lượt gửi mới ghi đè `pending` và `abort()`
   phiếu cũ, nên kết quả về muộn của phiếu cũ không bao giờ được ghi.
4. Ghi tin trả lời vào đúng `ticket.conversationId` (kể cả khi đó **không** phải hội thoại đang
   mở; người dùng quay lại vẫn thấy câu trả lời), rồi xóa `pending[ticket.conversationId]`.
5. Chỉ tự điều hướng khi **cả ba** đúng: `ticket.conversationId === state.activeId`, **khung chat
   đang mở** (`presentation.isOpen` đọc tại lúc kết quả về, qua ref), và kết quả là `ready` +
   `kind: "command"`. Khi đó so ảnh chụp với ngữ cảnh hiện tại theo ba khóa
   `projectId`, `courseId`, `pageType`:
   - giống nhau → gọi `useAiNavigation.go()` (mục 7.3);
   - khác nhau → hạ cấp thành thẻ hành động với câu `stale_context`, **không** điều hướng.
   Hội thoại không phải hội thoại đang mở, hoặc chat đã đóng, thì luôn chỉ ra thẻ hành động, không
   điều hướng: người dùng đã đóng chat nên không thể ngờ rằng trang sẽ tự đổi; kết quả vẫn nằm trong
   hội thoại để họ bấm khi mở lại.

Trạng thái chờ theo từng hội thoại, không phải toàn cục:
`pending: Record<conversationId, requestId>`; `status` hiển thị suy từ
`pending[state.activeId] !== undefined`. Nhờ vậy đổi sang hội thoại khác không thấy "đang soạn" giả.

Phạm vi hủy, chốt rõ để không mâu thuẫn với luật 4:

| Hành động | Hủy phiếu nào |
|---|---|
| Gửi lượt mới trong cùng hội thoại | hủy phiếu đang chờ **của hội thoại đó** |
| `switchConversation(id)` (chuyển qua lại) | **không hủy gì** — phiếu ở hội thoại cũ chạy tiếp và kết quả vẫn được ghi vào hội thoại cũ |
| `newConversation()` | **không hủy gì** — chỉ tạo hội thoại mới và đổi `activeId`; các phiếu cũ vẫn chạy và ghi vào hội thoại của chúng |
| `deleteConversation(id)` | hủy phiếu của hội thoại bị xóa |
| Đổi `userId` (đăng xuất / đổi tài khoản) | hủy **mọi** phiếu |

`mockChatAdapter.send(input, context, { signal })` ném `DOMException("AbortError")` khi bị hủy;
reducer bỏ qua lỗi này (không hiện tin lỗi) và xóa `pending` tương ứng.

Đăng xuất / đổi tài khoản: `useAiChat` theo dõi `useAuth().user?.id`; khi đổi, hủy mọi phiếu và
đặt lại `conversations` về một hội thoại rỗng để dữ liệu người trước không còn trong bộ nhớ.

### 5.6. Thẻ hành động phải giải lại quyền khi bấm

`NavigationActionCard` lưu **ý định** (`destinationId`, `params` thô, `focusTarget?`), không lưu
kết quả đã giải. Khi bấm "Đi đến":

1. Gọi lại `resolveDestination` với env hiện tại (vai trò, cờ dịch vụ, danh sách dự án, ngữ cảnh).
2. `ready` → điều hướng.
3. Khác `ready` → **không** điều hướng; thẻ chuyển sang trạng thái vô hiệu kèm lý do, và chat thêm
   một tin `text` với câu tương ứng ở bảng 5.3.

Nhờ vậy thẻ nằm lại trong lịch sử hội thoại không bao giờ trở thành đường tắt vượt quyền sau khi
người dùng bị gỡ khỏi dự án hoặc cờ dịch vụ đổi.


### 5.7. Nguồn danh sách dự án / lớp cho resolver

Resolver cần danh sách dự án (và lớp) để đổi tên → id. Hai nguồn khác nhau theo cờ dịch vụ, mà
hook không được gọi có điều kiện. Chốt cách làm: **một component riêng cho mỗi chế độ**, mỗi
component gọi đúng một hook vô điều kiện rồi đẩy kết quả vào store.

API hiện có (đã đọc): `useProjects()` trong `lib/query/studentFlowHooks.ts:84` (không nhận tham
số, `queryKey: studentFlowKeys.projects`); `useWorkProjects()` trong `lib/query/workHooks.ts:44`
(không nhận tham số, dùng `useUserId()` và **ném lỗi nếu chưa đăng nhập**). Cả hai **không** có
tham số `enabled`, nên không thể tắt bằng option — phải tắt bằng cách không mount.

```tsx
// features/ai-assistant/data/AiProjectDirectory.tsx
export function AiProjectDirectory() {              // mount bởi AiAssistantMount, CHỈ khi chat đang mở
  return isRealService("work") ? <WorkProjectsSource /> : <DemoProjectsSource />;
}

function WorkProjectsSource() {
  const { data, isLoading, isError } = useWorkProjects();     // WorkProjectCard[]
  usePublishProjectDirectory(data?.map(toEntry), isLoading, isError);
  return null;
}

function DemoProjectsSource() {
  const { data, isLoading, isError } = useProjects();         // ProjectSummary[]
  usePublishProjectDirectory(data?.map(toEntry), isLoading, isError);
  return null;
}
```

- `isRealService("work")` đọc biến môi trường build-time nên nhánh không đổi trong một phiên;
  mỗi nhánh vẫn là component riêng để hook luôn chạy vô điều kiện (quy tắc Hooks).
- `ProjectDirectoryEntry = { projectId: string; name: string; projectKey?: string; myRole?: "LEADER" | "MEMBER" | null }`.
  `toEntry` bỏ qua mục thiếu `projectId` hoặc `name` (mục 5.2).
- Store `data/projectDirectory.ts` (cùng kiểu `useSyncExternalStore` như `pageContext.ts`) giữ
  `{ status: "loading" | "ready" | "error"; entries: ProjectDirectoryEntry[] }`; resolver đọc store,
  **không** gọi hook. `status !== "ready"` → `needs_context` với câu "đang tải" ở bảng 5.3.
- **Không fetch khi chat đóng**: `AiAssistantMount` chỉ render `<AiProjectDirectory />` khi
  `isOpen === true`. Khi đóng, component unmount nhưng kho **giữ bản chụp cuối** (`entries` và
  `status: "ready"`): một yêu cầu còn đang chờ khi người dùng đóng chat vẫn phải được giải bằng đúng
  danh sách đã có, không được thành "đang tải" giả (mục 5.5 luật 5). Kho chỉ bị `reset()` khi `userId`
  đổi (cùng lúc với `pageContext.reset()`). Mở lại chat thì component dựng lại và đẩy bản mới; dữ
  liệu vẫn nằm trong cache React Query nên không gọi mạng thừa.
- Danh sách lớp của giảng viên **không cần nhánh**: `useTeacherCourses()`
  (`lib/query/teacherFlowHooks.ts:55`) đã tự chọn thật/mock trong `queryFn` và đã có
  `enabled: userId !== null`. Component `AiCourseDirectory` gọi đúng hook này và đẩy vào store
  `courseDirectory` với `CourseDirectoryEntry = { courseId: string; name: string; courseCode: string; section: string | null }`
  lấy từ `TeacherCourseSummary` (`lib/api/teacherFlow.ts:27-35`); khớp tên so cả `name` và
  `courseCode` (bỏ dấu). `AiAssistantMount` chỉ render nó khi chat mở **và**
  `canUseTeacherSpace(user)` đúng — điều kiện nằm ở chỗ render, không nằm trong hook.

## 6. Nhận biết ngữ cảnh

Chat shell nằm trên `<Outlet />` nên **trang tự đăng ký ngữ cảnh lên store**, không đọc ngược
context xuống:

```ts
// features/ai-assistant/context/pageContext.ts
export interface AiPageContext {
  pageType: "myWork" | "projects" | "project" | "courses" | "teacherCourse" | "settings" | "admin" | "other";
  projectId?: string; projectName?: string; projectRole?: "LEADER" | "MEMBER" | null;
  courseId?: string; courseName?: string;
  displayLabel: string;           // "Dự án Thư viện / Bảng công việc"
}
export function useRegisterAiPageContext(value: AiPageContext | null): void;  // dùng trong route
export function useAiPageContext(): AiPageContext | null;                     // dùng trong chat
```

Store là module nhỏ dùng `useSyncExternalStore`, không thêm thư viện. Bản ghi trong store:

```ts
interface AiPageContextRecord { value: AiPageContext; ownerId: string; pathname: string; userId: string; }
```

Vòng đời, để ngữ cảnh không rò giữa route và giữa tài khoản:

- `useRegisterAiPageContext(value)` sinh `ownerId` ổn định bằng `useId()`, ghi kèm
  `pathname` hiện tại và `userId` hiện tại.
- Khi unmount, chỉ xóa nếu `store.record?.ownerId === ownerId`. Route cũ unmount **sau** khi route
  mới mount (React 18) nên điều kiện này tránh việc trang cũ xóa ngữ cảnh của trang mới.
- `useAiPageContext()` trả `null` khi `record.pathname !== useLocation().pathname` hoặc
  `record.userId !== useAuth().user?.id`. Ngữ cảnh cũ không bao giờ được dùng cho trang mới hay
  tài khoản mới, kể cả khi route mới chưa kịp đăng ký.
- `AiAssistantMount` gọi `pageContext.reset()` trong `useEffect` khi `userId` đổi.

Nơi gọi `useRegisterAiPageContext` (mỗi nơi **một dòng hook**, không đổi logic sẵn có):
`ProjectWorkspaceLayout` (demo), `RealProjectLayout` (Work thật), `TeacherCourseLayout`.
Các trang còn lại không sửa: chat tự suy `pageType`/`displayLabel` từ `useLocation().pathname`
theo bảng tĩnh trong `pageContext.ts` (`/my-work` → `Bàn làm việc`, `/projects` →
`Danh sách dự án`, `/courses` → `Môn học`, `/notifications` → `Thông báo`, `/settings/*` →
`Cài đặt`, `/admin/*` → `Quản trị`, còn lại `other`/`UTask`).

Khi ngữ cảnh đổi, Context Bar cập nhật ngay; một yêu cầu đang chờ **không** đổi mục tiêu theo, mà
xử lý theo luật ở mục 5.5.

## 7. Điều hướng sâu và focus

### 7.1. Truyền ý định

`navigate(path, { state: { aiNavigation: { requestId, destinationId, focusTarget } } })` — chỉ
metadata cần cho điều hướng của trợ lý, không mang state của trang nguồn (mục 7.3 bước 4).
Không truyền selector CSS, không script, không URL. Người phát lệnh là `useAiNavigation.go()`
(mục 7.3); người tiêu thụ là `useAiFocusWatcher()` (mục 7.4).

### 7.2. Khu vực focus được phép

`focusTargets.ts` là allowlist cứng. Chỉ 4 mục ở đợt đầu, tất cả nằm trên `/projects/:id/info`.
Bỏ `active-sprint` khỏi đợt này: khối sprint ở Backlog là component lặp có `ref` riêng
(`ProjectBacklogRoute.tsx:307`), gắn `id` cho đúng sprint đang chạy cần thêm prop xuyên component.

| Focus target | Việc phải thêm vào mã | Điều kiện khu vực **thực sự** render |
|---|---|---|
| `project-overview` | `id`, `tabIndex={-1}`, `scroll-mt-24` cho `<section>` ở `ProjectInfoRoute.tsx:435` | luôn render |
| `project-members` | như trên cho `<section>` ở dòng 498 | luôn render |
| `project-archive` | như trên cho `<section>` ở dòng 455 | **chỉ khi `isLeader`** (`ProjectInfoRoute.tsx:454`) |
| `project-risk` | như trên cho `<section>` ở dòng 479 | **chỉ khi `isAiAvailable()`** (`ProjectInfoRoute.tsx:478`) |

Resolver phải kiểm các điều kiện này **trước khi điều hướng**, không để người dùng tới trang rồi
mới hết giờ chờ:

- `focusTarget === "project-archive"` mà `projectRole !== "LEADER"` → `forbidden` với `label`
  `Lưu trữ dự án` (thành viên thường và giảng viên xem dự án đều không có khối này).
- `focusTarget === "project-risk"` mà `isAiAvailable() === false` → `unavailable` với `label`
  `Rủi ro dự án`.
- Cả trang `/projects/:id/info` chỉ tồn tại khi Work thật (`ProjectInfoRoute.tsx:534` chuyển hướng
  về `../board` ở chế độ demo) → ở demo mọi focus target trả `unavailable`.

Thêm mục mới đồng nghĩa thêm `id` thật trong trang **và** một dòng điều kiện ở đây; không đoán.

### 7.3. `useAiNavigation.go()` — đóng lớp chặn rồi mới điều hướng

Việc đóng chat **phải** nằm ở phía phát lệnh, không nằm ở watcher: watcher chỉ chạy sau khi
`location` đã đổi, nên không thể đóng gì "trước khi điều hướng".

```ts
// hooks/useAiNavigation.ts
async function go(intent: NavigationIntent): Promise<void>;
```

1. Giải lại quyền bằng `resolveDestination(intent, env)` (mục 5.6). Khác `ready` → dừng, trả câu
   tương ứng, **không** điều hướng.
2. Sinh `requestId = crypto.randomUUID()` cho lần điều hướng này.
3. Nếu khung chat đang ở **dạng chặn tương tác** (`presentation.isModalSurface`: `Sheet` `<1024px`
   hoặc lớp phủ `1024px`–`1535px`), gọi `await presentation.requestClose({ restoreFocus: false })`
   rồi mới điều hướng. Promise **chỉ** xong khi chính khung modal báo bẫy focus đã nhả: `SheetContent`
   gọi `presentation.reportSurfaceClosed()` trong `onCloseAutoFocus`, tức khi `FocusScope` của Radix
   đã gỡ bẫy sau hiệu ứng đóng. Không dò `[data-radix-focus-guard]`: phần tử bảo vệ focus do Radix
   dùng chung cho mọi lớp phủ (Dialog, Popover, Menu…), nên nó còn tồn tại khi một lớp khác đang
   mở dù Sheet của chat đã đóng. Lưới an toàn: hết `600ms` (hiệu ứng đóng của Sheet là 300ms) vẫn
   đi tiếp, vì khung không báo đóng không được làm treo điều hướng; đây không phải điều kiện chính.
   Hội thoại nằm trong state của `AiAssistantMount` nên đóng khung **không** mất nội dung. Ở dạng
   cột và cửa sổ nổi (`isModalSurface === false`) không có bẫy focus: chat vẫn mở, điều hướng ngay.
4. `navigate(path, { state: buildAiNavigationState(...) })` (`path` do resolver dựng, đã qua
   `isSafeInternalPath`). **Không** sao chép router state của trang nguồn: state thuộc về một mục
   lịch sử cụ thể, mang sang trang đích sẽ kéo theo metadata không liên quan (ví dụ
   `issueOpenedInApp` của Board). `buildAiNavigationState` chỉ trả `{ aiNavigation }`; riêng
   deep link `?issue=` **trong cùng route** thêm `issueOpenedInApp: true` (đúng như
   `useIssueParam.openIssue`, để đóng panel bằng `navigate(-1)` không để lại mục lịch sử thừa), và
   dùng `replace` khi trang hiện tại đã có `?issue=`. Sang route khác thì không thêm khóa nào.
5. Thêm tin `Đang mở {label}.` vào hội thoại đang mở.

### 7.4. `useAiFocusWatcher()` — sau khi route đã đổi

Chạy ở **một nơi duy nhất**: gọi trong `AiAssistantMount`; trang đích chỉ cần có `id` +
`tabIndex={-1}`. Watcher **không** đóng/mở khung chat, chỉ chờ – cuộn – focus – highlight – dọn state.

1. Đọc `location.state.aiNavigation`; bỏ qua nếu `requestId` đã xử lý (lưu trong `useRef`), hoặc
   `focusTarget` không có trong allowlist. Nhận yêu cầu thì gỡ khóa khỏi lịch sử ngay (bước 7).
2. Chờ phần tử xuất hiện bằng `MutationObserver` trên `document.body` (`{ childList: true, subtree: true }`),
   hạn chót 5000ms — **không** dùng `setTimeout` cố định làm điều kiện duy nhất.
3. **Trước khi cuộn, highlight và focus**, kiểm tra không còn hộp thoại nào trong trang:
   `document.querySelector('[role="dialog"][data-state], [role="alertdialog"][data-state]')` phải là `null`.
   Tính cả hộp thoại đã đóng nhưng còn đang chạy hiệu ứng đóng, vì Radix trả focus về nút đã mở hộp thoại
   bằng `setTimeout(0)` sau khi gỡ nó; vì vậy sau khi hộp thoại biến mất watcher chờ thêm một lượt
   `setTimeout(0)` rồi mới focus. Đây là lớp bảo vệ cho trường hợp người dùng tự mở một hộp thoại khác trong
   lúc chờ. Còn hộp thoại thì tiếp tục chờ trong hạn chót, **không** làm bước nào trong ba bước nhìn thấy
   được (cuộn, highlight, focus) vì chúng đổi màn hình phía sau hộp thoại. Hết hạn mà vẫn còn hộp
   thoại thì bỏ cả ba bước và chat thêm tin `status`
   `Đã mở trang, nhưng bạn đang mở một hộp thoại khác nên mình chưa đưa bạn tới đúng phần.`
4. `element.scrollIntoView({ block: "start", behavior: reducedMotion ? "auto" : "smooth" })` —
   `scrollIntoView` tự tìm đúng vùng cuộn (Board có vùng cuộn riêng, `ProjectBoardRoute.tsx:94`);
   jsdom không có hàm này nên `src/test/setup.ts` thêm bản giả.
5. `element.focus({ preventScroll: true })` trên phần tử có `tabIndex={-1}`.
6. Highlight 1200ms bằng `data-ai-highlight="on"`, tự gỡ; `prefers-reduced-motion` thì hiện tĩnh
   rồi gỡ (kiểm `typeof window.matchMedia === "function"` trước khi gọi).
7. Dọn state **ngay khi nhận yêu cầu** (bước 1), không đợi chờ xong, và **chỉ xóa khóa của chat**, giữ nguyên các
   khóa khác của router (ví dụ `issueOpenedInApp` mà `useIssueParam` dựa vào để đóng panel bằng `navigate(-1)`).
   Yêu cầu đang chờ nằm trong một `ref` (`pending`); `ref` này bị bỏ khi `pathname` đổi, nên người dùng rời trang
   giữa chừng rồi Back hoặc tải lại không chạy lại việc focus:
   ```ts
   const rest = Object.fromEntries(Object.entries(location.state).filter(([key]) => key !== "aiNavigation"));
   navigate(location.pathname + location.search + location.hash, {
     replace: true,
     preventScrollReset: true,
     state: Object.keys(rest).length > 0 ? rest : null,
   });
   ```
8. Hết hạn chờ mà không thấy phần tử → chat thêm tin `status`
   `Đã mở trang nhưng chưa tìm thấy phần bạn cần.`, **không** báo thành công.

### 7.5. Deep link công việc

Dùng lại `useIssueParam` (`?issue=KEY`): resolver dựng `/projects/:projectId/board?issue=KEY`,
không tạo dialog thứ hai cho AI. Không xác định được dự án của mã công việc → `needs_context`, hỏi
lại dự án.

### 7.6. Khi điều hướng hỏng

**`Một phần`.** Khi trang đích do trợ lý vừa mở trả 403/404/lỗi tải, hội thoại hiện tin lỗi có nút "Thử lại" và
"Về danh sách dự án" (giảng viên: "Về danh sách lớp"). Tín hiệu lấy từ `navigation/destinationFailure.ts`: ba layout
(`RealProjectLayout`, `RealWorkspaceBoundary`, `TeacherCourseLayout`) báo lỗi truy vấn của mình; `useAiNavigation`
chỉ nhận khi người dùng còn đứng đúng đường dẫn mà trợ lý vừa mở (không đặt hạn giờ, vì trang tải chậm vẫn phải được báo), nên lỗi ở trang người dùng tự mở bị bỏ qua. Lỗi đã có sẵn trong bộ nhớ đệm lúc trang vừa mở không được báo; chỉ báo lỗi của lần tải mới.
- "Thử lại" dùng được **một lần** cho mỗi yêu cầu (cả 403/404 vì quyền có thể vừa đổi). Nếu người dùng vẫn ở trang
  đó thì tải lại các truy vấn đang lỗi; nếu đã rời đi thì giải lại quyền rồi mở lại. Lần thử lại vẫn lỗi thì tin mới
  có nút "Thử lại" bị vô hiệu. Trạng thái này nằm trong tin nhắn nên không bật lại khi mở lại khung chat.
- Chưa phủ: các trang chặn quyền riêng (`RequireProjectManagePermission`, `RequireTeacherSpace`) và trang khác
  ngoài ba layout trên. Không tự thử URL khác. Quyền vẫn được kiểm trước khi điều hướng (mục 5.6, 7.2); khu vực
  focus không xuất hiện hoặc bị hộp thoại chặn thì trợ lý báo lại, không báo thành công.

## 8. Hội thoại giả lập

`mockChatAdapter` là hàm async thuần `(input, context) => AiMessage[]`, độ trễ giả 200–600ms, có
kịch bản lỗi khi người dùng gõ từ khóa thử lỗi trong fixture. Mọi phản hồi điều hướng **bắt buộc
đi qua resolver** trước khi hiện nút.

Quy tắc hội thoại: không gửi khi đang xử lý; không gửi tin rỗng; `Enter` gửi, `Shift+Enter` xuống
dòng; textarea tự cao tối đa 6 dòng; tự cuộn xuống **chỉ khi** người dùng đang ở gần cuối (ngưỡng
80px), ngược lại hiện nút "Có tin nhắn mới".

Gợi ý nhanh lọc theo ngữ cảnh: ngoài dự án — "Mở danh sách dự án", "Bàn làm việc của tôi"; trong
dự án — "Mở bảng công việc", "Xem thành viên dự án này"; tài khoản giảng viên — thêm "Mở lớp phụ
trách".

## 9. Kế hoạch theo đợt

Mỗi đợt là một lần bàn giao riêng: mã + test + báo cáo, không gộp, không tự commit.

### F1 — Khung hiển thị

- `AiAssistantMount`, `AiChatLauncher`, `AiChatShell`, `AiChatHeader`, `AiChatDock` (cột),
  `AiChatSheet` (lớp phủ + toàn màn hình, dùng chung một component Radix), `AiChatBubble`,
  `useAiPresentation`. Trạng thái trình bày do `AuthenticatedLayout` giữ (layout cần biết khi nào
  dành cột thứ ba) và truyền xuống `AiAssistantMount`.
- Gắn vào `AuthenticatedLayout`; lazy-load thân chat.
- Chuyển chế độ, đóng/mở, `Esc`, phím tắt mở nhanh, giữ nội dung khi đổi route.
- **Test** (`features/ai-assistant/AiChatPresentation.test.tsx`): mở/đóng; đổi chế độ không mất
  tin nhắn; đổi route giữ nguyên hội thoại (dùng `renderAppRoutes`); không che sidebar; mobile mở
  toàn màn hình; focus quay về nút mở sau khi đóng.
- **Xong khi**: mở/đóng/đổi chế độ/đổi trang chạy đúng và `pnpm typecheck`, `pnpm lint`, vitest
  phạm vi thay đổi, `pnpm build` đều sạch.
- **Trạng thái F1: `Đã triển khai`** (có test `AiChatPresentation.test.tsx`; chưa smoke trên trình
  duyệt thật). Phần "đổi chế độ không mất tin nhắn" chuyển sang test của F2 vì F1 chưa có tin
  nhắn; F1 kiểm bằng việc thân chat giữ nguyên phần tử khi đổi route và chế độ chỉ lưu `mode`.
- **Review F1 (Opus)**: 1 P0 + 1 P1 đã sửa, kèm test. P0: mở cột/cửa sổ nổi làm focus rơi về `body`
  (nút mở biến mất, khung không nhận focus) → `AiChatShell` tự chuyển focus vào khung khi mở ở dạng
  không modal. P1: lưới an toàn 600 ms chỉ resolve mà không trả focus → dùng chung
  `restoreLauncherFocus`. P2 đã sửa: chặn `event.repeat` của phím tắt, nền cột trong lúc nạp thân
  chat. Test mới: `useAiPresentation.test.ts` (vòng đời `requestClose`), đổi cỡ cửa sổ khi đang mở,
  focus vào khung không modal. Đã bác bỏ: "mở cột làm layout chuyển động 200 ms" — số cột lưới đổi
  (2→3) nên `grid-template-columns` không nội suy được; chỉ nút ghim (cùng số cột) vẫn có hiệu ứng
  như trước. `Chưa xác minh` trên trình duyệt thật.

### F2 — Hội thoại

- `AiMessageList`, `AiChatComposer`, `AiConversationMenu`, `AiContextBar` (chỉ nhãn),
  `mockChatAdapter`, fixtures, trạng thái loading/lỗi/rỗng.
- **Test**: nhiều lượt hỏi đáp; không gửi khi rỗng/đang xử lý; `Shift+Enter`; nút thử lại sau lỗi;
  tự cuộn chỉ khi ở gần cuối; `role="status"` thông báo đúng câu.
- **Xong khi**: demo được hội thoại nhiều lượt không cần backend.
- **Trạng thái F2: `Đã triển khai`** (test: `aiChatReducer.test.ts`, `useAiChat.test.tsx`,
  `AiChatConversation.test.tsx`; chưa smoke trên trình duyệt thật). Khác bản kế hoạch ban đầu, có lý do:
  - `AiContextBar` cần ngữ cảnh trang nên **kho `pageContext` (mục 6) được làm ngay ở F2**; F3 chỉ còn
    việc gọi `useRegisterAiPageContext` trong 3 layout và dùng ngữ cảnh cho resolver.
  - Hội thoại và bản nháp đang gõ nằm trong `useAiChat`, gọi từ `AiAssistantMount` (trên `<Outlet />`,
    ngoài khung chat) để đổi dạng hiển thị — vốn dựng lại khung — không làm mất chữ. `AiChatState` có
    thêm `announcement` (câu đầy đủ cho vùng `role="status"` duy nhất).
  - Tin trả lời không có trường `paragraphs`: nhiều đoạn ngăn bằng dòng trống trong `text`.
  - `mockChatAdapter` được import tĩnh (vài KB; kịch bản lỗi chỉ ở lần gửi đầu, `attempt === 0`, để nút
    "Thử lại" demo được). Bộ chuẩn hóa tiếng Việt dùng chung nằm ở `lib/normalizeVietnamese.ts` để F3 tái sử dụng.
  - Gợi ý nhanh ở F2 chỉ là câu hỏi; gợi ý điều hướng theo ngữ cảnh thêm ở F3 khi đã có resolver.
  - Phản hồi `navigation` / `choice` và `NavigationIntent` thuộc F3, chưa có trong `AiMessage` hiện tại.
  - **Kết quả rà soát F2 (Opus)**: không có P0/P1. Đã sửa: chiều cao ô nhập chưa tính viền (xuất hiện thanh
    cuộn từ dòng thứ hai; trần 6 dòng là `max-h-[10.125rem]`); chuyển/xóa sang hội thoại đang chờ không còn
    xóa thông báo `role="status"`; thêm test cho `pageContext` (đăng ký, hủy đúng chủ), axe trên khung chat
    và menu đang mở, `Esc` trong menu không đóng cả khung, không ghi nội dung chat vào storage. Giữ nguyên:
    import tĩnh `mockChatAdapter` (vài KB; resolver ở F3 cần chạy cùng ngữ cảnh/kho danh sách ở bundle chính).

### F3 — Bộ máy điều hướng

- `destinations.ts`, `intentMatcher.ts`, `resolver.ts`, `pageContext.ts`, `NavigationActionCard`,
  đăng ký ngữ cảnh ở các route tại mục 6.
- **Test đơn vị** (`navigation/resolver.test.ts`, `intentMatcher.test.ts`): bảng ca kiểm cho mọi
  trạng thái ở mục 5.3; không dựng URL từ chuỗi người dùng; `encodeURIComponent`; từ chối
  `javascript:` và đường dẫn ngoài; **phủ định** "đừng mở Kanban" / "không cần mở backlog" → không
  có đích đến.
- **Test tích hợp** (`AiNavigation.test.tsx`, dùng `renderAppRoutes` để chạy guard thật): "mở my
  work" → `/my-work`; "danh sách dự án ở đâu?" → hiện thẻ, **không** đổi route; tài khoản sinh
  viên hỏi khu giảng viên → `forbidden`; tài khoản không phải LEADER hỏi Cài đặt dự án →
  `forbidden`; trùng tên dự án → `needs_selection`.
- **Test quyền giảng viên** (mục 5.2): danh sách lớp còn `isLoading` → `needs_context`, không điều
  hướng; một lớp trong danh sách thiếu `courseId` → bỏ qua mục đó, không sinh URL hỏng; thẻ hành
  động tạo lúc còn quyền, sau đó MSW đổi sang `403`/danh sách rỗng → bấm thẻ **không** điều hướng
  mà hiện câu `not_found` (lớp đã ghim không còn trong danh sách đã tải, mục 5.2; test ở `AiNavigation.test.tsx`).
- **Test vòng đời yêu cầu** (mục 5.5): gửi ở hội thoại A, đổi sang B trước khi adapter trả →
  tin nhắn vào A, B không hiện "đang soạn", không điều hướng, và phiếu của A **không** bị hủy;
  `newConversation()` giữa chừng → phiếu cũ vẫn ghi vào hội thoại cũ; gửi lượt thứ hai trong cùng
  hội thoại → kết quả của lượt đầu về sau bị bỏ (`pending` đã trỏ sang `requestId` mới, không có
  tin nhắn trùng); xóa hội thoại đang chờ → không có tin nào được ghi; gửi ở dự án X rồi chuyển
  sang dự án Y trước khi trả → `stale_context`, không tự điều hướng; đổi tài khoản giữa chừng →
  kết quả bị bỏ, hội thoại đặt lại rỗng.
- **Test nguồn danh sách** (mục 5.7): với `vi.stubEnv("VITE_REAL_SERVICES", "")` chỉ
  `studentFlowKeys.projects` được gọi; với `"auth,work"` chỉ `workKeys.projects` được gọi (đếm
  request MSW); khi chat **đóng**, không có request nào trong hai nhóm này phát sinh từ chat;
  trong lúc `status === "loading"`, hỏi "mở dự án Thư viện" → `needs_context` "đang tải", không
  điều hướng.
- **Test đóng chat giữa lúc xử lý** (mục 5.5 luật 5): gửi "mở Kanban dự án này", đóng chat ngay
  (`isOpen === false`) trước khi adapter trả → tin trả lời vẫn được ghi vào hội thoại, `location`
  **không** đổi; mở lại chat thấy thẻ hành động "Đi đến" và bấm thẻ thì điều hướng bình thường.
  Cùng kịch bản với "mở dự án Thư viện" (tên cần danh sách dự án): kết quả vẫn là `ready`/thẻ chứ
  không phải "đang tải", vì kho danh sách giữ bản chụp cuối khi chat đóng (mục 5.7).
- **Test ngữ cảnh** (mục 6): rời `/projects/:id/board` sang `/my-work` → `useAiPageContext()`
  không còn trả ngữ cảnh dự án cũ (kể cả trước khi route mới đăng ký).
- **Xong khi**: mọi đích trong registry mở đúng route và không vượt quyền.
- **Trạng thái F3: `Đã triển khai`** (test: `navigation/intentMatcher.test.ts`, `navigation/resolver.test.ts`,
  `AiNavigation.test.tsx`, `data/directorySources.test.tsx`, và phần điều hướng trong `useAiChat.test.tsx`,
  `aiChatReducer.test.ts`; chưa smoke trên trình duyệt thật). Khác bản kế hoạch ban đầu, có lý do:
  - Thêm `useAiNavigation` (giải ý định, `go()`, `isOpen()` đọc qua ref), `navigation/resolverEnv.ts`,
    `navigation/navigationState.ts` và `lib/chatMessages.ts` (dựng tin nhắn). `useAiChat(navigation)` nhận
    `resolve/go/isOpen`; quyết định "tự mở trang hay chỉ để thẻ" nằm trong hàm thuần `settleReply` để test được.
  - `mockChatAdapter` trả `MockChatReply` (`messages` hoặc `command`), gọi `resolve` **sau** độ trễ với ngữ
    cảnh lúc gửi; thẻ `navigation` đóng sẵn mã đã xác minh (`projectId`/`courseId`) vào ý định nên bấm muộn
    không mở sang dự án khác. Bấm thẻ/lựa chọn gọi `useAiChat.activate()`: giải lại quyền với ngữ cảnh hiện tại.
  - Nguồn danh sách dự án/lớp là `data/AiProjectDirectory` và `data/AiCourseDirectory`, chỉ mount khi chat
    mở (lớp: chỉ tài khoản giảng viên); kho giữ bản chụp cuối khi chat đóng và bị xóa khi đổi tài khoản.
  - `go()` đóng khung modal (lớp phủ, toàn màn hình) **trước** khi điều hướng, cột và cửa sổ nổi thì không.
  - Đích `projectInfo` trả `unavailable` khi Work chưa thật (route tự chuyển về bảng công việc); gợi ý
    "Xem thành viên dự án này" chỉ hiện khi Work thật, nếu không thì gợi ý "Mở backlog".
  - Chưa có ở F3 (thuộc F4): bộ theo dõi focus, `id` cho 4 khu vực của trang thông tin dự án, cờ
    `issueOpenedInApp` dùng khi mở `?issue=` (đã có trong `buildAiNavigationState`, chưa có test hành vi).
  - **Kết quả rà soát F3 (Opus)**: không có P0/P1. Đã sửa: (P2) nguồn danh sách dự án/lớp dựng lại theo `user.id`
    (`key`) nên đổi tài khoản trong phiên không để kho kẹt ở "đang tải"; (P2) bỏ đích `courseTeam` vì không có
    trang nào của sinh viên cung cấp `courseId` cho ngữ cảnh (đích luôn trả "không ở trong lớp nào"), thêm lại
    khi có nguồn lớp của sinh viên; (P3) "mở dự án Kanban" hiểu Kanban là tên dự án khi từ khóa đứng ngay sau
    "dự án"/"lớp"; khóa danh sách lựa chọn theo mã dự án/lớp; nút thẻ/lựa chọn dùng `aria-disabled` để focus
    không rơi về đầu trang; bỏ trường `issueKey` thừa của `AiPageContext`; hai test "đóng chat giữa chừng"
    dùng độ trễ lớn nhất (600 ms) làm mốc thay vì 200 ms; test đường dẫn an toàn đếm số đích đã giải được.

### F4 — Điều hướng sâu, chất lượng, nghiệm thu

- `focusTargets.ts`, `useAiFocusWatcher` trong `AiAssistantMount`, thêm `id`/`tabIndex={-1}` cho 4
  khu vực ở mục 7.2, deep link `?issue=`, xử lý thất bại. **Không** làm nút Hoàn tác.
- Rà trợ năng (bàn phím, `Esc`, thứ tự focus, nhãn), responsive 3 điểm gãy,
  `prefers-reduced-motion` (thêm stub `window.matchMedia` vào `src/test/setup.ts`, hiện chưa có).
- **Test focus** (`AiDeepNavigation.test.tsx`): "mở thành viên dự án" → `/info` + `#project-members`
  nhận focus; mã công việc → `?issue=`; phần tử không xuất hiện trong hạn chót → tin
  `Đã mở trang nhưng chưa tìm thấy phần bạn cần.`, không báo thành công; Back trả về đúng trang trước.
- **Test state router**: trước khi điều hướng đặt `state = { aiNavigation, issueOpenedInApp: true }`
  → sau khi focus xong, `location.state` còn `issueOpenedInApp: true` và không còn `aiNavigation`.
- **Test thứ tự đóng → điều hướng** (mục 7.3): ở bề rộng mobile, mở chat (Sheet) rồi ra lệnh điều
  hướng → khung chat đóng **trước** khi `location.pathname` đổi (kiểm bằng thứ tự
  `queryByRole("dialog")` biến mất rồi mới tới route mới); sau đó `document.activeElement` là khu
  vực đích, không bị giữ trong Sheet; mở chat lại thấy nguyên hội thoại. Ở bề rộng docked, chat
  **không** đóng khi điều hướng.
- **Test quyền khu vực**: MEMBER hỏi "lưu trữ dự án" → `forbidden`, **không** đổi route; cờ AI
  tắt → hỏi "rủi ro dự án" trả `unavailable`; focus target không có trong allowlist → bỏ qua.
- **Hồi quy**: toàn bộ vitest + `pnpm build`; kiểm `AuthenticatedLayout`, Kanban kéo thả, các AI
  Dialog cũ.
- **Smoke thủ công** trên dev server, có **đo** bằng DevTools: ở 1536px / 1440px / 1280px mở khung
  chat trên Board, ghi lại `getBoundingClientRect().width` của vùng board và số cột nhìn thấy; nếu
  số đo lệch bảng ở mục 3.1 thì sửa ngưỡng `1536px` theo số đo thật. Thêm 1024px và 390px.
- **Xong khi**: đạt mục 10, báo cáo ghi rõ phần nào kiểm bằng test, phần nào chỉ smoke tay.
- **Trạng thái F4: `Một phần`** (điều hướng sâu, focus và tin lỗi trang đích `Đã triển khai` có test; mục 7.6 chỉ phủ trang dự án và trang lớp của giảng viên, xem 10.1).
  - `navigation/focusTargets.ts` (allowlist ánh xạ khu vực → `id`), `hooks/useAiFocusWatcher.ts` chạy trong
    `AiAssistantMount`; trang `/projects/:id/info` có `id` + `tabIndex={-1}` + `scroll-mt-24` cho 4 khu vực
    (`project-overview`, `project-archive`, `project-risk`, `project-members`).
  - Watcher chờ bằng `MutationObserver` (`childList`, `subtree`) với hạn 5 giây; hộp thoại còn trong trang, kể cả
    đã đóng và đang chạy hiệu ứng đóng, vẫn chặn; sau khi gỡ thì chờ một lượt `setTimeout(0)` trước khi focus;
    dọn khóa `aiNavigation` kể cả khi lần điều hướng không kèm khu vực focus; giữ `hash` của URL khi dọn state;
    cờ "đã xử lý" chỉ đặt khi dọn state nên an toàn với `StrictMode`.
  - `useAiChat` thêm `notify(text)` để watcher báo kết quả vào hội thoại dưới dạng tin hệ thống (`status`); câu
    đọc ra không có tiền tố "Trợ lý:" vì đó không phải lời trợ lý. `systemStatus` nằm trong `lib/chatMessages.ts`.
  - `src/test/setup.ts` thêm stub `window.matchMedia` và `Element.prototype.scrollIntoView` (jsdom không có).
  - `globals.css` thêm kiểu `[data-ai-highlight="on"]` (vòng sáng bằng token `--ring`, chuyển 200ms; giảm chuyển
    động đã được xử lý toàn cục).
  - Test mới: `useAiFocusWatcher.test.tsx` (12), `AiDeepNavigation.test.tsx` (9, chế độ dịch vụ thật; gồm ca khu vực không xuất hiện và thông báo khi chat toàn màn hình đã đóng).
  - **Rà soát F4**: bản Opus bị giới hạn lượt gọi (429) nên đã nhờ một lượt rà soát độc lập khác thay thế; chưa có
    bản của Opus. Kết quả: không có P0/P1. Đã sửa (P2): watcher coi hộp thoại đã đóng nhưng chưa gỡ khỏi trang là
    vẫn đang chặn, và sau khi gỡ thì chờ thêm một lượt `setTimeout(0)` để Radix trả focus về nút mở xong rồi mới
    focus khu vực đích (test dùng `Dialog` thật có `DialogTrigger`; đã thử phá logic này thì test thất bại). Hai hạn
    chế còn lại sau rà soát (vùng thông báo khi chat modal đóng; khóa `aiNavigation` còn trong lịch sử khi rời trang
    giữa chừng) đã được sửa, xem mục 10.1.
- Chạy sau lần sửa cuối: `pnpm typecheck`, `pnpm lint`, vitest toàn bộ 144 tệp / 1611 test, `pnpm build`.

## 10. Tiêu chí nghiệm thu

1. Hai chế độ gắn cạnh / bong bóng, chuyển qua lại không mất hội thoại.
2. Hội thoại nhiều lượt với adapter giả lập, có loading/lỗi/thử lại.
3. Giữ nguyên hội thoại khi đổi route; không unmount theo `Outlet`.
4. Registry đích đến khớp bảng route thật; không URL nào dựng từ nội dung hội thoại.
5. Bốn nhánh lệnh / câu hỏi / mơ hồ / phủ định xử lý đúng mục 5.1; không có nút Hoàn tác.
6. Kiểm quyền frontend theo `canUseTeacherSpace`, `isStudentAccount`, `SYSTEM_ADMIN`, vai trò dự
   án; fail closed khi danh sách chưa tải, dữ liệu thiếu trường, hoặc quyền bị thu hồi; thẻ hành
   động giải lại quyền lúc bấm.
7. Yêu cầu bất đồng bộ theo đúng mục 5.5: kết quả về đúng hội thoại, không điều hướng khi ngữ
   cảnh đã đổi, bỏ kết quả khi đổi tài khoản.
8. Mở đúng trang và focus đúng khu vực cho 4 mục trong allowlist; chat ở dạng chặn tương tác đóng
   trước khi focus mà không mất hội thoại; dọn `aiNavigation` khỏi router state nhưng giữ các khóa
   khác; deep link công việc dùng lại `useIssueParam`.
9. Bàn phím dùng được toàn bộ; vùng chạm ≥44px; `role="status"` thông báo kết quả; tôn trọng
   `prefers-reduced-motion`.
10. Không sửa backend, AI Service, `contracts/`, Docker, `.env`.
11. Không hồi quy: `pnpm typecheck`, `pnpm lint`, vitest toàn bộ, `pnpm build` đều sạch.
12. Báo cáo phân biệt rõ `Đã triển khai` (có test) và `Chưa xác minh` (chỉ smoke tay), kèm số đo
    bề rộng board ở mục F4.

### 10.1. Kết quả nghiệm thu (F4)

| # | Tiêu chí | Trạng thái | Bằng chứng |
|---|---|---|---|
| 1 | Hai chế độ, chuyển qua lại không mất hội thoại | `Đã triển khai` | `AiChatPresentation.test.tsx`; `AiChatConversation.test.tsx` (giữ tin nhắn và bản nháp khi đổi chế độ) |
| 2 | Hội thoại nhiều lượt, loading/lỗi/thử lại | `Đã triển khai` | `AiChatConversation.test.tsx`, `useAiChat.test.tsx`, `aiChatReducer.test.ts` |
| 3 | Giữ hội thoại khi đổi route | `Đã triển khai` | `AiChatPresentation.test.tsx` (đổi route), `AiDeepNavigation.test.tsx` (sau điều hướng và đóng/mở lại) |
| 4 | Registry khớp route thật, không URL dựng từ nội dung hội thoại | `Đã triển khai` | `resolver.test.ts` (mọi đường dẫn dựng ra đều qua kiểm tra đường dẫn an toàn) |
| 5 | Bốn nhánh lệnh / câu hỏi / mơ hồ / phủ định, không nút Hoàn tác | `Đã triển khai` | `intentMatcher.test.ts`, `AiNavigation.test.tsx` |
| 6 | Kiểm quyền frontend, fail closed, giải lại quyền khi bấm | `Đã triển khai` | `resolver.test.ts`, `AiNavigation.test.tsx`, `AiDeepNavigation.test.tsx` (thành viên không vào được khối lưu trữ) |
| 7 | Yêu cầu bất đồng bộ đúng mục 5.5 | `Đã triển khai` | `useAiChat.test.tsx`, `AiNavigation.test.tsx` |
| 8 | Mở đúng trang, focus đúng 4 khu vực, đóng khung modal trước, dọn state, deep link công việc | `Đã triển khai` | `AiDeepNavigation.test.tsx`, `useAiFocusWatcher.test.tsx` |
| 9 | Bàn phím, vùng chạm ≥44px, `role="status"`, `prefers-reduced-motion` | `Một phần` | Có test: axe không lỗi, `Esc`, `Alt+Shift+A`, thông báo `role="status"`, cuộn không hiệu ứng khi giảm chuyển động. `Chưa xác minh`: vùng chạm 44px chỉ qua lớp `min-h-[var(--control-height)]`, chưa đo bằng trình duyệt; chưa thử bằng trình đọc màn hình |
| 10 | Không sửa backend, AI Service, `contracts/`, Docker, `.env` | `Đã triển khai` | Các commit F1–F4 chỉ chạm `apps/web/` và `docs/web/` (kiểm bằng `git show --name-only`) |
| 11 | Không hồi quy | `Đã triển khai` | `pnpm typecheck`, `pnpm lint`, vitest toàn bộ (144 tệp, 1611 test), `pnpm build` đều sạch; `build` chỉ còn cảnh báo kích thước chunk có từ trước |
| 12 | Báo cáo phân biệt có test / chỉ smoke tay, kèm số đo board | `Đã triển khai` | Bảng này và bảng đo bên dưới |

Mục 7.6 `Một phần` (xem mục 7.6): chỉ có tin lỗi cho trang dự án và trang lớp của giảng viên. Các trang khác
(ví dụ trang chặn quyền riêng như quản lý dự án) chưa báo vào hội thoại. Phần thất bại có sẵn: khu vực focus
không xuất hiện sau 5 giây, và bị hộp thoại khác chặn tới hết hạn (cả hai đều báo lại, không báo thành công).

Đã xử lý hai hạn chế phát hiện khi rà soát F4:

- Khung chat modal đóng để điều hướng thì vùng `role="status"` trong khung biến mất. `AiAssistantMount` giữ một vùng
  thay thế khi khung đóng (khung modal làm phần ngoài nó thành `aria-hidden`, nên khi mở vẫn phải dùng vùng trong
  khung). Test: `AiDeepNavigation.test.tsx`, ca khung toàn màn hình.
- Khóa `aiNavigation` được gỡ khỏi mục lịch sử ngay khi nhận yêu cầu; yêu cầu đang chờ nằm trong một `ref` và bị bỏ khi
  người dùng sang trang khác, nên Back hay tải lại không chạy lại việc focus. Test: `useAiFocusWatcher.test.tsx`.

### 10.2. Số đo bề rộng board (smoke trên dev server)

Đo bằng Chromium headless (Windows) qua giao thức DevTools, dữ liệu mô phỏng, đăng nhập `leader@utask.test`,
trang `/projects/project-nexus/board` (4 cột Kanban). "Board" là `getBoundingClientRect().width` của vùng
chứa các cột; "đủ cột" là số cột nằm trọn trong vùng đó. Không có cửa sổ nào tràn ngang trang.

| Bề rộng cửa sổ | Dạng chat | Board khi đóng chat | Board khi mở chat | Cột đủ (đóng → mở) |
|---|---|---|---|---|
| 1920px | cột 400px | 1632px | 1232px | 4 → 4 |
| 1600px | cột 400px | 1312px | 912px | 4 → 3 |
| **1536px** | cột 400px | 1248px | **848px** | 4 → 3 |
| 1535px | lớp phủ | 1247px | 1247px | 4 → 4 |
| 1440px | lớp phủ | 1152px | 1152px | 4 → 4 |
| 1280px | lớp phủ | 992px | 992px | 3 → 3 |
| 1024px | lớp phủ | 736px | 736px | 2 → 2 |
| 1023px | toàn màn hình | 975px | 975px | 3 → 3 |
| 390px | toàn màn hình | 327px | 327px | 1 → 1 |

Kết luận: số đo khớp bảng ở mục 3.1 (1536px mở chat còn đúng 848px = 3 cột trọn vẹn; 1535px chuyển sang lớp
phủ và board giữ nguyên), nên **giữ ngưỡng 1536px**. Chưa sửa gì theo số đo. Chưa xác minh: trình duyệt thật
của người dùng, chạm trên thiết bị di động thật, và chế độ dịch vụ thật (chỉ đo ở chế độ dữ liệu mô phỏng).

## 11. Ngoài phạm vi

LLM thật, API hội thoại, lưu hội thoại trong database, streaming, AI tự tạo/sửa công việc, voice,
điều khiển DOM tùy ý, mở URL ngoài allowlist. Khi cần một API chưa có, **ghi blocker** vào mục 7
của `docs/web/plans/frontend-completion-plan.md`, không tự thêm endpoint.

**Yêu cầu backend của đợt này: không có.** Toàn bộ chạy bằng dữ liệu giả lập ở frontend.
