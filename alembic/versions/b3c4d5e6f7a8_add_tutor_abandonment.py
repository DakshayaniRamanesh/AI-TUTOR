"""Persist tutor abandonment without erasing the original receipt."""
from alembic import op
import sqlalchemy as sa

revision = 'b3c4d5e6f7a8'
down_revision = 'a2b3c4d5e6f7'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('api_request_receipts', sa.Column('abandonment', sa.String(), nullable=True))
    op.add_column('api_request_receipts', sa.Column('intent_key', sa.String(), nullable=True))
    op.create_index('ix_api_request_receipts_intent_key', 'api_request_receipts', ['intent_key'])


def downgrade():
    raise RuntimeError('Refusing to erase tutor replay fences; use a reviewed backup instead.')
