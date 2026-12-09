from rest_framework.exceptions import NotFound

from apps.groups.interface import is_group_writable
from apps.projects.models import ProjectMember
from common.errors import CoreAPIError


def active_member(project, actor):
    return ProjectMember.objects.filter(project=project, user_id=actor.id, status="ACTIVE").first()


def is_project_classroom_writable(project) -> bool:
    class_id = getattr(project, "class_id", None)
    group_id = getattr(project, "classroom_group_id", None)
    if not class_id or not group_id:
        return True
    return is_group_writable(class_id, group_id)


def require_project_writable(project) -> None:
    if project.deleted_at or project.archived_at or not is_project_classroom_writable(project):
        raise CoreAPIError("INVALID_OPERATION", "Dự án đang ở chế độ chỉ đọc.")


def require_leader(project, actor, *, writable=True):
    member = active_member(project, actor)
    if member is None:
        raise NotFound("Không tìm thấy dự án yêu cầu.")
    if member.role != "LEADER":
        raise CoreAPIError(
            "LEADER_PERMISSION_REQUIRED",
            "Chỉ trưởng nhóm mới có quyền thực hiện thao tác này.",
            403,
        )
    if writable:
        require_project_writable(project)
    elif project.deleted_at:
        raise CoreAPIError("INVALID_OPERATION", "Dự án đang ở chế độ chỉ đọc.")
    return member
