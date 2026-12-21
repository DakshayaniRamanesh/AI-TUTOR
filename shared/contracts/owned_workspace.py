"""Portable DTOs for the opt-in actor-owned workspace API."""
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

WorkspaceId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
SubjectName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=250)]


class SubjectMutation(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    request_id: WorkspaceId


class RestoreSubject(SubjectMutation):
    deletion_request_id: WorkspaceId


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


class ResourceSummary(BaseModel):
    id: WorkspaceId
    subject_id: WorkspaceId
    filename: str
    resource_type: str | None
    mime_type: str | None
    file_size: int | None
    created_at: datetime | None
    ingestion_status: str | None
    chunk_count: int | None


class ResourcePage(BaseModel):
    items: list[ResourceSummary]
    next_after: str | None = None


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=600)]
    material_id: WorkspaceId | None = None
    limit: int = Field(default=10, ge=1, le=25)
    mode: Literal['lexical','hybrid','vector'] = 'lexical'


class SearchHit(BaseModel):
    chunk_id: WorkspaceId
    subject_id: WorkspaceId
    material_id: WorkspaceId
    title: str | None
    snippet: str
    page_number: int | None
    chapter: str | None
    section: str | None
    source: Literal['lexical','exact_title']
    score: float


class SearchResults(BaseModel):
    requested_mode: Literal['lexical','hybrid','vector']
    mode: Literal['lexical']
    vector_available: Literal[False]
    items: list[SearchHit]


class LayoutMutation(SubjectMutation):
    x: float = Field(ge=-1000000, le=1000000, allow_inf_nan=False)
    y: float = Field(ge=-1000000, le=1000000, allow_inf_nan=False)
