"""Kế hoạch chat có cấu trúc; không lưu hội thoại."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "ai_chat_plan",
        sa.Column("plan_id", sa.Uuid(), primary_key=True),
        sa.Column("owner", sa.Text(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("digest", sa.Text(), nullable=False),
        sa.Column("actions", postgresql.JSONB(), nullable=False),
        sa.Column("snapshots", postgresql.JSONB(), nullable=False),
        sa.Column("source_versions", postgresql.JSONB(), nullable=False),
        sa.Column("parent_plan_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("version > 0", name="ck_ai_chat_plan_version"),
        sa.CheckConstraint("expires_at > created_at", name="ck_ai_chat_plan_dates"),
        sa.CheckConstraint("digest ~ '^[0-9a-f]{64}$'", name="ck_ai_chat_plan_digest"),
    )
    op.create_index("ix_ai_chat_plan_owner_project", "ai_chat_plan", ["owner", "project_id"])
    op.create_index("ix_ai_chat_plan_expiry", "ai_chat_plan", ["expires_at", "plan_id"])


def downgrade():
    op.drop_table("ai_chat_plan")
