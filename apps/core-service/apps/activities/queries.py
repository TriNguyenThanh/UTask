from django.db.models import Q
from django.shortcuts import get_object_or_404

from apps.activities.filters import ClassroomActivityFilter
from apps.activities.models import ClassroomActivity
from apps.activities.serializers import ClassroomActivitySerializer
from apps.courses.filters import apply_filterset
from apps.courses.permissions import actor_roles, is_teacher, require_manage
from apps.groups.models import GroupJoinRequest, GroupMember, GroupTopicProposal, StudyGroup
from apps.groups.permissions import active_member, require_group_read
from common.pagination import paginate


def class_activities(request, section, group_id=None):
    qs = ClassroomActivity.objects.filter(class_section=section)
    if group_id:
        group = get_object_or_404(StudyGroup, pk=group_id, class_section=section)
        roles = actor_roles(request)
        require_group_read(group, request.user, roles=roles, admin_allowed=True)
        is_manager = "SYSTEM_ADMIN" in roles or is_teacher(request.user, section, roles=roles)
        member = None if is_manager else active_member(group, request.user, roles=roles)
        can_view_join_requests = is_manager or (member is not None and member.role == "LEADER")
        subject_filter = (
            Q(subject_type="StudyGroup", subject_id=group_id)
            | Q(
                subject_type="GroupMember",
                subject_id__in=GroupMember.objects.filter(group_id=group_id).values("pk"),
            )
            | Q(
                subject_type="GroupTopicProposal",
                subject_id__in=GroupTopicProposal.objects.filter(group_id=group_id).values("pk"),
            )
        )
        if can_view_join_requests:
            subject_filter |= Q(
                subject_type="GroupJoinRequest",
                subject_id__in=GroupJoinRequest.objects.filter(group_id=group_id).values("pk"),
            )
        qs = qs.filter(subject_filter)
    else:
        require_manage(request, section)
    qs, filters = apply_filterset(ClassroomActivityFilter, request.query_params, qs)
    rows, meta = paginate(
        qs,
        request.query_params,
        scope={
            "actor": str(request.user.id),
            "class": str(section.pk),
            "group": str(group_id) if group_id else None,
            "resource": "activities",
            **filters,
        },
        salt="classroom-list-v1",
    )
    return ClassroomActivitySerializer(rows, many=True).data, meta
