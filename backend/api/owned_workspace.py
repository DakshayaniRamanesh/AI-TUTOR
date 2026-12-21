"""Versioned route adapter for the optional trusted-local workspace."""
from fastapi import Depends, Query, Header
from fastapi.responses import JSONResponse, Response

from backend.application.owned_workspace import WorkspaceError
from .v1 import _require_local_origin
from shared.contracts.owned_workspace import CreateSubject, LayoutMutation, RestoreSubject, SearchRequest, SearchResults, SubjectMutation, SubjectPage, SubjectSummary, WorkspaceId


def register_workspace_routes(app, service, require_json):
    def call(method, *args):
        try:
            return method(*args)
        except WorkspaceError as error:
            return JSONResponse(status_code=error.status, content={'code': error.code, 'detail': error.detail})
        except Exception:
            return JSONResponse(status_code=500, content={
                'code': 'WORKSPACE_FAILED', 'detail': 'Workspace operation could not be completed.',
            })

    from shared.contracts.client_binding import ClientNotebookBinding, BoundLearningContext
    from backend.application.client_binding import bind_client_notebook

    @app.get('/api/v1/workspace/identity', dependencies=[Depends(_require_local_origin)])
    def workspace_identity():
        def identity():
            with service.Session() as db:
                service._authorize_actor(db)
            return {'actor_id': service.actor}
        return call(identity)

    @app.post('/api/v1/client-notebooks/bind', response_model=BoundLearningContext,
              dependencies=[Depends(require_json)])
    def bind_notebook(payload: ClientNotebookBinding):
        return call(bind_client_notebook, service, payload)

    @app.get('/api/v1/subjects', response_model=SubjectPage, dependencies=[Depends(_require_local_origin)])
    def subjects(after: WorkspaceId | None = None, limit: int = Query(50, ge=1, le=100)):
        return call(service.list_subjects, after, limit)

    @app.get('/api/v1/subjects/{subject_id}', response_model=SubjectSummary, dependencies=[Depends(_require_local_origin)])
    def subject(subject_id: WorkspaceId):
        return call(service.subject_detail, subject_id)

    @app.post('/api/v1/subjects', response_model=SubjectSummary, status_code=201,
              dependencies=[Depends(require_json)])
    def create(payload: CreateSubject):
        return call(service.create_subject, payload)

    @app.delete('/api/v1/subjects/{subject_id}', status_code=204,
                dependencies=[Depends(require_json)])
    def delete(subject_id: WorkspaceId, payload: SubjectMutation):
        result = call(service.delete_subject, subject_id, payload)
        return Response(status_code=204) if result is None else result

    @app.post('/api/v1/subjects/{subject_id}/restore', status_code=204, dependencies=[Depends(require_json)])
    def restore(subject_id: WorkspaceId, payload: RestoreSubject):
        result = call(service.restore_subject, subject_id, payload)
        return Response(status_code=204) if result is None else result

    from .owned_resources import register_resource_routes
    register_resource_routes(app, service, require_json, call)

    from backend.application.owned_search import search_workspace

    @app.post('/api/v1/subjects/{subject_id}/search', response_model=SearchResults,
              dependencies=[Depends(require_json)])
    def search(subject_id: WorkspaceId, payload: SearchRequest):
        return call(search_workspace, service, subject_id, payload)

    from backend.application.owned_graph import OwnedGraph
    from shared.contracts.graph_contracts import GraphSnapshot
    graph = OwnedGraph(service)

    @app.get('/api/v1/subjects/{subject_id}/graph', response_model=GraphSnapshot,
             dependencies=[Depends(_require_local_origin)])
    def subject_graph(subject_id: WorkspaceId):
        return call(graph.subject, subject_id)

    @app.get('/api/v1/graph', response_model=GraphSnapshot, dependencies=[Depends(_require_local_origin)])
    def global_graph():
        return call(graph.global_snapshot)

    @app.put('/api/v1/subjects/{subject_id}/graph/layout/{node_id}', status_code=204,
             dependencies=[Depends(require_json)])
    def save_layout(subject_id: WorkspaceId, node_id: WorkspaceId, payload: LayoutMutation,
                    x_kestrel_actor: str | None = Header(default=None)):
        if x_kestrel_actor is not None and x_kestrel_actor != service.actor:
            return JSONResponse(status_code=403, content={'code': 'ACTOR_CHANGED', 'detail': 'Configured local actor changed.'})
        result = call(graph.layout, subject_id, node_id, payload)
        return Response(status_code=204) if result is None else result

    from .owned_history import register_history_routes
    register_history_routes(app, service, call)
