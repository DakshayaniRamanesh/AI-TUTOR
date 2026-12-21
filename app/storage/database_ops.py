import os
import uuid
import datetime
from typing import List, Optional
from sqlalchemy.orm import joinedload
from backend.infrastructure.persistence.paths import get_data_root
from backend.infrastructure.persistence.json_files import write_json

from .database import (
    SessionLocal, User, Subject, Notebook, Material, Video, 
    ConceptNode, ConceptEdge, SubjectChunk, GraphEvidence, GraphLayout, GraphLayoutState
)
from app.services.knowledge.graph_reconciliation_service import GraphReconciliationService

def get_or_create_user(username: str) -> User:
    """Gets an existing user by username, or creates them if they don't exist."""
    with SessionLocal() as db:
        user = db.query(User).filter(User.username == username).first()
        if not user:
            user = User(id=uuid.uuid4().hex, username=username)
            db.add(user)
            db.commit()
            db.refresh(user)
        return user

def get_existing_user(username: str) -> Optional[User]:
    with SessionLocal() as db:
        return db.query(User).filter(User.username == username).first()


def create_subject(user_id: str, name: str) -> Subject:
    """Creates a new subject under a specific user."""
    with SessionLocal() as db:
        from backend.infrastructure.persistence.subjects import new_subject
        subject = new_subject(db, user_id, name)
        db.commit()
        db.refresh(subject)
        return subject

def get_user_subjects(user_id: str) -> List[Subject]:
    """Lists all subjects belonging to a user."""
    with SessionLocal() as db:
        return db.query(Subject).options(
            joinedload(Subject.notebooks),
            joinedload(Subject.materials),
            joinedload(Subject.videos)
        ).filter(Subject.user_id == user_id, Subject.archived_at.is_(None)).all()

def get_subject_details(subject_id: str, owner_id: Optional[str] = None) -> Optional[Subject]:
    """Fetches a subject and ALL its related items (notebooks, materials, videos) in one go."""
    with SessionLocal() as db:
        # joinedload ensures we pull the related lists in a single efficient query
        query = db.query(Subject).options(
            joinedload(Subject.notebooks),
            joinedload(Subject.materials),
            joinedload(Subject.videos),
            joinedload(Subject.concept_nodes),
            joinedload(Subject.concept_edges)
        ).filter(Subject.id == subject_id, Subject.archived_at.is_(None))
        if owner_id is not None:
            query = query.filter(Subject.user_id == owner_id)
        return query.first()

def create_notebook(name: str, subject_id: Optional[str] = None, override_id: str = None) -> Notebook:
    """Creates a notebook record in the database.
    
    If override_id is provided (e.g. from NotebookStorage), uses that ID
    and skips creating a JSON file (NotebookStorage already did it).
    """
    with SessionLocal() as db:
        if subject_id is not None and db.query(Subject.id).filter(
                Subject.id == subject_id, Subject.archived_at.is_not(None)).first() is not None:
            raise ValueError("This subject is not available.")
        nb_id = override_id or uuid.uuid4().hex
        notebook = Notebook(id=nb_id, name=name, subject_id=subject_id)
        db.add(notebook)
        db.commit()
        db.refresh(notebook)
        
        # Only create a JSON file if we're NOT using an override_id
        # (meaning NotebookStorage hasn't already created one)
        if not override_id:
            nb_dir = str(get_data_root() / "boards")
            os.makedirs(nb_dir, exist_ok=True)
            file_path = os.path.join(nb_dir, f"{nb_id}.json")
            if not os.path.exists(file_path):
                write_json(file_path, {"board_id": nb_id, "title": name, "items": []}, dict)
            
        return notebook

def save_desktop_notebook(notebook_id, name, items, subject_id, *, create=False):
    """Keep desktop SQL metadata and the canonical board/index on the same ID.

    Flush SQL before writing files. A filesystem failure prevents SQL commit.
    These stores are not one transaction; report a partial failure and let the
    same desktop request retry rather than creating another notebook.
    """
    from .notebook_storage import NotebookStorage

    with SessionLocal.begin() as db:
        if subject_id is not None and db.query(Subject.id).filter(
                Subject.id == subject_id, Subject.archived_at.is_not(None)).first() is not None:
            raise ValueError("This subject is not available.")
        notebook = db.get(Notebook, notebook_id)
        if notebook is None:
            if not create:
                raise ValueError("Notebook metadata is missing; reopen or review storage before saving.")
            notebook = Notebook(id=notebook_id, name=name, subject_id=subject_id)
            db.add(notebook)
        elif notebook.subject_id != subject_id:
            raise ValueError("Notebook subject does not match the open canvas.")
        notebook.name = name
        notebook.updated_at = datetime.datetime.utcnow()
        db.flush()
        NotebookStorage.save_notebook(notebook_id, name, items, subject_id=subject_id)


