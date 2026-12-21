"""Read-only owner-checked access to persisted learning history."""
import json
from sqlalchemy import and_, or_, select

from backend.infrastructure.persistence.api_state import ApiRequestReceipt
from backend.infrastructure.persistence.database import Material, Notebook, SubjectChunk
from backend.infrastructure.persistence.learning import (
    CanvasAnchorRecord, LearningSession, ProblemAttempt, ReasoningStep, ValidationEvent,
)
from backend.infrastructure.persistence.repositories import MemoryRepository, reasoning_steps_for_attempt
from shared.contracts.owned_history import (
    AnchorView, CitationIdentity, HistoryPage, LearningSessionView, ProblemAttemptView,
    ReasoningPage, ReasoningStepView, SequenceCursor, TutorReceiptView, ValidationEventView,
)
from shared.contracts.tutoring import TutorResponse
from .owned_workspace import WorkspaceError


def unavailable():
    return WorkspaceError(404,'HISTORY_NOT_FOUND','Learning history not found.')


class OwnedHistory:
    def __init__(self, workspace):
        self.workspace = workspace

    def _notebook(self, db, notebook_id):
        self.workspace._authorize_actor(db)
        notebook = db.get(Notebook, notebook_id)
        if notebook is None:
            raise unavailable()
        if notebook.subject_id is not None:
            try:
                self.workspace._subject(db, notebook.subject_id)
            except WorkspaceError:
                raise unavailable() from None
        elif db.scalar(self._session_query(notebook).with_only_columns(LearningSession.id).limit(1)) is None:
            raise unavailable()
        return notebook

    def _session_query(self, notebook):
        return select(LearningSession).where(LearningSession.notebook_id == notebook.id,
            LearningSession.subject_id == notebook.subject_id, LearningSession.user_id == self.workspace.actor)

    def _session(self, db, notebook_id, session_id):
        notebook = self._notebook(db, notebook_id)
        session = db.scalar(self._session_query(notebook).where(LearningSession.id == session_id))
        if session is None:
            raise unavailable()
        return session

    def _attempt(self, db, notebook_id, session_id, attempt_id):
        session = self._session(db, notebook_id, session_id)
        attempt = db.scalar(select(ProblemAttempt).where(
            ProblemAttempt.id == attempt_id, ProblemAttempt.learning_session_id == session.id))
        if attempt is None:
            raise unavailable()
        return attempt

    def _step(self, db, notebook_id, session_id, attempt_id, step_id):
        attempt = self._attempt(db, notebook_id, session_id, attempt_id)
        step = reasoning_steps_for_attempt(db, attempt.id).filter(ReasoningStep.id == step_id).first()
        if step is None:
            raise unavailable()
        return step

    @staticmethod
    def _page(db, query, key, after, limit):
        if after is not None:
            query = query.where(key > after)
        items = list(db.scalars(query.order_by(key).limit(limit + 1)))
        return items[:limit], getattr(items[limit - 1], key.key) if len(items) > limit else None

    def sessions(self, notebook_id, after, limit):
        with self.workspace.Session() as db:
            notebook = self._notebook(db, notebook_id)
            rows, cursor = self._page(db, self._session_query(notebook), LearningSession.id, after, limit)
            return HistoryPage[LearningSessionView](items=[
                LearningSessionView(id=r.id,notebook_id=notebook.id,subject_id=r.subject_id,
                                    status=r.status,started_at=r.started_at,ended_at=r.ended_at)
                for r in rows],next_after=cursor)

    def attempts(self, notebook_id, session_id, after, limit):
        with self.workspace.Session() as db:
            self._session(db, notebook_id, session_id)
            rows,cursor = self._page(db,select(ProblemAttempt).where(ProblemAttempt.learning_session_id==session_id),
                                     ProblemAttempt.id,after,limit)
            uncertain = set(db.scalars(select(ApiRequestReceipt.attempt_id).where(
                ApiRequestReceipt.actor_id==self.workspace.actor, ApiRequestReceipt.notebook_id==notebook_id,
                ApiRequestReceipt.attempt_id.in_([r.id for r in rows]),
                ApiRequestReceipt.abandonment=='OUTCOME_UNCERTAIN')))
            return HistoryPage[ProblemAttemptView](items=[ProblemAttemptView(id=r.id, session_id=session_id,
                status=r.status,problem_text=r.problem_text,problem_latex=r.problem_latex,started_at=r.started_at,
                completed_at=r.completed_at,abandoned_outcome_uncertain=r.id in uncertain) for r in rows],
                next_after=cursor)

    def steps(self, notebook_id, session_id, attempt_id, after_sequence, after_id, limit):
        with self.workspace.Session() as db:
            self._attempt(db,notebook_id,session_id,attempt_id)
            query = reasoning_steps_for_attempt(db,attempt_id)
            if (after_sequence is None) != (after_id is None):
                raise WorkspaceError(422,'CURSOR_INCOMPLETE','Supply both members of the step cursor.')
            if after_sequence is not None:
                query = query.filter(or_(ReasoningStep.sequence_number>after_sequence,
                    and_(ReasoningStep.sequence_number==after_sequence,ReasoningStep.id>after_id)))
            rows = query.order_by(ReasoningStep.sequence_number,ReasoningStep.id).limit(limit+1).all()
            cursor = SequenceCursor(sequence=rows[limit-1].sequence_number,id=rows[limit-1].id) if len(rows)>limit else None
            rows = rows[:limit]
            links = {key for row in rows for key in (row.previous_step_id,row.replaces_step_id) if key}
            owned_links = {row.id for row in reasoning_steps_for_attempt(db,attempt_id)
                           .filter(ReasoningStep.id.in_(links)).all()} if links else set()
            return ReasoningPage(next_after=cursor,items=[ReasoningStepView(id=r.id,attempt_id=attempt_id,
                sequence_number=r.sequence_number,recognized_text=r.recognized_text,recognized_latex=r.recognized_latex,
                normalized_expression=r.normalized_expression,content_type=r.content_type,
                validation_verdict=r.validation_verdict,group_id=r.group_id,group_revision=r.group_revision,
                previous_step_id=r.previous_step_id if r.previous_step_id in owned_links else None,
                replaces_step_id=r.replaces_step_id if r.replaces_step_id in owned_links else None,
                created_at=r.created_at) for r in rows])

    def anchors(self, notebook_id,session_id,attempt_id,step_id,after,limit):
        with self.workspace.Session() as db:
            self._step(db,notebook_id,session_id,attempt_id,step_id)
            rows,cursor=self._page(db,select(CanvasAnchorRecord).where(CanvasAnchorRecord.reasoning_step_id==step_id,
                CanvasAnchorRecord.board_id==notebook_id),CanvasAnchorRecord.id,after,limit)
            return HistoryPage[AnchorView](items=[AnchorView(id=r.id,board_id=r.board_id,
                board_revision=r.board_revision,item_ids=json.loads(r.item_ids),
                bbox_snapshot=json.loads(r.bbox_snapshot) if r.bbox_snapshot else None,
                coordinate_space=r.coordinate_space) for r in rows],next_after=cursor)

    def validations(self,notebook_id,session_id,attempt_id,step_id,after,limit):
        with self.workspace.Session() as db:
            self._step(db,notebook_id,session_id,attempt_id,step_id)
            rows,cursor=self._page(db,select(ValidationEvent).where(ValidationEvent.reasoning_step_id==step_id),
                                  ValidationEvent.id,after,limit)
            return HistoryPage[ValidationEventView](items=[ValidationEventView(id=r.id,
                validator_name=r.validator_name,verdict=r.verdict,rule_used=r.rule_used,created_at=r.created_at,
                explanation=None if (r.explanation or '').startswith('Validation failed:') else r.explanation)
                for r in rows],next_after=cursor)

    def receipts(self,notebook_id,session_id,attempt_id,after,limit):
        with self.workspace.Session() as db:
            self._attempt(db,notebook_id,session_id,attempt_id)
            subject_id = self._notebook(db,notebook_id).subject_id
            query=select(ApiRequestReceipt).where(ApiRequestReceipt.actor_id==self.workspace.actor,
                ApiRequestReceipt.notebook_id==notebook_id,ApiRequestReceipt.attempt_id==attempt_id)
            rows,cursor=self._page(db,query,ApiRequestReceipt.request_id,after,limit)
            expected={r.request_id:MemoryRepository.request_step_id(attempt_id,r.request_id) for r in rows}
            actual={row.id for row in reasoning_steps_for_attempt(db,attempt_id)
                    .filter(ReasoningStep.id.in_(expected.values())).all()} if expected else set()
            items=[]
            for r in rows:
                citations=[]
                if r.status=='SUCCEEDED' and r.response_json:
                    response=TutorResponse.model_validate_json(r.response_json)
                    if (response.notebook_id,response.session_id,response.attempt_id,response.request_id)==(
                            notebook_id,session_id,attempt_id,r.request_id):
                        for c in response.citations[:50]:
                            material = db.get(Material, c.material_id) if c.material_id else None
                            if material is None or material.subject_id != subject_id:
                                continue
                            chunk = db.get(SubjectChunk, c.chunk_id) if c.chunk_id else None
                            if c.chunk_id and (chunk is None or chunk.material_id != material.id
                                               or chunk.subject_id != material.subject_id):
                                continue
                            citations.append(CitationIdentity(material_id=material.id, chunk_id=c.chunk_id,
                                page_number=chunk.page_number if chunk is not None else c.page_number))
                items.append(TutorReceiptView(request_id=r.request_id,status=r.status,abandonment=r.abandonment,
                    step_id=expected[r.request_id] if expected[r.request_id] in actual else None,citations=citations))
            return HistoryPage[TutorReceiptView](items=items,next_after=cursor)
