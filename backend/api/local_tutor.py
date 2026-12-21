"""Explicit opt-in composition. No migrations, seed data or live AI calls."""
import os
from pathlib import Path


def create_local_tutor_app():
    root_value = os.environ.get('KESTREL_DATA_ROOT')
    actor = os.environ.get('KESTREL_API_ACTOR_ID')
    if not root_value or not actor or not actor.strip():
        raise RuntimeError('Configure an explicit data root and local actor before starting the tutor API.')
    from backend.infrastructure.persistence.paths import get_data_root
    root = get_data_root()
    if not root.is_dir():
        raise RuntimeError('The configured local tutor data root must already exist.')
    url = os.environ.get('KESTREL_DATABASE_URL')
    if url:
        from sqlalchemy.engine import make_url
        parsed = make_url(url)
        if parsed.get_backend_name() != 'sqlite' or not parsed.database or parsed.database == ':memory:':
            raise RuntimeError('The local tutor composition requires an existing SQLite file.')
        path = Path(parsed.database).resolve()
    else:
        path = root / 'kestrel.db'
    if not path.is_relative_to(root) or not path.is_file():
        raise RuntimeError('The tutor database must already exist inside the explicit data root.')
    from backend.infrastructure.persistence.database import get_engine, get_session_factory
    if Path(get_engine().url.database).resolve() != path:
        raise RuntimeError('Persistence was imported before the requested configuration; start a fresh process.')
    from backend.application.tutoring.local_api_service import LocalTutorService
    from sqlalchemy import inspect
    required = {'api_board_snapshots', 'api_board_heads', 'api_request_receipts'}
    schema = inspect(get_engine())
    if not required.issubset(schema.get_table_names()) or not {'abandonment', 'intent_key'}.issubset(
            column['name'] for column in schema.get_columns('api_request_receipts')):
        raise RuntimeError('The local tutor schema is not ready; migrate a disposable database explicitly before starting.')
    from backend.api.v1 import create_app
    return create_app(tutor_service=LocalTutorService(get_session_factory(), actor, path))
