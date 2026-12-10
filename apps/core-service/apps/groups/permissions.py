from apps.accounts.interface import has_global_role
from apps.courses.models import Enrollment
from apps.courses.permissions import is_teacher
from apps.groups.models import GroupMember
from common.errors import CoreAPIError


def _has_student_role(actor, *, roles=None) -> bool:
    if roles is not None:
        return "STUDENT" in roles
    user_id = actor.id if hasattr(actor, "id") else actor
    return has_global_role(user_id, "STUDENT")


def active_enrollment(section, actor, *, roles=None):
    user_id = actor.id if hasattr(actor, "id") else actor
    if not _has_student_role(user_id, roles=roles):
        raise CoreAPIError("ENROLLMENT_REQUIRED", "Bạn cần đang tham gia lớp học này.", 403)
    enrollment = Enrollment.objects.filter(
        class_section=section, user_id=user_id, status="ACTIVE"
    ).first()
    if enrollment is None:
        raise CoreAPIError("ENROLLMENT_REQUIRED", "Bạn cần đang tham gia lớp học này.", 403)
    return enrollment


def active_member(group, actor, *, roles=None):
    if not _has_student_role(actor, roles=roles):
        return None
    return GroupMember.objects.filter(
        group=group, enrollment__user_id=actor.id, enrollment__status="ACTIVE", status="ACTIVE"
    ).first()


def require_group_read(group, actor, *, roles=None, admin_allowed=False):
    effective_roles = () if roles is None else roles
    if admin_allowed and "SYSTEM_ADMIN" in effective_roles:
        return
    if not active_member(group, actor, roles=roles) and not is_teacher(
        actor, group.class_section, roles=effective_roles
    ):
        raise CoreAPIError("RESOURCE_NOT_FOUND", "Không tìm thấy nhóm học tập.", 404)


def require_leader(group, actor, *, teacher_allowed=False, roles=None, admin_allowed=False):
    effective_roles = () if roles is None else roles
    if admin_allowed and "SYSTEM_ADMIN" in effective_roles:
        return
    member = active_member(group, actor, roles=roles)
    if not (member and member.role == "LEADER") and not (
        teacher_allowed and is_teacher(actor, group.class_section, roles=effective_roles)
    ):
        raise CoreAPIError(
            "LEADER_PERMISSION_REQUIRED",
            (
                "Chỉ trưởng nhóm hoặc giảng viên phụ trách mới được thực hiện thao tác này."
                if teacher_allowed
                else "Chỉ trưởng nhóm mới được thực hiện thao tác này."
            ),
            403,
        )
