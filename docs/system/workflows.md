# Các luồng nghiệp vụ

**Trạng thái: Thiết kế mục tiêu.** Các luồng theo
[baseline](architecture-baseline.md), không xác nhận đã tích hợp runtime.

## Đăng ký và đăng nhập

```text
User → Web → Nginx → Identity API → Identity DB
                     ← JWT access token + refresh token
```

Service khác xác thực token, kiểm tra quyền tài nguyên và không đọc Identity DB.

## Tạo lớp, nhóm và project

```text
Teacher → Classroom → Classroom DB + outbox → publisher → Kafka
User → Work → Classroom API (nếu cần xác minh nhóm)
            → Work DB + outbox → publisher → Kafka
```

Classroom sở hữu lớp/nhóm/GroupMember; Work sở hữu Project/ProjectMember.
Liên kết nhóm–project chỉ dùng ID tham chiếu, không foreign key xuyên service.

## Sprint, task và tiến độ

```text
User → Work API → Work DB + outbox → publisher → Kafka
                  └── công thức/quy tắc tiến độ → dashboard qua Work API
```

Không tạo service riêng cho Project, Task, Sprint, Comment hoặc tiến độ trong
baseline ban đầu. Dashboard không cần AI để tính và hiển thị chỉ số.

## GitHub

Theo [ADR-004](adr/004-integration-github-account-ownership.md), user liên
kết GitHub cá nhân trực tiếp qua Integration; mapping và credential thuộc
Integration. Identity chỉ xác thực Bearer qua `GET /users/me` hiện có. Luồng
OAuth/GitHub App bên dưới vẫn là thiết kế mục tiêu; hiện đã có lưu trữ mapping
và API đọc/thu hồi, chưa có OAuth/provider adapter.

```text
User → Integration → GitHub user consent / account mapping
User → Work → Integration → GitHub App installation / repository connection
GitHub webhook → Integration: verify signature + chống lặp + chuẩn hóa
               → Integration DB + outbox → publisher → Kafka
Đồng bộ theo lịch / retry → Redis → Celery worker của Integration → GitHub
```

Integration là service duy nhất gọi GitHub API.

## Yêu cầu AI qua hội thoại

```text
User → AI chat API → xác minh Identity và quyền Project qua REST Work
     → lượt tạm trong RAM → ADK agent → domain tools → context Work
     → answer / clarification / plan
Plan cấu trúc → PostgreSQL AI
Client → GET lượt / SSE / hủy / đọc hoặc sửa plan
Work → AI internal verify plan/version/digest (chưa áp dụng nghiệp vụ)
```

Không còn API request-analysis, dispatcher, Redis broker hoặc Celery worker
của AI. AI chỉ đề xuất; Work apply kế hoạch chat và Web chatbox **Chưa triển
khai**. Lịch sử migration và dữ liệu request cũ vẫn được giữ. Xem
[kiến trúc AI](../ai-service/architecture.md) và
[vòng đời chat](../ai-service/request-lifecycle.md).

## Thông báo

```text
Domain event → Kafka → Notification consumer → Notification DB
                       └── Redis → Celery worker → email
```

In-app và email là kênh ban đầu; Web Push thuộc giai đoạn sau. Thông báo
không liên quan AI vẫn hoạt động khi AI lỗi.
