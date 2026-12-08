from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound

from apps.activities.services import record_work_activity
from apps.collaboration.models import Comment, CommentMention
from apps.collaboration.permissions import admin_feedback_access
from apps.collaboration.queries import comment_queryset, hydrate_comment_profiles
from apps.collaboration.serializers import CommentSerializer
from apps.collaboration.serializers.events import (
    MentionIntentSerializer,
    TeacherFeedbackEventSerializer,
)
from apps.groups.interface import VerifiedFeedbackScope
from apps.messaging.services.outbox import emit_work_event
from apps.projects.permissions import active_member, is_project_classroom_writable
from apps.projects.services.locking import lock_project
from apps.tasks.models import Task
from common.content import clean_content
from common.errors import CoreAPIError
from common.responses import success_response


def _require_comment_actor_permission(project, comment, actor, member, *, delete: bool) -> None:
    if comment is None or comment.user_id == actor.id:
        return
    author_is_project_member = (
        not comment.is_teacher_feedback and project.members.filter(user_id=comment.user_id).exists()
    )
    can_leader_delete = (
        delete and member is not None and member.role == "LEADER" and author_is_project_member
    )
    if can_leader_delete:
        return
    message = (
        "Không thể xóa nhận xét của giảng viên hoặc bình luận ngoài phạm vi thành viên dự án."
        if delete and member is not None and member.role == "LEADER"
        else "Chỉ tác giả mới có quyền sửa bình luận; tác giả hoặc trưởng nhóm "
        "có quyền xóa bình luận thành viên."
    )
    raise CoreAPIError("PERMISSION_DENIED", message, 403)


def comment_command(
    actor,
    project_id,
    payload,
    *,
    task_id=None,
    comment_id=None,
    teacher=False,
    teacher_mentions=frozenset(),
    delete=False,
):
    with transaction.atomic():
        project = lock_project(project_id)
        member = active_member(project, actor)
        if member is None:
            if isinstance(teacher, VerifiedFeedbackScope):
                teacher.validate(actor, project)
            elif not admin_feedback_access(actor, project):
                raise NotFound("Không tìm thấy đối tượng bình luận yêu cầu.")
        task = (
            Task.objects.select_for_update()
            .filter(pk=task_id, project=project, deleted_at__isnull=True)
            .first()
            if task_id
            else None
        )
        classroom_readonly = member is not None and not is_project_classroom_writable(project)
        if (
            (task_id and task is None)
            or project.archived_at
            or classroom_readonly
            or (task and task.archived_at)
        ):
            raise CoreAPIError(
                "INVALID_OPERATION", "Nội dung được bình luận hiện không thể chỉnh sửa."
            )
        comment = (
            Comment.objects.select_for_update()
            .filter(pk=comment_id, deleted_at__isnull=True)
            .first()
            if comment_id
            else None
        )
        if comment_id and (
            comment is None
            or comment.task_id != task_id
            or comment.project_id != (None if task_id else project.pk)
        ):
            raise NotFound("Không tìm thấy bình luận yêu cầu.")
        _require_comment_actor_permission(project, comment, actor, member, delete=delete)
        if delete:
            comment.deleted_at = timezone.now()
            comment.save(update_fields=["deleted_at", "updated_at"])
            verb, status = "deleted", 200
        else:
            html, text, parsed = clean_content(payload["content_html"])
            mentions = parsed | set(payload.get("mentioned_user_ids", []))
            active = set(
                project.members.filter(status="ACTIVE", user_id__in=mentions).values_list(
                    "user_id", flat=True
                )
            )
            if mentions - active - set(teacher_mentions):
                raise CoreAPIError(
                    "VALIDATION_ERROR",
                    "Người được nhắc tên (@mention) không thuộc phạm vi dự án hiện tại.",
                    422,
                )
            previous = set(comment.mentions.values_list("user_id", flat=True)) if comment else set()
            if comment:
                old = {"content_html": comment.content_html, "mentioned_user_ids": sorted(previous)}
                comment.content_html, comment.content_stripped = html, text
                comment.save(update_fields=["content_html", "content_stripped", "updated_at"])
                record_work_activity(
                    comment,
                    actor.id,
                    "updated",
                    field="content",
                    old=old,
                    new={"content_html": html, "mentioned_user_ids": sorted(mentions)},
                )
                verb, status = "updated", 200
            else:
                comment = Comment.objects.create(
                    task=task,
                    project=None if task else project,
                    user_id=actor.id,
                    content_html=html,
                    content_stripped=text,
                    is_teacher_feedback=isinstance(teacher, VerifiedFeedbackScope)
                    and member is None,
                )
                verb, status = "created", 201
            CommentMention.objects.filter(comment=comment, user_id__in=previous - mentions).delete()
            CommentMention.objects.bulk_create(
                [
                    CommentMention(comment=comment, user_id=user_id)
                    for user_id in sorted(mentions - previous)
                ]
            )
            if mentions - previous:
                emit_work_event(
                    project,
                    "comment.mentions.added",
                    MentionIntentSerializer(
                        {
                            "comment_id": str(comment.pk),
                            "task_id": str(task.pk) if task else None,
                            "recipient_ids": [str(value) for value in sorted(mentions - previous)],
                            "actor_user_id": str(actor.id),
                        }
                    ).data,
                    aggregate_type="comment",
                    aggregate_id=comment.pk,
                )
        comment_row = comment_queryset().get(pk=comment.pk)
        hydrate_comment_profiles([comment_row])
        data = CommentSerializer(comment_row).data
        if verb != "updated":
            record_work_activity(comment, actor.id, verb, new=data)
        project.board_revision += 1
        project.save(update_fields=["board_revision"])
        emit_work_event(
            project, "comment." + verb, data, aggregate_type="comment", aggregate_id=comment.pk
        )
        if verb == "created" and comment.is_teacher_feedback:
            emit_work_event(
                project,
                "teacher.feedback.added",
                TeacherFeedbackEventSerializer(
                    comment_row,
                    context={
                        "scope_source_version": teacher.source_version,
                        "recipient_ids": list(
                            project.members.filter(status="ACTIVE").values_list(
                                "user_id", flat=True
                            )
                        ),
                    },
                ).data,
                aggregate_type="comment",
                aggregate_id=comment.pk,
            )
        return success_response(
            data,
            status=status,
            message={
                "created": "Đã gửi nhận xét của giảng viên."
                if comment.is_teacher_feedback
                else "Đã gửi bình luận.",
                "updated": "Đã cập nhật bình luận.",
                "deleted": "Đã xóa bình luận.",
            }[verb],
        )
