"""Persist media jobs and their actor-scoped submission identities."""
import sqlalchemy as sa
from alembic import op

revision = "d5e6f7a8b9c0"
down_revision = "c4d5e6f7a8b9"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "media_jobs",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("actor_id", sa.String(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("request_id", sa.String(128), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("target", sa.String(40), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column("state", sa.String(20), nullable=False),
        sa.Column("claim", sa.String(32)),
        sa.Column("result", sa.Text()),
        sa.Column("error_code", sa.String(40)),
        sa.Column("created_at", sa.String(32), nullable=False),
        sa.Column("updated_at", sa.String(32), nullable=False),
        sa.UniqueConstraint("actor_id", "request_id", name="uq_media_actor_request"),
        sa.CheckConstraint(
            "state IN ('QUEUED', 'CLAIMED', 'RUNNING', 'SUCCEEDED', 'FAILED', "
            "'CANCEL_REQUESTED', 'CANCELLED', 'UNCERTAIN', 'ACKNOWLEDGED')",
            name="ck_media_state",
        ),
    )
    op.create_index("ix_media_queue", "media_jobs", ["actor_id", "target", "state", "created_at", "id"])


def downgrade():
    raise RuntimeError("Downgrade would discard media receipts and execution evidence; restore a reviewed backup.")
