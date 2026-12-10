from django.db import IntegrityError, transaction

from apps.activities.services import record_classroom_activity as record_activity
from apps.courses.models import ClassSection
from apps.courses.permissions import require_open
from apps.groups.models import GroupMember, GroupProjectLink, StudyGroup
from common.errors import CoreAPIError


def _verify_link_target(section, group_id, actor_id, expected_source_version):
    require_open(section)
    group = (
        StudyGroup.objects.select_for_update()
        .filter(pk=group_id, class_section=section, status="ACTIVE")
        .first()
    )
    if group is None:
        raise CoreAPIError(
            "RESOURCE_NOT_FOUND", "Không tìm thấy nhóm đang hoạt động trong lớp học.", 404
        )
    if expected_source_version is not None and group.source_version != expected_source_version:
        raise CoreAPIError(
            "VERSION_CONFLICT",
            "Thành viên nhóm học tập vừa thay đổi, vui lòng thử lại.",
            409,
        )
    if (
        actor_id is not None
        and not GroupMember.objects.filter(
            group=group,
            enrollment__user_id=actor_id,
            enrollment__status="ACTIVE",
            role="LEADER",
            status="ACTIVE",
        ).exists()
    ):
        raise CoreAPIError(
            "LEADER_PERMISSION_REQUIRED",
            "Chỉ trưởng nhóm hiện tại mới có quyền tạo dự án đề tài.",
            403,
        )
    return group


def link_project(project_id, class_id, group_id, *, actor_id=None, expected_source_version=None):
    with transaction.atomic():
        section = ClassSection.objects.select_for_update().filter(pk=class_id).first()
        if section is None:
            raise CoreAPIError("RESOURCE_NOT_FOUND", "Không tìm thấy lớp học.", 404)
        existing = GroupProjectLink.objects.filter(project_id=project_id).first()
        if existing:
            if existing.class_section_id != class_id or existing.group_id != group_id:
                raise CoreAPIError("PROJECT_LINK_CONFLICT", "Dự án đã liên kết với nhóm khác.", 409)
            return False
        group = _verify_link_target(section, group_id, actor_id, expected_source_version)
        try:
            with transaction.atomic():
                link = GroupProjectLink.objects.create(
                    class_section=section, group=group, project_id=project_id
                )
        except IntegrityError as exc:
            if (
                getattr(getattr(exc.__cause__, "diag", None), "constraint_name", None)
                != "uq_group_project_project"
            ):
                raise
            existing = GroupProjectLink.objects.get(project_id=project_id)
            if existing.class_section_id != class_id or existing.group_id != group_id:
                raise CoreAPIError(
                    "PROJECT_LINK_CONFLICT", "Dự án đã liên kết với nhóm khác.", 409
                ) from exc
            return False
        record_activity(
            link, None, "project.linked", new={"project_id": project_id, "group_id": group_id}
        )
        return True
