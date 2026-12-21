"""Typed local tutor route; loaded only by an explicit tutor composition."""
from typing import Literal, Union, Optional

from fastapi import Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from backend.application.tutoring.local_api_service import TutorScopeError, TutorRevisionError, TutorInputError, TutorProviderError, TutorRequestStateError
from shared.contracts.common import StableId
from shared.contracts.context import ContextRequest, ContextScope
from shared.contracts.tutoring import TutorResponse
from .v1 import ErrorResponse


class LocalTutorRequest(ContextRequest):
    model_config = ConfigDict(extra='forbid', strict=True)
    user_id: StableId
    notebook_id: StableId
    session_id: StableId
    attempt_id: StableId
    canvas_revision: int = Field(ge=0)
    scope: ContextScope = Field(default=ContextScope.SELECTION, strict=False)
    tutor_mode: Literal['CHECK_STEP', 'AUTO_CHECK', 'HINT', 'EXPLAIN', 'ASK'] = 'CHECK_STEP'
    snapshot_id: Optional[StableId] = None


class SnapshotPublication(LocalTutorRequest):
    expected_snapshot_id: Optional[StableId] = None


class SnapshotState(BaseModel):
    snapshot_id: Optional[StableId]
    canvas_revision: Optional[int]


class LocalTutorResponse(TutorResponse):
    snapshot_id: Optional[StableId] = None


class TutorRequestStatus(BaseModel):
    request_id: StableId
    snapshot_id: Optional[StableId]
    canvas_revision: int
    semantic_block_id: Optional[StableId]
    group_revision: Optional[int]
    state: Literal['NOT_RECORDED', 'COMPLETED', 'REJECTED', 'UNRESOLVED', 'ABANDONED']
    error_code: Optional[str] = None
    response: Optional[LocalTutorResponse] = None
    abandonment: Optional[Literal['BEFORE_EXECUTION', 'OUTCOME_UNCERTAIN']] = None
    retryable: Literal[False] = False


class TutorContinuation(BaseModel):
    request_id: StableId
    notebook_id: StableId
    session_id: StableId
    attempt_id: StableId
    continuation_attempt_id: StableId


class TutorAPIError(BaseModel):
    code: str
    detail: str
    request_id: str
    retryable: bool = False


def register_tutor_route(app, service, require_local_json):
    def failure(status, code, detail, request_id):
        body = TutorAPIError(code=code, detail=detail, request_id=request_id)
        return JSONResponse(status_code=status, content=body.model_dump())

    def error_reply(error, request_id):
        if isinstance(error, TutorScopeError):
            return failure(403, 'CONTEXT_FORBIDDEN', 'Request is outside the configured local user context.', request_id)
        if isinstance(error, TutorInputError):
            return failure(422, 'INVALID_TUTOR_REQUEST', 'Invalid tutor request context.', request_id)
        code = getattr(error, 'code', None)
        if isinstance(error, TutorProviderError) or (code or '').startswith('PROVIDER_'):
            return failure(503, code or 'PROVIDER_FAILED', 'The requested tutor provider operation is unavailable.', request_id)
        if isinstance(error, TutorRevisionError) or code in {'CONTEXT_CONFLICT', 'STALE_BEFORE_EXECUTION'}:
            return failure(409, 'CONTEXT_CONFLICT', 'Request conflicts with stored reasoning or revision context.', request_id)
        recovery_errors = {
            'REQUEST_ABANDONED': 'The earlier operation was abandoned and cannot be replayed.',
            'ATTEMPT_UNCERTAIN': 'This attempt may contain interrupted work. Open a different attempt for new work.',
            'REQUEST_ACTIVE_OR_LOCKED': 'The local execution lock is busy or unavailable. Nothing was abandoned.',
            'LEGACY_REQUEST_UNCERTAIN': 'This older pending receipt predates execution tracking. Nothing was abandoned.',
            'RECOVERY_NOT_AVAILABLE': 'This operation does not authorize a new attempt in the current session.',
        }
        if code in recovery_errors:
            return failure(409, code, recovery_errors[code], request_id)
        if code == 'REQUEST_PENDING':
            return failure(409, code, 'A prior operation is unresolved; it will not be executed again automatically.', request_id)
        return failure(500, 'TUTOR_INTERNAL_ERROR', 'Tutoring could not be completed.', request_id)

    @app.post('/api/v1/boards/snapshots/current', response_model=SnapshotState,
        dependencies=[Depends(require_local_json)])
    def current_snapshot(payload: LocalTutorRequest):
        try:
            return service.current_snapshot(payload)
        except Exception as error:
            return error_reply(error, payload.request_id)

    @app.post('/api/v1/boards/snapshots', response_model=SnapshotState,
        dependencies=[Depends(require_local_json)])
    def publish_snapshot(payload: SnapshotPublication):
        try:
            return service.publish_snapshot(payload, payload.expected_snapshot_id)
        except Exception as error:
            return error_reply(error, payload.request_id)

    @app.post('/api/v1/tutor/status', response_model=TutorRequestStatus,
        dependencies=[Depends(require_local_json)])
    def tutor_status(payload: LocalTutorRequest):
        return receipt_response(payload, service.request_status)

    @app.post('/api/v1/tutor/abandon', response_model=TutorRequestStatus,
        dependencies=[Depends(require_local_json)])
    def tutor_abandon(payload: LocalTutorRequest):
        return receipt_response(payload, service.abandon_request)

    @app.post('/api/v1/tutor/continue', response_model=TutorContinuation,
        dependencies=[Depends(require_local_json)])
    def tutor_continue(payload: LocalTutorRequest):
        try:
            return TutorContinuation(request_id=payload.request_id, notebook_id=payload.notebook_id,
                session_id=payload.session_id, attempt_id=payload.attempt_id,
                continuation_attempt_id=service.continue_request(payload))
        except Exception as error:
            return error_reply(error, payload.request_id)

    def receipt_response(payload, action):
        try:
            result = action(payload)
            response = result.pop('response', None)
            return TutorRequestStatus(
                **result, request_id=payload.request_id, snapshot_id=payload.snapshot_id,
                canvas_revision=payload.canvas_revision, semantic_block_id=payload.semantic_block_id,
                group_revision=payload.group_revision,
                response=LocalTutorResponse(**response.model_dump(), snapshot_id=payload.snapshot_id)
                if response is not None else None,
            )
        except Exception as error:
            return error_reply(error, payload.request_id)

    @app.post('/api/v1/tutor', response_model=LocalTutorResponse,
        dependencies=[Depends(require_local_json)],
        responses={
            403: {'model': Union[TutorAPIError, ErrorResponse]},
            409: {'model': TutorAPIError},
            415: {'model': ErrorResponse},
            422: {'model': Union[TutorAPIError, ErrorResponse]},
            500: {'model': TutorAPIError},
            503: {'model': TutorAPIError},
        })
    def tutor(payload: LocalTutorRequest):
        try:
            response = service.process_request(payload)
            return LocalTutorResponse(**response.model_dump(), snapshot_id=payload.snapshot_id)
        except Exception as error:
            return error_reply(error, payload.request_id)
