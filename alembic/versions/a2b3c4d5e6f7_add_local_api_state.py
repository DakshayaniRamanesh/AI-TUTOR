"""Add local API snapshot authority and durable request receipts.

Revision ID: a2b3c4d5e6f7
Revises: f1a2b3c4d5e6
"""
from alembic import op
import sqlalchemy as sa

revision = 'a2b3c4d5e6f7'
down_revision = 'f1a2b3c4d5e6'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('api_board_snapshots',
        sa.Column('id', sa.String(), primary_key=True),
        sa.Column('actor_id', sa.String(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('notebook_id', sa.String(), sa.ForeignKey('notebooks.id', ondelete='CASCADE'), nullable=False),
        sa.Column('session_id', sa.String(), sa.ForeignKey('learning_sessions.id', ondelete='CASCADE'), nullable=False),
        sa.Column('attempt_id', sa.String(), sa.ForeignKey('problem_attempts.id', ondelete='CASCADE'), nullable=False),
        sa.Column('publication_id', sa.String(), nullable=False),
        sa.Column('fingerprint', sa.String(), nullable=False),
        sa.Column('canvas_revision', sa.Integer(), nullable=False),
        sa.Column('context_json', sa.Text()),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.UniqueConstraint('actor_id', 'publication_id', name='uq_api_snapshot_publication'))
    op.create_table('api_board_heads',
        sa.Column('actor_id', sa.String(), sa.ForeignKey('users.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('notebook_id', sa.String(), sa.ForeignKey('notebooks.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('snapshot_id', sa.String(), sa.ForeignKey('api_board_snapshots.id', ondelete='CASCADE'), nullable=False))
    op.create_table('api_request_receipts',
        sa.Column('actor_id', sa.String(), sa.ForeignKey('users.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('request_id', sa.String(), primary_key=True),
        sa.Column('notebook_id', sa.String(), sa.ForeignKey('notebooks.id', ondelete='CASCADE'), nullable=False),
        sa.Column('attempt_id', sa.String(), sa.ForeignKey('problem_attempts.id', ondelete='CASCADE'), nullable=False),
        sa.Column('fingerprint', sa.String(), nullable=False),
        sa.Column('status', sa.String(), nullable=False),
        sa.Column('response_json', sa.Text()), sa.Column('error_code', sa.String()),
        sa.Column('created_at', sa.DateTime(), nullable=False))


def downgrade():
    op.drop_table('api_request_receipts')
    op.drop_table('api_board_heads')
    op.drop_table('api_board_snapshots')
