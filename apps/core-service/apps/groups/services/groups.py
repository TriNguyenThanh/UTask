from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.response import Response

from apps.accounts.interface import get_users_batch
from apps.activities.services import record_classroom_activity as record_activity
from apps.courses.access_codes import code_hash, generate_code
from apps.courses.models import ClassSection
from apps.courses.permissions import (
    actor_roles,
    is_teacher,
    require_manage,
    require_open,
    require_read,
    require_role,
)
from apps.courses.services.classes import lock_class
from apps.groups.models import GroupMember, StudyGroup
from apps.groups.permissions import active_enrollment, require_group_read, require_leader
from apps.groups.queries.profiles import normalize_users_batch
from apps.groups.queries.scope import membership_snapshot
from apps.groups.serializers.groups import GroupSerializer
from apps.messaging.services.receipts import (
    begin_receipt,
    finish_receipt,
    lookup_receipt,
    receipt_scope,
    replay_response,
    require_key,
)
from common.errors import CoreAPIError


@dataclass(frozen=True)
class _ActorRef:
    id: UUID
    is_authenticated: bool = True


def lock_group(group_id):
    group_class = get_object_or_404(StudyGroup.objects.only("class_section_id"), pk=group_id)
    section = lock_class(group_class.class_section_id)
    return section, get_object_or_404(
        StudyGroup.objects.select_for_update(), pk=group_id, class_section=section
    )


def check_group_version(group, version):
    if group.source_version != version:
        raise CoreAPIError(
            "VERSION_CONFLICT", "Nhóm học tập đã thay đổi. Vui lòng tải lại dữ liệu.", 409
        )


def publish_membership(section, group, actor_id, verb, *, reason=None, increment=True):
    if increment:
        group.source_version += 1
        group.save(update_fields=["source_version", "updated_at"])
    snapshot_data = membership_snapshot(group)
    record_activity(
        group, actor_id, verb, new={"source_version": group.source_version, "reason": reason}
    )
    from apps.groups.interface import snapshot_from_data
    from apps.projects.interface import sync_group_membership

    snapshot = snapshot_from_data(snapshot_data, group_id=group.pk)
    sync_group_membership(group.pk, snapshot)


def _cancel_pending_requests(**kwargs):
    from apps.groups.services.join_requests import cancel_pending_join_requests

    return cancel_pending_join_requests(**kwargs)


def create_group(request, payload):
    actor_roles(request)
    leader_id = payload.get("leader_id", request.user.id)
    on_behalf = leader_id != request.user.id
    section = get_object_or_404(ClassSection, pk=payload["class_id"])
    require_read(request, section)
    if on_behalf:
        require_manage(request, section)
        saved = lookup_receipt(
            receipt_scope(request, require_key(request, require_uuid=True), domain="classroom"),
            payload,
        )
        if saved is None or saved.status != "COMPLETED":
            users = normalize_users_batch(get_users_batch([leader_id]))
            leader = users.get(str(leader_id))
            if (
                not leader
                or str(leader.get("id", leader_id)) != str(leader_id)
                or "STUDENT" not in leader.get("roles", [])
                or leader.get("account_status") != "ACTIVE"
            ):
                raise CoreAPIError(
                    "INVALID_GROUP_LEADER", "Hãy chọn sinh viên có tài khoản đang hoạt động.", 422
                )
    else:
        require_role(request, "STUDENT")
    with transaction.atomic():
        section = lock_class(payload["class_id"])
        require_read(request, section)
        if on_behalf:
            require_manage(request, section)
        else:
            require_role(request, "STUDENT")
        receipt = begin_receipt(
            request, payload, section=section, domain="classroom", require_uuid=True
        )
        if receipt.status == "COMPLETED":
            return replay_response(receipt)
        require_open(section, forming=True)
        enrollment = active_enrollment(section, _ActorRef(leader_id))
        if GroupMember.objects.filter(enrollment=enrollment, status="ACTIVE").exists():
            raise CoreAPIError(
                "ALREADY_IN_GROUP", "Bạn đã tham gia một nhóm trong lớp học này.", 409
            )
        create_kwargs = {"class_section": section, "name": payload["name"]}
        for optional_field in ("is_recruiting", "recruitment_note", "needed_skills"):
            if optional_field in payload:
                create_kwargs[optional_field] = payload[optional_field]
        group = StudyGroup.objects.create(**create_kwargs)
        GroupMember.objects.create(
            class_section=section, group=group, enrollment=enrollment, role="LEADER"
        )
        _cancel_pending_requests(
            actor_id=request.user.id,
            note="Sinh viên đã tạo nhóm học tập mới.",
            class_section=section,
            enrollment=enrollment,
        )
        publish_membership(section, group, request.user.id, "group.created", increment=False)
        return finish_receipt(
            receipt,
            GroupSerializer(group).data,
            status=201,
            message="Đã tạo nhóm và phân công trưởng nhóm.",
        )


