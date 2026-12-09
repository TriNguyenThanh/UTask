# User Story 3 — UI automation bằng Playwright Python

## Phạm vi và mức bằng chứng

Bộ này dùng cùng framework với `../user_story_2`: pytest, Playwright Chromium,
Page Object và Vite local. Chỉ bổ sung file trong thư mục `user_story_3`.

**Đây là UI automation trên HTTP giả lập, KHÔNG phải E2E full-stack.** Browser
render ứng dụng thật và thao tác qua role/label thật. `network_fixtures.py` trả dữ
liệu qua Playwright `page.route`, không gọi Docker, GitHub hay LLM, không chèn DOM,
không viết state React/localStorage để giả làm thao tác thành công. Dữ liệu và request
mỗi ca độc lập; route API ngoài hợp đồng fixture bị chặn và làm teardown thất bại.
Không dùng fixture của các file `test_*.py` khác.

Đã đối chiếu hai chế độ của Web:

- Demo MSW: `apps/web/src/mocks/handlers.ts:43-55`,
  `apps/web/src/lib/featureFlags.ts:8-9`; dự án demo có ID không phải UUID nên không
  phù hợp để gửi chat (`AgentChatWorkspace.tsx:214-215`).
- Adapter thật: `apps/web/src/lib/config/services.ts:10-27`; yêu cầu bật cả `auth`
  khi bật service khác. Suite đặt `VITE_REAL_SERVICES=auth,classroom,work,integrations`,
  `VITE_ENABLE_MOCKS=false`, `VITE_API_BASE_URL=''` rồi giả lập biên HTTP đúng contract.
  Cách này kiểm được `RealGitLinks`, repository và chat thật, không nhầm với màn demo.
- `vite.config.ts:14-31,43-45` proxy `/api`; suite không gửi đến backend ngoài ý muốn
  (proxy trỏ cổng loopback đóng, mọi API hợp lệ phải được fixture phục vụ).

Chạy PASS ở đây **không chứng minh** phân quyền Backend, DB/activity/outbox thật,
webhook, quyền GitHub, AI stub/LLM hay SSE xuyên gateway hoạt động. Các case có
Test Level gốc là API chỉ được bổ sung phần UI tương ứng, không thay thế API test.

## Cách chạy

Từ gốc repository; cần dependency Web đã cài theo `apps/web/package.json`:

```bash
uv venv --python python3 tests/e2e/user_story_3/.venv
uv pip install --python tests/e2e/user_story_3/.venv/bin/python -r tests/e2e/requirements.txt
tests/e2e/user_story_3/.venv/bin/python -m playwright install chromium
python3 -m py_compile tests/e2e/user_story_3/*.py

tests/e2e/user_story_3/.venv/bin/python -m pytest tests/e2e/user_story_3 \
  -c tests/e2e/user_story_3/pytest.ini \
  --junitxml=tests/e2e/user_story_3/reports/junit.xml
```

Thêm `--us3-headed` để trình diễn, `-k TC_US3_03_014` để chạy một hành vi.
Không chạy song song bằng xdist vì server dùng một cổng. Server được tạo/dừng theo
phiên; suite từ chối cổng đang bận thay vì mượn nhầm server khác.

### WSL với dependency Web phía Windows: dùng cầu nối loopback

Browser phải mở `http://127.0.0.1:5176`, **không** mở HTTP qua IP host Windows:
loopback là secure context để `crypto.randomUUID` hoạt động. Giữ ba terminal riêng:

