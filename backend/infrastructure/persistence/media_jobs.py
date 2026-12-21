"""Canonical media metadata. Job row also serves as the submission receipt."""
from sqlalchemy import CheckConstraint, Column, ForeignKey, Index, String, Text, UniqueConstraint

from .database import Base

STATES = (
    "QUEUED", "CLAIMED", "RUNNING", "SUCCEEDED", "FAILED",
    "CANCEL_REQUESTED", "CANCELLED", "UNCERTAIN", "ACKNOWLEDGED",
)
STATE_CHECK = "state IN (" + ", ".join(repr(s) for s in STATES) + ")"


class MediaJob(Base):
    __tablename__ = "media_jobs"
    id = Column(String(32), primary_key=True)
    actor_id = Column(String, ForeignKey("users.id"), nullable=False)
    request_id = Column(String(128), nullable=False)
    kind = Column(String(32), nullable=False)
    target = Column(String(40), nullable=False)
    fingerprint = Column(String(64), nullable=False)
    payload = Column(Text, nullable=False)
    state = Column(String(20), nullable=False)
    claim = Column(String(32))
    result = Column(Text)
    error_code = Column(String(40))
    created_at = Column(String(32), nullable=False)
    updated_at = Column(String(32), nullable=False)
    __table_args__ = (
        UniqueConstraint("actor_id", "request_id", name="uq_media_actor_request"),
        CheckConstraint(STATE_CHECK, name="ck_media_state"),
        Index("ix_media_queue", "actor_id", "target", "state", "created_at", "id"),
    )
