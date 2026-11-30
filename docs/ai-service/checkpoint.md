# Checkpoint AI Service — 28/11/2026

## Mục đích bàn giao

Checkpoint này ghi nhận trạng thái tại thời điểm rà soát tài liệu. Nó không thay
thế kiến trúc hoặc API contract. Kiến trúc được mô tả tại
[trang kiến trúc](architecture.md); kết nối service tại
[trang tích hợp](service-integration.md); luồng request tại
[vòng đời request](request-lifecycle.md).

## Source và cấu hình đã xác nhận

- Branch: `feat/ai-service`.
- Commit source hiện tại: `411e6224bc53a107a8deff251e141962cf32aceb`.
- Worktree có thay đổi tài liệu và routing AI Service trong lần refactor này;
  chưa commit.
- API nhận `POST /api/ai/v1/requests` và cung cấp GET trạng thái. Các intent
  trong contract v1 là `backlog_generation`, `task_decomposition` và
  `risk_analysis`.
- Source có persistence PostgreSQL, delivery dispatcher, Redis/Celery worker,
  ADK workflow, context tools và completion inbox/listener. Có bốn migration
  từ `0001_request_pipeline` đến `0004_terminal_retention`.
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

## Bằng chứng gần nhất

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

## Tài liệu

Tài liệu AI Service đã được gom thành bốn chủ đề và README điều hướng. Contract
API vẫn nằm trong `contracts/api/`; `apps/ai-service/AGENTS.md` và routing của
skill AI trỏ tới cấu trúc mới. Tài liệu bàn giao liên service nằm trong tài
liệu của service sở hữu từng contract, không thuộc kiến trúc AI.