def archived_notebook_ids():
    with SessionLocal() as db:
        return {row[0] for row in db.query(Notebook.id)
                .join(Subject, Subject.id == Notebook.subject_id)
                .filter(Subject.archived_at.is_not(None))}


def notebook_is_quarantined(notebook_id):
    with SessionLocal() as db:
        return db.query(Notebook.id).join(Subject, Subject.id == Notebook.subject_id).filter(
            Notebook.id == notebook_id, Subject.archived_at.is_not(None)).first() is not None


def owned_standalone_notebook_ids(actor_id):
    """Blank notebooks are discoverable via this actor's persisted session evidence."""
    if not actor_id:
        return set()
    from sqlalchemy import select
    from .models.learning import LearningSession

    with SessionLocal() as db:
        return set(db.scalars(
            select(Notebook.id).join(LearningSession, LearningSession.notebook_id == Notebook.id)
            .where(Notebook.subject_id.is_(None), LearningSession.subject_id.is_(None),
                   LearningSession.user_id == actor_id)
        ))


def delete_subject(subject_id: str):
    """Deletes a subject and all its related cascades (notebooks, sessions, graph, materials) from the DB."""
    from sqlalchemy import text
    from .models.learning import LearningSession, ProblemAttempt, ReasoningStep, LearnerObservation, CanvasAnchorRecord, ValidationEvent

    with SessionLocal() as db:
        subject = db.query(Subject).filter(Subject.id == subject_id, Subject.archived_at.is_(None)).first()
        if not subject:
            return

        # 1. Collect all notebooks belonging to this subject
        notebook_ids = [row[0] for row in db.query(Notebook.id).filter(Notebook.subject_id == subject_id).all()]

        # 2. Collect all learning sessions associated with this subject or its notebooks
        session_filter = (LearningSession.subject_id == subject_id)
        if notebook_ids:
            session_filter = session_filter | (LearningSession.notebook_id.in_(notebook_ids))
        session_ids = [row[0] for row in db.query(LearningSession.id).filter(session_filter).all()]

        if session_ids:
            attempt_ids = [row[0] for row in db.query(ProblemAttempt.id).filter(ProblemAttempt.learning_session_id.in_(session_ids)).all()]
            if attempt_ids:
                step_ids = [row[0] for row in db.query(ReasoningStep.id).filter(ReasoningStep.attempt_id.in_(attempt_ids)).all()]
                if step_ids:
                    db.query(CanvasAnchorRecord).filter(CanvasAnchorRecord.reasoning_step_id.in_(step_ids)).delete(synchronize_session=False)
                    db.query(ValidationEvent).filter(ValidationEvent.reasoning_step_id.in_(step_ids)).delete(synchronize_session=False)
                    for att_id in attempt_ids:
                        db.execute(text("UPDATE reasoning_steps SET previous_step_id = NULL, replaces_step_id = NULL WHERE attempt_id = :att_id"), {"att_id": att_id})
                    db.query(ReasoningStep).filter(ReasoningStep.attempt_id.in_(attempt_ids)).delete(synchronize_session=False)
                db.query(ProblemAttempt).filter(ProblemAttempt.learning_session_id.in_(session_ids)).delete(synchronize_session=False)
            db.query(LearningSession).filter(LearningSession.id.in_(session_ids)).delete(synchronize_session=False)

        # 3. Clean up learner observations
        db.query(LearnerObservation).filter(LearnerObservation.subject_id == subject_id).delete(synchronize_session=False)

        # 4. Clean up graph evidence, layouts, edges, and nodes
        db.query(GraphEvidence).filter(GraphEvidence.subject_id == subject_id).delete(synchronize_session=False)
        db.query(GraphLayout).filter(GraphLayout.scope_id == subject_id).delete(synchronize_session=False)
        db.query(GraphLayoutState).filter(GraphLayoutState.scope_id == subject_id).delete(synchronize_session=False)
        db.query(ConceptEdge).filter(ConceptEdge.subject_id == subject_id).delete(synchronize_session=False)
        db.query(ConceptNode).filter(ConceptNode.subject_id == subject_id).delete(synchronize_session=False)

        # 5. Clean up subject_chunks (and FTS)
        try:
            db.execute(text("DELETE FROM subject_chunks_fts WHERE rowid IN (SELECT rowid FROM subject_chunks WHERE subject_id = :sid)"), {"sid": subject_id})
        except Exception:
            pass
        db.query(SubjectChunk).filter(SubjectChunk.subject_id == subject_id).delete(synchronize_session=False)

        # 6. Clean up materials, videos, notebooks
        db.query(Material).filter(Material.subject_id == subject_id).delete(synchronize_session=False)
        db.query(Video).filter(Video.subject_id == subject_id).delete(synchronize_session=False)
        db.query(Notebook).filter(Notebook.subject_id == subject_id).delete(synchronize_session=False)

        # 7. Finally delete the Subject
        db.delete(subject)
        db.commit()

    # Preserve main branch cleanup after the database transaction succeeds.
    from app.storage.notebook_storage import NotebookStorage
    for notebook_id in notebook_ids:
        NotebookStorage.delete_notebook(notebook_id)

