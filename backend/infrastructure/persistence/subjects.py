"""SQL subject operations shared with the desktop compatibility boundary."""
from collections import Counter
import uuid

from sqlalchemy import func, select
from .database import Material, Notebook, Subject, Video
from shared.contracts.owned_workspace import SubjectSummary


def new_subject(db, user_id, name):
    subject = Subject(id=uuid.uuid4().hex, user_id=user_id, name=name)
    db.add(subject)
    db.flush()
    return subject


def owned_subject(db, actor, subject_id):
    return db.scalar(select(Subject).where(Subject.user_id == actor, Subject.id == subject_id,
                                           Subject.archived_at.is_(None)))


def summarize_subjects(db, subjects):
    ids = [subject.id for subject in subjects]
    if not ids:
        return []
    notebooks = {
        sid: (count, updated) for sid, count, updated in db.execute(
            select(Notebook.subject_id, func.count(Notebook.id), func.max(Notebook.updated_at))
            .where(Notebook.subject_id.in_(ids)).group_by(Notebook.subject_id))
    }
    videos = dict(db.execute(select(Video.subject_id, func.count(Video.id))
        .where(Video.subject_id.in_(ids)).group_by(Video.subject_id)).all())
    materials = {sid: Counter() for sid in ids}
    for sid, state, count in db.execute(select(Material.subject_id, Material.ingestion_status, func.count(Material.id))
            .where(Material.subject_id.in_(ids)).group_by(Material.subject_id, Material.ingestion_status)):
        materials[sid][state] = count
    summaries = []
    for subject in subjects:
        count, updated = notebooks.get(subject.id, (0, None))
        states = materials[subject.id]
        summaries.append(SubjectSummary(id=subject.id, name=subject.name, created_at=subject.created_at,
            last_updated=updated or subject.created_at, notebook_count=count,
            video_count=videos.get(subject.id, 0), material_count=sum(states.values()),
            ready_count=states['READY'], partial_count=states['PARTIAL'], failed_count=states['FAILED'],
            processing_count=sum(states[state] for state in ('REGISTERED', 'EXTRACTING', 'INDEXING'))))
    return summaries
