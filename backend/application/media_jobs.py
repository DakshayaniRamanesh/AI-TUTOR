"""Durable local media policy; never imports a generation implementation."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from uuid import uuid4

from sqlalchemy import exists, select, text, update

from backend.infrastructure.persistence.database import Material, Notebook, Subject, User
from backend.infrastructure.persistence.learning import LearningSession
from backend.infrastructure.persistence.media_jobs import MediaJob


class MediaJobError(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def canonical_json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)


class MediaJobs:
    """SQLite coordinator. BEGIN IMMEDIATE serializes check/insert and claim on disk."""

    def __init__(self, sessions, actor_id):
        self.sessions = sessions
        self.actor = actor_id

    def _owned(self, db, job_id):
        row = db.get(MediaJob, job_id)
        if row is None or row.actor_id != self.actor or db.get(User, self.actor) is None:
            raise MediaJobError("not_found")
        return row

    def _validate_scope(self, db, payload):
        if db.get(User, self.actor) is None:
            raise MediaJobError("not_found")

        def check(subject_id):
            subject = db.get(Subject, subject_id)
            if subject is None or subject.user_id != self.actor or subject.archived_at is not None:
                raise MediaJobError("not_found")

        subject = payload.get("subject_id")
        notebook_id = payload.get("notebook_id")
        if subject:
            check(subject)
        if notebook_id:
            notebook = db.get(Notebook, notebook_id)
            if notebook is None:
                raise MediaJobError("not_found")
            if notebook.subject_id:
                check(notebook.subject_id)
            elif not db.scalar(select(exists().where(
                LearningSession.notebook_id == notebook_id, LearningSession.user_id == self.actor,
                LearningSession.subject_id.is_(None),
            ))):
                raise MediaJobError("not_found")
            if subject and notebook.subject_id != subject:
                raise MediaJobError("not_found")
            subject = notebook.subject_id
        material_id = payload.get("material_id")
        if material_id:
            material = db.get(Material, material_id)
            if material is None or (subject and material.subject_id != subject):
                raise MediaJobError("not_found")
            check(material.subject_id)
        session_id = payload.get("session_id")
        if session_id:
            learning = db.get(LearningSession, session_id)
            if (learning is None or learning.user_id != self.actor or not notebook_id
                    or learning.notebook_id != notebook_id or learning.subject_id != subject):
                raise MediaJobError("not_found")

    def submit(self, request_id, kind, target, payload, *, accept_new=True):
        encoded = canonical_json(payload)
        fingerprint = sha256(canonical_json([kind, target, payload]).encode("ascii")).hexdigest()
        with self.sessions.begin() as db:
            db.execute(text("BEGIN IMMEDIATE"))
            if db.get(User, self.actor) is None:
                raise MediaJobError('not_found')
            row = db.scalar(select(MediaJob).where(
                MediaJob.actor_id == self.actor, MediaJob.request_id == request_id,
            ))
            if row is not None:
                if row.fingerprint != fingerprint:
                    raise MediaJobError("intent_conflict")
                return row.id, False
            self._validate_scope(db, payload)
            if not accept_new:
                raise MediaJobError('executor_unavailable')
            job_id, now = uuid4().hex, _now()
            db.add(MediaJob(
                id=job_id, actor_id=self.actor, request_id=request_id, kind=kind,
                target=target, fingerprint=fingerprint, payload=encoded, state="QUEUED",
                created_at=now, updated_at=now,
            ))
            return job_id, True


    def get(self, job_id):
        with self.sessions() as db:
            return self._owned(db, job_id)

    def by_request(self, request_id):
        with self.sessions() as db:
            if db.get(User, self.actor) is None:
                raise MediaJobError("not_found")
            row = db.scalar(select(MediaJob).where(
                MediaJob.actor_id == self.actor, MediaJob.request_id == request_id,
            ))
            if row is None:
                raise MediaJobError("not_found")
            return row

    def claim(self, target, kinds):
        with self.sessions.begin() as db:
            db.execute(text("BEGIN IMMEDIATE"))
            row = db.scalar(select(MediaJob).where(
                MediaJob.actor_id == self.actor, MediaJob.target == target,
                MediaJob.kind.in_(kinds), MediaJob.state == "QUEUED",
            ).order_by(MediaJob.created_at, MediaJob.id).limit(1))
            if row is None:
                return None
            row.claim, row.state, row.updated_at = uuid4().hex, "CLAIMED", _now()
            return row.id, row.claim

    def start(self, job_id, claim):
        with self.sessions.begin() as db:
            db.execute(text("BEGIN IMMEDIATE"))
            row = self._owned(db, job_id)
            if row.state != "CLAIMED" or row.claim != claim:
                return False
            try:
                self._validate_scope(db, json.loads(row.payload))
            except MediaJobError:
                row.state, row.error_code = "FAILED", "source_unavailable"
                row.updated_at = _now()
                return False
            row.state, row.updated_at = "RUNNING", _now()
            return True

    def cancel(self, job_id):
        with self.sessions.begin() as db:
            db.execute(text("BEGIN IMMEDIATE"))
            row = self._owned(db, job_id)
            if row.state in {"QUEUED", "CLAIMED"}:
                row.state, row.updated_at = "CANCELLED", _now()
            elif row.state == "RUNNING":
                row.state, row.updated_at = "CANCEL_REQUESTED", _now()
            return row.state

    def finish(self, job_id, claim, state, *, result=None, error=None):
        if state not in {"SUCCEEDED", "FAILED", "CANCELLED", "UNCERTAIN"}:
            raise ValueError("Illegal finish state")
        if state == "SUCCEEDED" and not result:
            raise ValueError("Verified results are required")
        if error not in {None, "executor_failed", "artifact_invalid", "execution_unconfirmed",
                         "worker_interrupted", "source_unavailable"}:
            raise ValueError("Diagnostics must be a fixed code")
        allowed = ("CANCEL_REQUESTED",) if state == "CANCELLED" else ("RUNNING", "CANCEL_REQUESTED")
        with self.sessions.begin() as db:
            changed = db.execute(update(MediaJob).where(
                MediaJob.id == job_id, MediaJob.actor_id == self.actor,
                MediaJob.claim == claim, MediaJob.state.in_(allowed),
            ).values(state=state, result=canonical_json(result) if result else None,
                     error_code=error, updated_at=_now())).rowcount
            return changed == 1

    def acknowledge(self, job_id):
        with self.sessions.begin() as db:
            db.execute(text("BEGIN IMMEDIATE"))
            row = self._owned(db, job_id)
            if row.state == "UNCERTAIN":
                row.state, row.updated_at = "ACKNOWLEDGED", _now()
            elif row.state != "ACKNOWLEDGED":
                raise MediaJobError("illegal_state")
            return row.state

    def recover_exclusive(self, target):
        """Caller must hold the OS worker lock for the database, not just a service lock."""
        with self.sessions.begin() as db:
            return db.execute(update(MediaJob).where(
                MediaJob.actor_id == self.actor, MediaJob.target == target,
                MediaJob.state.in_(("CLAIMED", "RUNNING", "CANCEL_REQUESTED")),
            ).values(state="UNCERTAIN", updated_at=_now(), error_code="worker_interrupted")).rowcount
