"""Explicit, provider-free PDF indexing and structural graph build."""
from datetime import datetime
import hashlib
from pathlib import Path
import tempfile

from sqlalchemy import select, text

from backend.infrastructure.persistence.database import SubjectChunk
from .owned_pdf_graph import build_pdf_graph
from .owned_resources import OwnedResources
from .owned_workspace import WorkspaceError


def index_resource(workspace, subject_id, material_id, payload):
    resources = OwnedResources(workspace)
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
    title = Path(filename).stem
    with tempfile.TemporaryDirectory(prefix='kestrel-index-') as directory:
        path = Path(directory) / 'document.pdf'
        path.write_bytes(content)
        try:
            with fitz.open(path) as document:
                if document.needs_pass or document.page_count > 200:
                    raise WorkspaceError(422, 'PDF_INDEX_LIMIT', 'Use an unencrypted PDF with at most 200 pages.')
                chunks = PdfHierarchicalParser().parse(str(path), subject_id, title)
                pages_with_chunks = {chunk.get('page_number') for chunk in chunks if chunk.get('text', '').strip()}
                # Preserve old chunk ordering/IDs. Also index real text on
                # pages where the canonical hierarchy parser found no chunk.
                for page in document:
                    if page.number + 1 not in pages_with_chunks:
                        body = page.get_text().strip()
                        if body:
                            chunks.append(dict(text=body, page_number=page.number + 1, document_title=title))
        except WorkspaceError:
            raise
        except Exception as error:
            raise WorkspaceError(422, 'PDF_EXTRACTION_FAILED', 'The local parser could not extract this PDF.') from error
    chunks = [chunk for chunk in chunks if (chunk.get('text') or '').strip()]
    if not chunks:
        raise WorkspaceError(422, 'OCR_REQUIRED', 'No indexable text was extracted; this PDF may require OCR.')
    if len(chunks) > 4000 or sum(len(chunk['text']) for chunk in chunks) > 2_000_000:
        raise WorkspaceError(422, 'PDF_INDEX_LIMIT', 'The extracted document exceeds the local indexing limit.')
    with workspace.Session() as db:
        workspace._begin_write(db)
        resources._authorize(db, subject_id)
        subject = workspace._subject(db, subject_id)
        material = resources._resource(db, subject_id, material_id)
        if workspace._receipt(db, payload.request_id, 'RESOURCE_INDEX', value):
            return resources._summary(material)
        if material.content_hash != digest:
            raise WorkspaceError(409, 'ARTIFACT_CHANGED', 'The resource changed during extraction.')
        triggers = set(db.scalars(text("SELECT name FROM sqlite_master WHERE type='trigger'")))
        if not {'subject_chunks_ai', 'subject_chunks_ad', 'subject_chunks_au'} <= triggers:
            raise WorkspaceError(503, 'LEXICAL_SCHEMA_UNAVAILABLE', 'The local lexical schema is not ready.')
        existing = {row.id: row for row in db.scalars(select(SubjectChunk).where(
            SubjectChunk.material_id == material_id, SubjectChunk.subject_id == subject_id))}
        indexed_rows = []
        for index, chunk in enumerate(chunks):
            body = chunk['text']
            page = chunk.get('page_number', 1)
            identity = f'{subject_id}_{material_id}_{page}_{index}_{body}'
            key = hashlib.md5(identity.encode()).hexdigest()  # Preserve existing storage IDs.
            chapter, section = chunk.get('chapter'), chunk.get('section')
            old = existing.pop(key, None)
            if old is not None:
                if (old.page_number, old.text, old.chapter or '', old.section or '') != (
                        page, body, chapter or '', section or ''):
                    raise WorkspaceError(409, 'GRAPH_REBUILD_REQUIRED', 'Existing chunk provenance would change.')
            else:
                old = SubjectChunk(id=key, subject_id=subject_id, material_id=material_id, chunk_index=index,
                    document_title=chunk.get('document_title'), chapter=chapter, section=section, page_number=page,
                    content_type=chunk.get('content_type', 'text'), text=body, token_count=len(body.split()),
                    content_hash=hashlib.md5(body.encode()).hexdigest(),
                    parent_path=f"{chapter or ''}/{section or ''}")
                db.add(old)
            indexed_rows.append(old)
        if existing:
            raise WorkspaceError(409, 'GRAPH_REBUILD_REQUIRED', 'Indexing would replace existing evidence; upload a replacement resource.')
        db.flush()
        build_pdf_graph(db, subject, material, indexed_rows)
        material.ingestion_status = 'PARTIAL'  # Lexical and structural only, not semantic/vector.
        material.chunk_count = len(indexed_rows)
        material.last_indexed_at = datetime.utcnow()
        material.ingestion_error = None
        workspace._receipt(db, payload.request_id, 'RESOURCE_INDEX', value, material_id)
        db.flush()
        result = resources._summary(material)
        db.commit()
        return result