```bash
# Terminal 1, từ apps/web; WSLENV bắt buộc để Node Windows nhận đúng chế độ API.
export VITE_ENABLE_MOCKS=false
export VITE_REAL_SERVICES=auth,classroom,work,integrations
export VITE_API_BASE_URL=''
export VITE_API_PROXY_TARGET=http://127.0.0.1:9
export WSLENV="${WSLENV:+$WSLENV:}VITE_ENABLE_MOCKS:VITE_REAL_SERVICES:VITE_API_BASE_URL:VITE_API_PROXY_TARGET"
node.exe node_modules/vite/bin/vite.js --host 0.0.0.0 --port 5176 --strictPort

# Terminal 2, WSL: cầu nối TCP, chỉ lắng nghe loopback, không sửa HTML hay API.
WIN_HOST=$(ip route show default | awk '{print $3}')
python3 - "$WIN_HOST" <<'PY'
import select
import socket
import socketserver
import sys

class Forward(socketserver.BaseRequestHandler):
    def handle(self):
        with socket.create_connection((sys.argv[1], 5176)) as remote:
            peers = {self.request: remote, remote: self.request}
            while True:
                readable, _, _ = select.select(list(peers), [], [])
                for source in readable:
                    data = source.recv(65536)
                    if not data:
                        return
                    peers[source].sendall(data)

class LoopbackServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

with LoopbackServer(("127.0.0.1", 5176), Forward) as server:
    server.serve_forever()
PY

# Terminal 3, từ gốc repository:
E2E_US3_BASE_URL="http://127.0.0.1:5176" \
  tests/e2e/user_story_3/.venv/bin/python -m pytest tests/e2e/user_story_3 \
  -c tests/e2e/user_story_3/pytest.ini -q
```

Trong phiên kiểm chứng hiện tại, cầu nối tương đương đã được chuẩn bị ở
`/tmp/loopback_proxy.py`; lệnh chạy là
`python3 /tmp/loopback_proxy.py "$WIN_HOST" 5176 5176`. Nếu Vite/cầu nối đã được
khởi động, **chỉ chạy lệnh pytest**, không mở thêm server trùng cổng. Dừng các
terminal do mình khởi động bằng Ctrl+C; không dừng server người khác đang dùng.
Không cần cờ Chromium bỏ bảo mật, polyfill `crypto`, Docker hoặc sửa dependency Web.

| Biến | Mặc định | Ý nghĩa |
| --- | --- | --- |
| `E2E_US3_VITE_PORT` | `5176` | Cổng riêng; cố ý từ chối `5174` và `5175` |
| `E2E_US3_NODE` | `node` | Node chạy Vite; dùng đường dẫn tuyệt đối nếu PATH khác |
| `E2E_US3_BASE_URL` | chưa đặt | URL server US3 đã chủ động khởi động; bỏ qua tự chạy/dừng Vite |
| `E2E_HEADED` | chưa đặt | `1` để hiện browser; tương đương `--us3-headed` |

Đây là biến của test runner, không thêm biến triển khai sản phẩm. Không cần
`E2E_FIXTURES_FILE` hoặc seed DB. Tài khoản demo chỉ dùng làm dữ liệu fixture, không
phải thông tin đăng nhập môi trường thật. Ảnh từng ca và log Vite ở `reports/`
(artifact local); JUnit sinh theo lệnh trên. Các thư mục `.venv/`, `__pycache__/`
và `reports/` không phải mã nguồn bàn giao.

## Ánh xạ ca kiểm thử

Tên test chứa nguyên case ID; marker `case_id` phục vụ báo cáo pytest/JUnit.

