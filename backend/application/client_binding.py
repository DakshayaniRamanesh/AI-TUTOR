"""Atomic native notebook binding using existing workspace mutation receipts."""
import uuid
from sqlalchemy import select
from backend.application.owned_workspace import WorkspaceError
from backend.infrastructure.persistence.database import Notebook
from backend.infrastructure.persistence.learning import LearningSession, ProblemAttempt, SessionStatus, AttemptStatus
from shared.contracts.client_binding import BoundLearningContext


def bind_client_notebook(workspace, payload):
    value = payload.model_dump(exclude={'request_id'})
    for key in ('client_instance_id', 'client_notebook_id'):
        try:
            valid = str(uuid.UUID(value[key])) == value[key]
        except (ValueError, AttributeError):
            valid = False
        if not valid:
            raise WorkspaceError(422, 'INVALID_CLIENT_ID', 'Use canonical client UUID identities.')
    with workspace.Session() as db:
        workspace._begin_write(db)
        workspace._authorize_actor(db)
        if payload.subject_id is not None:
            workspace._subject(db, payload.subject_id)
        prior = workspace._receipt(db, payload.request_id, 'CLIENT_NOTEBOOK_BIND', value)
        if prior is None:
            # Actor + installation + local notebook partition server records. A client
            # never supplies a database notebook/session/attempt primary key.
            notebook_id = str(uuid.uuid5(uuid.NAMESPACE_URL,
                f'kestrel/notebook/{workspace.actor}/{payload.client_instance_id}/{payload.client_notebook_id}'))
            notebook = db.get(Notebook, notebook_id)
            if notebook is None:
                notebook = Notebook(id=notebook_id, name=payload.title, subject_id=payload.subject_id)
                db.add(notebook)
                db.flush()
            elif notebook.subject_id != payload.subject_id:
                raise WorkspaceError(409, 'BINDING_CONFLICT', 'Notebook is already bound to a different subject.')
            # Do not create fresh attempts to bypass uncertain tutor work. Exactly
            # one initial binding is permitted for this installation/notebook.
            existing = db.scalar(select(LearningSession).where(LearningSession.notebook_id == notebook_id).limit(1))
            if existing is not None:
                raise WorkspaceError(409, 'BINDING_EXISTS', 'Recover the original binding request; do not replace its identity.')
            session = LearningSession(id=str(uuid.uuid4()), user_id=workspace.actor,
                notebook_id=notebook_id, subject_id=payload.subject_id, status=SessionStatus.ACTIVE)
            attempt = ProblemAttempt(id=str(uuid.uuid4()), learning_session_id=session.id,
                status=AttemptStatus.IN_PROGRESS, source_type='NATIVE_CLIENT', source_reference=payload.client_instance_id)
            db.add(session)
            db.flush()
            db.add(attempt)
            workspace._receipt(db, payload.request_id, 'CLIENT_NOTEBOOK_BIND', value, attempt.id)
        else:
            attempt = db.get(ProblemAttempt, prior.target_id)
            session = db.get(LearningSession, attempt.learning_session_id) if attempt else None
            notebook = db.get(Notebook, session.notebook_id) if session else None
            if (notebook is None or session.user_id != workspace.actor
                    or notebook.subject_id != payload.subject_id or session.subject_id != payload.subject_id):
                raise WorkspaceError(409, 'BINDING_UNAVAILABLE', 'The original binding is unavailable.')
        result = BoundLearningContext(user_id=workspace.actor, notebook_id=notebook.id,
            session_id=session.id, attempt_id=attempt.id, subject_id=notebook.subject_id)
        db.commit()
        return result

