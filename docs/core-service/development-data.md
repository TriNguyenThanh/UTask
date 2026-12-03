# Dữ liệu mẫu Core cho phát triển

**Đã triển khai:** [core.json](../../mock-data/core.json) chứa dữ liệu Identity,
Classroom và Work; [seed_core.py](../../mock-data/seed_core.py) nạp thủ công bằng
Django trong một giao dịch PostgreSQL. Script chỉ chấp nhận cấu hình
`config.settings.development` hoặc `config.settings.test` và yêu cầu database đã
chạy migration. Container vẫn khởi động theo [quy trình vận hành](operations.md),
không tự nạp dữ liệu mẫu.

## Dữ liệu được tạo

| Miền | Đối tượng |
| --- | --- |
| Identity | Bảo đảm 3 `GlobalRole` theo định nghĩa hiện có; tạo 8 `User`, mỗi tài khoản kèm `UserProfile`, `UserGlobalRole` và `EmailAddress` chính đã xác minh. |
| Classroom | 1 `Course`, 1 `ClassSection` đang mở, 1 `ClassTeacher` chính, 6 `Enrollment` đang hoạt động, 1 `StudyGroup`, 5 `GroupMember` (4 đang hoạt động, Huy đã rời nhóm), 1 `GroupJoinRequest` chờ duyệt của Mai, 1 `GroupTopicProposal` đã duyệt. |
| Liên kết nhóm–dự án | 1 `Project`, 1 `GroupProjectLink`, 5 `ProjectMember` khớp thành viên nhóm và phiên bản nguồn. |
| Công việc | 6 `State` gồm đủ nhóm trạng thái và đúng 1 mặc định; 2 `Epic`, 3 `Label`, 3 `Sprint`, 25 `Task` (gồm 3 công việc con), 22 `SprintTask`, 15 `TaskAssignment`, 25 `TaskLabel`, 8 `TaskRelation`. |
| Cộng tác | 23 `Comment` (22 bình luận task và 1 phản hồi giảng viên trên dự án), 9 `CommentMention`. |

Tài khoản được tạo bằng [UserManager](../../apps/core-service/apps/accounts/managers.py),
mật khẩu được băm bằng cơ chế hiện hành. `Site` do migration tạo được giữ nguyên;
script không thay domain, tên hoặc cấu hình OAuth. Không tạo `SocialAccount` vì
bộ mẫu không giả lập tài khoản đã liên kết nhà cung cấp OAuth.

Không chèn dữ liệu phiên/token, xác nhận email, kiểm toán, hàng đợi sự kiện,
biên nhận chống lặp, lịch sử hoạt động, tệp đính kèm hay liên kết GitHub. Các bảng
runtime sẽ phát sinh qua thao tác thật sau khi nạp. Phần `development` có trạng
thái `CONNECTED` trong mock AI không tạo kết nối GitHub thật cho Core.

## Tài khoản và các ID chính

| Email đăng nhập | Vai trò và kịch bản |
| --- | --- |
| `admin@mock.utask.test` | `SYSTEM_ADMIN` |
| `teacher@mock.utask.test` | `TEACHER`, giảng viên chính của lớp và người tạo môn học |
| `minh@mock.utask.test` | `STUDENT`, trưởng nhóm và dự án |
| `nam.backend@mock.utask.test` | `STUDENT`, thành viên đang hoạt động, tên hiển thị Nam |
| `nam.frontend@mock.utask.test` | `STUDENT`, thành viên đang hoạt động, cũng tên Nam |
| `linh@mock.utask.test` | `STUDENT`, thành viên đang hoạt động |
| `huy@mock.utask.test` | `STUDENT`, vẫn ghi danh lớp nhưng đã rời nhóm/dự án |
| `mai@mock.utask.test` | `STUDENT`, đang chờ duyệt yêu cầu tham gia nhóm |

Tám tài khoản dùng mật khẩu mặc định `DevelopmentSeed123!` do
[`seed_core.py`](../../mock-data/seed_core.py) tự cấp (đáp ứng
`AUTH_PASSWORD_VALIDATORS` của ứng dụng; chỉ dùng cho `development`/`test` và vẫn
hỗ trợ truyền `password` khác khi gọi hàm trong kiểm thử). Username là `mock.`
cộng phần trước `@` của email. Mỗi sinh viên có mã sinh viên bắt đầu bằng `MOCK`.

