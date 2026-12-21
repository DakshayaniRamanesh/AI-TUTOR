"""Durable receipts for atomic SQL workspace mutations, not tutor execution."""
from sqlalchemy import Column, ForeignKey, String
from .database import Base


class WorkspaceRequest(Base):
    __tablename__ = 'workspace_requests'
    actor_id = Column(String, ForeignKey('users.id'), primary_key=True)
    request_id = Column(String, primary_key=True)
    operation = Column(String, nullable=False)
    fingerprint = Column(String, nullable=False)
    target_id = Column(String, nullable=False)
