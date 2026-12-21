"""Canonical subject-material SQL operations; no desktop imports."""
import datetime
import uuid
from typing import List, Optional
from .database import Material, SubjectChunk, GraphEvidence, get_session_factory

def new_material(db, subject_id, filename, file_path, resource_type, *, material_id=None, **attributes):
    row = Material(id=material_id or uuid.uuid4().hex, subject_id=subject_id, filename=filename,
                   file_path=file_path, resource_type=resource_type, **attributes)
    db.add(row)
    db.flush()
    return row


class MaterialRepository:
    def __init__(self, session_factory=None):
        self.Session = session_factory or get_session_factory()

    def update_material_status(
        self,
        material_id: str, 
        status: str, 
        error: Optional[str] = None, 
        chunk_count: Optional[int] = None,
        content_hash: Optional[str] = None,
        file_size: Optional[int] = None,
        last_indexed_at: Optional[datetime.datetime] = None
    ) -> Optional[Material]:
        with self.Session() as db:
            mat = db.query(Material).filter(Material.id == material_id).first()
            if mat:
                mat.ingestion_status = status
                if error is not None:
                    mat.ingestion_error = error
                if chunk_count is not None:
                    mat.chunk_count = chunk_count
                if content_hash is not None:
                    mat.content_hash = content_hash
                if file_size is not None:
                    mat.file_size = file_size
                if last_indexed_at is not None:
                    mat.last_indexed_at = last_indexed_at
                db.commit()
                db.refresh(mat)
                return mat
        return None

    def replace_subject_chunks(self, material_id: str, subject_id: str, chunks: List[dict]):
        """Transactionally deletes old chunks for a material and inserts new ones."""
        with self.Session() as db:
            material = db.get(Material, material_id)
            if material is None or material.subject_id != subject_id:
                raise ValueError("Material does not belong to requested subject")
            # Drop derived evidence before replacing referenced chunks in one transaction.
            db.query(GraphEvidence).filter(GraphEvidence.material_id == material_id).delete(synchronize_session=False)
            # Delete old chunks
            db.query(SubjectChunk).filter(SubjectChunk.material_id == material_id).delete()
        
            # Insert new chunks
            for chunk in chunks:
                c = SubjectChunk(
                    id=chunk.get("id"),
                    subject_id=subject_id,
                    material_id=material_id,
                    chunk_index=chunk.get("chunk_index"),
                    document_title=chunk.get("document_title"),
                    chapter=chunk.get("chapter"),
                    section=chunk.get("section"),
                    page_number=chunk.get("page_number"),
                    content_type=chunk.get("content_type"),
                    text=chunk.get("text"),
                    token_count=chunk.get("token_count"),
                    content_hash=chunk.get("content_hash"),
                    parent_path=chunk.get("parent_path")
                )
                db.add(c)
            db.commit()