def add_material(subject_id: str, filename: str, file_path: str, resource_type: str = "PDF") -> Material:
    """Logs an uploaded PDF/document under a subject."""
    with SessionLocal() as db:
        from backend.infrastructure.persistence.materials import new_material
        material = new_material(db, subject_id, filename, file_path, resource_type)
        db.commit()
        db.refresh(material)
        return material

def add_video(subject_id: str, title: str, video_url: str) -> Video:
    """Logs a generated AI video under a subject."""
    with SessionLocal() as db:
        video = Video(id=uuid.uuid4().hex, subject_id=subject_id, title=title, video_url=video_url)
        db.add(video)
        db.commit()
        db.refresh(video)
        return video

def delete_notebook_record(notebook_id: str):
    """Deletes a notebook record from the DB. Does NOT delete the JSON board file."""
    from sqlalchemy import text
    from .models.learning import LearningSession, ProblemAttempt, ReasoningStep, CanvasAnchorRecord, ValidationEvent

    with SessionLocal() as db:
        db.execute(
            text("UPDATE learning_sessions SET notebook_id = NULL WHERE notebook_id = :nb_id"),
            {"nb_id": notebook_id}
        )
        nb = db.query(Notebook).filter(Notebook.id == notebook_id).first()
        if not nb:
            return

        # Clean up learning sessions attached to this notebook
        session_ids = [row[0] for row in db.query(LearningSession.id).filter(LearningSession.notebook_id == notebook_id).all()]
        if session_ids:
            attempt_ids = [row[0] for row in db.query(ProblemAttempt.id).filter(ProblemAttempt.learning_session_id.in_(session_ids)).all()]
            if attempt_ids:
                step_ids = [row[0] for row in db.query(ReasoningStep.id).filter(ReasoningStep.attempt_id.in_(attempt_ids)).all()]
                if step_ids:
                    db.query(CanvasAnchorRecord).filter(CanvasAnchorRecord.reasoning_step_id.in_(step_ids)).delete(synchronize_session=False)
                    db.query(ValidationEvent).filter(ValidationEvent.reasoning_step_id.in_(step_ids)).delete(synchronize_session=False)
                    for att_id in attempt_ids:
                        db.execute(text("UPDATE reasoning_steps SET previous_step_id = NULL, replaces_step_id = NULL WHERE attempt_id = :att_id"), {"att_id": att_id})
                    db.query(ReasoningStep).filter(ReasoningStep.attempt_id.in_(attempt_ids)).delete(synchronize_session=False)
                db.query(ProblemAttempt).filter(ProblemAttempt.learning_session_id.in_(session_ids)).delete(synchronize_session=False)
            db.query(LearningSession).filter(LearningSession.id.in_(session_ids)).delete(synchronize_session=False)

        db.delete(nb)
        db.commit()

def delete_material(material_id: str) -> Optional[str]:
    """Deletes a material record from the DB and its vector points. Returns the file_path."""
    from backend.workspace.subject_vector_store import SubjectVectorStore
    from sqlalchemy import text
    
    with SessionLocal() as db:
        mat = db.query(Material).filter(Material.id == material_id).first()
        if not mat:
            return None
            
        subject_id = mat.subject_id
        path = mat.file_path
        
        try:
            SubjectVectorStore().delete_by_material(subject_id, material_id)
        except Exception as e:
            print(f"[DB] Failed to delete vector points for material {material_id}: {e}")
            
        try:
            GraphReconciliationService().reconcile_material_graph(subject_id, material_id, [], [])
        except Exception as e:
            print(f"[DB] Failed to cleanup graph for material {material_id}: {e}")
            
        db.delete(mat)
        db.commit()
        return path

