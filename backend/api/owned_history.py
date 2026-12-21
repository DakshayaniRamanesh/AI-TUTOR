"""Read-only notebook/session/attempt history routes."""
from fastapi import Depends, Query

from backend.application.owned_history import OwnedHistory
from shared.contracts.owned_history import (
    AnchorView, HistoryPage, LearningSessionView, ProblemAttemptView, ReasoningPage,
    TutorReceiptView, ValidationEventView,
)
from shared.contracts.owned_workspace import WorkspaceId
from .v1 import _require_local_origin


def register_history_routes(app, workspace, call):
    history = OwnedHistory(workspace)
    boundary = [Depends(_require_local_origin)]
    base = '/api/v1/notebooks/{notebook_id}/learning-sessions'
    attempt_base = base + '/{session_id}/attempts'
    path = attempt_base + '/{attempt_id}'

    @app.get(base, response_model=HistoryPage[LearningSessionView], dependencies=boundary)
    def sessions(notebook_id: WorkspaceId, after: WorkspaceId | None=None, limit: int=Query(25,ge=1,le=100)):
        return call(history.sessions,notebook_id,after,limit)

    @app.get(attempt_base, response_model=HistoryPage[ProblemAttemptView], dependencies=boundary)
    def attempts(notebook_id: WorkspaceId, session_id: WorkspaceId,
                 after: WorkspaceId | None=None, limit: int=Query(25,ge=1,le=100)):
        return call(history.attempts,notebook_id,session_id,after,limit)

    @app.get(path+'/steps', response_model=ReasoningPage, dependencies=boundary)
    def steps(notebook_id: WorkspaceId, session_id: WorkspaceId, attempt_id: WorkspaceId,
              after_sequence: int | None=Query(None,ge=0), after_id: WorkspaceId | None=None,
              limit: int=Query(25,ge=1,le=100)):
        return call(history.steps,notebook_id,session_id,attempt_id,after_sequence,after_id,limit)

    @app.get(path+'/steps/{step_id}/anchors', response_model=HistoryPage[AnchorView], dependencies=boundary)
    def anchors(notebook_id: WorkspaceId, session_id: WorkspaceId, attempt_id: WorkspaceId,
                step_id: WorkspaceId, after: WorkspaceId | None=None, limit: int=Query(25,ge=1,le=100)):
        return call(history.anchors,notebook_id,session_id,attempt_id,step_id,after,limit)

    @app.get(path+'/steps/{step_id}/validations', response_model=HistoryPage[ValidationEventView],
             dependencies=boundary)
    def validations(notebook_id: WorkspaceId, session_id: WorkspaceId, attempt_id: WorkspaceId,
                    step_id: WorkspaceId, after: WorkspaceId | None=None, limit: int=Query(25,ge=1,le=100)):
        return call(history.validations,notebook_id,session_id,attempt_id,step_id,after,limit)

    @app.get(path+'/tutor-receipts', response_model=HistoryPage[TutorReceiptView], dependencies=boundary)
    def receipts(notebook_id: WorkspaceId, session_id: WorkspaceId, attempt_id: WorkspaceId,
                 after: WorkspaceId | None=None, limit: int=Query(25,ge=1,le=100)):
        return call(history.receipts,notebook_id,session_id,attempt_id,after,limit)
