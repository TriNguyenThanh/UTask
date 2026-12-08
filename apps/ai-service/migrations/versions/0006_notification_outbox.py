"""Bảng outbox độc lập cho cảnh báo dead-letter tới Notification Service."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "ai_notification_outbox",
        sa.Column("event_id", sa.Uuid(), primary_key=True),
        sa.Column("failure_id", sa.Text(), nullable=False),
        sa.Column("envelope", postgresql.JSONB(), nullable=False),
        sa.Column(
            "state",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'PENDING'"),
        ),
        sa.Column(
            "attempts",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("lease_id", sa.Uuid(), nullable=True),
        sa.Column("lease_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "last_error_code",
            sa.Text(),
            nullable=False,
            server_default=sa.text("''"),
        ),
        sa.UniqueConstraint("failure_id", name="uq_ai_notification_outbox_failure_id"),
        sa.CheckConstraint(
            "state IN ('PENDING', 'PUBLISHING', 'PUBLISHED')",
            name="ck_ai_notification_outbox_state",
        ),
        sa.CheckConstraint("attempts >= 0", name="ck_ai_notification_outbox_attempts"),
        sa.CheckConstraint(
            "(state = 'PUBLISHING' AND lease_id IS NOT NULL AND lease_until IS NOT NULL) "
            "OR (state <> 'PUBLISHING' AND lease_id IS NULL AND lease_until IS NULL)",
            name="ck_ai_notification_outbox_lease",
        ),
    )
    op.create_index(
        "ix_ai_notification_outbox_pending",
        "ai_notification_outbox",
        ["available_at", "created_at", "event_id"],
        postgresql_where=sa.text("state IN ('PENDING', 'PUBLISHING')"),
    )
    op.create_index(
        "ix_ai_notification_outbox_published",
        "ai_notification_outbox",
        ["published_at", "event_id"],
        postgresql_where=sa.text("state = 'PUBLISHED'"),
    )


def downgrade():
    op.drop_index("ix_ai_notification_outbox_published", table_name="ai_notification_outbox")
    op.drop_index("ix_ai_notification_outbox_pending", table_name="ai_notification_outbox")
    op.drop_table("ai_notification_outbox")
