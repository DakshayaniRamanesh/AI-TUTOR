"""Durable local API snapshots and request receipts, on the canonical registry."""
from datetime import datetime
from sqlalchemy import Column, String, Text, Integer, DateTime, ForeignKey, UniqueConstraint
from .database import Base


class ApiBoardSnapshot(Base):
    __tablename__ = 'api_board_snapshots'
    id = Column(String, primary_key=True)
    actor_id = Column(String, ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    notebook_id = Column(String, ForeignKey('notebooks.id', ondelete='CASCADE'), nullable=False)
    session_id = Column(String, ForeignKey('learning_sessions.id', ondelete='CASCADE'), nullable=False)
    attempt_id = Column(String, ForeignKey('problem_attempts.id', ondelete='CASCADE'), nullable=False)
    publication_id = Column(String, nullable=False)
    fingerprint = Column(String, nullable=False)
    canvas_revision = Column(Integer, nullable=False)
    context_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    __table_args__ = (UniqueConstraint('actor_id', 'publication_id', name='uq_api_snapshot_publication'),)


class ApiBoardHead(Base):
    __tablename__ = 'api_board_heads'
    actor_id = Column(String, ForeignKey('users.id', ondelete='CASCADE'), primary_key=True)
    notebook_id = Column(String, ForeignKey('notebooks.id', ondelete='CASCADE'), primary_key=True)
    snapshot_id = Column(String, ForeignKey('api_board_snapshots.id', ondelete='CASCADE'), nullable=False)


class ApiRequestReceipt(Base):
    __tablename__ = 'api_request_receipts'
    actor_id = Column(String, ForeignKey('users.id', ondelete='CASCADE'), primary_key=True)
    request_id = Column(String, primary_key=True)
    notebook_id = Column(String, ForeignKey('notebooks.id', ondelete='CASCADE'), nullable=False)
    attempt_id = Column(String, ForeignKey('problem_attempts.id', ondelete='CASCADE'), nullable=False)
    fingerprint = Column(String, nullable=False)
    status = Column(String, nullable=False)
    response_json = Column(Text, nullable=True)
    error_code = Column(String, nullable=True)
    abandonment = Column(String, nullable=True)
    intent_key = Column(String, nullable=True, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
