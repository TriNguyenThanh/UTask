"""Integration security tests for project/task attachment presign and confirm flows (SEC-03)."""

from __future__ import annotations

from datetime import timedelta
from uuid import uuid4

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.collaboration.models import Attachment
from apps.courses.models import ClassSection, Course, Enrollment
from apps.groups.models import GroupMember, StudyGroup
from apps.projects.models import Project
from tests.fixtures.storage import InMemoryStorage

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


def _login_client(user) -> APIClient:
    auth_client = APIClient()
    reply = auth_client.post(
        "/api/auth/login",
        {"email": user.email, "password": "StrongPass123!"},
        format="json",
        secure=True,
    )
    assert reply.status_code == 200, reply.content
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {reply.json()['data']['access']}")
    return client


@pytest.fixture
def memory_storage(settings):
    adapter_path = "tests.fixtures.storage.InMemoryStorage"
    settings.CORE_STORAGE_ADAPTER = adapter_path
    settings.WORK_STORAGE_ADAPTER = adapter_path
    InMemoryStorage.reset()
    yield InMemoryStorage
    InMemoryStorage.reset()


@pytest.fixture
def attachment_scope(make_user):
    leader = make_user(roles=("STUDENT",), first_name="Leader", last_name="Upload")
    member = make_user(roles=("STUDENT",), first_name="Member", last_name="Upload")
    outsider = make_user(roles=("STUDENT",), first_name="Outsider", last_name="Upload")

    today = timezone.localdate()
    course = Course.objects.create(code=f"ATT{uuid4().hex[:5].upper()}", name="Attachment Sec")
    section = ClassSection.objects.create(
        course=course,
        code=f"AS{uuid4().hex[:6].upper()}",
        name="Lop Attachment",
        term="2026-2027-HK1",
        starts_on=today - timedelta(days=5),
        ends_on=today + timedelta(days=60),
        status="OPEN",
        grouping_phase="FORMING",
        group_min_size=1,
        group_max_size=5,
    )
    group = StudyGroup.objects.create(
        class_section=section, name="Nhom Upload", status="ACTIVE", source_version=1
    )
    for usr, role in ((leader, "LEADER"), (member, "MEMBER")):
        enr = Enrollment.objects.create(
            class_section=section, user_id=usr.id, status="ACTIVE", source="TEACHER"
        )
        GroupMember.objects.create(
            class_section=section, group=group, enrollment=enr, role=role, status="ACTIVE"
        )

    leader_client = _login_client(leader)
    member_client = _login_client(member)
    outsider_client = _login_client(outsider)

    proj = leader_client.post(
        "/api/work/projects/",
        {
            "identifier": f"AT{uuid4().hex[:5].upper()}",
            "name": "Du an Attachment",
            "start_date": today.isoformat(),
            "end_date": (today + timedelta(days=30)).isoformat(),
            "classroom_group_id": str(group.id),
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY=f"att-proj-{uuid4().hex}",
    )
    assert proj.status_code == 201, proj.content
    project = Project.objects.get(pk=proj.json()["data"]["id"])
    return {
        "project": project,
        "leader_client": leader_client,
        "member_client": member_client,
        "outsider_client": outsider_client,
    }


def _presign(
    client, project_id, *, file_name="spec.pdf", file_size=1024, content_type="application/pdf"
):
    return client.post(
        f"/api/work/projects/{project_id}/attachments/presigned-url/",
        {"file_name": file_name, "file_size": file_size, "content_type": content_type},
        format="json",
        secure=True,
    )


def _confirm(client, project_id, attachment_id, *, idem_key: str | None = None):
    return client.post(
        f"/api/work/projects/{project_id}/attachments/",
        {"attachment_id": str(attachment_id)},
        format="json",
        HTTP_IDEMPOTENCY_KEY=idem_key or f"confirm-{uuid4().hex}",
        secure=True,
    )


@pytest.mark.case_id("TC_SEC03_001", "TC_SEC03_002", "TC_SEC03_003")
def test_presign_membership_and_readonly_boundaries(attachment_scope, memory_storage):
    project = attachment_scope["project"]

    # TC_SEC03_001: active project member gets presigned upload URL (expires_in=900)
    ok = _presign(attachment_scope["member_client"], project.id)
    assert ok.status_code == 200
    data = ok.json()["data"]
    assert data["expires_in"] == 900
    assert Attachment.objects.filter(pk=data["attachment_id"], status="PENDING").exists()

    # TC_SEC03_002: non-member receives 404
    denied = _presign(attachment_scope["outsider_client"], project.id)
    assert denied.status_code == 404

    # TC_SEC03_003: archived project rejects presign with 400 INVALID_OPERATION
    project.archived_at = timezone.now()
    project.save(update_fields=["archived_at"])
    archived = _presign(attachment_scope["member_client"], project.id)
    assert archived.status_code == 400
    assert archived.json()["error"]["code"] == "INVALID_OPERATION"


@pytest.mark.case_id("TC_SEC03_009", "TC_SEC03_010")
def test_confirm_rejects_other_member_and_expired_presign(
    attachment_scope, memory_storage, monkeypatch
):
    project = attachment_scope["project"]
    presign_resp = _presign(attachment_scope["leader_client"], project.id)
    att_id = presign_resp.json()["data"]["attachment_id"]
    att = Attachment.objects.get(pk=att_id)
    InMemoryStorage.put_object(att.storage_key, size=1024, content_type="application/pdf")

    # TC_SEC03_009: different member in same project cannot confirm uploader's file
    other_confirm = _confirm(attachment_scope["member_client"], project.id, att_id)
    assert other_confirm.status_code == 403
    assert other_confirm.json()["error"]["code"] == "PERMISSION_DENIED"

    # TC_SEC03_010: expired upload session (>= 15 min) is rejected
    future = att.expires_at + timedelta(minutes=1)
    monkeypatch.setattr("apps.collaboration.services.attachments.timezone.now", lambda: future)
    expired_confirm = _confirm(attachment_scope["leader_client"], project.id, att_id)
    assert expired_confirm.status_code == 400
    assert expired_confirm.json()["error"]["code"] == "INVALID_OPERATION"


@pytest.mark.case_id("TC_SEC03_011", "TC_SEC03_012", "TC_SEC03_013", "TC_SEC03_014")
def test_confirm_rejects_mismatched_storage_facts_and_supports_idempotent_confirm(
    attachment_scope, memory_storage
):
    project = attachment_scope["project"]
    leader_client = attachment_scope["leader_client"]

    def make_pending():
        resp = _presign(
            leader_client, project.id, file_name="img.png", file_size=1024, content_type="image/png"
        )
        att = Attachment.objects.get(pk=resp.json()["data"]["attachment_id"])
        return att

    # TC_SEC03_011: size mismatch -> 422 VALIDATION_ERROR
    att_size = make_pending()
    InMemoryStorage.put_object(
        att_size.storage_key, size=2048, content_type="image/png", valid_content=True
    )
    resp_size = _confirm(leader_client, project.id, att_size.id)
    assert resp_size.status_code == 422
    assert resp_size.json()["error"]["code"] == "VALIDATION_ERROR"

    # TC_SEC03_012: MIME mismatch -> 422 VALIDATION_ERROR
    att_mime = make_pending()
    InMemoryStorage.put_object(
        att_mime.storage_key, size=1024, content_type="text/html", valid_content=True
    )
    resp_mime = _confirm(leader_client, project.id, att_mime.id)
    assert resp_mime.status_code == 422
    assert resp_mime.json()["error"]["code"] == "VALIDATION_ERROR"

    # TC_SEC03_013: spoofed content (valid_content=False) -> 422 VALIDATION_ERROR
    att_spoof = make_pending()
    InMemoryStorage.put_object(
        att_spoof.storage_key, size=1024, content_type="image/png", valid_content=False
    )
    resp_spoof = _confirm(leader_client, project.id, att_spoof.id)
    assert resp_spoof.status_code == 422
    assert resp_spoof.json()["error"]["code"] == "VALIDATION_ERROR"

    # TC_SEC03_014: valid content confirms PENDING -> CONFIRMED and replays idempotently
    att_ok = make_pending()
    InMemoryStorage.put_object(
        att_ok.storage_key, size=1024, content_type="image/png", valid_content=True
    )
    key = f"idem-ok-{uuid4().hex}"
    ok_1 = _confirm(leader_client, project.id, att_ok.id, idem_key=key)
    assert ok_1.status_code == 200
    assert ok_1.json()["data"]["status"] == "CONFIRMED"
    assert ok_1.json()["data"]["confirmed_at"] is not None

    ok_2 = _confirm(leader_client, project.id, att_ok.id, idem_key=key)
    assert ok_2.status_code == 200
    assert ok_2.json()["data"]["id"] == ok_1.json()["data"]["id"]
