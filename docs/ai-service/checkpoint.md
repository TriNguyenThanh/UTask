# Checkpoint AI Service — 02/12/2026

## Mục đích bàn giao

Checkpoint này ghi nhận trạng thái tại thời điểm rà soát tài liệu. Nó không thay
thế kiến trúc hoặc API contract. Kiến trúc được mô tả tại
[trang kiến trúc](architecture.md); kết nối service tại
[trang tích hợp](service-integration.md); luồng request tại
[vòng đời request](request-lifecycle.md).

## Source và cấu hình đã xác nhận

- Branch: `feat/ai-service`.
- Commit source hiện tại: `411e6224bc53a107a8deff251e141962cf32aceb`.
- Worktree có backend chat, contract, context mock, test và tài liệu mới;
  chưa commit. Plan chatbot có sẵn trước lần triển khai được giữ nguyên.
- API nhận `POST /api/ai/v1/requests` và cung cấp GET trạng thái. Các intent
  trong contract v1 là `backlog_generation`, `task_decomposition` và
  `risk_analysis`.
- Source có persistence PostgreSQL, delivery dispatcher, Redis/Celery worker,
  ADK workflow, context tools và completion inbox/listener. Migration mới
  `0005_chat_plans` nối sau bốn migration pipeline v1.
- Source xác minh JWT RS256 và session Identity; Work authorization/context và
  Integration GitHub context có adapter trong source.
- `AI_WORK_SERVICE_AUTH_ENABLED` mặc định `false` trong Settings, trong khi
  Work contract yêu cầu Bearer actor và service key. Môi trường tích hợp Work
  phải bật cờ và cung cấp key caller `ai`.
- Không tìm thấy Kafka client/consumer trong `apps/ai-service/src`; không mô tả
  Kafka như một phần của luồng request hiện tại. Event/projection chỉ xem xét
  khi có use case và contract riêng.

Các mục trên được xác nhận bằng source và contract trong checkout; chúng không
chứng minh runtime Identity, Work, Integration hoặc nhà cung cấp LLM ở staging/
production đã được nghiệm thu.

## Backend chatbot với context mock

**Đã triển khai trong phạm vi AI Service, sử dụng mock context**:

- API lượt chat nhận/trả trạng thái, hủy và SSE; ba loại kết quả trả lời,
  làm rõ, kế hoạch. Source tại
  [`chat_routes.py`](../../apps/ai-service/src/api/chat_routes.py).
- Mười domain tools giới hạn Project, quyền, phiên bản, phân trang, byte,
  freshness và số lần gọi; fixture Task/Sprint/team/comments/permissions/
  progress/GitHub. Source tại
  [`chat_tools.py`](../../apps/ai-service/src/context/chat_tools.py).
- ADK runtime có ngân sách, kiểm tra bằng chứng context, sửa output giới hạn,
  dọn session và chặn ghi transcript vào telemetry/log SDK.
- Kế hoạch Task/Sprint/Comment bất biến, bản xem trước trước/sau, phụ thuộc,
  owner/Project, digest, phiên bản nguồn, TTL; repository PostgreSQL và API
  verify nội bộ. Source tại
  [`chat_plans.py`](../../apps/ai-service/src/application/chat_plans.py).
- Contract [AI Chat v1](../../contracts/api/ai-chat-v1.yaml) được xuất từ
  route/model thật; cấu hình đi qua `.env.example` và mapping AI hiện có.

**Một phần so với toàn bộ plan chatbot**: chỉ backend AI và dữ liệu mẫu.
Work apply/receipt/transaction nhiều action, adapter Work tiêu thụ verify
chat, frontend chat/duyệt và REST context chat mở rộng **Chưa triển khai trong
phạm vi này**. Route `verify-proposal` mà adapter Work v1 đang gọi vẫn là
khoảng trống riêng; API verify chat không tự lấp khoảng trống đó.

**Chưa xác minh**: chất lượng hiểu ngôn ngữ tự nhiên, suy luận ngày, phân giải
tên trùng và nội dung đề xuất với LLM thật; gateway/SSE và tích hợp Work/
Identity/Integration thật cho luồng chat mới. Các test model giả chứng minh
ngân sách/schema/nhánh xử lý, không chứng minh chất lượng model.

