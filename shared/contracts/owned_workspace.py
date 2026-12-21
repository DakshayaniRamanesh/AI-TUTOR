"""Portable DTOs for the opt-in actor-owned workspace API."""
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

WorkspaceId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
SubjectName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=250)]


class SubjectMutation(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    request_id: WorkspaceId


class CreateSubject(SubjectMutation):
    name: SubjectName


class SubjectSummary(BaseModel):
    id: WorkspaceId
    name: str
    created_at: datetime | None
    last_updated: datetime | None
    notebook_count: int
    material_count: int
    video_count: int
    ready_count: int
    partial_count: int
    processing_count: int
    failed_count: int


class SubjectPage(BaseModel):
    items: list[SubjectSummary]
    next_after: str | None = None
