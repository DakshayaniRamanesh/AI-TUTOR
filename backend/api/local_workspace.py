"""Separate opt-in workspace composition. Never seeds, migrates or starts providers."""
import os
from pathlib import Path


def create_local_workspace_app():
    value = os.environ.get('KESTREL_DATA_ROOT', '')
    actor = os.environ.get('KESTREL_API_ACTOR_ID', '').strip()
    configured_root = Path(value).expanduser()
    if not value or not actor or not configured_root.is_absolute():
        raise RuntimeError('Configure an absolute local data root and an existing actor.')
    root = configured_root.resolve()
    from sqlalchemy import inspect
    from sqlalchemy.engine import make_url
    url = make_url(os.environ.get('KESTREL_DATABASE_URL') or f'sqlite:///{(root / "kestrel.db").as_posix()}')
    if url.get_backend_name() != 'sqlite' or not url.database or url.database == ':memory:':
        raise RuntimeError('The local workspace requires an existing SQLite file.')
    path = Path(url.database).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise RuntimeError('The workspace database must exist inside the explicit data root.')
    from backend.infrastructure.persistence.database import get_engine, get_session_factory
    engine = get_engine()
    if engine.url.get_backend_name() != 'sqlite' or Path(engine.url.database).resolve() != path:
        raise RuntimeError('Start a fresh process with the requested workspace database configuration.')
    schema = inspect(engine)
    if not schema.has_table('workspace_requests') or 'archived_at' not in {
            column['name'] for column in schema.get_columns('subjects')}:
        raise RuntimeError('The workspace schema is not ready; migrate a disposable database explicitly.')
    from backend.application.owned_workspace import OwnedWorkspace
    from backend.api.v1 import create_app
    return create_app(workspace_service=OwnedWorkspace(get_session_factory(), actor, root=root))
