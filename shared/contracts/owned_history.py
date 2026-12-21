"""Read-only portable learning-history payloads."""
from datetime import datetime
from typing import Generic, TypeVar

from pydantic import BaseModel

T = TypeVar('T')


class HistoryPage(BaseModel, Generic[T]):
    items: list[T]
    next_after: str | None = None


class LearningSessionView(BaseModel):
    id: str
    notebook_id: str
    subject_id: str | None
    status: str | None
    started_at: datetime | None
    ended_at: datetime | None


class ProblemAttemptView(BaseModel):
    id: str
    session_id: str
    status: str | None
    problem_text: str | None
    problem_latex: str | None
    started_at: datetime | None
    completed_at: datetime | None
    abandoned_outcome_uncertain: bool


class ReasoningStepView(BaseModel):
    id: str
    attempt_id: str
    sequence_number: int
    recognized_text: str
    recognized_latex: str | None
    normalized_expression: str | None
    content_type: str | None
    validation_verdict: str | None
    group_id: str | None
    group_revision: int | None
    previous_step_id: str | None
    replaces_step_id: str | None
    created_at: datetime | None


class SequenceCursor(BaseModel):
    sequence: int
    id: str


class ReasoningPage(BaseModel):
    items: list[ReasoningStepView]
    next_after: SequenceCursor | None = None


class AnchorView(BaseModel):
    id: str
    board_id: str
    board_revision: str | None
    item_ids: list[str]
    bbox_snapshot: dict | None
    coordinate_space: str


class ValidationEventView(BaseModel):
    id: str
    validator_name: str
    verdict: str
    explanation: str | None
    rule_used: str | None
    created_at: datetime | None


class CitationIdentity(BaseModel):
    material_id: str | None
    chunk_id: str | None
    page_number: int | None


class TutorReceiptView(BaseModel):
    request_id: str
    step_id: str | None
    status: str
    abandonment: str | None
    citations: list[CitationIdentity]
