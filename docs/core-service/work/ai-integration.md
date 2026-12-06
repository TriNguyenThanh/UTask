# Tích hợp AI — Cung cấp quyền và ngữ cảnh từ Miền Work

Tài liệu đặc tả 3 endpoint nội bộ tại [`apps/core-service`](../../../apps/core-service/README.md) (bí danh mạng Docker `http://work-service:8000`) phục vụ kiểm tra quyền truy cập và cung cấp ngữ cảnh giới hạn (context) cho `ai-service` và `integration-service`.

- **Hợp đồng chuẩn:** [`contracts/api/work-ai-context-v1.yaml`](../../../contracts/api/work-ai-context-v1.yaml) (được tham chiếu bởi [`contracts/api/work-service.yaml`](../../../contracts/api/work-service.yaml))
- **Cấu hình khóa gọi nội bộ:** `AI_WORK_SERVICE_KEY` dùng chung với AI; `WORK_SERVICE_KEYS` chỉ giữ key của Integration (xem [Vận hành Core Service](../operations.md))
- **Tài liệu liên quan:** [ADR-005](../../system/adr/005-integration-work-ai-contracts.md) · [Checkpoint AI](../../ai-service/checkpoint.md) · [Miền Work](README.md)

Khi có thay đổi về đường dẫn, schema hoặc mã lỗi, cần cập nhật đồng bộ hợp đồng, provider, consumer và kiểm thử hợp đồng; không tự ý bổ sung trường ngoài schema.

## 1. Phạm vi hiện tại và cách thay đổi

Đội Work sở hữu endpoint, xác thực actor, quyền trên target, truy vấn và tính
chỉ số. AI chỉ đọc context để tạo proposal; không được ghi Task/Project hoặc
đọc trực tiếp Work DB. Chỉ Integration được gọi GitHub API.

Provider đọc nội bộ hiện có ba endpoint: AI authorize `ai.analyze`, AI đọc context và
Integration authorize `github.read`. Bên cạnh đó, Work đã triển khai luồng xác minh và áp dụng kế hoạch chat AI công khai (`/api/work/projects/{project_id}/chat-plans/apply/` và `GET /receipt/`) qua adapter [`ai.py`](../../../apps/core-service/infrastructure/ai.py) (`RemoteChatPlans`, gọi `POST /api/ai/v1/internal/chat/plans/{plan_id}/verify` với `AI_WORK_SERVICE_KEY` + Bearer actor) và dịch vụ thực thi nguyên tử [`ai_plans.py`](../../../apps/core-service/apps/projects/services/ai_plans.py). Khi thay đổi endpoint hoặc dữ liệu, giữ
thứ tự phối hợp sau: cập nhật contract; cập nhật provider/consumer; cập nhật
contract test; cập nhật URL/key config; rồi xác minh runtime với service thật.
Không xem source/test đơn lẻ là bằng chứng triển khai staging/production.

