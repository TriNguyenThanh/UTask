from uuid import uuid4

from django.db import models
from django.db.models import Q
from django.utils import timezone


class GitHubJob(models.Model):
    """Durable inbox and provider revocation intents; Redis carries only row IDs."""

    kind = models.CharField(max_length=20)
    delivery_id = models.CharField(max_length=100, unique=True, null=True)
    payload_hash = models.CharField(max_length=64, blank=True)
    event = models.CharField(max_length=80, blank=True)
    payload = models.JSONField(default=dict)
    status = models.CharField(max_length=12, default="PENDING")
    attempts = models.PositiveSmallIntegerField(default=0)
    version = models.PositiveBigIntegerField(default=0)
    claim = models.UUIDField(null=True)
    lease_until = models.DateTimeField(null=True)
    available_at = models.DateTimeField(default=timezone.now)
    received_at = models.DateTimeField(default=timezone.now)
    completed_at = models.DateTimeField(null=True)
    secret_expires_at = models.DateTimeField(null=True)
    last_error = models.CharField(max_length=80, blank=True)

    class Meta:
        indexes = [models.Index(fields=["status", "available_at"], name="github_job_pending")]
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=["PENDING", "PROCESSING", "DONE", "IGNORED", "FAILED"]),
                name="ck_github_job_status",
            ),
            models.CheckConstraint(
                condition=(
                    Q(status="PROCESSING", claim__isnull=False, lease_until__isnull=False)
                    | (~Q(status="PROCESSING") & Q(claim__isnull=True, lease_until__isnull=True))
                ),
                name="ck_github_job_claim",
            ),
        ]


class NotificationOutboxEvent(models.Model):
    """Independent operational alerts; never part of a project's ordered stream."""

    event_id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    failure_id = models.CharField(max_length=200, unique=True)
    envelope = models.JSONField()
    state = models.CharField(max_length=12, default="PENDING")
    attempts = models.PositiveIntegerField(default=0)
    lease_id = models.UUIDField(null=True)
    lease_until = models.DateTimeField(null=True)
    available_at = models.DateTimeField(default=timezone.now)
    created_at = models.DateTimeField(default=timezone.now)
    published_at = models.DateTimeField(null=True)
    last_error_code = models.CharField(max_length=80, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["state", "available_at"], name="notification_outbox_pending")
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(state__in=["PENDING", "PUBLISHING", "PUBLISHED"]),
                name="ck_notification_outbox_state",
            ),
            models.CheckConstraint(
                condition=(
                    Q(state="PUBLISHING", lease_id__isnull=False, lease_until__isnull=False)
                    | (~Q(state="PUBLISHING") & Q(lease_id__isnull=True, lease_until__isnull=True))
                ),
                name="ck_notification_outbox_lease",
            ),
        ]
