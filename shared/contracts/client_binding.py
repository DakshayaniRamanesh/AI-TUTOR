"""Trusted-local native notebook binding; no actor identity is accepted from clients."""
from pydantic import BaseModel, ConfigDict
from shared.contracts.owned_workspace import WorkspaceId, SubjectName


class ClientNotebookBinding(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    request_id: WorkspaceId
    client_instance_id: WorkspaceId
    client_notebook_id: WorkspaceId
    title: SubjectName
    subject_id: WorkspaceId | None = None


class BoundLearningContext(BaseModel):
    user_id: str
    notebook_id: str
    session_id: str
    attempt_id: str
    subject_id: str | None

