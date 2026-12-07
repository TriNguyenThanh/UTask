"""Load the local Core demo dataset through Django's configured connection."""

import json
import secrets
from pathlib import Path

from allauth.account.models import EmailAddress
from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.contrib.sites.models import Site
from django.core import serializers
from django.core.exceptions import ValidationError
from django.core.management.base import CommandError
from django.db import IntegrityError, connection, transaction

from apps.accounts.models import GlobalRole, User
from apps.accounts.roles import ROLE_SEEDS
from apps.sprints.models import Sprint

DATA_PATH = Path(__file__).with_name("core.json")
# One value per execution, shared by the loader and its local success output.
DEFAULT_PASSWORD = secrets.token_urlsafe(32) + "aA1!"
DOMAIN_MODELS = {
    "courses.course",
    "courses.classsection",
    "courses.classteacher",
    "courses.enrollment",
    "groups.studygroup",
    "groups.groupmember",
    "groups.groupjoinrequest",
    "groups.grouptopicproposal",
    "groups.groupprojectlink",
    "projects.project",
    "projects.projectmember",
    "projects.state",
    "tasks.epic",
    "tasks.label",
    "tasks.task",
    "tasks.taskassignment",
    "tasks.tasklabel",
    "tasks.taskrelation",
    "sprints.sprint",
    "sprints.sprinttask",
    "collaboration.comment",
    "collaboration.commentmention",
}


def seed_core(password=DEFAULT_PASSWORD, data_path=DATA_PATH):
    """Insert one complete dataset atomically; reject collisions without updating rows."""
    if settings.SETTINGS_MODULE not in {"config.settings.development", "config.settings.test"}:
        raise CommandError("Chỉ nạp dữ liệu mẫu bằng cấu hình development hoặc test.")
    if not isinstance(password, str) or not password:
        raise CommandError("Mật khẩu chưa đáp ứng chính sách của ứng dụng.")
    try:
        validate_password(password)
    except ValidationError as error:
        raise CommandError("Mật khẩu chưa đáp ứng chính sách của ứng dụng.") from error

    data = json.loads(Path(data_path).read_text(encoding="utf-8"))
    if any(row["model"] not in DOMAIN_MODELS for row in data["objects"]):
        raise CommandError("Bộ dữ liệu chứa loại đối tượng ngoài phạm vi seed Core.")
    sprint_ids = {row["pk"] for row in data["objects"] if row["model"] == "sprints.sprint"}
    if any(row["id"] not in sprint_ids for row in data["sprint_closures"]):
        raise CommandError("Chỉ được đóng chu kỳ làm việc thuộc bộ dữ liệu vừa tạo.")

    try:
        with transaction.atomic():
            # Migrations own the Site configuration and canonical role definitions.
            Site.objects.get(pk=settings.SITE_ID)
            for code, name, description in ROLE_SEEDS:
                GlobalRole.objects.get_or_create(
                    code=code, defaults={"name": name, "description": description}
                )
            for account in data["users"]:
                user = User.objects.create_user(password=password, **account)
                EmailAddress.objects.create(
                    user=user, email=user.email, verified=True, primary=True
                )
            for row in serializers.deserialize("python", data["objects"]):
                # Preserve fixture timestamps and run PostgreSQL guards, without
                # Django's update-first fixture behavior overwriting existing rows.
                row.object.save_base(raw=True, force_insert=True)
            # Closed scope rejects inserts, so restore historical memberships first.
            for closure in data["sprint_closures"]:
                Sprint.objects.filter(pk=closure["id"]).update(
                    status="COMPLETED",
                    started_at=closure["started_at"],
                    closed_at=closure["closed_at"],
                    closure_snapshot=closure["closure_snapshot"],
                    version=closure["version"],
                )
            connection.check_constraints()
    except IntegrityError:
        raise CommandError(
            "Không thể nạp do dữ liệu trùng hoặc vi phạm ràng buộc. "
            "Toàn bộ lần nạp đã được hoàn tác; hãy kiểm tra database development đích."
        ) from None

    return {"users": len(data["users"]), "objects": len(data["objects"])}


if __name__ == "__main__":
    result = seed_core()
    print(
        f"Đã tạo {result['users']} tài khoản và {result['objects']} đối tượng nghiệp vụ. "
        f"Mật khẩu mặc định: {DEFAULT_PASSWORD}"
    )
