from uuid import UUID

from django.db import connection
from django.db.models import CharField, Count, IntegerField, OuterRef, Subquery, UUIDField, Value
from django.db.models.functions import Coalesce

from apps.courses.filters import ClassSectionFilter, apply_filterset, list_status
from apps.courses.models import ClassSection, ClassTeacher, Enrollment
from apps.courses.permissions import actor_roles, is_teacher, require_read, visible_classes
from apps.courses.serializers.classes import ClassSerializer, TeacherSerializer
from apps.groups.models import GroupMember, StudyGroup
from common.pagination import paginate


def annotate_classes(queryset, *, actor_id=None):
    enrolled_subquery = (
        Enrollment.objects.filter(class_section_id=OuterRef("pk"), status="ACTIVE")
        .values("class_section_id")
        .annotate(total=Count("pk"))
        .values("total")[:1]
    )
    active_group_subquery = (
        StudyGroup.objects.filter(class_section_id=OuterRef("pk"), status="ACTIVE")
        .values("class_section_id")
        .annotate(total=Count("pk"))
        .values("total")[:1]
    )
    primary_teacher_subquery = (
        ClassTeacher.objects.filter(
            class_section_id=OuterRef("pk"), status="ACTIVE", role="PRIMARY"
        )
        .order_by("assigned_at", "id")
        .values("user_id")[:1]
    )
    fallback_teacher_subquery = (
        ClassTeacher.objects.filter(class_section_id=OuterRef("pk"), status="ACTIVE")
        .order_by("assigned_at", "id")
        .values("user_id")[:1]
    )
    annotations = {
        "_enrolled_count": Coalesce(
            Subquery(enrolled_subquery, output_field=IntegerField()), Value(0)
        ),
        "_active_group_count": Coalesce(
            Subquery(active_group_subquery, output_field=IntegerField()), Value(0)
        ),
        "_primary_teacher_id": Coalesce(
            Subquery(primary_teacher_subquery, output_field=UUIDField()),
            Subquery(fallback_teacher_subquery, output_field=UUIDField()),
        ),
    }
    if actor_id is not None:
        my_membership = GroupMember.objects.filter(
            class_section_id=OuterRef("pk"),
            enrollment__user_id=actor_id,
            enrollment__status="ACTIVE",
            status="ACTIVE",
            group__status="ACTIVE",
        )
        annotations["_my_group_id"] = Subquery(
            my_membership.values("group_id")[:1], output_field=UUIDField()
        )
        annotations["_my_group_name"] = Subquery(
            my_membership.values("group__name")[:1], output_field=CharField()
        )
    else:
        annotations["_my_group_id"] = Value(None, output_field=UUIDField())
        annotations["_my_group_name"] = Value(None, output_field=CharField())
    return queryset.select_related("course").annotate(**annotations)


