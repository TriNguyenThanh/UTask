from dataclasses import dataclass
from uuid import UUID

from django.db import transaction
from django.utils import timezone

from apps.activities.services import record_work_activity as record_activity
from apps.messaging.services.outbox import emit_work_event as emit_event
from apps.projects.models import ProjectMember
from apps.projects.services.locking import lock_project
from common.errors import CoreAPIError

_CLASSROOM_UNAVAILABLE_CODE = "CLASSROOM_UNAVAILABLE"


@dataclass(frozen=True)
class GroupMemberFact:
    user_id: UUID
    role: str
    status: str = "ACTIVE"


@dataclass(frozen=True)
class GroupSnapshot:
    group_id: str
    class_id: str
    source_version: int
    members: tuple[GroupMemberFact, ...]
    group_status: str = "ACTIVE"

    def validate(self):
        active = [m for m in self.members if m.status == "ACTIVE"]
        invalid_status_state = (
            self.group_status not in {"ACTIVE", "ARCHIVED"}
            or (self.group_status == "ACTIVE" and sum(m.role == "LEADER" for m in active) != 1)
            or (self.group_status == "ARCHIVED" and len(active) != 0)
        )
        if (
            not self.group_id
            or not self.class_id
            or type(self.source_version) is not int
            or self.source_version < 0
            or len({m.user_id for m in self.members}) != len(self.members)
            or any(
                not isinstance(m.user_id, UUID)
                or m.role not in {"LEADER", "MEMBER"}
                or m.status not in {"ACTIVE", "LEFT", "REMOVED"}
                for m in self.members
            )
            or invalid_status_state
        ):
            raise CoreAPIError(
                _CLASSROOM_UNAVAILABLE_CODE, "Dữ liệu thành viên nhóm học tập không hợp lệ.", 503
            )
        return self


def _coerce_member_fact(raw) -> GroupMemberFact:
    if isinstance(raw, GroupMemberFact):
        return raw
    if isinstance(raw, dict):
        raw_user_id = raw["user_id"]
        return GroupMemberFact(
            user_id=raw_user_id if isinstance(raw_user_id, UUID) else UUID(str(raw_user_id)),
            role=raw["role"],
            status=raw.get("status", "ACTIVE"),
        )
    uid = raw.user_id
    return GroupMemberFact(
        user_id=uid if isinstance(uid, UUID) else UUID(str(uid)),
        role=raw.role,
        status=getattr(raw, "status", "ACTIVE"),
    )


def coerce_group_snapshot(raw) -> GroupSnapshot:
    """Normalize either a GroupSnapshot object or Classroom dict into a validated GroupSnapshot."""
    if isinstance(raw, GroupSnapshot):
        return raw.validate()
    try:
        if isinstance(raw, dict):
            raw_members = raw["members"]
            if not isinstance(raw_members, (list, tuple)):
                raise ValueError("Invalid snapshot members")
            snapshot = GroupSnapshot(
                group_id=str(UUID(str(raw["group_id"]))),
                class_id=str(UUID(str(raw["class_id"]))),
                source_version=raw["source_version"],
                members=tuple(_coerce_member_fact(member) for member in raw_members),
                group_status=raw.get("group_status", "ACTIVE"),
            )
        else:
            raw_members = raw.members
            snapshot = GroupSnapshot(
                group_id=str(UUID(str(raw.group_id))),
                class_id=str(UUID(str(raw.class_id))),
                source_version=raw.source_version,
                members=tuple(_coerce_member_fact(member) for member in raw_members),
                group_status=getattr(raw, "group_status", "ACTIVE"),
            )
        return snapshot.validate()
    except CoreAPIError:
        raise
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise CoreAPIError(
            _CLASSROOM_UNAVAILABLE_CODE, "Dữ liệu thành viên nhóm học tập không hợp lệ.", 503
        ) from exc


_GITHUB_USERNAME_FIELD = "github_username"
_GROUP_SOURCE_VERSION_FIELD = "group_source_version"
_UPDATED_AT_FIELD = "updated_at"


def _clear_project_member_github(member, *, save=False):
    if not member.github_username:
        return []
    record_activity(
        member,
        None,
        "updated",
        field=_GITHUB_USERNAME_FIELD,
        old=member.github_username,
        new=None,
    )
    member.github_username = None
    fields = [_GITHUB_USERNAME_FIELD]
    if member.is_github_verified:
        member.is_github_verified = False
        fields.append("is_github_verified")
    if save:
        member.save(update_fields=[*fields, _UPDATED_AT_FIELD])
    return fields


def _resolve_reactivation_github_conflict(project, member):
    if not member.github_username:
        return
    collider = (
        ProjectMember.objects.select_for_update()
        .filter(
            project=project,
            status="ACTIVE",
            github_username__iexact=member.github_username,
        )
        .exclude(pk=member.pk)
        .first()
    )
    if collider is None:
        return
    if member.is_github_verified and not collider.is_github_verified:
        _clear_project_member_github(collider, save=True)
        return
    _clear_project_member_github(member, save=False)