Dự án có mã `UTASK`, UUID `11111111-1111-4111-8111-111111111111`; Minh có UUID
`00000000-0000-4000-8000-000000000001`. UUID dự án, 5 thành viên, trạng thái,
25 task, 3 sprint và 22 bình luận task được giữ tương thích với
[chat.json](../../mock-data/chat.json). Mã môn học là `MOCKSE`, mã lớp `MOCKSE2026`.
Các UUID còn lại nằm tường minh trong `core.json`.

Các mốc ngày là mẫu cố định tháng 11–12/2026. `Sprint 0` đã đóng với 4 công việc
hoàn thành và bản chụp số liệu cuối kỳ theo cấu trúc hiện hành của
[lệnh đóng sprint](../../apps/core-service/apps/sprints/services/closure.py).
Script tạo sprint này ở trạng thái nháp, khôi phục phạm vi công việc đã kết thúc,
rồi lưu trạng thái đóng; trigger PostgreSQL vẫn chạy. `Sprint 1` đang hoạt động,
`Sprint 2` là bản nháp. Bộ đếm công việc của dự án là 25 để lần tạo tiếp theo nhận
`UTASK-26`. Bản chụp phục vụ dữ liệu demo; không có nhật ký hoạt động mẫu để kiểm
chứng lịch sử chuyển trạng thái từng ngày.

## Nạp vào Docker Compose local

Chạy từ root repository sau khi `core-service` đã healthy. Kiểm tra đúng Compose
project và database development đích theo [pipeline môi trường](../system/infrastructure/environment.md).
Các lệnh dưới đây dùng cấu hình development cho riêng tiến trình seed, giữ nguyên
database/credential được container nhận qua `env_file`.

```bash
docker compose cp mock-data/core.json core-service:/tmp/core.json
docker compose cp mock-data/seed_core.py core-service:/tmp/seed_core.py
docker compose exec core-service python manage.py shell --settings=config.settings.development -c "import runpy; runpy.run_path('/tmp/seed_core.py', run_name='__main__')"
```

Script tự gán mật khẩu mặc định `DevelopmentSeed123!` cho cả 8 tài khoản mà không
yêu cầu nhập tay. Kết quả thành công:
`Đã tạo 8 tài khoản và 165 đối tượng nghiệp vụ. Mật khẩu mặc định: DevelopmentSeed123!`
Không chạy bằng cấu hình development trỏ tới database staging/production. Sau khi
nạp, đăng nhập qua Web hoặc API Identity bằng email mẫu và mật khẩu
`DevelopmentSeed123!`; JWT mock của AI không thay phiên đăng nhập thật của Core.

## Nạp từ host

Từ `apps/core-service`, dùng môi trường `.venv` đã chuẩn bị theo quy ước của repo
và cấp cấu hình PostgreSQL/Identity như khi chạy Core trực tiếp. Script dùng
settings hiện hành, không tự đọc hay thay `.env` và không cần dependency mới.

```bash
.venv/bin/python manage.py migrate --settings=config.settings.development
.venv/bin/python manage.py shell --settings=config.settings.development -c "import runpy; runpy.run_path('../../mock-data/seed_core.py', run_name='__main__')"
```

`core.json` có phần `users`, danh sách fixture `objects` theo thứ tự phụ thuộc và
`sprint_closures` cho bản chụp cuối kỳ; dùng script đi kèm thay vì gọi `loaddata`
trực tiếp. Các vai trò được tìm theo `code`, không phụ thuộc UUID ngẫu nhiên của
migration. Khi ID/email/username/mã nghiệp vụ bị trùng hoặc ràng buộc không hợp
lệ, toàn bộ lần nạp được hoàn tác. Chạy lại sẽ báo lỗi trùng, không cập nhật hay
xóa dữ liệu đã có. Muốn thử lại từ đầu, dùng database development riêng đã migrate.

## Kiểm chứng

[Kiểm thử tích hợp](../../apps/core-service/tests/integration/cross_domain/test_core_mock_data.py)
nạp bộ dữ liệu bằng kết nối PostgreSQL thật, kiểm tra ràng buộc hoãn tới cuối
giao dịch, đăng nhập, phạm vi truy cập, số liệu sprint đã đóng, bộ đếm tạo task
tiếp theo và việc bảo toàn dữ liệu khi chạy lại.

```bash
# Từ apps/core-service, với CORE_TEST_DB_* trỏ tới PostgreSQL kiểm thử riêng:
.venv/bin/pytest tests/integration/cross_domain/test_core_mock_data.py -q
```

Kiểm thử này không xác minh giao diện Web, OAuth, Kafka, lưu trữ R2 hay kết nối
GitHub thật.
