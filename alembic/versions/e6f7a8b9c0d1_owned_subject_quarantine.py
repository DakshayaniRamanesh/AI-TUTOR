"""Retain a recoverable tombstone for owned subject deletion."""
from alembic import op
import sqlalchemy as sa

revision = 'e6f7a8b9c0d1'
down_revision = 'd5e6f7a8b9c0'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('subjects', sa.Column('archived_at', sa.DateTime(), nullable=True))


def downgrade():
    bind = op.get_bind()
    if bind.execute(sa.text('SELECT 1 FROM subjects WHERE archived_at IS NOT NULL LIMIT 1')).first():
        raise RuntimeError('Restore quarantined subjects before removing archive markers.')
    op.drop_column('subjects', 'archived_at')