Khi xác minh lại kế hoạch vượt ngân sách đọc dữ liệu, adapter giữ mã
`BUDGET_EXCEEDED` và HTTP 422, kèm hướng dẫn chia kế hoạch nhỏ hơn; không
đổi lỗi này thành `VALIDATION_ERROR` chỉ vì cùng HTTP 422. Adapter cũng nhận
phản hồi AI cũ `RATE_LIMITED`/429 với `details.reason=BUDGET_EXCEEDED` và
chuẩn hóa về cùng kết quả. Phân loại lỗi AI hiện hành ở
[kết nối AI Service](../../ai-service/service-integration.md#lỗi-và-dữ-liệu).

**Đã triển khai trong source:** adapter ưu tiên mã nguyên nhân trước HTTP:
`CONTEXT_TOO_LARGE`/422, `CONTEXT_INVALID`/502,
`CONTEXT_UNAVAILABLE` và `AUTH_UNAVAILABLE`/503, `PLAN_INVALID`/422,
`WORKFLOW_TIMEOUT`/504. `CONTEXT_STALE` vẫn đổi thành `VERSION_CONFLICT`/409;
giữ xử lý `PLAN_EXPIRED`, `PLAN_MISMATCH` và budget cũ. Chỉ mã
`INVALID_INPUT`/`VALIDATION_ERROR` rõ ràng mới thành lỗi nhập liệu; body rỗng,
HTML hoặc mã lạ cùng HTTP 422/404/409 thành `AI_DEPENDENCY_UNAVAILABLE`/503.
`SERVICE_AUTHENTICATION_FAILED` từ AI cũng thành lỗi phụ thuộc 503 và không
cho thử lại; phản hồi 401/403 của máy chủ cũ vẫn giữ từ chối để bảo vệ quyền.

Envelope Core giữ năm trường gốc, `error.details` vẫn là mảng. Metadata tùy
chọn `error.reason`, `error.retryable`, `error.request_id` giữ cả giá trị
`false`; thiếu không đồng nghĩa có thể thử lại. Request ID ưu tiên trace
hiện tại của Core. Chỉ phát `Retry-After` khi có thời gian chờ hợp lệ và cho
phép thử lại; budget/dung lượng quá lớn luôn không cho thử lại nguyên yêu cầu.
Thông báo lỗi dùng câu tiếng Việt cố định, không chuyển tiếp chẩn đoán từ AI.

Ba API này không thay thế luồng connect/disconnect repository, receipt,
consumer sự kiện. Nếu cần GitHub connected thật, triển khai
các điều kiện riêng trong
[hướng dẫn Work–Integration](../../integration-service/work-service-integration-guide.md).
Không đưa proposal apply, Kafka projection mới hoặc specialist agent vào phạm vi này.

## 2. Xác thực và quyền dùng chung

Mọi lời gọi AI→Work qua REST đều phải gửi cả Bearer actor và service key; không
có chế độ tắt service key, kể cả local. Luồng mock trong development/test dùng
fixture và không gọi HTTP nên không cần service key trong lần chạy đó.
Integration→Work cũng cần cả hai header.

```http
Authorization: Bearer <JWT hiện hành của actor>
X-Service-Key: <key của đúng caller>
```

Service key xác định service gọi; Bearer xác định người dùng. Cả hai luôn bắt buộc
đối với provider Work hiện tại. Không nhận `actor_id` từ body và không dùng JWT
của service thay cho actor. Kiểm tra session bị thu hồi theo cơ chế Work hiện hành; lỗi
nguồn xác minh quyền không được biến thành cho phép.

Tái dùng quyền đọc Project: membership phải `ACTIVE`, hoặc quyền teacher
được Work xác minh qua Classroom. Không áp điều kiện Leader/quyền ghi cho
thao tác chỉ đọc AI. Với Task/Sprint, Work phải resolve Project và kiểm target
thuộc đúng scope trước khi trả dữ liệu. Target không tồn tại hoặc actor không
được đọc trả `404`, không tiết lộ tài nguyên. Không tin quyền đã kiểm ở lần gọi trước.

Tham chiếu source có thể tái dùng (trong `apps/core-service`):

- [JWT/session authentication](../../../apps/core-service/common/authentication.py),
  [Identity interface nội bộ](../../../apps/core-service/apps/accounts/interface.py).
- [read_project_scope, visible_project và readable_project](../../../apps/core-service/apps/projects/queries/projects.py).
- [read_context_snapshot](../../../apps/core-service/apps/projects/queries/context.py)
  và [kiểm thử hợp đồng & tích hợp Work](../../../apps/core-service/tests/contract/test_external_team_contracts.py).

Snapshot hiện có là query nội bộ với chunks/checksum, không phải REST API AI.
Chỉ tái dùng logic scope/lọc dữ liệu phù hợp; không trả nguyên snapshot,
snapshot ID, chunks hoặc checksum thay cho `ContextDocument`. Endpoint mới
không ghi snapshot, outbox hay dữ liệu nghiệp vụ.

Luồng hiện tại: query chụp dữ liệu thuần và version dưới barrier Project;
view gọi `ContextDocumentSerializer` để lọc nội dung, giới hạn danh sách/byte
và tạo response. Serializer không đọc DB. Authorize Integration dùng
`readable_project` chung, không phụ thuộc module context AI. Schema context
được khai báo trực tiếp bằng extension `drf-spectacular`, không tạo proxy rồi
ghi đè schema; chi tiết và kiểm chứng ở kế hoạch triển khai.

## 3. API hiện được triển khai

### 3.1. AI kiểm quyền target

`POST /api/v1/internal/ai/targets/{target_type}/{target_id}/authorize`

Chỉ caller `ai`. `target_type` viết thường; ID là UUID. Ví dụ body cho Project:

```json
{"action":"ai.analyze","intent":"chat_context"}
```

| Intent | Target được chấp nhận |
| --- | --- |
| `chat_context` | `project` |

Response `200` dùng envelope Work, có `Cache-Control: no-store`:

```json
{
  "success": true,
  "data": {
    "target_type": "project",
    "target_id": "11111111-1111-4111-8111-111111111111",
    "action": "ai.analyze",
    "allowed": true
  }
}
```

Chỉ `allowed: true` rõ ràng mới cấp quyền. Body sai action, intent hoặc cặp
intent/target không hợp lệ phải bị từ chối; không tự đổi target. Dữ liệu trong
`data` phải khớp request và schema, không trả object Project đầy đủ.

### 3.2. AI đọc context

`GET /api/v1/internal/ai/targets/{target_type}/{target_id}/contexts/{domain}`

Chỉ caller `ai`; không nhận body. Mỗi lần đọc tự kiểm quyền, kể cả sau khi
POST authorize vừa thành công. Endpoint cung cấp chín domain để chat đọc dữ liệu theo Project; `chat_context` chỉ
được authorize với target `project`.

| Target | Domain hỗ trợ |
| --- | --- |
| `project` | `project`, `tasks`, `task`, `team`, `progress`, `sprints`, `sprint`, `comments`, `permissions` |
| `task` | `task`, `project`, `team`, `progress` |
| `sprint` | `project`, `team`, `progress` |

Work tự ánh xạ Task/Sprint sang Project. Không nhận `project_id` khác do AI
chọn để mở rộng scope. Với target Project, `task`, `sprint` và `comments`
nhận ID đối tượng bắt buộc và Work xác minh đối tượng thuộc Project đó.

Query chỉ nhận các tham số theo domain sau; tham số thừa, lặp lại, sai kiểu
hoặc không hợp lệ bị từ chối:

| Domain | Query được phép |
| --- | --- |
| `tasks` | `search`, `state_id`, `assignee_id`, `sprint_id`, `priority`, `is_blocked`, `due_date_from`, `due_date_to`, `page`, `page_size` |
| `task` | `task_id` |
| `sprints` | `page`, `page_size` |
| `sprint` | `sprint_id` |
| `comments` | `task_id`, `page`, `page_size` |
| `progress` | `sprint_id` tùy chọn |
| `project`, `team`, `permissions` | Không có |

Phân trang mặc định trang 1, 20 mục; `page` tối đa 1000 và `page_size` tối đa
50. Các danh sách lồng nhau bị giới hạn 100 mục và response tối đa 65.536 byte;
response danh sách phân trang vượt giới hạn trả `422` để caller giảm `page_size`.
Trường được bổ sung trong các context cũ là tùy chọn để giữ tương thích.
Progress theo Sprint đã đóng được đánh dấu stale theo snapshot, không đại diện
cho tiến độ hiện hành.

Trả JSON `ContextDocument` trực tiếp, **không bọc `success/data` của Work**;
header `Cache-Control: no-store`. Ví dụ progress của Project không có task:

```json
{
  "domain": "progress",
  "as_of": "2026-10-21T03:00:00Z",
  "status": "available",
  "source_version": "42",
  "data": {
    "metrics": [],
    "blocked_tasks": [],
    "completed_tasks": 0,
    "total_tasks": 0,
    "as_of": "2026-10-21T03:00:00Z"
  },
  "warning": null
}
```

Timestamp trong ví dụ chỉ minh họa, không dùng cố định trong fixture smoke
thật. `as_of` phải phản ánh thời điểm dữ liệu, dạng RFC 3339 có múi giờ.

### 3.3. Integration kiểm quyền đọc GitHub

`POST /api/v1/internal/integration/projects/{project_id}/authorize`

Chỉ caller `integration`, Bearer actor và key Integration→Work; phải từ chối
key của AI dù cùng actor. Body cố định:

```json
{"action":"github.read"}
```

Response `200` dùng envelope Work:

```json
{
  "success": true,
  "data": {
    "project_id": "11111111-1111-4111-8111-111111111111",
    "action": "github.read",
    "allowed": true
  }
}
```

Đây là quyền đọc Project hiện hành, không phải xác nhận repository đã connect
hoặc user đã consent GitHub. Integration tự kiểm tra mapping/consent rồi mới
trả GitHub context. AI không gọi trực tiếp endpoint này và không tự kiểm quyền
GitHub bằng Work key; AI vẫn kiểm `ai.analyze` và lấy progress từ Work.

Lưu ý consumer Integration hiện phân biệt: `200` với `allowed: false` thành
access denied; HTTP khác `200` thành Work unavailable. Không giả định Work
`404` sẽ được Integration ánh xạ thành `403`. Cả hai trường hợp đều phải
fail-closed, không trả context. Không đổi quy tắc che giấu target của Work
chỉ để làm smoke thành công.

## 4. Dữ liệu, phiên bản và giới hạn

### Shape theo domain

Tạo serializer riêng, chỉ xuất trường trong contract; không serialize model
hoặc profile nguyên khối. Mọi trường required phải có mặt, kể cả trường nullable.

| Domain | Dữ liệu cần ánh xạ |
| --- | --- |
| `project` | `id`, `name`, `description`, `goals` từ `target_goals`, `deadline` từ `end_date`, cùng `tasks` và `sprints` dạng summary. `goals` là chuỗi, không phải mảng. |
| `task` | `id`, `project_id`, `title`, `description` đã strip HTML, `status` dạng chuỗi, `priority` dạng chuỗi, `deadline` từ `due_date`, `estimate_points` từ `story_points`, `dependencies` là mảng UUID, `acceptance_criteria` là chuỗi. Không trả object state/dependency. |
| `team` | `members` chỉ có `user_id`, `capacity`, `workload`; thêm tổng `capacity`, `workload`. Không có display name, email, avatar hay GitHub identity. |
| `progress` | `metrics` gồm `name/value/unit/observed_at`, `blocked_tasks` dạng task summary, `completed_tasks`, `total_tasks`, `as_of`. Work tự tính, không gọi AI để sinh chỉ số. |

Task summary gồm `id/title/status`; chỉ thêm `priority/deadline/estimate_points`
theo schema. Sprint summary gồm `id/name/status/deadline`, status là
`DRAFT/ACTIVE/COMPLETED`. Deadline là ngày `YYYY-MM-DD` hoặc `null`;
estimate là số không âm hoặc `null`, không thay missing estimate bằng số 0
nếu quy tắc Work chưa quy định. Các trường text dài tối đa theo contract,
không đưa HTML hoặc secret trong nội dung vào response.

Quy tắc scope và chỉ số:

- Loại task deleted/archived và thành viên không `ACTIVE`; cô lập Project.
- Progress Project dùng toàn bộ task active thuộc Project, không chỉ 100 task
  được đưa vào summary. Khi target Task, resolve scope Project tương ứng.
- Progress Sprint dùng scope Sprint, không dùng toàn Project. Tái dùng
  [scope query](../../../apps/core-service/apps/sprints/queries/scope.py): membership
  hiện hành cho Sprint `DRAFT/ACTIVE`; khi hỗ trợ đọc Sprint `COMPLETED` phải
  giữ quy tắc snapshot bất biến của Work, không tự dựng lại từ task hiện tại.
- Tái dùng công thức trong
  [work-metrics-v1](../../../apps/core-service/apps/projects/metrics.py). Ghi rõ
  cách xử lý mẫu số 0, task bị chặn, thiếu estimate và chia workload nhiều assignee
  trong test/provider docs; không tạo công thức riêng cho AI.

Quy tắc triển khai `team` và `tasks` cho ngữ cảnh chat: `capacity` lấy `weekly_capacity` theo giờ/tuần;
`workload` là điểm ước lượng còn lại của task cấp gốc, loại `COMPLETED/CANCELLED`,
phân bổ bằng `allocate_points` hiện có. Ngoài ra, trên intent `chat_context`,
`team` bổ sung `display_name`, `role`, `status` và các bộ đếm task vô hướng theo
từng thành viên (`assigned_task_count`, `completed_task_count`, `in_progress_task_count`,
`unstarted_task_count`, `blocked_task_count`, `overdue_task_count`) bằng một truy
vấn tổng hợp trên `TaskAssignment` (cùng mốc ngày `Asia/Ho_Chi_Minh`); domain
`tasks` hỗ trợ tham số `include_details=false` để lược bỏ `description`,
`acceptance_criteria` và `dependencies` khi cần liệt kê/thống kê trang gọn. Task
thiếu estimate phải được báo qua `partial/warning`, không được coi là đã biết
đầy đủ khối lượng.
[Dashboard query](../../../apps/core-service/apps/projects/queries/dashboard.py)
chưa loại task `COMPLETED/CANCELLED` khỏi phép phân bổ này; cần lọc đúng scope
cho context AI, không sửa ngầm ý nghĩa dashboard. Schema team chưa có trường unit;
ghi đơn vị qua `warning` và tài liệu, giữ nguyên shape consumer đang dùng.
Không lấy workload chia capacity hoặc gọi hai giá trị là cùng đơn vị.
Quy tắc này **đã triển khai và có provider tests**. Không thêm `unit` ngoài schema hoặc tự quy đổi
story points thành giờ.

### Source version và thời điểm

| Context | `source_version` |
| --- | --- |
| Project, team, progress theo Project | Chuỗi `Project.event_sequence`, ví dụ `"42"` |
| Task | Chuỗi `Task.version` |
| Progress theo Sprint đang mở | Chuỗi `sprint.version:project.event_sequence`, ví dụ `"3:42"` |
| Progress theo Sprint đã đóng | Phiên bản Sprint kèm `cut_project_sequence` của snapshot; không dùng Project sequence hiện tại cho payload lịch sử |

Project/team đọc qua target Task/Sprint vẫn dùng phiên bản Project. Đọc dữ
liệu và phiên bản nhất quán; không trả phiên bản mới với payload cũ.
Với Sprint đã đóng, thiết kế provider giữ `captured_at`, trả `stale` và warning
về dữ liệu lịch sử; không ghép summary task hiện tại vào totals snapshot.
AI hiện từ chối context `stale`; không coi đây là luồng phân tích dữ liệu hiện hành
đã hỗ trợ. Xem giới hạn snapshot và checklist trong kế hoạch triển khai.
`as_of` không thay thế `source_version`. AI mặc định từ chối context quá 300
giây hoặc timestamp tương lai quá 30 giây; đồng bộ đồng hồ môi trường.

### Kích thước và trạng thái

JSON UTF-8 sau serialize tối đa **65536 byte**, không phải 65536 ký tự.
Mỗi mảng tối đa 100 mục; chọn thứ tự ổn định. Khi giới hạn summary/dependency/
member hoặc rút gọn nội dung, phải báo `partial` và warning rõ ràng, không
âm thầm cắt rồi gắn `available`. Counts và metrics vẫn tính toàn bộ scope.
Nếu không tạo được document đúng schema trong giới hạn, trả lỗi `422`,
không trả JSON cắt ngang hoặc protocol phân trang/chunks mới.

`ContextDocument` luôn có `domain/as_of/status/source_version/data/warning`:

| Status | Quy tắc |
| --- | --- |
| `available` | Đủ context đúng shape; `warning` có thể `null`. Project rỗng vẫn có dữ liệu hợp lệ với mảng/count rỗng, không mặc định là missing. |
| `partial` | Dữ liệu đúng typed shape nhưng thiếu một phần; bắt buộc warning không rỗng, tối đa 500 ký tự. |
| `missing` | Context thực sự không có; không đủ thỏa required context của workflow. Không dùng để che permission denied hoặc lỗi nguồn. |
| `stale` | Dữ liệu cũ; AI trả `CONTEXT_STALE`, không coi là trạng thái hiện tại. |
| `unavailable` | Không lấy được context; AI coi là lỗi retryable, không thay bằng fixture. |

Required context của AI: backlog cần `project`, decomposition cần `task`, risk
cần `progress`; chỉ `available/partial` hợp lệ. Giới hạn 100 cũng áp dụng
`metrics`, `blocked_tasks`, `dependencies`, không chỉ task/sprint summary.

## 5. Mã lỗi và an toàn

| HTTP Work | Ý nghĩa / yêu cầu |
| --- | --- |
| `400` | Target/domain/body hoặc cặp intent/target không hợp lệ. |
| `401` | Actor/Bearer không hợp lệ hoặc session không còn hiệu lực. |
| `403` | Service key sai, thiếu hoặc không đúng caller. |
| `404` | Target không tồn tại hoặc actor không được đọc. |
| `422` | Context vượt giới hạn và không thể trả document hợp lệ. |
| `429`, `503` | Lỗi tạm thời; không được trả allowed=true hoặc dữ liệu giả. |

Lỗi dùng `WorkErrorEnvelope` hiện hành. AI ánh xạ `401` thành
`AUTHENTICATION_REQUIRED`/401, `403` thành `CONTEXT_UNAVAILABLE`/503 không
thử lại, `404` thành `TARGET_ACCESS_DENIED`/403. Timeout/lỗi kết nối, `429`
và `503` cho phép thử lại; không suy rộng cho mọi `5xx`. Payload sai
schema và `409` không được retry như lỗi tạm thời. Không redirect sang login
hoặc trả HTML. Không fallback fixture khi quyền thật bị từ chối.

Không log Bearer, service key, raw context hoặc nội dung task. Log metadata
đủ truy vết request/trace, caller/domain, status, duration, payload size;
giữ nội dung text là dữ liệu không đáng tin, không phải chỉ thị cho agent.
Provider phải lọc PII/secret, không dựa hoàn toàn vào bộ lọc prompt của AI.

## 6. Cấu hình phối hợp với AI và Integration

Hướng dẫn cấu hình end-to-end, file Compose, Identity key, thứ tự rollout và
giới hạn xác minh được tập trung tại
[kết nối AI Service với các service khác](../../ai-service/service-integration.md).
Phần dưới đây giữ contract và map chi tiết riêng của Work.

`WORK_SERVICE_KEYS` **đã được Work đọc trong settings** cho caller Integration;
map này không chứa khóa AI. Caller AI dùng riêng `AI_WORK_SERVICE_KEY`, cùng
giá trị được cấu hình ở AI và Core để xác thực hai chiều. Default rỗng không
cấp quyền cho Integration hoặc AI.
`WORK_SERVICE_KEYS` được dùng cho xác thực Integration→Work; caller này dùng
map mới hoặc fallback `WORK_INTEGRATION_INBOUND_KEYS` đang có. Nếu cùng khai
báo thì hai bộ key phải khớp, không lấy hợp danh sách. JSON sai hoặc cấu hình
xung đột đóng quyền. Receipt hiện hữu dùng bộ key Integration hiệu lực nhưng
vẫn key-only; hai API authorize mới cần thêm Bearer. AI→Work dùng riêng
`AI_WORK_SERVICE_KEY`, không lấy key AI từ `WORK_SERVICE_KEYS`. Key được so
sánh an toàn, không ghi log.
Các secret Integration phải riêng theo chiều, inject qua secret store/Compose;
không commit giá trị thật. Key Integration cần tuân thủ giới hạn định dạng
của Integration (ít nhất 32 ký tự ASCII hợp lệ).

| Bên giữ key gửi | Phải khớp bên nhận |
| --- | --- |
| AI/Core: `AI_WORK_SERVICE_KEY` | AI và Work cùng kiểm tra khóa này theo chiều gọi tương ứng; mọi request AI→Work qua REST còn phải có Bearer actor và quyền hiện hành |
| Integration: `INTEGRATION_WORK_SERVICE_KEY` | Work: một key trong `WORK_SERVICE_KEYS["integration"]` |
| AI: `AI_INTEGRATION_SERVICE_KEY` | Integration: một key trong `INTEGRATION_SERVICE_KEYS["ai"]` |

Key Work→Integration cho connect là chiều khác, xem guide Work–Integration;
không tái sử dụng key trên. `INTEGRATION_WORK_URL=http://work-service:8000`.
Các URL bên dưới dùng DNS nội bộ, không dùng prefix gateway `/api/work`.
Gateway phải tiếp tục chặn route internal.

`Settings.authorization_urls` và `Settings.context_urls` giữ nguyên tên thuộc tính
Python để adapter sử dụng; URL mặc định được quản lý trong
[`apps/ai-service/src/config.py`](../../../apps/ai-service/src/config.py), không đặt
trong `.env` hoặc `infra/env/ai-service.env`. Nếu topology thay đổi, cập nhật map
trong `config.py`. `authorization_urls` cần đủ ba đích `project`, `task`, `sprint`;
`context_urls` cần đủ mười cặp Work của request v1 theo contract. Chat dùng
target URL nội bộ hiện có rồi gọi route context mở rộng theo Project, không
thêm cặp URL hoặc biến môi trường. Khởi tạo `Settings` trực tiếp
trong test vẫn có thể truyền các thuộc tính này. Các biến môi trường URL cũ
`AI_IDENTITY_BASE_URL`, `AI_AUTHORIZATION_URLS` và `AI_CONTEXT_URLS` không còn
nằm trong `.env.example` hay mapping Compose vào container.

Chỉ hai placeholder `{target_type}` và `{target_id}` được hỗ trợ; không dùng
`{domain}` hoặc `{project_id}`. Khi đủ điều kiện bật GitHub, thêm key
`Settings.context_urls["project:github_activity"]` trong `config.py` trỏ tới
`http://integration-service:8000/api/v1/internal/projects/{target_id}/github/context`.
URL này là cấu hình source; xác nhận port theo Compose của môi trường trước khi
dùng. Giữ `AI_GITHUB_CONTEXT_ENABLED` và `AI_INTEGRATION_SERVICE_KEY` trong cấu
hình môi trường theo pipeline hiện hành.

Chạy thật phải tắt mock (`MOCK_TEST=false`), dùng JWT Identity còn hiệu lực
và target có quyền thật. API, worker, dispatcher và beat AI phải nhận cùng
map/key; staging/production fail startup khi thiếu cấu hình Work bắt buộc.
Health check thành công không chứng minh các endpoint này hoạt động.

Giữ `AI_GITHUB_CONTEXT_ENABLED=false` đến khi Work authorization, Integration
smoke và release gate thật đạt. Phía Integration cũng cần các flag tương
ứng theo [guide AI–Integration](../../integration-service/ai-service-integration-guide.md).
GitHub chỉ được cấp cho risk Project với focus phù hợp; Sprint không gọi
Integration dù focus có `github_activity`. Tắt GitHub không tắt risk analysis:
AI vẫn dùng Work progress và trả limitation.

## 7. Kiểm thử và bàn giao

Work cần có unit test cho mỗi nhánh mới và provider contract test bằng
PostgreSQL thật; mock consumer AI không thay thế việc này.

- Authorization: đúng caller/key; key xoay vòng; thiếu/sai header; actor hết
  hạn/revoked; member active/removed; teacher; outsider; target không tồn tại;
  intent/target sai; membership bị thu hồi giữa authorize và GET.
- Scope: giữ domain của request v1 và hỗ trợ chín domain chat trên target Project;
  Task/Sprint/Comment khác Project không làm lộ dữ liệu; query được allowlist
  theo domain, không nhận body hoặc tham số mở rộng scope.
- Shape: response authorize dùng envelope, context không envelope; UUID/date/
  version đúng; nullable khác missing; task HTML đã strip; không PII/secret.
- Giới hạn: phân trang 50/51, page 1000/1001; nested list 100/101; text Unicode
  sát 65.536 byte; danh sách quá lớn trả 422; partial có warning; thứ tự ổn
  định; counts/metrics không bị tính trên mảng đã cắt.
- Metrics: mẫu số 0, blocked/deadline/thiếu estimate, nhiều assignee; scope
  Sprint hiện hành và snapshot Sprint đã đóng; đơn vị capacity/workload rõ ràng.
- Read-only: không mutation, snapshot mới, outbox hoặc side effect; nguồn lỗi
  fail-closed, error/log không chứa credential hoặc raw payload.

Checklist nghiệm thu liên service:

1. Work bàn giao route chạy được, cấu hình caller, bộ test provider và quy tắc
   mapping/metric/đơn vị; contract vẫn khớp AI consumer.
2. Trên môi trường test/staging, dùng actor/Project thật chạy qua gateway AI:
   enqueue → dispatcher → worker → Work context → terminal result. Kiểm tra
   ba intent, partial, missing, stale và deny; không chỉ gọi health endpoint.
3. Nếu bật GitHub: có connection/consent hợp lệ, kiểm tra connected/partial/
   missing/stale/deny; xác nhận Sprint risk không gọi Integration.
4. Chạy evaluation/release gate theo quy trình phát hành đã chọn và lưu báo cáo;
   đối chiếu tình trạng runtime trong [checkpoint AI](../../ai-service/checkpoint.md);
   chỉ đổi trạng thái tài liệu sang **Đã triển khai** cho phần đã có bằng chứng.

Provider Work đọc context và Work apply chat plan (`RemoteChatPlans` + thực thi nguyên tử + biên nhận `IdempotencyRecord`) đã có trong source và test hợp đồng trên PostgreSQL (`FakeChatPlans` / mock HTTP ở adapter); khi môi trường chưa đủ key/URL/dependency thật hoặc chưa chạy nghiệm thu xuyên container với LLM thật thì giữ
trạng thái nghiệm thu runtime là **Chưa xác minh**. Không né blocker bằng đọc
DB Work, bỏ kiểm quyền hoặc bật fixture trong staging.
