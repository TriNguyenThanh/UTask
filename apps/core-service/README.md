# UTask Core Service

`apps/core-service` là dịch vụ lõi của UTask được xây dựng theo kiến trúc **Django Modular Monolith**, tổ chức ba miền nghiệp vụ (**Identity**, **Classroom**, **Work**) và tầng nền tảng dùng chung trên một cơ sở dữ liệu PostgreSQL (`core_db`).

## Tài liệu chuẩn

Toàn bộ tài liệu kiến trúc, đặc tả miền phụ trách, hợp đồng API và hướng dẫn vận hành được duy trì tại thư mục [`docs/core-service/`](../../docs/core-service/README.md):

- [Tổng quan & Bản đồ phụ trách Core Service](../../docs/core-service/README.md)
- [Kiến trúc mô-đun & Ranh giới miền](../../docs/core-service/architecture.md)
- [Vận hành, Cấu hình & Kiểm thử](../../docs/core-service/operations.md)
- Tài liệu theo miền: [Identity](../../docs/core-service/identity/README.md) · [Classroom](../../docs/core-service/classroom/README.md) · [Work](../../docs/core-service/work/README.md)
- Quyết định kiến trúc: [ADR-006](../../docs/system/adr/006-consolidate-core-monolith.md)

## Phân bổ mô-đun nhanh

- **Identity:** `apps/accounts`, `apps/authentication` (`/api/auth/`)
- **Classroom:** `apps/courses`, `apps/groups` (`/api/classroom/`)
- **Work:** `apps/projects`, `apps/sprints`, `apps/tasks`, `apps/collaboration`, `apps/integrations` (`/api/work/`)
- **Platform:** `apps/messaging`, `apps/activities`, `common/`, `infrastructure/`, `config/`

## Kiểm tra cục bộ nhanh

Chạy từ thư mục `apps/core-service` (yêu cầu PostgreSQL 16 test theo `config.settings.test`):

```bash
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run python manage.py check --settings=config.settings.test
uv run python manage.py makemigrations --check --dry-run --settings=config.settings.test
uv run pytest -v
```
