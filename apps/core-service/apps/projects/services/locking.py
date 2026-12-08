from contextlib import contextmanager

from django.db import connection, transaction
from rest_framework.exceptions import NotFound

from apps.projects.models import Project


def lock_project(project_id):
    if not connection.in_atomic_block:
        raise RuntimeError("Project barrier requires transaction.atomic")
    try:
        return Project.objects.select_for_update().get(pk=project_id, deleted_at__isnull=True)
    except Project.DoesNotExist as exc:
        raise NotFound("Không tìm thấy dự án yêu cầu.") from exc


@contextmanager
def project_read_snapshot():
    """Open a lock-free REPEATABLE READ READ ONLY snapshot on Postgres."""
    already_atomic = connection.in_atomic_block
    with transaction.atomic():
        if connection.vendor == "postgresql" and not already_atomic:
            with connection.cursor() as cursor:
                cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        yield


def lock_project_shared(project_id):
    """Read active project inside a snapshot transaction without acquiring a row lock."""
    if not connection.in_atomic_block:
        raise RuntimeError("Project barrier requires transaction.atomic")
    project = Project.objects.filter(pk=project_id, deleted_at__isnull=True).first()
    if project is None:
        raise NotFound("Không tìm thấy dự án yêu cầu.")
    return project
