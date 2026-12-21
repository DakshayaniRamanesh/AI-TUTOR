"""Keep retry identity for owned workspace mutations."""
from alembic import op
import sqlalchemy as sa

revision = 'c4d5e6f7a8b9'
down_revision = 'b3c4d5e6f7a8'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('workspace_requests',
        sa.Column('actor_id', sa.String(), sa.ForeignKey('users.id'), primary_key=True),
        sa.Column('request_id', sa.String(), primary_key=True),
        sa.Column('operation', sa.String(), nullable=False),
        sa.Column('fingerprint', sa.String(), nullable=False),
        sa.Column('target_id', sa.String(), nullable=False))


def downgrade():
    raise RuntimeError('Refusing to erase durable workspace mutation receipts; use a reviewed backup.')
