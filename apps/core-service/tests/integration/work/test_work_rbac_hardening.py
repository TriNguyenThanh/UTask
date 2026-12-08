"""PostgreSQL integration regression tests for Work & Collaboration RBAC hardening."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from io import BytesIO
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest
from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework.throttling import SimpleRateThrottle

from apps.accounts.models import User, UserSession
from apps.authentication.adapters.session_tokens import FamilyRefreshToken, token_expiry
from apps.collaboration.models import Attachment, Comment
from apps.collaboration.views.attachments import AttachmentListConfirmView, PresignView
from apps.courses.models import ClassSection, ClassTeacher, Course, Enrollment
from apps.groups.models import GroupMember, StudyGroup
from apps.integrations.models import TaskGitHubLink
from apps.integrations.services.accounts import apply_account_fact
from apps.projects.models import Project, ProjectMember, State
from apps.projects.services.membership import GroupMemberFact, GroupSnapshot, synchronize_membership
from apps.sprints.models import Sprint
from apps.tasks.models import Task, TaskAssignment
from apps.tasks.queries.my_work import business_today
from infrastructure.integration import AccountFact, ReferenceFact
from infrastructure.storage import R2Storage, _verify_json_stream, _verify_text_stream
from tests.fixtures.ai_plans import FakeChatPlans
from tests.fixtures.storage import InMemoryStorage

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

COMMENTS_URL = "/api/work/comments/"
OVERSIGHT_URL = "/api/work/teacher/oversight/projects/"
PROJECTS_API = "/api/work/projects/"
TASKS_API = "/api/work/tasks/"
GROUPS_API = "/api/classroom/groups/"
UNARCHIVE_SUFFIX = "/unarchive/"
GITHUB_LINKS_SUFFIX = "/github-links/"
PRESIGNED_URL_SUFFIX = "/attachments/presigned-url/"
LABELS_SUFFIX = "/labels/"
RELATIONS_SUFFIX = "/relations/"
TRANSITION_SUFFIX = "/transition/"
DELETED_TASKS_SUFFIX = "/tasks/?status=deleted"
CHAT_PLANS_APPLY_SUFFIX = "/chat-plans/apply/"
PERMISSION_DENIED_CODE = "PERMISSION_DENIED"
PROJECT_ID_KEY = "project_id"
CONTENT_HTML_KEY = "content_html"
EXPECTED_VERSION_KEY = "expected_version"
TARGET_STATE_ID_KEY = "target_state_id"
ACTION_ID_KEY = "action_id"
FILE_NAME_KEY = "file_name"
FILE_SIZE_KEY = "file_size"
CONTENT_TYPE_KEY = "content_type"
TEXT_PLAIN_MIME = "text/plain"
TEST_REPO_ID = "repo-rbac"
PULL_REQUEST_TYPE = "PULL_REQUEST"
TEST_DIGEST = "e" * 64
_ATTACHMENTS_SUFFIX = "/attachments/"
_ATTACHMENT_ID_KEY = "attachment_id"
_ATTACHMENT_UPLOAD_SCOPE = "attachment_upload"
_GITHUB_USERNAME_FIELD = "github_username"
_PREVIOUS_TASK_ID_KEY = "previous_task_id"


def _idem() -> dict[str, str]:
    return {"HTTP_IDEMPOTENCY_KEY": str(uuid4())}


def _session_client(user: User) -> APIClient:
    refresh = FamilyRefreshToken.for_user(user)
    session_id = uuid4()
    family = uuid4()
    refresh["session_id"] = str(session_id)
    refresh["token_family"] = str(family)
    refresh["family_exp"] = refresh["exp"]
    raw_refresh = str(refresh)
    UserSession.objects.create(
        id=session_id,
        user=user,
        token_family=family,
        refresh_token_hash=hashlib.sha256(raw_refresh.encode()).hexdigest(),
        refresh_jti=refresh["jti"],
        ip_address="127.0.0.1",
        user_agent="pytest-work-rbac",
        expires_at=token_expiry(refresh),
    )
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {refresh.access_token}")
    return client


@dataclass
class WorkHardeningEnv:
    teacher: User
    admin: User
    leader: User
    member1: User
    member2: User
    outsider: User
    section: ClassSection
    group: StudyGroup
    leader_enrollment: Enrollment
    member1_enrollment: Enrollment
    member2_enrollment: Enrollment
    project: Project
    project_id: str
    todo: State
    doing: State
    assigned_task: Task
    unassigned_task: Task
    clients: dict


@pytest.fixture
def work_env(make_user) -> WorkHardeningEnv:
    teacher = make_user(roles=("TEACHER",), first_name="Hùng", last_name="Trần")
    admin = make_user(roles=("SYSTEM_ADMIN",), first_name="Quản", last_name="Trị")
    leader = make_user(roles=("STUDENT",), student_id=f"SV{uuid4().hex[:6].upper()}")
    member1 = make_user(roles=("STUDENT",), student_id=f"SV{uuid4().hex[:6].upper()}")
    member2 = make_user(roles=("STUDENT",), student_id=f"SV{uuid4().hex[:6].upper()}")
    outsider = make_user(roles=("STUDENT",), student_id=f"SV{uuid4().hex[:6].upper()}")

    today = timezone.localdate()
    course = Course.objects.create(
        created_by_id=teacher.pk, code=f"C{uuid4().hex[:5].upper()}", name="SE"
    )
    section = ClassSection.objects.create(
        course=course,
        code=f"CL{uuid4().hex[:6].upper()}",
        name="Lớp SE",
        term="2026-1",
        starts_on=today - timedelta(days=5),
        ends_on=today + timedelta(days=90),
        status="OPEN",
        grouping_phase="FORMING",
        group_min_size=1,
        group_max_size=6,
    )
    ClassTeacher.objects.create(
        class_section=section, user_id=teacher.pk, role="PRIMARY", status="ACTIVE"
    )
    group = StudyGroup.objects.create(
        class_section=section, name="Nhóm 1", status="ACTIVE", source_version=1
    )
    enrollments = {}
    for usr, role in ((leader, "LEADER"), (member1, "MEMBER"), (member2, "MEMBER")):
        enr = Enrollment.objects.create(
            class_section=section, user_id=usr.pk, status="ACTIVE", source="TEACHER"
        )
        GroupMember.objects.create(
            class_section=section, group=group, enrollment=enr, role=role, status="ACTIVE"
        )
        enrollments[usr.pk] = enr

    clients = {
        usr.pk: _session_client(usr) for usr in (teacher, admin, leader, member1, member2, outsider)
    }
    proj_resp = clients[leader.pk].post(
        PROJECTS_API,
        {
            "identifier": f"R{uuid4().hex[:5].upper()}",
            "name": "RBAC Project",
            "start_date": today.isoformat(),
            "end_date": (today + timedelta(days=45)).isoformat(),
            "classroom_group_id": str(group.pk),
        },
        format="json",
        **_idem(),
    )
    assert proj_resp.status_code == 201, proj_resp.content
    project = Project.objects.get(pk=proj_resp.json()["data"]["id"])
    todo = State.objects.filter(project=project, group="BACKLOG").first()
    doing = State.objects.filter(project=project, group="STARTED").first()
    assert todo is not None
    assert doing is not None

    assigned_resp = clients[leader.pk].post(
        f"{PROJECTS_API}{project.pk}/tasks/",
        {
            "title": "Task được giao",
            "due_date": business_today().isoformat(),
            "assignee_ids": [str(member1.pk)],
        },
        format="json",
        **_idem(),
    )
    unassigned_resp = clients[leader.pk].post(
        f"{PROJECTS_API}{project.pk}/tasks/",
        {"title": "Task chưa giao", "due_date": business_today().isoformat()},
        format="json",
        **_idem(),
    )
    assert assigned_resp.status_code == 201
    assert unassigned_resp.status_code == 201
    assigned_task = Task.objects.get(pk=assigned_resp.json()["data"]["id"])
    unassigned_task = Task.objects.get(pk=unassigned_resp.json()["data"]["id"])

    return WorkHardeningEnv(
        teacher=teacher,
        admin=admin,
        leader=leader,
        member1=member1,
        member2=member2,
        outsider=outsider,
        section=section,
        group=group,
        leader_enrollment=enrollments[leader.pk],
        member1_enrollment=enrollments[member1.pk],
        member2_enrollment=enrollments[member2.pk],
        project=project,
        project_id=str(project.pk),
        todo=todo,
        doing=doing,
        assigned_task=assigned_task,
        unassigned_task=unassigned_task,
        clients=clients,
    )


def test_leader_cannot_delete_teacher_feedback_or_admin_comments(work_env: WorkHardeningEnv):
    c_teacher = work_env.clients[work_env.teacher.pk].post(
        COMMENTS_URL,
        {PROJECT_ID_KEY: work_env.project_id, CONTENT_HTML_KEY: "<p>Nhận xét giảng viên</p>"},
        format="json",
    )
    assert c_teacher.status_code == 201, c_teacher.content
    teacher_cid = c_teacher.json()["data"]["id"]

    c_admin = work_env.clients[work_env.admin.pk].post(
        COMMENTS_URL,
        {"task_id": str(work_env.assigned_task.pk), CONTENT_HTML_KEY: "<p>Ghi chú admin</p>"},
        format="json",
    )
    assert c_admin.status_code == 201, c_admin.content
    admin_cid = c_admin.json()["data"]["id"]

    c_member = work_env.clients[work_env.member1.pk].post(
        COMMENTS_URL,
        {PROJECT_ID_KEY: work_env.project_id, CONTENT_HTML_KEY: "<p>Bình luận sinh viên</p>"},
        format="json",
    )
    assert c_member.status_code == 201
    member_cid = c_member.json()["data"]["id"]

    leader_client = work_env.clients[work_env.leader.pk]
    del_teacher = leader_client.delete(f"{COMMENTS_URL}{teacher_cid}/")
    assert del_teacher.status_code == 403
    assert del_teacher.json()["error"]["code"] == PERMISSION_DENIED_CODE
    assert Comment.objects.filter(pk=teacher_cid, deleted_at__isnull=True).exists()

    del_admin = leader_client.delete(f"{COMMENTS_URL}{admin_cid}/")
    assert del_admin.status_code == 403
    assert del_admin.json()["error"]["code"] == PERMISSION_DENIED_CODE
    assert Comment.objects.filter(pk=admin_cid, deleted_at__isnull=True).exists()

    assert leader_client.delete(f"{COMMENTS_URL}{member_cid}/").status_code == 200
    assert (
        work_env.clients[work_env.teacher.pk].delete(f"{COMMENTS_URL}{teacher_cid}/").status_code
        == 200
    )
    assert (
        work_env.clients[work_env.admin.pk].delete(f"{COMMENTS_URL}{admin_cid}/").status_code == 200
    )


def test_archived_project_syncs_membership_and_verifies_classroom_on_unarchive(
    work_env: WorkHardeningEnv,
):
    leader_client = work_env.clients[work_env.leader.pk]
    m1_client = work_env.clients[work_env.member1.pk]

    arch = leader_client.post(
        f"{PROJECTS_API}{work_env.project_id}/archive/",
        {EXPECTED_VERSION_KEY: work_env.project.version},
        format="json",
    )
    assert arch.status_code == 200, arch.content

    # Transfer leadership to member1 and remove ex-leader via Classroom while project is archived.
    group_ver = work_env.group.source_version
    xfer = leader_client.post(
        f"{GROUPS_API}{work_env.group.pk}/transfer-leader/",
        {"version": group_ver, "user_id": str(work_env.member1.pk), "reason": "Bàn giao"},
        format="json",
        **_idem(),
    )
    assert xfer.status_code == 200, xfer.content
    removed = work_env.clients[work_env.teacher.pk].post(
        f"{GROUPS_API}{work_env.group.pk}/remove-member/",
        {
            "version": xfer.json()["data"]["source_version"],
            "user_id": str(work_env.leader.pk),
            "reason": "Chuyển nhóm",
        },
        format="json",
        **_idem(),
    )
    assert removed.status_code == 200, removed.content

    work_env.project.refresh_from_db()
    ex_leader_pm = ProjectMember.objects.get(project=work_env.project, user_id=work_env.leader.pk)
    new_leader_pm = ProjectMember.objects.get(project=work_env.project, user_id=work_env.member1.pk)
    assert ex_leader_pm.status == "REMOVED"
    assert new_leader_pm.role == "LEADER"
    assert new_leader_pm.status == "ACTIVE"

    old_unarch = leader_client.post(
        f"{PROJECTS_API}{work_env.project_id}{UNARCHIVE_SUFFIX}",
        {EXPECTED_VERSION_KEY: work_env.project.version},
        format="json",
    )
    assert old_unarch.status_code in (403, 404)

    new_unarch = m1_client.post(
        f"{PROJECTS_API}{work_env.project_id}{UNARCHIVE_SUFFIX}",
        {EXPECTED_VERSION_KEY: work_env.project.version},
        format="json",
    )
    assert new_unarch.status_code == 200, new_unarch.content
    assert new_unarch.json()["data"]["archived_at"] is None

    # Archive project again, archive Classroom group -> current leader cannot unarchive project.
    re_arch = m1_client.post(
        f"{PROJECTS_API}{work_env.project_id}/archive/",
        {EXPECTED_VERSION_KEY: new_unarch.json()["data"]["version"]},
        format="json",
    )
    assert re_arch.status_code == 200
    work_env.group.refresh_from_db()
    grp_arch = work_env.clients[work_env.teacher.pk].patch(
        f"{GROUPS_API}{work_env.group.pk}/",
        {"version": work_env.group.source_version, "status": "ARCHIVED", "reason": "Đóng nhóm"},
        format="json",
        **_idem(),
    )
    assert grp_arch.status_code == 200
    blocked_unarch = m1_client.post(
        f"{PROJECTS_API}{work_env.project_id}{UNARCHIVE_SUFFIX}",
        {EXPECTED_VERSION_KEY: re_arch.json()["data"]["version"]},
        format="json",
    )
    assert blocked_unarch.status_code in (403, 404, 409)


def test_unassigned_member_cannot_mutate_github_links_or_task_attachments(
    work_env: WorkHardeningEnv,
    monkeypatch: pytest.MonkeyPatch,
):
    Project.objects.filter(pk=work_env.project.pk).update(
        github_connection_status="CONNECTED",
        github_repo_id=TEST_REPO_ID,
        github_repo_owner="utask",
        github_repo_name="rbac",
        github_default_branch="main",
        github_connection_generation=1,
    )
    fake_fact = ReferenceFact(
        project_id=work_env.project.pk,
        repo_id=TEST_REPO_ID,
        generation=1,
        source_version=1,
        link_type=PULL_REQUEST_TYPE,
        ref_id="77",
        title="PR 77",
        status="OPEN",
        url="https://github.com/utask/rbac/pull/77",
        is_verified=True,
        synced_at=datetime.now(UTC),
    )
    fake_client = MagicMock()
    fake_client.verify_reference.return_value = fake_fact
    monkeypatch.setattr("apps.integrations.services.links.integration_client", lambda: fake_client)

    unassigned_client = work_env.clients[work_env.member2.pk]
    assigned_client = work_env.clients[work_env.member1.pk]

    denied_create = unassigned_client.post(
        f"{TASKS_API}{work_env.assigned_task.pk}{GITHUB_LINKS_SUFFIX}",
        {"link_type": PULL_REQUEST_TYPE, "github_ref_id": "77"},
        format="json",
        **_idem(),
    )
    assert denied_create.status_code == 403
    assert denied_create.json()["error"]["code"] == PERMISSION_DENIED_CODE

    ok_create = assigned_client.post(
        f"{TASKS_API}{work_env.assigned_task.pk}{GITHUB_LINKS_SUFFIX}",
        {"link_type": PULL_REQUEST_TYPE, "github_ref_id": "77"},
        format="json",
        **_idem(),
    )
    assert ok_create.status_code == 201
    link_id = ok_create.json()["data"]["id"]

    pending_link = TaskGitHubLink.objects.create(
        task=work_env.assigned_task,
        github_repo_id=TEST_REPO_ID,
        connection_generation=1,
        source_version=2,
        link_type="BRANCH",
        github_ref_id="feat/test",
        github_title="feat/test",
        github_url="https://github.com/utask/rbac/tree/feat/test",
        confirmation_status="PENDING",
        is_verified=True,
        synced_at=timezone.now(),
    )
    assert (
        unassigned_client.post(
            f"{TASKS_API}{work_env.assigned_task.pk}{GITHUB_LINKS_SUFFIX}{pending_link.pk}/confirm/",
            {},
            format="json",
            **_idem(),
        ).status_code
        == 403
    )
    assert (
        unassigned_client.delete(
            f"{TASKS_API}{work_env.assigned_task.pk}{GITHUB_LINKS_SUFFIX}{link_id}/"
        ).status_code
        == 403
    )

    storage_fake = InMemoryStorage()
    storage_fake.reset()
    monkeypatch.setattr(
        "apps.collaboration.services.attachments.storage_client", lambda: storage_fake
    )
    monkeypatch.setattr("apps.collaboration.views.attachments.storage_client", lambda: storage_fake)

    assert (
        unassigned_client.post(
            f"{TASKS_API}{work_env.assigned_task.pk}{PRESIGNED_URL_SUFFIX}",
            {FILE_NAME_KEY: "note.txt", FILE_SIZE_KEY: 100, CONTENT_TYPE_KEY: TEXT_PLAIN_MIME},
            format="json",
        ).status_code
        == 403
    )
    assert (
        unassigned_client.post(
            f"{PROJECTS_API}{work_env.project_id}{PRESIGNED_URL_SUFFIX}",
            {FILE_NAME_KEY: "proj.txt", FILE_SIZE_KEY: 100, CONTENT_TYPE_KEY: TEXT_PLAIN_MIME},
            format="json",
        ).status_code
        == 200
    )

    ok_presign = assigned_client.post(
        f"{TASKS_API}{work_env.assigned_task.pk}{PRESIGNED_URL_SUFFIX}",
        {FILE_NAME_KEY: "mine.txt", FILE_SIZE_KEY: 100, CONTENT_TYPE_KEY: TEXT_PLAIN_MIME},
        format="json",
    )
    assert ok_presign.status_code == 200
    att_id = ok_presign.json()["data"][_ATTACHMENT_ID_KEY]
    att_row = Attachment.objects.get(pk=att_id)
    storage_fake.put_object(att_row.storage_key, size=100, content_type=TEXT_PLAIN_MIME)
    assert (
        assigned_client.post(
            f"{TASKS_API}{work_env.assigned_task.pk}{_ATTACHMENTS_SUFFIX}",
            {_ATTACHMENT_ID_KEY: att_id},
            format="json",
            **_idem(),
        ).status_code
        == 200
    )
    # Uploader who is later unassigned can still delete their own attachment.
    TaskAssignment.objects.filter(task=work_env.assigned_task, user_id=work_env.member1.pk).delete()
    assert (
        assigned_client.delete(
            f"{TASKS_API}{work_env.assigned_task.pk}{_ATTACHMENTS_SUFFIX}{att_id}/"
        ).status_code
        == 200
    )


def test_member_restricted_on_labels_relations_reorder_and_deleted_tasks(
    work_env: WorkHardeningEnv,
):
    leader_client = work_env.clients[work_env.leader.pk]
    m1_client = work_env.clients[work_env.member1.pk]
    teacher_client = work_env.clients[work_env.teacher.pk]

    lbl = leader_client.post(
        f"{PROJECTS_API}{work_env.project_id}{LABELS_SUFFIX}",
        {"name": "Backend", "color": "#2563EB"},
        format="json",
    )
    assert lbl.status_code == 201
    label_id = lbl.json()["data"]["id"]

    # Member cannot create/update project labels or assign task labels.
    assert (
        m1_client.post(
            f"{PROJECTS_API}{work_env.project_id}{LABELS_SUFFIX}",
            {"name": "Rogue", "color": "#DC2626"},
            format="json",
        ).status_code
        == 403
    )
    assert (
        m1_client.patch(
            f"{PROJECTS_API}{work_env.project_id}{LABELS_SUFFIX}{label_id}/",
            {"name": "Renamed"},
            format="json",
        ).status_code
        == 403
    )
    assert (
        m1_client.post(
            f"{TASKS_API}{work_env.assigned_task.pk}{LABELS_SUFFIX}",
            {
                EXPECTED_VERSION_KEY: work_env.assigned_task.version,
                "action": "ADD",
                "label_ids": [label_id],
            },
            format="json",
        ).status_code
        == 403
    )

    # Assigned member cannot create or delete task relations.
    leader_rel = leader_client.post(
        f"{TASKS_API}{work_env.assigned_task.pk}{RELATIONS_SUFFIX}",
        {"related_task_id": str(work_env.unassigned_task.pk), "relation_type": "BLOCKS"},
        format="json",
    )
    assert leader_rel.status_code == 201
    rel_id = leader_rel.json()["data"]["id"]
    assert (
        m1_client.post(
            f"{TASKS_API}{work_env.assigned_task.pk}{RELATIONS_SUFFIX}",
            {"related_task_id": str(work_env.unassigned_task.pk), "relation_type": "RELATES_TO"},
            format="json",
        ).status_code
        == 403
    )
    assert (
        m1_client.delete(
            f"{TASKS_API}{work_env.assigned_task.pk}{RELATIONS_SUFFIX}{rel_id}/"
        ).status_code
        == 403
    )

    # Assigned member can move task to another column, but cannot reorder in same column.
    work_env.assigned_task.refresh_from_db()
    move_col = m1_client.patch(
        f"{TASKS_API}{work_env.assigned_task.pk}{TRANSITION_SUFFIX}",
        {
            EXPECTED_VERSION_KEY: work_env.assigned_task.version,
            TARGET_STATE_ID_KEY: str(work_env.doing.pk),
        },
        format="json",
    )
    assert move_col.status_code == 200
    t_doing = move_col.json()["data"]

    leader_move = leader_client.patch(
        f"{TASKS_API}{work_env.unassigned_task.pk}{TRANSITION_SUFFIX}",
        {
            EXPECTED_VERSION_KEY: work_env.unassigned_task.version,
            TARGET_STATE_ID_KEY: str(work_env.doing.pk),
            _PREVIOUS_TASK_ID_KEY: t_doing["id"],
        },
        format="json",
    )
    assert leader_move.status_code == 200

    reorder_denied = m1_client.patch(
        f"{TASKS_API}{t_doing['id']}{TRANSITION_SUFFIX}",
        {
            EXPECTED_VERSION_KEY: t_doing["version"],
            TARGET_STATE_ID_KEY: str(work_env.doing.pk),
            _PREVIOUS_TASK_ID_KEY: str(work_env.unassigned_task.pk),
        },
        format="json",
    )
    assert reorder_denied.status_code == 403
    assert reorder_denied.json()["error"]["code"] == "LEADER_PERMISSION_REQUIRED"

    # Soft-deleted tasks hidden from MEMBER and TEACHER under ?status=deleted.
    work_env.unassigned_task.refresh_from_db()
    assert (
        leader_client.delete(
            f"{TASKS_API}{work_env.unassigned_task.pk}/",
            {EXPECTED_VERSION_KEY: work_env.unassigned_task.version},
            format="json",
        ).status_code
        == 200
    )
    assert (
        m1_client.get(f"{PROJECTS_API}{work_env.project_id}{DELETED_TASKS_SUFFIX}").status_code
        == 403
    )
    assert (
        teacher_client.get(f"{PROJECTS_API}{work_env.project_id}{DELETED_TASKS_SUFFIX}").status_code
        == 403
    )
    leader_deleted = leader_client.get(f"{PROJECTS_API}{work_env.project_id}{DELETED_TASKS_SUFFIX}")
    assert leader_deleted.status_code == 200
    assert [row["id"] for row in leader_deleted.json()["data"]] == [
        str(work_env.unassigned_task.pk)
    ]


def test_ai_plan_apply_blocks_archived_project_and_edge_abuses(work_env: WorkHardeningEnv):
    FakeChatPlans.reset()
    with override_settings(AI_CHAT_PLAN_ADAPTER="tests.fixtures.ai_plans.FakeChatPlans"):
        leader_client = work_env.clients[work_env.leader.pk]
        m1_client = work_env.clients[work_env.member1.pk]

        # 1. SUBTASK nested under SUBTASK -> 422
        sub1 = Task.objects.create(
            project=work_env.project,
            sequence_id=90,
            state=work_env.todo,
            type="SUBTASK",
            parent=work_env.assigned_task,
            title="Sub 1",
            created_by_user_id=work_env.leader.pk,
        )
        p_nested = uuid4()
        FakeChatPlans.register(
            plan_id=p_nested,
            project_id=work_env.project.pk,
            digest=TEST_DIGEST,
            actions=[
                {
                    ACTION_ID_KEY: "nested_sub",
                    "type": "create_task",
                    "fields": {
                        "title": "Nested Sub",
                        "type": "SUBTASK",
                        "parent": {
                            "kind": "task",
                            "task_id": str(sub1.pk),
                            "version": sub1.version,
                        },
                    },
                }
            ],
        )
        assert (
            leader_client.post(
                f"{PROJECTS_API}{work_env.project_id}{CHAT_PLANS_APPLY_SUFFIX}",
                {"plan_id": str(p_nested), "version": 1, "digest": TEST_DIGEST},
                format="json",
                **_idem(),
            ).status_code
            == 422
        )

        # 2. Transition into soft-deleted State -> 422
        del_state = State.objects.create(
            project=work_env.project,
            name="Deleted",
            slug="deleted-state",
            color="#000000",
            sequence=99000,
            group="UNSTARTED",
            deleted_at=timezone.now(),
        )
        p_del_state = uuid4()
        FakeChatPlans.register(
            plan_id=p_del_state,
            project_id=work_env.project.pk,
            digest=TEST_DIGEST,
            actions=[
                {
                    ACTION_ID_KEY: "bad_state",
                    "type": "update_task",
                    "target": {
                        "kind": "task",
                        "task_id": str(work_env.assigned_task.pk),
                        "version": work_env.assigned_task.version,
                    },
                    "fields": {"state_id": str(del_state.pk)},
                }
            ],
        )
        assert (
            leader_client.post(
                f"{PROJECTS_API}{work_env.project_id}{CHAT_PLANS_APPLY_SUFFIX}",
                {"plan_id": str(p_del_state), "version": 1, "digest": TEST_DIGEST},
                format="json",
                **_idem(),
            ).status_code
            == 422
        )

        # 3. Member update_task without task_id -> 422 (no 500 KeyError)
        p_missing_tid = uuid4()
        FakeChatPlans.register(
            plan_id=p_missing_tid,
            project_id=work_env.project.pk,
            digest=TEST_DIGEST,
            actions=[
                {
                    ACTION_ID_KEY: "missing_tid",
                    "type": "update_task",
                    "target": {"kind": "task", ACTION_ID_KEY: "nonexistent"},
                    "fields": {"title": "Invalid"},
                }
            ],
        )
        assert (
            m1_client.post(
                f"{PROJECTS_API}{work_env.project_id}{CHAT_PLANS_APPLY_SUFFIX}",
                {"plan_id": str(p_missing_tid), "version": 1, "digest": TEST_DIGEST},
                format="json",
                **_idem(),
            ).status_code
            == 422
        )

        # 4. Archived project rejects apply_chat_plan without creating tasks or sprints.
        work_env.project.archived_at = timezone.now()
        work_env.project.save(update_fields=["archived_at"])
        p_arch = uuid4()
        FakeChatPlans.register(
            plan_id=p_arch,
            project_id=work_env.project.pk,
            digest=TEST_DIGEST,
            actions=[{ACTION_ID_KEY: "s1", "type": "create_sprint", "fields": {"name": "Blocked"}}],
        )
        before_sprints = Sprint.objects.filter(project=work_env.project).count()
        arch_resp = leader_client.post(
            f"{PROJECTS_API}{work_env.project_id}{CHAT_PLANS_APPLY_SUFFIX}",
            {"plan_id": str(p_arch), "version": 1, "digest": TEST_DIGEST},
            format="json",
            **_idem(),
        )
        assert arch_resp.status_code == 400
        assert arch_resp.json()["error"]["code"] == "INVALID_OPERATION"
        assert Sprint.objects.filter(project=work_env.project).count() == before_sprints
    FakeChatPlans.reset()


def test_admin_feedback_blocks_mentions_and_stale_group_plus_oversight_and_openapi(
    work_env: WorkHardeningEnv,
):
    admin_client = work_env.clients[work_env.admin.pk]
    leader_client = work_env.clients[work_env.leader.pk]

    # SYSTEM_ADMIN cannot mention either member UUID or non-member UUID (same 403, no oracle).
    for probed_uid in (work_env.member1.pk, work_env.outsider.pk):
        res = admin_client.post(
            COMMENTS_URL,
            {
                PROJECT_ID_KEY: work_env.project_id,
                CONTENT_HTML_KEY: "<p>Probe</p>",
                "mentioned_user_ids": [str(probed_uid)],
            },
            format="json",
        )
        assert res.status_code == 403
        assert res.json()["error"]["code"] == PERMISSION_DENIED_CODE

    # Archiving the linked group immediately revokes SYSTEM_ADMIN comment capability.
    work_env.group.status = "ARCHIVED"
    work_env.group.save(update_fields=["status"])
    stale_res = admin_client.post(
        COMMENTS_URL,
        {PROJECT_ID_KEY: work_env.project_id, CONTENT_HTML_KEY: "<p>After group archive</p>"},
        format="json",
    )
    assert stale_res.status_code == 404

    # Oversight returns 403 FORBIDDEN_TEACHER_ONLY for non-teachers, 200 for TEACHER.
    for client in (leader_client, admin_client):
        resp = client.get(OVERSIGHT_URL)
        assert resp.status_code == 403
        assert resp.json()["error"]["code"] == "FORBIDDEN_TEACHER_ONLY"
    assert work_env.clients[work_env.teacher.pk].get(OVERSIGHT_URL).status_code == 200

    # Public Work OpenAPI excludes /api/v1/internal/ paths.
    schema = APIClient().get("/api/work/openapi/", HTTP_ACCEPT="application/json").json()
    assert not any("/api/v1/internal/" in p for p in schema["paths"])


def _assert_student_work_writes_blocked(work_env: WorkHardeningEnv) -> None:
    leader_client = work_env.clients[work_env.leader.pk]
    m1_client = work_env.clients[work_env.member1.pk]

    assert (
        leader_client.post(
            f"{PROJECTS_API}{work_env.project_id}/tasks/",
            {"title": "Blocked create", "due_date": business_today().isoformat()},
            format="json",
            **_idem(),
        ).status_code
        == 400
    )
    assert (
        m1_client.patch(
            f"{TASKS_API}{work_env.assigned_task.pk}/",
            {EXPECTED_VERSION_KEY: work_env.assigned_task.version, "title": "Blocked update"},
            format="json",
        ).status_code
        == 400
    )
    assert (
        m1_client.patch(
            f"{TASKS_API}{work_env.assigned_task.pk}{TRANSITION_SUFFIX}",
            {
                EXPECTED_VERSION_KEY: work_env.assigned_task.version,
                TARGET_STATE_ID_KEY: str(work_env.doing.pk),
            },
            format="json",
        ).status_code
        == 400
    )
    assert (
        leader_client.post(
            f"{PROJECTS_API}{work_env.project_id}{LABELS_SUFFIX}",
            {"name": "Blocked label", "color": "#112233"},
            format="json",
        ).status_code
        == 400
    )
    assert (
        m1_client.post(
            f"{PROJECTS_API}{work_env.project_id}{PRESIGNED_URL_SUFFIX}",
            {FILE_NAME_KEY: "blocked.txt", FILE_SIZE_KEY: 10, CONTENT_TYPE_KEY: TEXT_PLAIN_MIME},
            format="json",
        ).status_code
        == 400
    )
    assert (
        leader_client.post(
            COMMENTS_URL,
            {PROJECT_ID_KEY: work_env.project_id, CONTENT_HTML_KEY: "<p>Blocked student</p>"},
            format="json",
        ).status_code
        == 400
    )
    assert (
        m1_client.patch(
            f"{PROJECTS_API}{work_env.project_id}/members/{work_env.member1.pk}/github/",
            {_GITHUB_USERNAME_FIELD: "blocked-dev"},
            format="json",
        ).status_code
        == 400
    )


def test_classroom_closed_and_archived_write_feedback_matrix_q1a(work_env: WorkHardeningEnv):
    teacher_client = work_env.clients[work_env.teacher.pk]
    leader_client = work_env.clients[work_env.leader.pk]

    # Q1-A: ClassSection CLOSED blocks ALL student Work writes but STILL allows teacher feedback.
    work_env.section.status = "CLOSED"
    work_env.section.save(update_fields=["status"])

    _assert_student_work_writes_blocked(work_env)

    with override_settings(AI_CHAT_PLAN_ADAPTER="tests.fixtures.ai_plans.FakeChatPlans"):
        FakeChatPlans.reset()
        plan_id = uuid4()
        FakeChatPlans.register(
            plan_id=plan_id,
            project_id=work_env.project.pk,
            digest=TEST_DIGEST,
            actions=[{ACTION_ID_KEY: "c1", "type": "create_sprint", "fields": {"name": "Blocked"}}],
        )
        assert (
            leader_client.post(
                f"{PROJECTS_API}{work_env.project_id}{CHAT_PLANS_APPLY_SUFFIX}",
                {"plan_id": str(plan_id), "version": 1, "digest": TEST_DIGEST},
                format="json",
                **_idem(),
            ).status_code
            == 400
        )
        FakeChatPlans.reset()

    teacher_closed_comment = teacher_client.post(
        COMMENTS_URL,
        {PROJECT_ID_KEY: work_env.project_id, CONTENT_HTML_KEY: "<p>Nhận xét chấm điểm</p>"},
        format="json",
    )
    assert teacher_closed_comment.status_code == 201

    # Q1-A: ClassSection ARCHIVED blocks BOTH teacher feedback and student Work writes.
    work_env.section.status = "ARCHIVED"
    work_env.section.save(update_fields=["status"])
    _assert_student_work_writes_blocked(work_env)
    arch_sec_comment = teacher_client.post(
        COMMENTS_URL,
        {PROJECT_ID_KEY: work_env.project_id, CONTENT_HTML_KEY: "<p>Blocked archived sec</p>"},
        format="json",
    )
    assert arch_sec_comment.status_code == 409
    assert arch_sec_comment.json()["error"]["code"] == "CLASSROOM_SCOPE_DENIED"

    # Q1-A: StudyGroup ARCHIVED blocks teacher feedback and student Work writes.
    work_env.section.status = "OPEN"
    work_env.section.save(update_fields=["status"])
    work_env.group.status = "ARCHIVED"
    work_env.group.save(update_fields=["status"])
    _assert_student_work_writes_blocked(work_env)
    arch_grp_comment = teacher_client.post(
        COMMENTS_URL,
        {PROJECT_ID_KEY: work_env.project_id, CONTENT_HTML_KEY: "<p>Blocked archived grp</p>"},
        format="json",
    )
    assert arch_grp_comment.status_code == 409
    assert arch_grp_comment.json()["error"]["code"] == "CLASSROOM_SCOPE_DENIED"


def test_github_username_validation_uniqueness_eviction_and_membership_cleanup(
    work_env: WorkHardeningEnv,
):
    leader_client = work_env.clients[work_env.leader.pk]
    m1_client = work_env.clients[work_env.member1.pk]
    m2_client = work_env.clients[work_env.member2.pk]
    gh_url_m1 = f"{PROJECTS_API}{work_env.project_id}/members/{work_env.member1.pk}/github/"
    gh_url_m2 = f"{PROJECTS_API}{work_env.project_id}/members/{work_env.member2.pk}/github/"

    # Invalid username formats rejected cleanly.
    for bad in ("-badstart", "double--hyphen", "x" * 40, "space name"):
        bad_resp = m1_client.patch(gh_url_m1, {_GITHUB_USERNAME_FIELD: bad}, format="json")
        assert bad_resp.status_code == 400

    # Unique active handle within project + case-insensitive duplicate blocked (409).
    ok_decl = m1_client.patch(gh_url_m1, {_GITHUB_USERNAME_FIELD: "alice-dev"}, format="json")
    assert ok_decl.status_code == 200
    dup = m2_client.patch(gh_url_m2, {_GITHUB_USERNAME_FIELD: "ALICE-DEV"}, format="json")
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "DUPLICATE_GITHUB_USERNAME_IN_PROJECT"

    # Leader can clear an unverified declaration (None), freeing the handle.
    cleared = leader_client.patch(gh_url_m1, {_GITHUB_USERNAME_FIELD: None}, format="json")
    assert cleared.status_code == 200
    pm1_cleared = ProjectMember.objects.get(project=work_env.project, user_id=work_env.member1.pk)
    assert pm1_cleared.github_username is None

    # Member2 squats unverified "bob-dev"; verified AccountFact for Member1 evicts Member2 safely.
    squat = m2_client.patch(gh_url_m2, {_GITHUB_USERNAME_FIELD: "bob-dev"}, format="json")
    assert squat.status_code == 200
    assert (
        m1_client.patch(gh_url_m1, {_GITHUB_USERNAME_FIELD: "temp-m1"}, format="json").status_code
        == 200
    )
    applied = apply_account_fact(
        AccountFact(
            user_id=work_env.member1.pk,
            github_user_id="1001",
            github_username="bob-dev",
            source_version=1,
            verified=True,
        )
    )
    assert applied == 1
    pm1 = ProjectMember.objects.get(project=work_env.project, user_id=work_env.member1.pk)
    pm2 = ProjectMember.objects.get(project=work_env.project, user_id=work_env.member2.pk)
    assert pm1.github_username == "bob-dev"
    assert pm1.is_github_verified is True
    assert pm2.github_username is None

    # Verified owner cannot be overwritten with None by leader.
    clear_verified = leader_client.patch(gh_url_m1, {_GITHUB_USERNAME_FIELD: None}, format="json")
    assert clear_verified.status_code == 400

    # synchronize_membership: clears unverified handle on removal & resolves reactivation.
    redecl = m2_client.patch(gh_url_m2, {_GITHUB_USERNAME_FIELD: "carol-dev"}, format="json")
    assert redecl.status_code == 200
    next_ver = work_env.project.group_source_version + 1
    snap_removed = GroupSnapshot(
        group_id=str(work_env.group.pk),
        class_id=str(work_env.section.pk),
        source_version=next_ver,
        members=(
            GroupMemberFact(user_id=work_env.leader.pk, role="LEADER", status="ACTIVE"),
            GroupMemberFact(user_id=work_env.member1.pk, role="MEMBER", status="ACTIVE"),
        ),
    )
    assert synchronize_membership(work_env.project.pk, snap_removed) is True
    pm2.refresh_from_db()
    assert pm2.status == "REMOVED"
    assert pm2.github_username is None

    # Reactivate a removed member with previously claimed handle colliding against active member.
    ProjectMember.objects.filter(project=work_env.project, user_id=work_env.member2.pk).update(
        github_username="bob-dev", is_github_verified=False
    )
    snap_rejoined = GroupSnapshot(
        group_id=str(work_env.group.pk),
        class_id=str(work_env.section.pk),
        source_version=next_ver + 1,
        members=(
            GroupMemberFact(user_id=work_env.leader.pk, role="LEADER", status="ACTIVE"),
            GroupMemberFact(user_id=work_env.member1.pk, role="MEMBER", status="ACTIVE"),
            GroupMemberFact(user_id=work_env.member2.pk, role="MEMBER", status="ACTIVE"),
        ),
    )
    assert synchronize_membership(work_env.project.pk, snap_rejoined) is True
    pm2.refresh_from_db()
    assert pm2.status == "ACTIVE"
    assert pm2.github_username is None


def test_subtask_depth_member_rank_sprint_snapshot_and_storage_precheck(
    work_env: WorkHardeningEnv,
    monkeypatch,
):
    assert PresignView.throttle_scope == _ATTACHMENT_UPLOAD_SCOPE
    assert AttachmentListConfirmView.throttle_scope == _ATTACHMENT_UPLOAD_SCOPE

    leader_client = work_env.clients[work_env.leader.pk]
    m1_client = work_env.clients[work_env.member1.pk]

    # M-6a: create_subtask rejects nested subtask-of-subtask (422).
    sub_resp = leader_client.post(
        f"{TASKS_API}{work_env.assigned_task.pk}/subtasks/",
        {"title": "Subtask cấp 1"},
        format="json",
        **_idem(),
    )
    assert sub_resp.status_code == 201
    sub_id = sub_resp.json()["data"]["id"]
    nested_resp = leader_client.post(
        f"{TASKS_API}{sub_id}/subtasks/",
        {"title": "Subtask cấp 2 bị chặn"},
        format="json",
        **_idem(),
    )
    assert nested_resp.status_code == 422

    # M-6b: MEMBER cross-column transition appends at end of target column.
    t_doing = leader_client.post(
        f"{PROJECTS_API}{work_env.project_id}/tasks/",
        {
            "title": "Doing 1",
            "state_id": str(work_env.doing.pk),
            "due_date": business_today().isoformat(),
        },
        format="json",
        **_idem(),
    ).json()["data"]
    moved = m1_client.patch(
        f"{TASKS_API}{work_env.assigned_task.pk}{TRANSITION_SUFFIX}",
        {
            EXPECTED_VERSION_KEY: work_env.assigned_task.version,
            TARGET_STATE_ID_KEY: str(work_env.doing.pk),
            _PREVIOUS_TASK_ID_KEY: None,
        },
        format="json",
    )
    assert moved.status_code == 200
    assert float(moved.json()["data"]["sort_order"]) > float(t_doing["sort_order"])

    # M-7a: sprint scope_read (progress/burndown) does not invoke lock_project.
    sprint = Sprint.objects.create(
        project=work_env.project,
        name="Sprint 1",
        status="ACTIVE",
        started_at=timezone.now(),
        start_date=business_today(),
        end_date=business_today() + timedelta(days=7),
    )
    with patch(
        "apps.projects.services.locking.lock_project",
        side_effect=AssertionError("lock_project should not run on sprint read"),
    ):
        prog = m1_client.get(f"/api/work/sprints/{sprint.pk}/progress/")
        burn = m1_client.get(f"/api/work/sprints/{sprint.pk}/burndown/")
    assert prog.status_code == 200
    assert burn.status_code == 200

    # M-7b & M-9: precheck + R2Storage stream bounds + attachment_upload throttle.
    storage = InMemoryStorage
    storage.reset()
    with override_settings(
        CORE_STORAGE_ADAPTER="tests.fixtures.storage.InMemoryStorage",
        WORK_STORAGE_ADAPTER="tests.fixtures.storage.InMemoryStorage",
    ):
        try:
            presign_ok = m1_client.post(
                f"{PROJECTS_API}{work_env.project_id}{PRESIGNED_URL_SUFFIX}",
                {FILE_NAME_KEY: "note.txt", FILE_SIZE_KEY: 12, CONTENT_TYPE_KEY: TEXT_PLAIN_MIME},
                format="json",
            )
            assert presign_ok.status_code == 200
            att_id = presign_ok.json()["data"][_ATTACHMENT_ID_KEY]
            work_env.section.status = "CLOSED"
            work_env.section.save(update_fields=["status"])
            storage.fail_on["inspect"] = AssertionError(
                "storage.inspect called before subject precheck"
            )
            closed_confirm = m1_client.post(
                f"{PROJECTS_API}{work_env.project_id}{_ATTACHMENTS_SUFFIX}",
                {_ATTACHMENT_ID_KEY: att_id},
                format="json",
                **_idem(),
            )
            assert closed_confirm.status_code == 400
            storage.fail_on.clear()

            work_env.section.status = "OPEN"
            work_env.section.save(update_fields=["status"])

            assert _verify_json_stream(BytesIO(b"{}"), 5 * 1024 * 1024 + 1) is False
            bad_text_stream = BytesIO(b"\xff\xfe")
            with pytest.raises(UnicodeError):
                _verify_text_stream(bad_text_stream, 2)

            bad_stream = MagicMock()
            bad_stream.read.side_effect = [b"\xff\xfe", b""]
            mock_s3 = MagicMock()
            mock_s3.head_object.return_value = {
                "ContentLength": 2,
                "ContentType": TEXT_PLAIN_MIME,
                "ETag": '"e1"',
            }
            mock_s3.get_object.return_value = {"Body": bad_stream}
            r2 = R2Storage()
            with (
                patch.object(
                    r2, "_resolve_config", return_value=("https://r2", "ak", "sk", "bucket")
                ),
                patch.object(r2, "client", return_value=mock_s3),
            ):
                facts = r2.inspect(
                    MagicMock(storage_key="work/k", file_size=2, content_type=TEXT_PLAIN_MIME)
                )
            assert facts.valid_content is False
            assert bad_stream.close.called

            monkeypatch.setitem(
                SimpleRateThrottle.THROTTLE_RATES, _ATTACHMENT_UPLOAD_SCOPE, "1/min"
            )
            cache.clear()
            for _ in range(3):
                assert (
                    m1_client.get(
                        f"{PROJECTS_API}{work_env.project_id}{_ATTACHMENTS_SUFFIX}"
                    ).status_code
                    == 200
                )
            assert (
                m1_client.post(
                    f"{PROJECTS_API}{work_env.project_id}{PRESIGNED_URL_SUFFIX}",
                    {FILE_NAME_KEY: "n2.txt", FILE_SIZE_KEY: 12, CONTENT_TYPE_KEY: TEXT_PLAIN_MIME},
                    format="json",
                ).status_code
                == 200
            )
            assert (
                m1_client.post(
                    f"{PROJECTS_API}{work_env.project_id}{PRESIGNED_URL_SUFFIX}",
                    {FILE_NAME_KEY: "n3.txt", FILE_SIZE_KEY: 12, CONTENT_TYPE_KEY: TEXT_PLAIN_MIME},
                    format="json",
                ).status_code
                == 429
            )
        finally:
            cache.clear()
            storage.reset()