def _update_existing_project_member(project, member, fact, source_version, now):
    was_active = member.status == "ACTIVE"
    for field in ("role", "status"):
        old, new = getattr(member, field), getattr(fact, field)
        if old == new:
            continue
        record_activity(member, None, "updated", field=field, old=old, new=new)
        if field == "status":
            member.left_at = None if new == "ACTIVE" else now
            if new == "ACTIVE":
                member.joined_at = now
        setattr(member, field, new)
    if not was_active and member.status == "ACTIVE":
        _resolve_reactivation_github_conflict(project, member)
    elif was_active and member.status != "ACTIVE" and not member.is_github_verified:
        _clear_project_member_github(member, save=False)
    member.group_source_version = source_version
    member.save()


def _demote_stale_leaders(slots, members):
    new_leader = next(
        (m.user_id for m in members if m.status == "ACTIVE" and m.role == "LEADER"),
        None,
    )
    for member in slots.values():
        if member.status == "ACTIVE" and member.role == "LEADER" and member.user_id != new_leader:
            record_activity(member, None, "updated", field="role", old=member.role, new="MEMBER")
            member.role = "MEMBER"
            member.save(update_fields=["role", _UPDATED_AT_FIELD])


def _remove_absent_members(slots, snapshot, now):
    facts = {m.user_id: m for m in snapshot.members}
    for user_id, member in slots.items():
        if user_id in facts or member.status != "ACTIVE":
            continue
        record_activity(member, None, "removed", field="status", old="ACTIVE", new="REMOVED")
        member.status, member.left_at = "REMOVED", now
        member.group_source_version = snapshot.source_version
        fields = ["status", "left_at", _GROUP_SOURCE_VERSION_FIELD, _UPDATED_AT_FIELD]
        if not member.is_github_verified:
            fields.extend(_clear_project_member_github(member))
        member.save(update_fields=fields)


def _same_version_matches(slots, snapshot) -> bool:
    current = {(m.user_id, m.role, m.status) for m in slots.values() if m.status == "ACTIVE"}
    incoming = {(m.user_id, m.role, m.status) for m in snapshot.members if m.status == "ACTIVE"}
    if current != incoming:
        return False
    return all(
        fact.user_id in slots
        and slots[fact.user_id].role == fact.role
        and slots[fact.user_id].status == fact.status
        for fact in snapshot.members
    )


def _sync_member_fact(project, slots, fact, source_version, now):
    member = slots.get(fact.user_id)
    if member is None:
        member = ProjectMember.objects.create(
            project=project,
            user_id=fact.user_id,
            role=fact.role,
            status=fact.status,
            group_source_version=source_version,
            joined_at=now,
            left_at=None if fact.status == "ACTIVE" else now,
        )
        record_activity(member, None, "joined", new={"role": member.role, "status": member.status})
        return
    _update_existing_project_member(project, member, fact, source_version, now)


def synchronize_membership(project_id, snapshot):
    """Apply a full verified Classroom snapshot; never invent missing members on a gap."""
    snapshot = coerce_group_snapshot(snapshot)
    with transaction.atomic():
        project = lock_project(project_id)
        if snapshot.group_id != project.classroom_group_id or snapshot.class_id != project.class_id:
            raise CoreAPIError(
                _CLASSROOM_UNAVAILABLE_CODE,
                "Dữ liệu thành viên không khớp với phạm vi của dự án.",
                503,
            )
        if snapshot.source_version < project.group_source_version:
            return False
        slots = {
            member.user_id: member
            for member in ProjectMember.objects.select_for_update()
            .filter(project=project)
            .order_by("id")
        }
        if snapshot.source_version == project.group_source_version:
            if not _same_version_matches(slots, snapshot):
                raise CoreAPIError(
                    "SOURCE_VERSION_CONFLICT",
                    "Dữ liệu thành viên bị xung đột phiên bản với hệ thống đồng bộ.",
                    409,
                )
            return False
        # Demote before promoting to respect the immediate partial unique constraint.
        _demote_stale_leaders(slots, snapshot.members)
        now = timezone.now()
        _remove_absent_members(slots, snapshot, now)
        for fact in snapshot.members:
            _sync_member_fact(project, slots, fact, snapshot.source_version, now)
        if (
            snapshot.group_status == "ACTIVE"
            and not ProjectMember.objects.filter(
                project=project, role="LEADER", status="ACTIVE"
            ).exists()
        ):
            raise CoreAPIError(
                "ONE_LEADER_PER_PROJECT", "Dự án phải duy trì một trưởng nhóm đang hoạt động.", 409
            )
        project.group_source_version = snapshot.source_version
        project.version += 1
        project.save(update_fields=[_GROUP_SOURCE_VERSION_FIELD, "version", _UPDATED_AT_FIELD])
        emit_event(
            project,
            "project.membership.synchronized",
            {
                "group_source_version": snapshot.source_version,
                "members": [
                    {"user_id": str(m.user_id), "role": m.role, "status": m.status}
                    for m in snapshot.members
                ],
            },
        )
        return True
