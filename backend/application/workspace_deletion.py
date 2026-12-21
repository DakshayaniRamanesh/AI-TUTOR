"""State guards and narrowly scoped derivative cleanup for owned workspace deletion."""
from contextlib import contextmanager
import json
from pathlib import Path

from sqlalchemy import func, or_, select

from backend.infrastructure.persistence.api_state import ApiRequestReceipt
from backend.infrastructure.persistence.database import (
    ConceptEdge, ConceptNode, GraphEvidence, GraphLayout, GraphLayoutState, Material, Notebook, SubjectChunk,
)
from backend.infrastructure.persistence.media_jobs import MediaJob
from backend.infrastructure.persistence.workspace_requests import WorkspaceRequest


@contextmanager
def tutor_delete_guard(workspace):
    from shared.local_file_lock import FileLockError, exclusive_file_lock
    from .owned_workspace import WorkspaceError

    with workspace.Session() as db:
        path = Path(db.get_bind().url.database).resolve()
    try:
        with exclusive_file_lock(Path(str(path) + '.tutor-execution.lock')):
            yield
    except FileLockError:
        raise WorkspaceError(409, 'DELETION_BLOCKED_BY_WORK', 'The tutor is active; wait and retry.') from None


def has_active_media(db, actor, *, subject_id=None, material_id=None):
    # Persisted media scope lives in the canonical submission envelope. Never
    # consult caches or infer a worker stopped from its age.
    states = ('QUEUED', 'CLAIMED', 'RUNNING', 'CANCEL_REQUESTED', 'UNCERTAIN')
    rows = db.scalars(select(MediaJob.payload).where(MediaJob.actor_id == actor, MediaJob.state.in_(states)))
    for raw in rows:
        try:
            payload = json.loads(raw)
            if not isinstance(payload, dict):
                return True
        except (ValueError, TypeError):
            return True
        if material_id is not None:
            if payload.get('material_id') == material_id:
                return True
            continue
        if payload.get('subject_id') == subject_id:
            return True
        for model, key in ((Notebook, 'notebook_id'), (Material, 'material_id')):
            if payload.get(key):
                row = db.get(model, payload[key])
                if row is not None and row.subject_id == subject_id:
                    return True
    return False


def has_uncertain_tutor(db, actor, subject_id):
    # Old PENDING rows may come from writers without the OS lock.
    ambiguous_failure = (ApiRequestReceipt.status == 'FAILED') & (
        ApiRequestReceipt.error_code.is_(None) | ApiRequestReceipt.error_code.not_in(
            ('PROVIDER_NOT_CONFIGURED', 'STALE_BEFORE_EXECUTION')))
    return db.scalar(select(ApiRequestReceipt.request_id)
        .join(Notebook, Notebook.id == ApiRequestReceipt.notebook_id)
        .where(ApiRequestReceipt.actor_id == actor, Notebook.subject_id == subject_id,
               ApiRequestReceipt.abandonment.is_(None),
               ApiRequestReceipt.status.in_(('PENDING', 'QUEUED', 'RUNNING')) | ambiguous_failure).limit(1)) is not None


def remove_indexed_pdf_derivatives(db, actor, material):
    """Clean owned lexical/structural rows atomically; never touch legacy vectors."""
    from .owned_workspace import WorkspaceError

    index_receipt = db.scalar(select(WorkspaceRequest.request_id).where(
        WorkspaceRequest.actor_id == actor, WorkspaceRequest.target_id == material.id,
        WorkspaceRequest.operation == 'RESOURCE_INDEX').limit(1))
    if index_receipt is None or material.ingestion_status != 'PARTIAL':
        raise WorkspaceError(409, 'RESOURCE_HAS_DERIVATIVES', 'This resource has legacy derivatives requiring separate verification.')

    chunks = select(SubjectChunk.id).where(SubjectChunk.material_id == material.id)
    evidence = db.scalars(select(GraphEvidence).where(
        or_(GraphEvidence.material_id == material.id, GraphEvidence.chunk_id.in_(chunks)))).all()
    if any(row.subject_id != material.subject_id or row.material_id not in (None, material.id) for row in evidence):
        raise WorkspaceError(409, 'RESOURCE_EVIDENCE_CONFLICT', 'An inconsistent evidence reference must be reviewed.')
    if db.scalar(select(SubjectChunk.id).where(SubjectChunk.material_id == material.id,
                     SubjectChunk.subject_id != material.subject_id).limit(1)):
        raise WorkspaceError(409, 'RESOURCE_EVIDENCE_CONFLICT', 'An inconsistent chunk reference must be reviewed.')

    nodes = {row.node_id for row in evidence if row.node_id is not None}
    edges = {row.edge_id for row in evidence if row.edge_id is not None}
    for row in evidence:
        db.delete(row)
    db.flush()
    for keys, model, fk in ((edges, ConceptEdge, GraphEvidence.edge_id),
                             (nodes, ConceptNode, GraphEvidence.node_id)):
        for key in sorted(keys):
            row = db.get(model, key)
            if not row or row.subject_id != material.subject_id:
                continue
            count = db.scalar(select(func.count(GraphEvidence.id)).where(fk == key))
            row.evidence_count = count
            if count or not key.startswith('pdf_') or row.extraction_method != 'OFFLINE_STRUCTURAL':
                continue
            if model is ConceptNode:
                if row.node_type == 'SUBJECT' or db.scalar(select(ConceptEdge.id).where(or_(
                        ConceptEdge.source_node_id == key, ConceptEdge.target_node_id == key)).limit(1)):
                    continue
                for layout in (GraphLayout, GraphLayoutState):
                    db.query(layout).filter(layout.node_id == key).delete(synchronize_session=False)
            db.delete(row)
        db.flush()
    # Material's ORM cascade deletes its chunks, and SQLite's FTS delete
    # triggers remove lexical entries inside the same transaction.
