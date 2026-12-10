import logging

from django.db import transaction

from apps.activities.services import record_work_activity
from apps.messaging.services.outbox import emit_work_event
from apps.messaging.services.receipts import claim_receipt, replay_response, save_receipt
from apps.projects.models import ProjectMember
from apps.projects.permissions import active_member, require_leader, require_project_writable
from apps.projects.services.locking import lock_project
from common.errors import CoreAPIError
from common.responses import success_response

logger = logging.getLogger("core.integrations")
_GITHUB_USERNAME_FIELD = "github_username"
_IS_GITHUB_VERIFIED_FIELD = "is_github_verified"
_PROJECT_ID_FIELD = "project_id"


def _clear_unverified_username(member, *, actor_id=None) -> None:
    if member.is_github_verified or not member.github_username:
        return
    record_work_activity(
        member,
        actor_id,
        "updated",
        field=_GITHUB_USERNAME_FIELD,
        old=member.github_username,
        new=None,
    )
    member.github_username = None
    member.save(update_fields=[_GITHUB_USERNAME_FIELD, "updated_at"])


def declare_username(actor, project_id, user_id, username):
    with transaction.atomic():
        project = lock_project(project_id)
        caller = active_member(project, actor)
        can_leader_clear = caller is not None and caller.role == "LEADER" and username is None
        if caller is None or (actor.id != user_id and not can_leader_clear):
            raise CoreAPIError(
                "PERMISSION_DENIED",
                "Bạn chỉ có thể khai báo tài khoản GitHub của mình khi còn là thành viên dự án.",
                403,
            )
        require_project_writable(project)
        member = (
            ProjectMember.objects.select_for_update()
            .filter(project=project, user_id=user_id, status="ACTIVE")
            .first()
        )
        if member is None:
            raise CoreAPIError(
                "MEMBER_NOT_ACTIVE", "Thành viên không còn ở trạng thái hoạt động.", 422
            )
        if member.is_github_verified and member.github_username != username:
            raise CoreAPIError(
                "INVALID_OPERATION",
                "Liên kết tài khoản đã xác thực chỉ có thể thay đổi thông qua cổng ủy quyền OAuth.",
            )
        if (
            username is not None
            and ProjectMember.objects.select_for_update()
            .filter(project=project, status="ACTIVE", github_username__iexact=username)
            .exclude(pk=member.pk)
            .exists()
        ):
            raise CoreAPIError(
                "DUPLICATE_GITHUB_USERNAME_IN_PROJECT",
                "Tên tài khoản GitHub này đã được thành viên khác sử dụng trong dự án.",
                409,
            )
        if member.github_username != username:
            record_work_activity(
                member,
                actor.id,
                "updated",
                field=_GITHUB_USERNAME_FIELD,
                old=member.github_username,
                new=username,
            )
            member.github_username = username
            member.save(update_fields=[_GITHUB_USERNAME_FIELD, "updated_at"])
            emit_work_event(
                project,
                "project.member.github_declared",
                {
                    "user_id": str(user_id),
                    _GITHUB_USERNAME_FIELD: username,
                    _IS_GITHUB_VERIFIED_FIELD: member.is_github_verified,
                },
            )
        message = (
            "Đã gỡ khai báo tài khoản GitHub."
            if username is None
            else "Đã ghi nhận tài khoản GitHub do bạn khai báo."
        )
        return success_response(
            {
                "user_id": str(user_id),
                _GITHUB_USERNAME_FIELD: member.github_username,
                _IS_GITHUB_VERIFIED_FIELD: member.is_github_verified,
            },
            message=message,
        )


def _evict_or_skip_verified_collision(project, member, fact) -> bool:
    if not fact.verified:
        return True
    collider = (
        ProjectMember.objects.select_for_update()
        .filter(
            project=project,
            status="ACTIVE",
            github_username__iexact=fact.github_username,
        )
        .exclude(pk=member.pk)
        .first()
    )
    if collider is None:
        return True
    if collider.is_github_verified:
        logger.warning(
            "Skipping verified GitHub username collision project=%s user=%s",
            project.pk,
            fact.user_id,
        )
        return False
    _clear_unverified_username(collider)
    return True


def _apply_account_fact_for_project(project_id, fact) -> bool:
    with transaction.atomic():
        project = lock_project(project_id)
        member = (
            ProjectMember.objects.select_for_update()
            .filter(project=project, user_id=fact.user_id, status="ACTIVE")
            .first()
        )
        if member is None or (
            member.github_source_version is not None
            and fact.source_version <= member.github_source_version
        ):
            return False
        matching_id = member.github_user_id == fact.github_user_id
        matching_name = (member.github_username or "").casefold() == fact.github_username.casefold()
        if (fact.verified and member.is_github_verified and not (matching_id or matching_name)) or (
            not fact.verified and not matching_id
        ):
            return False
        if not _evict_or_skip_verified_collision(project, member, fact):
            return False
        values = {
            _IS_GITHUB_VERIFIED_FIELD: fact.verified,
            "github_source_version": fact.source_version,
        }
        if fact.verified:
            values.update(
                github_user_id=fact.github_user_id,
                github_username=fact.github_username,
            )
        for field, value in values.items():
            if getattr(member, field) != value:
                record_work_activity(
                    member, None, "updated", field=field, old=getattr(member, field), new=value
                )
                setattr(member, field, value)
        member.save()
        emit_work_event(
            project,
            "project.member.github_mapping_updated",
            {"user_id": str(fact.user_id), **values},
        )
        return True


def apply_account_fact(fact):
    fact.validate()
    project_ids = list(
        ProjectMember.objects.filter(user_id=fact.user_id, status="ACTIVE")
        .order_by(_PROJECT_ID_FIELD)
        .values_list(_PROJECT_ID_FIELD, flat=True)
    )
    return sum(
        1
        for item_project_id in project_ids
        if _apply_account_fact_for_project(item_project_id, fact)
    )


def request_verification(actor, project_id, user_id, scope):
    with transaction.atomic():
        project = lock_project(project_id)
        require_leader(project, actor)
        body = {"user_id": str(user_id)}
        receipt, fresh = claim_receipt(scope, body)
        if not fresh:
            return replay_response(receipt)
        member = ProjectMember.objects.filter(
            project=project, user_id=user_id, status="ACTIVE"
        ).first()
        if member is None:
            raise CoreAPIError(
                "MEMBER_NOT_ACTIVE", "Thành viên không còn ở trạng thái hoạt động.", 422
            )
        data = {
            _PROJECT_ID_FIELD: str(project.pk),
            "user_id": str(user_id),
            "requested_by_user_id": str(actor.id),
        }
        record_work_activity(member, actor.id, "github_verification_requested")
        emit_work_event(project, "project.member.github_verification_requested", data)
        return save_receipt(
            scope,
            body,
            data,
            message="Đã ghi nhận yêu cầu nhắc thành viên xác minh tài khoản GitHub.",
        )