| Case ID | File / hành vi UI | Phạm vi |
| --- | --- | --- |
| `TC_US3_01_014` | `test_ai_proposals_ui.py`: Member gửi yêu cầu, đọc phản hồi, Backlog không đổi | UI trên phản hồi `answer`; không bịa happy-path Member tạo subtask AI |
| `TC_US3_02_016` | Cùng file: Leader xem plan nháp trước xác nhận | UI, chưa tạo công việc |
| `TC_US3_02_009` | Cùng file: Leader bấm Áp dụng, nhận receipt, thấy task trong Backlog | Bổ sung UI cho case API; request/receipt giả lập |
| `TC_US3_02_011`, `TC_US3_01_007` | Cùng file: Member không được thấy nút Áp dụng dành cho Leader | `xfail(strict=True)` do thiếu UI guard; không bấm Apply bằng Member |
| `TC_US3_03_014` | `test_task_blocking_ui.py`: Member được giao / Leader đánh dấu, viền và badge đỏ, lý do script là văn bản | 2 biến thể; listener phát hiện dialog XSS |
| `TC_US3_03_015` | Cùng file: tự block rồi unblock, reload Board và xem detail | Độc lập thứ tự case; không còn cảnh báo/lý do |
| `TC_US3_03_005` | Cùng file: lý do rỗng / khoảng trắng / tab không gửi PATCH | 3 biến thể UI; không bao phủ payload thiếu/null của API |
| `TC_US3_04_016` | `test_github_workspace_ui.py`: thêm PR thủ công | `skip` do chưa có form; không gọi API thay cho UI |
| `TC_US3_04_009` | Cùng file: xem URL GitHub và xác nhận candidate có sẵn | Bổ sung UI; không tuyên bố webhook tạo candidate |
| `TC_US3_04_013` | Cùng file: hủy dialog không DELETE, xác nhận mới gỡ, reload giữ kết quả | Bổ sung UI; không xác minh GitHub ngoài |
| `TC_US3_05_015` | Cùng file: Leader xem trạng thái/kho/nhánh, mở picker; Member xem Mã nguồn nhưng bị chặn Cài đặt | 2 bài test; không gửi yêu cầu đổi kho |
| `TC_US3_05_003` | Cùng file với biến thể Member của `TC_US3_05_015` | Bổ sung UI cho quyền kết nối, không thay kiểm tra 403 Backend |

## Selector và route đã đối chiếu

- `/projects/:projectId/board`, `/backlog`, `/code`, `/settings`:
  `features/projects/components/RealProjectLayout.tsx:80-88,216-236`.
- `article[data-issue-key]`, `Thao tác cho US3-1`, menu `Đánh dấu bị chặn…` /
  `Bỏ đánh dấu bị chặn`: `IssueCard.tsx:110-118`,
  `hooks/useIssueMover.tsx:275,287-304`; label `Lý do` và role `alert`:
  `components/feedback/ReasonDialog.tsx:77-96`.
- Badge `Bị chặn`, `text-rose-700`, `border-rose-300`, tooltip lý do:
  `IssueCard.tsx:44-55,117`; dialog `Chi tiết issue …`,
  `#issue-status-select`, lý do trong `<dd>`: `IssuePanel.tsx:483-489,709-712`.
- `Mở UAssistant`, dialog `UAssistant` / `UAssistant Đang trả lời` khi bận,
  `#agent-chat-message`, `Tin nhắn cho UAssistant`, `Gửi`, `Ẩn UAssistant`:
  `AgentChatWorkspace.tsx:241,328-336,344-368,503-546`. Kiểm trạng thái xử lý ở
  badge `header [role=status]`, đồng thời kiểm nút `Hủy lượt` hiện;
  không dùng locator status chung vì footer cũng có status (`459-477`).
  Region `Đề xuất thay đổi`, `Đề xuất · v1`, `Áp dụng`, receipt:
  `ChatPlanCard.tsx:417-430,726-766`.
- List `Liên kết GitHub`, anchor GitHub, `Xác nhận liên kết …`, `Gỡ liên kết …`:
  `RealGitLinks.tsx:42-45,74-103`; dialog `Gỡ liên kết GitHub?`: dòng 110-117.
- Region `Repository GitHub`, `Đã kết nối`, `Đổi repository`, `Ngắt kết nối`:
  `ProjectRepositorySection.tsx:44-80`; dialog `Chọn repository GitHub`, combobox
  `Tài khoản GitHub`, `Chọn nhom-nexus/nexus`: `RepositoryPickerDialog.tsx:73-76,103-138`.
- Login dùng `Email trường học`, `Mật khẩu`, `Đăng nhập` như Page Object gốc
  `../pages/login_page.py:16-23`; Member bị chặn Cài đặt theo
  `routes/RequireProjectManagePermission.tsx` và test hiện có
  `RealProjectRepository.test.tsx:184-188`.