def update_group(request, group_id, payload):
    roles = actor_roles(request)
    with transaction.atomic():
        section, group = lock_group(group_id)
        require_group_read(group, request.user, roles=roles, admin_allowed=True)
        require_leader(
            group,
            request.user,
            teacher_allowed=True,
            roles=roles,
            admin_allowed=True,
        )
        receipt = begin_receipt(
            request, payload, section=section, domain="classroom", require_uuid=True
        )
        if receipt.status == "COMPLETED":
            return replay_response(receipt)
        is_manager = is_teacher(request.user, section, roles=roles) or "SYSTEM_ADMIN" in roles
        archiving = payload.get("status") == "ARCHIVED"
        require_open(section, forming=archiving and not is_manager)
        check_group_version(group, payload["version"])
        if group.status == "ARCHIVED":
            raise CoreAPIError("GROUP_ARCHIVED", "Nhóm đã được lưu trữ.", 409)
        if archiving:
            reason = str(payload.get("reason") or "").strip()
            if not reason:
                raise CoreAPIError(
                    "VALIDATION_ERROR",
                    "Cần nêu lý do khi lưu trữ nhóm học tập.",
                    400,
                    details=[
                        {"field": "reason", "issue": "Trường này là bắt buộc khi lưu trữ nhóm."}
                    ],
                )
            active_members = list(
                GroupMember.objects.select_for_update()
                .filter(group=group, status="ACTIVE")
                .order_by("id")
            )
            if active_members:
                left_at = max(timezone.now(), max(member.joined_at for member in active_members))
                GroupMember.objects.filter(pk__in=[member.pk for member in active_members]).update(
                    status="REMOVED", left_at=left_at
                )
            if "name" in payload:
                group.name = payload["name"]
            group.status = "ARCHIVED"
            group.is_recruiting = False
            group.invite_code_hash = None
            group.invite_expires_at = None
            group.source_version += 1
            group.save()
            _cancel_pending_requests(
                actor_id=request.user.id,
                note="Nhóm học tập đã được lưu trữ.",
                class_section=section,
                group=group,
            )
            publish_membership(
                section, group, request.user.id, "group.archived", reason=reason, increment=False
            )
            return finish_receipt(
                receipt,
                GroupSerializer(group).data,
                message="Đã lưu trữ nhóm học tập và giải phóng các thành viên.",
            )
        for key, value in payload.items():
            if key not in {"version", "reason"}:
                setattr(group, key, value)
        group.source_version += 1
        group.save()
        record_activity(group, request.user.id, "group.updated", new=GroupSerializer(group).data)
        return finish_receipt(
            receipt, GroupSerializer(group).data, message="Đã cập nhật thông tin nhóm học tập."
        )


def issue_invite_code(request, group_id, payload):
    actor_roles(request)
    with transaction.atomic():
        section, group = lock_group(group_id)
        require_group_read(group, request.user, roles=actor_roles(request))
        require_leader(group, request.user, roles=actor_roles(request))
        receipt = begin_receipt(
            request, payload, section=section, domain="classroom", require_uuid=True
        )
        if receipt.status == "COMPLETED":
            return replay_response(receipt)
        require_open(section, forming=True)
        check_group_version(group, payload["version"])
        if group.status != "ACTIVE":
            raise CoreAPIError("GROUP_ARCHIVED", "Nhóm đã được lưu trữ.", 409)
        enabled = payload["enabled"]
        expires = payload.get("expires_at", timezone.now() + timedelta(days=7)) if enabled else None
        if expires and expires <= timezone.now():
            raise CoreAPIError("VALIDATION_ERROR", "Thời hạn mã phải ở tương lai.")
        for _ in range(5):
            code = generate_code() if enabled else None
            try:
                with transaction.atomic():
                    group.invite_code_hash = code_hash(code) if enabled else None
                    group.invite_expires_at = expires
                    group.source_version += 1
                    group.save(
                        update_fields=[
                            "invite_code_hash",
                            "invite_expires_at",
                            "source_version",
                            "updated_at",
                        ]
                    )
                break
            except IntegrityError as exc:
                group.source_version -= 1
                if (
                    getattr(getattr(exc.__cause__, "diag", None), "constraint_name", None)
                    != "uq_study_groups_invite_code"
                ):
                    raise
        else:
            raise CoreAPIError("ACCESS_CODE_UNAVAILABLE", "Chưa thể cấp mã mời nhóm.", 503)
        record_activity(group, request.user.id, "group.code.changed", new={"enabled": enabled})
        response = finish_receipt(
            receipt,
            {
                "id": str(group.pk),
                "version": group.source_version,
                "expires_at": expires,
                "enabled": enabled,
            },
            message="Đã cấp mã mời nhóm." if enabled else "Đã tắt mã mời nhóm.",
        )
        if code:
            response = Response({**response.data, "data": {**response.data["data"], "code": code}})
        return response
