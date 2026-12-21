"""Trusted-local owned workspace operations with stable SQL mutation receipts."""
from datetime import datetime

from sqlalchemy import select, text

from backend.infrastructure.persistence.api_receipts import fingerprint
from backend.infrastructure.persistence.database import (
    Material, Subject, User,
)
from backend.infrastructure.persistence.subjects import new_subject, owned_subject, summarize_subjects
from backend.infrastructure.persistence.workspace_requests import WorkspaceRequest
from shared.contracts.owned_workspace import SubjectPage


class WorkspaceError(Exception):
    def __init__(self, status, code, detail):
        self.status, self.code, self.detail = status, code, detail


class OwnedWorkspace:
    def __init__(self, session_factory, actor, root=None):
        self.Session, self.actor, self.root = session_factory, actor, root

    def _authorize_actor(self, db):
        if db.get(User, self.actor) is None:
            raise WorkspaceError(403, 'ACTOR_UNAVAILABLE', 'Configured local actor is unavailable.')

    @staticmethod
    def _begin_write(db):
        db.execute(text('BEGIN IMMEDIATE'))

    def _subject(self, db, subject_id):
        subject = owned_subject(db, self.actor, subject_id)
        if subject is None:
            raise WorkspaceError(404, 'SUBJECT_NOT_FOUND', 'Subject not found.')
        return subject

    def _receipt(self, db, request_id, operation, value, target_id=None):
        digest = fingerprint(value)
        receipt = db.get(WorkspaceRequest, (self.actor, request_id))
        if receipt is not None:
            if receipt.operation != operation or receipt.fingerprint != digest:
                raise WorkspaceError(409, 'REQUEST_CONFLICT', 'Request ID belongs to another operation.')
            return receipt
        if target_id is not None:
            db.add(WorkspaceRequest(actor_id=self.actor, request_id=request_id, operation=operation,
                                    fingerprint=digest, target_id=target_id))
        return None

    def list_subjects(self, after, limit):
        with self.Session() as db:
            self._authorize_actor(db)
            q = select(Subject).where(Subject.user_id == self.actor, Subject.archived_at.is_(None))
            if after is not None:
                q = q.where(Subject.id > after)
            rows = list(db.scalars(q.order_by(Subject.id).limit(limit + 1)))
            return SubjectPage(items=summarize_subjects(db, rows[:limit]),
                               next_after=rows[limit - 1].id if len(rows) > limit else None)

    def subject_detail(self, subject_id):
        with self.Session() as db:
            self._authorize_actor(db)
            return summarize_subjects(db, [self._subject(db, subject_id)])[0]

    def create_subject(self, payload):
        with self.Session() as db:
            self._begin_write(db)
            self._authorize_actor(db)
            value = {'name': payload.name}
            prior = self._receipt(db, payload.request_id, 'SUBJECT_CREATE', value)
            if prior is not None:
                subject = owned_subject(db, self.actor, prior.target_id)
                if subject is None:
                    raise WorkspaceError(409, 'SUBJECT_REMOVED', 'The original subject no longer exists.')
            else:
                subject = new_subject(db, self.actor, payload.name)
                self._receipt(db, payload.request_id, 'SUBJECT_CREATE', value, subject.id)
            result = summarize_subjects(db, [subject])[0]
            db.commit()
            return result

    def delete_subject(self, subject_id, payload):
        from .workspace_deletion import has_active_media, has_uncertain_tutor, tutor_delete_guard

        with tutor_delete_guard(self), self.Session() as db:
            self._begin_write(db)
            self._authorize_actor(db)
            value = {'subject_id': subject_id}
            if self._receipt(db, payload.request_id, 'SUBJECT_DELETE', value):
                return
            subject = self._subject(db, subject_id)
            if (has_active_media(db, self.actor, subject_id=subject_id)
                    or has_uncertain_tutor(db, self.actor, subject_id)
                    or db.scalar(select(Material.id).where(Material.subject_id == subject_id,
                                  Material.ingestion_status.in_(('EXTRACTING', 'INDEXING'))).limit(1))):
                raise WorkspaceError(409, 'DELETION_BLOCKED_BY_WORK', 'Resolve the active or uncertain work before deleting this subject.')
            # Logical deletion is atomic. Keeping the dependency tree in its
            # original immutable identity avoids cross-store partial erasure.
            subject.archived_at = datetime.utcnow()
            token = subject_id + '#' + subject.archived_at.isoformat(timespec='microseconds')
            self._receipt(db, payload.request_id, 'SUBJECT_DELETE', value, token)
            db.commit()

    def restore_subject(self, subject_id, payload):
        with self.Session() as db:
            self._begin_write(db)
            self._authorize_actor(db)
            value = {'subject_id': subject_id, 'deletion_request_id': payload.deletion_request_id}
            if self._receipt(db, payload.request_id, 'SUBJECT_RESTORE', value):
                return
            subject = db.get(Subject, subject_id)
            if subject is None or subject.user_id != self.actor:
                raise WorkspaceError(404, 'SUBJECT_NOT_FOUND', 'Subject not found.')
            deletion = db.get(WorkspaceRequest, (self.actor, payload.deletion_request_id))
            token = (subject_id + '#' + subject.archived_at.isoformat(timespec='microseconds')
                     if subject.archived_at else None)
            if deletion is None or deletion.operation != 'SUBJECT_DELETE' or deletion.target_id != token:
                raise WorkspaceError(409, 'ARCHIVE_CHANGED', 'The original deletion does not match the current quarantine.')
            subject.archived_at = None
            self._receipt(db, payload.request_id, 'SUBJECT_RESTORE', value, subject_id)
            db.commit()