Các path source không ghi tiền tố nằm dưới `apps/web/src/` hoặc
`apps/web/src/features/projects/` theo tên file. Không dùng `data-testid` tự bịa.

## Khoảng trống UI phát hiện được

1. **Chưa triển khai thêm liên kết thủ công**: `RealGitLinks.tsx:61-103` chỉ xem,
   xác nhận và gỡ. `TC_US3_04_016` skip; không đánh đồng test xem/xác nhận với test thêm.
2. **Chưa lọc Apply theo vai trò ở giao diện**:
   `AgentChatWorkspace.tsx:427-435` luôn truyền `session.apply`,
   `ChatMessages.tsx:188-203` chuyển tiếp, `ChatPlanCard.tsx:726-738` luôn render nút.
   Assertion yêu cầu nút vắng mặt dùng strict-xfail. Điều này không chứng minh lỗi
   vượt quyền Backend (Backend vẫn kiểm quyền).
3. **Một phần validation lý do**: `ReasonDialog.tsx:18` giới hạn 3–500 ký tự;
   Backend serializer cho 1–10000. Suite không giả định hai biên này giống nhau.
4. Repository quản lý ở **Cài đặt**, không phải Thông tin; Member bị chặn cả trang
   Cài đặt (`RealProjectRepository.test.tsx:184-188`) nhưng vẫn xem tab Mã nguồn.
5. Chưa có cảnh báo khi đổi kho: `ProjectRepositorySection.tsx:70-80,91-106`
   mở picker trực tiếp; chỉ ngắt kết nối có dialog cảnh báo. Không kiểm thử giả rằng
   cảnh báo đổi kho đã tồn tại. Không kiểm pipeline webhook tự đề xuất hay PR merge tự Done.

## Kết quả thực thi

- Sau sửa cuối: `python3 -m py_compile tests/e2e/user_story_3/*.py` **PASS**.
- Đã chạy đúng lệnh:

  ```bash
  E2E_US3_BASE_URL="http://127.0.0.1:5176" tests/e2e/user_story_3/.venv/bin/python -m pytest tests/e2e/user_story_3 -c tests/e2e/user_story_3/pytest.ini -q
  ```

- Kết quả thật: **13 passed, 1 skipped, 1 xfailed, 0 failed, 0 teardown errors**
  trong **16,52 giây**, tổng 15 test.
- Skip: `TC_US3_04_016`, chưa có form thêm liên kết thủ công. Xfail strict:
  `TC_US3_02_011` / `TC_US3_01_007`, Member vẫn thấy Apply. Không nới assertion
  quyền Backend hoặc dùng xfail che lỗi fixture/selector.
- Đã bổ sung GET plan nháp theo `lib/api/chat/endpoints.ts:68-76` và
  `publicChatPlanSchema`; progress/burndown theo
  `apps/core-service/apps/sprints/serializers/reports.py:4-46` và
  `apps/web/src/lib/api/work/dto.ts:143-184`. Không còn route chưa phục vụ trong
  lần chạy này.
- Nguyên nhân lần chạy IP host cũ thất bại đã được giải quyết bằng **cầu nối
  loopback + WSLENV**, không sửa sản phẩm, không chèn polyfill `crypto` và
  không cài lại dependency Web. Server/cầu nối của phiên chính được giữ nguyên.
- Ảnh từng ca nằm trong `reports/`. Lệnh `-q` trên không xuất JUnit; XML có sẵn
  từ lần chạy cũ không đại diện kết quả này. Muốn xuất mới, thêm
  `--junitxml=tests/e2e/user_story_3/reports/junit.xml` ở lần chạy tiếp theo.
- Đây vẫn chỉ là UI automation với HTTP fixture, **không phải E2E full-stack**;
  không suy ra Backend, DB, webhook, GitHub hoặc LLM thật đã PASS.
