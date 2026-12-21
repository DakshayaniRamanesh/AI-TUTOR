"""Owned, offline-only tutor operations for a trusted single-process local API.

Actor binding is a development context, not remote authentication. No state is
created on behalf of an unknown user/notebook/session/attempt.
"""
import threading
from types import SimpleNamespace

from backend.application.context.context_builder import ContextBuilder
from backend.application.knowledge.graph_query_service import GraphQueryService
from backend.application.tutoring.orchestrator import TutorOrchestrator
from backend.infrastructure.persistence.database import User, Subject, Notebook
from backend.infrastructure.persistence.learning import LearningSession, ProblemAttempt, SessionStatus, AttemptStatus
from backend.infrastructure.persistence.repositories import MemoryRepository
from backend.infrastructure.retrieval.subject_search_service import SubjectSearchService
from backend.infrastructure.persistence.api_receipts import ApiStateRepository, ApiStateConflict, ApiRequestUnresolved
from shared.contracts.tutoring import TutorResponse


class TutorScopeError(Exception):
    pass


class TutorRevisionError(Exception):
    pass


class TutorInputError(Exception):
    pass


class TutorProviderError(Exception):
    def __init__(self, code='PROVIDER_FAILED'):
        self.code = code


class TutorRequestStateError(Exception):
    def __init__(self, code):
        self.code = code


class _ObservedProvider:
    def __init__(self, provider):
        self.provider = provider
        self.error = None

    def generate_content(self, *args, **kwargs):
        try:
            value = self.provider.generate_content(*args, **kwargs)
            if not isinstance(value, str) or not value.strip():
                raise ValueError('Provider returned no usable text')
            return value
        except Exception as error:
            self.error = error
            raise


class LocalTutorService:
    supported_modes = frozenset({'CHECK_STEP', 'AUTO_CHECK', 'HINT', 'EXPLAIN', 'ASK'})

    def __init__(self, session_factory, actor_user_id, db_path, provider=None, require_snapshot=True):
        if not actor_user_id or not actor_user_id.strip():
            raise ValueError('A local actor must be configured')
        self.Session = session_factory
        self.actor = actor_user_id.strip()
        self.repo = MemoryRepository(session_factory)
        self.state = ApiStateRepository(session_factory)
        self.require_snapshot = require_snapshot
        self.provider = _ObservedProvider(provider) if provider is not None else None
        # Never construct a live vector client or provider for this composition.
        lexical_only = SimpleNamespace(embeddings=SimpleNamespace(_available=False),
            degraded_reason='Vector retrieval disabled in the local tutor API')
        context = ContextBuilder(self.repo,
            search_service=SubjectSearchService(vector_store=lexical_only, db_path=str(db_path)),
            graph_service=GraphQueryService(session_factory))
        self.orchestrator = TutorOrchestrator(self.repo, context, provider=self.provider)
        # Keep context selection and writes ordered in this one local service.
        # This does not coordinate separate API processes.
        self._requests = threading.RLock()

    def _authorize(self, request):
        if request.user_id != self.actor:
            raise TutorScopeError()
        with self.Session() as db:
            user = db.get(User, self.actor)
            notebook = db.get(Notebook, request.notebook_id)
            session = db.get(LearningSession, request.session_id)
            attempt = db.get(ProblemAttempt, request.attempt_id)
            if (user is None or notebook is None or session is None or attempt is None
                    or session.user_id != self.actor
                    or session.notebook_id != notebook.id
                    or attempt.learning_session_id != session.id
                    or request.subject_id != notebook.subject_id
                    or session.subject_id != notebook.subject_id):
                raise TutorScopeError()
            if notebook.subject_id:
                subject = db.get(Subject, notebook.subject_id)
                if subject is None or subject.user_id != self.actor:
                    raise TutorScopeError()
            if session.status != SessionStatus.ACTIVE or attempt.status != AttemptStatus.IN_PROGRESS:
                raise TutorRevisionError()

    def current_snapshot(self, request):
        with self._requests:
            self._authorize(request)
            return self.state.current_snapshot(request.user_id, request.notebook_id)

    def publish_snapshot(self, request, expected_snapshot_id):
        with self._requests:
            self._authorize(request)
            self._validate_descriptor(request)
            try:
                return self.state.publish(request, expected_snapshot_id)
            except ApiStateConflict:
                raise TutorRevisionError() from None

    @staticmethod
    def _validate_descriptor(request):
        if request.canvas_revision is None or request.canvas_revision < 0:
            raise TutorInputError()
        if (request.semantic_block_id is None) != (request.group_revision is None):
            raise TutorInputError()
        if request.group_revision is not None and request.group_revision < 0:
            raise TutorInputError()
        if request.canvas_context:
            context = request.canvas_context
            if (context.board_id != request.notebook_id
                    or context.canvas_revision != request.canvas_revision
                    or (request.semantic_block_id and context.active_block_id != request.semantic_block_id)):
                raise TutorRevisionError()

    def process_request(self, request):
        if request.tutor_mode not in self.supported_modes:
            raise TutorInputError()
        if not all((request.user_id, request.notebook_id, request.session_id, request.attempt_id)):
            raise TutorInputError()
        self._validate_descriptor(request)
        with self._requests:
            self._authorize(request)
            try:
                cached = self.state.begin_request(request, self.require_snapshot)
            except ApiStateConflict:
                raise TutorRevisionError() from None
            except ApiRequestUnresolved as error:
                raise TutorRequestStateError(error.code) from None
            if cached is not None:
                return TutorResponse.model_validate_json(cached)
            try:
                if request.tutor_mode in {'EXPLAIN', 'ASK'} and self.provider is None:
                    raise TutorProviderError('PROVIDER_NOT_CONFIGURED')
                if self.provider:
                    self.provider.error = None
                if request.semantic_block_id:
                    from backend.infrastructure.persistence.learning import ReasoningStep
                    with self.Session() as db:
                        revisions = [r[0] for r in db.query(ReasoningStep.group_revision).filter_by(
                            attempt_id=request.attempt_id, group_id=request.semantic_block_id).all()
                            if r[0] is not None]
                    replay = self.repo.get_step_for_request(request.attempt_id, request.request_id)
                    if revisions and request.group_revision < max(revisions) and replay is None:
                        raise TutorRevisionError()
                response = self.orchestrator.process_request(request)
                if self.provider and self.provider.error is not None:
                    raise TutorProviderError()
                self.state.finish_request(request, response=response)
                return response
            except Exception as error:
                is_conflict = isinstance(error, TutorRevisionError) or (
                    isinstance(error, ValueError) and str(error).startswith((
                        'Request identity reused', 'Reasoning identity reused',
                        'Stale group revision', 'Reasoning ancestry', 'Unknown reasoning attempt')))
                code = error.code if isinstance(error, TutorProviderError) else (
                    'CONTEXT_CONFLICT' if is_conflict else 'TUTOR_INTERNAL_ERROR')
                self.state.finish_request(request, error_code=code)
                if is_conflict:
                    raise TutorRevisionError() from None
                raise