def hydrate_classes(sections, *, actor_id=None):
    rows = list(sections)
    if not rows:
        return rows
    section_ids = [row.pk for row in rows]
    if connection.vendor == "postgresql":
        actor_param = str(actor_id) if actor_id is not None else None
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT
                    s.id,
                    (SELECT COUNT(*) FROM enrollments e
                     WHERE e.class_section_id = s.id AND e.status = 'ACTIVE') AS enrolled_count,
                    (SELECT COUNT(*) FROM study_groups g
                     WHERE g.class_section_id = s.id AND g.status = 'ACTIVE') AS active_group_count,
                    COALESCE(
                        (SELECT ct.user_id FROM class_teachers ct
                         WHERE ct.class_section_id = s.id
                           AND ct.status = 'ACTIVE'
                           AND ct.role = 'PRIMARY'
                         ORDER BY ct.assigned_at, ct.id LIMIT 1),
                        (SELECT ct.user_id FROM class_teachers ct
                         WHERE ct.class_section_id = s.id AND ct.status = 'ACTIVE'
                         ORDER BY ct.assigned_at, ct.id LIMIT 1)
                    ) AS primary_teacher_id,
                    mg.group_id,
                    mg.group_name
                FROM unnest(%s::uuid[]) AS s(id)
                LEFT JOIN LATERAL (
                    SELECT gm.group_id, g.name AS group_name
                    FROM group_members gm
                    JOIN enrollments e ON e.id = gm.enrollment_id
                    JOIN study_groups g ON g.id = gm.group_id
                    WHERE gm.class_section_id = s.id
                      AND %s::uuid IS NOT NULL
                      AND e.user_id = %s::uuid
                      AND e.status = 'ACTIVE'
                      AND gm.status = 'ACTIVE'
                      AND g.status = 'ACTIVE'
                    LIMIT 1
                ) mg ON TRUE
                """,
                [[str(sid) for sid in section_ids], actor_param, actor_param],
            )
            hydrated = {
                (row_id if isinstance(row_id, UUID) else UUID(str(row_id))): (
                    enrolled_count or 0,
                    active_group_count or 0,
                    primary_teacher_id,
                    group_id,
                    group_name,
                )
                for (
                    row_id,
                    enrolled_count,
                    active_group_count,
                    primary_teacher_id,
                    group_id,
                    group_name,
                ) in cursor.fetchall()
            }
        for row in rows:
            (
                row._enrolled_count,
                row._active_group_count,
                row._primary_teacher_id,
                row._my_group_id,
                row._my_group_name,
            ) = hydrated.get(row.pk, (0, 0, None, None, None))
        return rows
    enrolled_counts = dict(
        Enrollment.objects.filter(class_section_id__in=section_ids, status="ACTIVE")
        .values("class_section_id")
        .annotate(total=Count("pk"))
        .values_list("class_section_id", "total")
    )
    active_group_counts = dict(
        StudyGroup.objects.filter(class_section_id__in=section_ids, status="ACTIVE")
        .values("class_section_id")
        .annotate(total=Count("pk"))
        .values_list("class_section_id", "total")
    )
    primary_teachers = {}
    fallback_teachers = {}
    for class_section_id, role, user_id in (
        ClassTeacher.objects.filter(class_section_id__in=section_ids, status="ACTIVE")
        .order_by("assigned_at", "id")
        .values_list("class_section_id", "role", "user_id")
    ):
        fallback_teachers.setdefault(class_section_id, user_id)
        if role == "PRIMARY":
            primary_teachers.setdefault(class_section_id, user_id)
    my_groups = {}
    if actor_id is not None:
        for class_section_id, group_id, group_name in GroupMember.objects.filter(
            class_section_id__in=section_ids,
            enrollment__user_id=actor_id,
            enrollment__status="ACTIVE",
            status="ACTIVE",
            group__status="ACTIVE",
        ).values_list("class_section_id", "group_id", "group__name"):
            my_groups.setdefault(class_section_id, (group_id, group_name))
    for row in rows:
        row._enrolled_count = enrolled_counts.get(row.pk, 0)
        row._active_group_count = active_group_counts.get(row.pk, 0)
        row._primary_teacher_id = primary_teachers.get(row.pk) or fallback_teachers.get(row.pk)
        group_id, group_name = my_groups.get(row.pk, (None, None))
        row._my_group_id = group_id
        row._my_group_name = group_name
    return rows


def list_classes(request):
    base_qs = visible_classes(request)
    if request.query_params:
        qs, filters = apply_filterset(ClassSectionFilter, request.query_params, base_qs)
    else:
        qs, filters = base_qs, {}
    rows, meta = paginate(
        qs.select_related("course"),
        request.query_params,
        scope={"actor": str(request.user.id), "resource": "classes", **filters},
    )
    hydrate_classes(rows, actor_id=request.user.id)
    return ClassSerializer(rows, many=True).data, meta


def class_detail(request, section):
    require_read(request, section)
    target = (
        annotate_classes(ClassSection.objects.filter(pk=section.pk), actor_id=request.user.id).get()
        if isinstance(section, ClassSection)
        else section
    )
    return ClassSerializer(target, context={"actor_id": request.user.id}).data


def class_teachers(request, section):
    require_read(request, section)
    active_only = not (
        is_teacher(request.user, section, roles=actor_roles(request))
        or "SYSTEM_ADMIN" in actor_roles(request)
    )
    status = list_status(request.query_params, {"ACTIVE", "LEFT"})
    qs = section.teachers.all()
    if active_only:
        qs = qs.filter(status="ACTIVE")
    if status is not None:
        qs = qs.filter(status=status)
    rows, meta = paginate(
        qs,
        request.query_params,
        scope={
            "actor": str(request.user.id),
            "class": str(section.pk),
            "resource": "teachers",
            "status": status,
            "active_only": active_only,
        },
        time_field="assigned_at",
    )
    return TeacherSerializer(rows, many=True).data, meta
