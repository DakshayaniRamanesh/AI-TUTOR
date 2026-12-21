"""Explicit, provider-free PDF lexical indexing of owned managed artifacts."""
from datetime import datetime
import hashlib
from pathlib import Path
import tempfile

from sqlalchemy import select, text

from backend.infrastructure.persistence.database import GraphEvidence, SubjectChunk
from .owned_resources import OwnedResources
from .owned_workspace import WorkspaceError


def index_resource(workspace, subject_id, material_id, payload):
    resources = OwnedResources(workspace)
    # Download verifies ownership, managed path, size and content hash.
    filename, mime, content = resources.download(subject_id, material_id)
    if mime != 'application/pdf':
        raise WorkspaceError(422, 'OCR_REQUIRED', 'Image indexing requires an explicitly configured recognizer.')
    digest = hashlib.sha256(content).hexdigest()
    value = dict(subject_id=subject_id, material_id=material_id, content_hash=digest)
    with workspace.Session() as db:
        resources._authorize(db, subject_id)
        if workspace._receipt(db, payload.request_id, 'RESOURCE_INDEX', value):
            return resources._summary(resources._resource(db, subject_id, material_id))
    try:
        import fitz
        from backend.workspace.pdf_hierarchical_parser import PdfHierarchicalParser
    except ImportError as error:
        raise WorkspaceError(503, 'PARSER_UNAVAILABLE', 'The local PDF parser is unavailable.') from error
    with tempfile.TemporaryDirectory(prefix='kestrel-index-') as directory:
        path = Path(directory) / 'document.pdf'
        path.write_bytes(content)
        try:
            with fitz.open(path) as document:
                if document.needs_pass or document.page_count > 200:
                    raise WorkspaceError(422, 'PDF_INDEX_LIMIT', 'Use an unencrypted PDF with at most 200 pages.')
            chunks = PdfHierarchicalParser().parse(str(path), subject_id, Path(filename).stem)
        except WorkspaceError:
            raise
        except Exception as error:
            raise WorkspaceError(422, 'PDF_EXTRACTION_FAILED', 'The local parser could not extract this PDF.') from error
    if not chunks or not any((chunk.get('text') or '').strip() for chunk in chunks):
        raise WorkspaceError(422, 'OCR_REQUIRED', 'No indexable text was extracted; this PDF may require OCR.')
    if len(chunks) > 4000 or sum(len(chunk.get('text') or '') for chunk in chunks) > 2_000_000:
        raise WorkspaceError(422, 'PDF_INDEX_LIMIT', 'The extracted document exceeds the local indexing limit.')
    with workspace.Session() as db:
        workspace._begin_write(db)
        resources._authorize(db, subject_id)
        material = resources._resource(db, subject_id, material_id)
        if workspace._receipt(db, payload.request_id, 'RESOURCE_INDEX', value):
            return resources._summary(material)
        if material.content_hash != digest:
            raise WorkspaceError(409, 'ARTIFACT_CHANGED', 'The resource changed during extraction.')
        # Only a migrated store with the canonical FTS triggers is supported.
        triggers = set(db.scalars(text("SELECT name FROM sqlite_master WHERE type='trigger'")))
        if not {'subject_chunks_ai', 'subject_chunks_ad', 'subject_chunks_au'} <= triggers:
            raise WorkspaceError(503, 'LEXICAL_SCHEMA_UNAVAILABLE', 'The local lexical schema is not ready.')
        # New indexing is intentionally non-destructive. Existing derived graphs
        # need a coordinated rebuild rather than silently losing their evidence.
        if db.scalar(select(GraphEvidence.id).where(GraphEvidence.material_id == material_id).limit(1)):
            raise WorkspaceError(409, 'GRAPH_REBUILD_REQUIRED', 'This indexed resource requires a coordinated graph rebuild.')
        db.query(SubjectChunk).filter_by(material_id=material_id, subject_id=subject_id).delete(synchronize_session=False)
        for index, chunk in enumerate(chunks):
            body = chunk['text']
            page = chunk.get('page_number', 1)
            identity = f'{subject_id}_{material_id}_{page}_{index}_{body}'
            db.add(SubjectChunk(id=hashlib.md5(identity.encode()).hexdigest(), subject_id=subject_id,
                material_id=material_id, chunk_index=index, document_title=chunk.get('document_title'),
                chapter=chunk.get('chapter'), section=chunk.get('section'), page_number=page,
                content_type=chunk.get('content_type', 'text'), text=body, token_count=len(body.split()),
                content_hash=hashlib.md5(body.encode()).hexdigest(),
                parent_path=f"{chunk.get('chapter', '')}/{chunk.get('section', '')}"))
        material.ingestion_status = 'PARTIAL'  # Real lexical chunks; no semantic/vector claim.
        material.chunk_count = len(chunks)
        material.last_indexed_at = datetime.utcnow()
        material.ingestion_error = None
        workspace._receipt(db, payload.request_id, 'RESOURCE_INDEX', value, material_id)
        db.flush()
        result = resources._summary(material)
        db.commit()
        return result
