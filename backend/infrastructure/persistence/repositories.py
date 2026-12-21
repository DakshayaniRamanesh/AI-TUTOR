import json
import uuid
from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, text
from backend.infrastructure.persistence.database import SessionLocal, User
from backend.infrastructure.persistence.learning import (
    LearningSession, ProblemAttempt, ReasoningStep, CanvasAnchorRecord, ValidationEvent,
    LearnerObservation, SessionStatus, AttemptStatus
)

class ReasoningStepDTO(BaseModel):
    id: str
    attempt_id: str
    sequence_number: int
    recognized_text: str
    recognized_latex: Optional[str] = None
    validation_verdict: Optional[str] = None
    content_type: Optional[str] = None
    group_id: Optional[str] = None
    group_revision: Optional[int] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

class LearnerObservationDTO(BaseModel):
    id: str
    user_id: str
    subject_id: Optional[str] = None
    observation_type: str
    description: str
    supporting_attempt_ids: List[str] = []
    supporting_step_ids: List[str] = []
    occurrence_count: int = 1
    status: str = "ACTIVE"
    confidence: float = 1.0
    first_seen: Optional[datetime] = None
    last_seen: Optional[datetime] = None

def reasoning_steps_for_attempt(session, attempt_id):
    return session.query(ReasoningStep).filter(ReasoningStep.attempt_id == attempt_id)