def update_material_status(
    material_id: str, 
    status: str, 
    error: Optional[str] = None, 
    chunk_count: Optional[int] = None,
    content_hash: Optional[str] = None,
    file_size: Optional[int] = None,
    last_indexed_at: Optional[datetime.datetime] = None
) -> Optional[Material]:
    from backend.infrastructure.persistence.materials import MaterialRepository
    return MaterialRepository(SessionLocal).update_material_status(material_id=material_id, status=status, error=error, chunk_count=chunk_count, content_hash=content_hash, file_size=file_size, last_indexed_at=last_indexed_at)

def replace_subject_chunks(material_id: str, subject_id: str, chunks: List[dict]):
    from backend.infrastructure.persistence.materials import MaterialRepository
    return MaterialRepository(SessionLocal).replace_subject_chunks(material_id=material_id, subject_id=subject_id, chunks=chunks)

def delete_video(video_id: str) -> Optional[str]:
    """Deletes a video record from the DB. Returns the video_url so the caller can remove the physical file."""
    with SessionLocal() as db:
        vid = db.query(Video).filter(Video.id == video_id).first()
        if vid:
            path = vid.video_url
            db.delete(vid)
            db.commit()
            return path
    return None

def update_subject_knowledge_graph(subject_id: str, nodes: List[dict], edges: List[dict], clear_existing: bool = False):
    """Merges new nodes and edges, or replaces them entirely if clear_existing is True."""
    with SessionLocal() as db:
        if clear_existing:
            from sqlalchemy import text
            db.execute(text("DELETE FROM graph_evidence WHERE subject_id = :sid"), {"sid": subject_id})
            db.execute(text("DELETE FROM concept_edges WHERE subject_id = :sid"), {"sid": subject_id})
            db.execute(text("DELETE FROM concept_nodes WHERE subject_id = :sid"), {"sid": subject_id})
            db.commit()
            
        # 1. Load existing nodes to check for duplicates
        existing_nodes = {
            n.name: n for n in db.query(ConceptNode).filter(ConceptNode.subject_id == subject_id).all()
        }
        
        # 2. Add new nodes if they don't already exist
        for node_data in nodes:
            name = node_data.get("term", node_data.get("name", "Unknown"))

            if name not in existing_nodes:
                node = ConceptNode(
                    id=uuid.uuid4().hex,
                    subject_id=subject_id,
                    name=name,
                    category=node_data.get("category", "concept"),
                    description=node_data.get("description", "")
                )
                db.add(node)
                existing_nodes[name] = node  # Add to our tracker
                
        # 3. Load existing edges to check for duplicates
        existing_edges = {
            (e.source_name, e.target_name) for e in db.query(ConceptEdge).filter(ConceptEdge.subject_id == subject_id).all()
        }
            
        # 4. Add new edges if they don't exist, AND if both nodes exist
        for edge_data in edges:
            src = edge_data["source"]
            tgt = edge_data["target"]
            if (src, tgt) not in existing_edges and src in existing_nodes and tgt in existing_nodes:
                edge = ConceptEdge(
                    id=uuid.uuid4().hex,
                    subject_id=subject_id,
                    source_name=src,
                    target_name=tgt,
                    relationship_desc=edge_data.get("relationship", "related_to")
                )
                db.add(edge)
                existing_edges.add((src, tgt))
            
        db.commit()



def bootstrap_db():
    """Run Alembic migrations programmatically to ensure schema is up-to-date."""
    from alembic.config import Config
    from alembic import command
    import os
    
    # The owned transport requires a staged, explicitly upgraded database.
    if any(os.environ.get(key) == "local-api" for key in (
            "KESTREL_WORKSPACE_TRANSPORT", "KESTREL_TUTOR_TRANSPORT", "KESTREL_MEDIA_TRANSPORT")):
        from sqlalchemy import inspect
        with SessionLocal() as db:
            columns = {column["name"] for column in inspect(db.get_bind()).get_columns("subjects")}
        if "archived_at" not in columns:
            raise RuntimeError("Upgrade the configured local database explicitly before opening owned mode.")
        return

    # Locate alembic.ini from the project root for unchanged legacy startup.
    _BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
    alembic_cfg = Config(os.path.join(_BASE_DIR, 'alembic.ini'))
    
    try:
        command.upgrade(alembic_cfg, 'head')
        print("[DB] Alembic upgrade head successful.", flush=True)
    except Exception as e:
        print(f"[DB] Alembic migration failed: {e}", flush=True)
        raise e