Chat chỉ bật trong development/test với `MOCK_TEST=true`; một process API
giữ lượt tạm trong RAM. Mất process/TTL phải gửi lại, không phục hồi hội
thoại. Chỉ kế hoạch cấu trúc lưu bền vững ở AI. Xem
[vòng đời chat](request-lifecycle.md#lượt-chat-tạm-thời) và
[cấu hình context mẫu](service-integration.md#context-cho-chat-mock).

## Bằng chứng gần nhất

Lần triển khai 02/12/2026 chạy toàn bộ suite AI Service bằng môi trường uv
tách biệt: **742 passed, 0 skipped**, gồm PostgreSQL 17, Redis 7/Celery thật,
migration upgrade/downgrade và so sánh ORM schema, ADK Runner thật với model
giả. Test chat có HTTP → application → ADK → context mock → PostgreSQL thật,
kiểm tra không lưu transcript vào request v1. Một cảnh báo tính năng schema
tool thử nghiệm của SDK. Ruff check/format và xuất/đối chiếu contract đều đạt.

Image `utask/ai-service:chat-backend` build đạt, khởi động migration/API với
chat mock trên database test; `/healthz` trả 200 và request chat chưa xác
thực trả 401 bằng tiếng Việt. Compose local/staging/standalone kiểm tra
`config --quiet` đạt. Không recreate stack của người dùng hoặc triển khai
staging. Kiểm tra nguồn chỉ giới hạn AI và dependency path liên quan, không
phải review toàn repository.

`apps/ai-service/.agent/TASKS.md` ghi thay đổi cấu hình môi trường AI ngày
24/11/2026, kèm kết quả kiểm tra của lần thay đổi đó. Log ghi chưa recreate
container và chưa nghiệm thu PostgreSQL/Redis/LLM runtime sau thay đổi. Lượt
refactor tài liệu này không chạy test hoặc thay đổi source/configuration.

Biên bản runtime ngày 22/10/2026 ghi Work, Identity và Classroom thật đã qua
các kiểm tra quyền/session/context; AI adapter đạt 24 kiểm tra runtime. Trong
bốn request LLM qua pipeline khi đó, một request phân rã Task thành công và ba
request timeout quanh 30 giây. Deadline workflow sau đó được nâng lên tối đa
300 giây theo task log ngày 21/11; chưa có biên bản chạy lại live evaluation
sau thay đổi này. Không dùng kết quả timeout cũ để kết luận về deadline hiện tại.
Xem [biên bản Work–AI tại commit 889346e](https://github.com/TriNguyenThanh/UTask/blob/889346ef19c7b9fb12b367decd7fb07592b2fe1c/docs/project-service/ai-context-staging-validation-20261022.md).

## Việc tiếp theo

1. Xác minh issuer/JWKS và kiểm tra phiên với Identity ở môi trường đích.
2. Chạy kiểm tra quyền và context với Work/Integration thật; xác nhận key AI→Work
   được bật và đồng bộ.
3. Chạy workflow qua gateway với model được pin; đánh giá chất lượng đầu ra
   (evaluation) và độ trễ theo contract phát hành.
4. Nghiệm thu retention, khôi phục completion và vận hành lỗi delivery trên
   database/broker của môi trường đích.
5. Dọn tham chiếu biến legacy `AI_CREDENTIAL_KEY` ngoài phạm vi AI runtime theo
   task hạ tầng riêng nếu biến này còn được giữ trong cấu hình dùng chung.
6. Hoàn thiện contract/apply/receipt tại Work cho kế hoạch chat; triển khai
   frontend, adapter context thật và nghiệm thu các trường hợp trong plan.

## Tài liệu

Tài liệu AI Service đã được gom thành bốn chủ đề và README điều hướng. Contract
API vẫn nằm trong `contracts/api/`; `apps/ai-service/AGENTS.md` và routing của
skill AI trỏ tới cấu trúc mới. Tài liệu bàn giao liên service nằm trong tài
liệu của service sở hữu từng contract, không thuộc kiến trúc AI.
