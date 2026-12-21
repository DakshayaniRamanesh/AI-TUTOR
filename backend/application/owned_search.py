"""Actor-owned access to the existing lexical retrieval service."""
from types import SimpleNamespace

from backend.infrastructure.persistence.database import Material
from backend.infrastructure.retrieval.subject_search_service import SubjectSearchService
from shared.contracts.owned_workspace import SearchHit, SearchResults

from .owned_workspace import WorkspaceError


def search_workspace(workspace, subject_id, payload):
    with workspace.Session() as db:
        workspace._authorize_actor(db)
        workspace._subject(db, subject_id)
        if payload.material_id is not None:
            material = db.get(Material, payload.material_id)
            if material is None or material.subject_id != subject_id:
                raise WorkspaceError(404, 'RESOURCE_NOT_FOUND', 'Resource not found.')
        db_path = db.get_bind().url.database
    if payload.mode == 'vector':
        raise WorkspaceError(503,'VECTOR_UNAVAILABLE','Vector search is not enabled for the local workspace.')
    local_only = SimpleNamespace(embeddings=SimpleNamespace(_available=False),degraded_reason='offline')
    try:
        search = SubjectSearchService(vector_store=local_only, db_path=db_path, strict_lexical=True)
        hits = search.search(subject_id, payload.query, top_k=payload.limit, material_id=payload.material_id)
    except Exception as error:
        raise WorkspaceError(503,'LEXICAL_UNAVAILABLE','The local lexical index is unavailable.') from error
    return SearchResults(requested_mode=payload.mode, mode='lexical', vector_available=False,
        items=[SearchHit(chunk_id=r['id'], subject_id=r['subject_id'], material_id=r['material_id'],
            title=r['document_title'], snippet=(r.get('text') or '')[:500], chapter=r.get('chapter'),
            section=r.get('section'), page_number=r['page_number'], source=r['source'], score=r['score'])
            for r in hits])