class MemoryRepository:
    def __init__(self, session_factory=None):
        self.Session = session_factory or SessionLocal

    def get_or_create_active_session(
        self, 
        notebook_id: Optional[str] = None, 
        user_id: Optional[str] = None,
        subject_id: Optional[str] = None
    ) -> str:
        with self.Session() as db:
            query = db.query(LearningSession).filter(
                LearningSession.notebook_id == notebook_id,
                LearningSession.status == SessionStatus.ACTIVE
            )
            if subject_id:
                query = query.filter(LearningSession.subject_id == subject_id)
            session = query.first()
            if session:
                return session.id
            
            # Create new if none exists
            new_session = LearningSession(
                id=str(uuid.uuid4()),
                notebook_id=notebook_id,
                subject_id=subject_id,
                user_id=user_id,
                status=SessionStatus.ACTIVE
            )
            db.add(new_session)
            db.commit()
            return new_session.id

    def start_learning_session(
        self, 
        notebook_id: Optional[str] = None, 
        user_id: Optional[str] = None,
        subject_id: Optional[str] = None
    ) -> str:
        with self.Session() as db:
            session = LearningSession(
                id=str(uuid.uuid4()),
                notebook_id=notebook_id,
                subject_id=subject_id,
                user_id=user_id,
                status=SessionStatus.ACTIVE
            )
            db.add(session)
            db.commit()
            return session.id

    def bind_session_context(
        self,
        session_id: str,
        notebook_id: Optional[str],
        subject_id: Optional[str] = None,
        user_id: Optional[str] = None,
    ) -> None:
        """Attach an existing scratch session to the notebook created on save."""
        with self.Session() as db:
            session = db.query(LearningSession).filter(LearningSession.id == session_id).first()
            if not session:
                raise ValueError(f"Learning session not found: {session_id}")
            session.notebook_id = notebook_id
            session.subject_id = subject_id
            if user_id:
                session.user_id = user_id
            db.commit()

    def get_or_create_active_attempt(self, session_id: str, problem_text: Optional[str] = None,
                                     *, tutor_recovery: bool = False) -> str:
        with self.Session() as db:
            active = db.query(ProblemAttempt).filter(
                ProblemAttempt.learning_session_id == session_id,
                ProblemAttempt.status == AttemptStatus.IN_PROGRESS
            )
            if tutor_recovery:
                from .api_receipts import RECOVERY_SOURCE
                continued = active.filter_by(source_type=RECOVERY_SOURCE).order_by(
                    ProblemAttempt.started_at.desc(), ProblemAttempt.id.desc()).first()
                if continued is not None:
                    return continued.id
            attempt = active.first()
            if attempt:
                return attempt.id
                
            new_attempt = ProblemAttempt(
                id=str(uuid.uuid4()),
                learning_session_id=session_id,
                problem_text=problem_text,
                status=AttemptStatus.IN_PROGRESS
            )
            db.add(new_attempt)
            db.commit()
            return new_attempt.id

    def start_problem_attempt(self, session_id: str, problem_text: Optional[str] = None) -> str:
        with self.Session() as db:
            attempt = ProblemAttempt(
                id=str(uuid.uuid4()),
                learning_session_id=session_id,
                problem_text=problem_text,
                status=AttemptStatus.IN_PROGRESS
            )
            db.add(attempt)
            db.commit()
            return attempt.id

    @staticmethod
    def request_step_id(attempt_id: str, request_id: str) -> str:
        return str(uuid.uuid5(uuid.NAMESPACE_URL, json.dumps([attempt_id, request_id])))

    @staticmethod
    def _lock_attempt(db, attempt_id):
        if db.get_bind().dialect.name == "sqlite":
            db.execute(text("BEGIN IMMEDIATE"))
        attempt = db.query(ProblemAttempt).filter(ProblemAttempt.id == attempt_id).with_for_update().first()
        if attempt is None:
            raise ValueError("Unknown reasoning attempt")

    def get_step_for_request(self, attempt_id, request_id):
        with self.Session() as db:
            step = db.get(ReasoningStep, self.request_step_id(attempt_id, request_id))
            return ReasoningStepDTO.model_validate(step) if step else None

    def append_reasoning_step(
        self, attempt_id: str, recognized_text: str,
        recognized_latex: Optional[str] = None, content_type: Optional[str] = None,
        anchors: Optional[List[Dict[str, Any]]] = None, group_id: Optional[str] = None,
        group_revision: Optional[int] = None, previous_step_id: Optional[str] = None,
        replaces_step_id: Optional[str] = None, request_id: Optional[str] = None
    ) -> str:
        with self.Session() as db:
            self._lock_attempt(db, attempt_id)
            step_id = self.request_step_id(attempt_id, request_id) if request_id else str(uuid.uuid4())
            existing = db.get(ReasoningStep, step_id) if request_id else None
            group_steps = []
            if group_id is not None:
                group_steps = db.query(ReasoningStep).filter_by(attempt_id=attempt_id, group_id=group_id).order_by(ReasoningStep.sequence_number).all()
                if existing is None:
                    existing = next((s for s in group_steps if s.group_revision == group_revision), None)
            if existing:
                if (existing.recognized_text, existing.recognized_latex, existing.content_type,
                    existing.group_id, existing.group_revision) != (recognized_text, recognized_latex,
                    content_type, group_id, group_revision):
                    raise ValueError("Reasoning identity reused with different content")
                if request_id and existing.previous_step_id != previous_step_id:
                    raise ValueError("Request identity reused with different ancestry")
                if replaces_step_id is not None and existing.replaces_step_id != replaces_step_id:
                    raise ValueError("Request identity reused with different replacement")
                stored = db.query(CanvasAnchorRecord).filter_by(reasoning_step_id=existing.id).all()
                stored_anchors = [dict(board_id=a.board_id, board_revision=a.board_revision,
                    item_ids=json.loads(a.item_ids), bbox_snapshot=json.loads(a.bbox_snapshot) if a.bbox_snapshot else None,
                    coordinate_space=a.coordinate_space) for a in stored]
                input_anchors = [dict(board_id=a.get('board_id', 'default'),
                    board_revision=str(a['board_revision']) if a.get('board_revision') is not None else None,
                    item_ids=a.get('item_ids', []), bbox_snapshot=a.get('bbox_snapshot') or None,
                    coordinate_space=a.get('coordinate_space', 'SCENE')) for a in anchors or []]
                normalize = lambda rows: sorted(json.dumps(row, sort_keys=True) for row in rows)
                if normalize(stored_anchors) != normalize(input_anchors):
                    raise ValueError("Reasoning identity reused with different anchors")
                return existing.id
            if group_steps and group_revision is not None:
                revisions = [s.group_revision for s in group_steps if s.group_revision is not None]
                if revisions and group_revision < max(revisions):
                    raise ValueError("Stale group revision requires review")
                # Preserve the previous revision instead of overwriting its history.
                if replaces_step_id is None:
                    replaces_step_id = group_steps[-1].id
            for parent in (previous_step_id, replaces_step_id):
                if parent:
                    row = db.get(ReasoningStep, parent)
                    if row is None or row.attempt_id != attempt_id:
                        raise ValueError("Reasoning ancestry must belong to the same attempt")
            maximum = db.query(func.max(ReasoningStep.sequence_number)).filter_by(attempt_id=attempt_id).scalar() or 0
            step = ReasoningStep(id=step_id, attempt_id=attempt_id, sequence_number=maximum + 1,
                recognized_text=recognized_text, recognized_latex=recognized_latex,
                content_type=content_type, group_id=group_id, group_revision=group_revision,
                previous_step_id=previous_step_id, replaces_step_id=replaces_step_id)
            db.add(step)
            for anchor_data in anchors or []:
                db.add(CanvasAnchorRecord(id=str(uuid.uuid4()), reasoning_step_id=step.id,
                    board_id=anchor_data.get("board_id", "default"),
                    board_revision=str(anchor_data["board_revision"]) if anchor_data.get("board_revision") is not None else None,
                    item_ids=json.dumps(anchor_data.get("item_ids", [])),
                    bbox_snapshot=json.dumps(anchor_data["bbox_snapshot"]) if anchor_data.get("bbox_snapshot") else None,
                    coordinate_space=anchor_data.get("coordinate_space", "SCENE")))
            db.commit()
            return step.id

    def update_step_validation(self, step_id: str, verdict: str, explanation: Optional[str] = None):
        with self.Session() as db:
            if db.get_bind().dialect.name == "sqlite":
                db.execute(text("BEGIN IMMEDIATE"))
            step = db.query(ReasoningStep).filter_by(id=step_id).with_for_update().first()
            if step:
                duplicate = db.query(ValidationEvent).filter_by(reasoning_step_id=step_id,
                    verdict=verdict, explanation=explanation).first()
                if duplicate and step.validation_verdict == verdict:
                    return
                step.validation_verdict = verdict
                db.add(ValidationEvent(id=str(uuid.uuid4()), reasoning_step_id=step_id,
                    validator_name="TriStateValidator", verdict=verdict, explanation=explanation))
                db.commit()

    def get_recent_steps(self, attempt_id: str, limit: int = 5, before_sequence=None) -> List[ReasoningStepDTO]:
        with self.Session() as db:
            query = reasoning_steps_for_attempt(db, attempt_id)
            if before_sequence is not None:
                query = query.filter(ReasoningStep.sequence_number < before_sequence)
            steps = query.order_by(ReasoningStep.sequence_number.desc()).limit(limit).all()
            return [ReasoningStepDTO.model_validate(s) for s in reversed(steps)]

    def get_last_step(self, attempt_id: str) -> Optional[ReasoningStepDTO]:
        with self.Session() as db:
            step = db.query(ReasoningStep).filter(
                ReasoningStep.attempt_id == attempt_id
            ).order_by(ReasoningStep.sequence_number.desc()).first()
            if step:
                return ReasoningStepDTO.model_validate(step)
            return None

    def get_last_valid_step(self, attempt_id: str) -> Optional[ReasoningStepDTO]:
        with self.Session() as db:
            step = db.query(ReasoningStep).filter(
                ReasoningStep.attempt_id == attempt_id,
                ReasoningStep.validation_verdict == "VALID"
            ).order_by(ReasoningStep.sequence_number.desc()).first()
            if step:
                return ReasoningStepDTO.model_validate(step)
            return None

    def get_user_id_for_session(self, session_id: str) -> Optional[str]:
        with self.Session() as db:
            session = db.query(LearningSession).filter(LearningSession.id == session_id).first()
            if session:
                return session.user_id
            return None

    def get_user_id_for_attempt(self, attempt_id: str) -> Optional[str]:
        with self.Session() as db:
            att = db.query(ProblemAttempt).filter(ProblemAttempt.id == attempt_id).first()
            if att and att.session:
                return att.session.user_id
            return None

    def record_learner_observation(
        self,
        user_id: Optional[str],
        observation_type: str,
        description: str,
        attempt_id: Optional[str] = None,
        step_id: Optional[str] = None,
        subject_id: Optional[str] = None
    ) -> Optional[str]:
        """
        Record an evidence-backed observation. If an active observation of the same
        type already exists for this user/subject, increment occurrence_count and attach evidence.
        """
        with self.Session() as db:
            if attempt_id and not user_id:
                att = db.query(ProblemAttempt).filter(ProblemAttempt.id == attempt_id).first()
                if att and att.session and att.session.user_id:
                    user_id = att.session.user_id

            if not user_id:
                # Resolve identities via active session/attempt rather than auto-creating default users
                print("[MemoryRepository] Warning: No user_id resolved. Cannot record learner observation.")
                return None

            # Ensure user exists for foreign key constraint
            user_row = db.query(User).filter(User.id == user_id).first()
            if not user_row:
                user_row = User(id=user_id, username=user_id)
                db.add(user_row)
                db.flush()

            query = db.query(LearnerObservation).filter(
                LearnerObservation.user_id == user_id,
                LearnerObservation.observation_type == observation_type,
                LearnerObservation.status == "ACTIVE"
            )
            if subject_id:
                query = query.filter(LearnerObservation.subject_id == subject_id)
            existing = query.first()

            if existing:
                try: attempts = json.loads(existing.supporting_attempt_ids_json or "[]")
                except: attempts = []
                try: steps = json.loads(existing.supporting_step_ids_json or "[]")
                except: steps = []

                if attempt_id and attempt_id not in attempts:
                    attempts.append(attempt_id)
                if step_id and step_id not in steps:
                    steps.append(step_id)

                existing.supporting_attempt_ids_json = json.dumps(attempts)
                existing.supporting_step_ids_json = json.dumps(steps)
                existing.occurrence_count += 1
                existing.last_seen = datetime.utcnow()
                db.commit()
                return existing.id
            else:
                attempts = [attempt_id] if attempt_id else []
                steps = [step_id] if step_id else []
                obs = LearnerObservation(
                    id=str(uuid.uuid4()),
                    user_id=user_id,
                    subject_id=subject_id,
                    observation_type=observation_type,
                    description=description,
                    supporting_attempt_ids_json=json.dumps(attempts),
                    supporting_step_ids_json=json.dumps(steps),
                    occurrence_count=1,
                    status="ACTIVE",
                    confidence=1.0,
                    first_seen=datetime.utcnow(),
                    last_seen=datetime.utcnow()
                )
                db.add(obs)
                db.commit()
                return obs.id

    def get_learner_observations(
        self,
        user_id: str,
        subject_id: Optional[str] = None,
        status: str = "ACTIVE"
    ) -> List[LearnerObservationDTO]:
        with self.Session() as db:
            query = db.query(LearnerObservation).filter(
                LearnerObservation.user_id == user_id,
                LearnerObservation.status == status
            )
            if subject_id:
                query = query.filter(LearnerObservation.subject_id == subject_id)
            results = query.all()

            dtos = []
            for r in results:
                try: attempts = json.loads(r.supporting_attempt_ids_json or "[]")
                except: attempts = []
                try: steps = json.loads(r.supporting_step_ids_json or "[]")
                except: steps = []

                dtos.append(LearnerObservationDTO(
                    id=r.id,
                    user_id=r.user_id,
                    subject_id=r.subject_id,
                    observation_type=r.observation_type,
                    description=r.description,
                    supporting_attempt_ids=attempts,
                    supporting_step_ids=steps,
                    occurrence_count=r.occurrence_count,
                    status=r.status,
                    confidence=r.confidence,
                    first_seen=r.first_seen,
                    last_seen=r.last_seen
                ))
            return dtos
