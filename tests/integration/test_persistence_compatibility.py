"""One engine/model registry through canonical and desktop compatibility paths."""
import os
from pathlib import Path
import subprocess
import sys

import pytest


@pytest.mark.parametrize("legacy_first", [False, True])
def test_import_order_shares_registry_and_session_factory(tmp_path, legacy_first):
    code = '''
import importlib, pathlib
names = ['backend.infrastructure.persistence.database',
         'backend.infrastructure.persistence.learning',
         'app.storage.database', 'app.storage.models.learning']
if LEGACY_FIRST:
    names = names[2:] + names[:2]
modules = {name: importlib.import_module(name) for name in names}
canonical = modules['backend.infrastructure.persistence.database']
legacy = modules['app.storage.database']
learning = modules['backend.infrastructure.persistence.learning']
assert legacy is canonical
assert modules['app.storage.models.learning'] is learning
assert legacy.Base is canonical.Base is learning.Base
assert legacy.engine is canonical.get_engine()
assert legacy.SessionLocal is canonical.get_session_factory()
assert legacy.get_db_path() == EXPECTED_PATH
assert not pathlib.Path(EXPECTED_PATH).exists(), 'Import connected or created the SQLite file'
for model in ['User','Subject','Notebook','Material','SubjectChunk','Video',
              'ConceptNode','ConceptEdge','GraphEvidence','GraphLayoutState','GraphLayout']:
    assert getattr(legacy,model) is getattr(canonical,model)
for model in ['LearningSession','ProblemAttempt','ReasoningStep','CanvasAnchorRecord',
              'ValidationEvent','ConceptMemory','LearnerObservation']:
    cls = getattr(learning,model)
    assert cls.metadata is canonical.Base.metadata
registry = list(canonical.Base.registry.mappers)
assert len(registry) == len(canonical.Base.metadata.tables)
assert len({mapper.local_table.name for mapper in registry}) == len(registry)
repo_names = ['backend.infrastructure.persistence.repositories', 'app.services.memory.repositories']
if LEGACY_FIRST:
    repo_names.reverse()
first, second = [importlib.import_module(name) for name in repo_names]
assert first is second
assert first.MemoryRepository is second.MemoryRepository
assert first.ReasoningStepDTO is second.ReasoningStepDTO
assert first.LearnerObservationDTO is second.LearnerObservationDTO
assert first.SessionLocal is canonical.SessionLocal
assert first.MemoryRepository().Session is canonical.SessionLocal
assert first.MemoryRepository(session_factory='injected-test-sentinel').Session == 'injected-test-sentinel'
'''
    env = os.environ.copy()
    path = tmp_path / "not-created-on-import.db"
    env["KESTREL_DATABASE_URL"] = "sqlite:///" + path.as_posix()
    result = subprocess.run([sys.executable, "-B", "-c",
        f"LEGACY_FIRST={legacy_first!r}\nEXPECTED_PATH={path.as_posix()!r}\n" + code],
        env=env, text=True, capture_output=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr


def test_default_database_location_preserved(tmp_path):
    # No connection is made; reading the default path does not open user data.
    env = os.environ.copy()
    env.pop("KESTREL_DATABASE_URL", None)
    env.pop("KESTREL_DATA_ROOT", None)
    expected = str(Path.cwd() / "storage_data" / "kestrel.db")
    code = ("from backend.infrastructure.persistence.database import DB_PATH, get_db_path\n"
            f"assert DB_PATH == get_db_path() == {expected!r}\n")
    result = subprocess.run([sys.executable, "-B", "-c", code], env=env,
        capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr


def test_backend_models_and_migrations_without_desktop_or_providers(tmp_path):
    path = tmp_path / "backend-only.db"
    code = '''
import importlib.abc, sys
class DenyDesktopProviders(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'app', 'PyQt6', 'google', 'groq', 'manim', 'qdrant_client'}:
            raise ImportError('Forbidden dependency: ' + fullname)
sys.meta_path.insert(0, DenyDesktopProviders())
from backend.infrastructure.persistence.database import Base
import backend.infrastructure.persistence.learning
from backend.infrastructure.persistence.repositories import MemoryRepository
assert MemoryRepository is not None
from alembic import command
from alembic.config import Config
config = Config('alembic.ini')
config.set_main_option('sqlalchemy.url', URL)
command.upgrade(config, 'head')
assert 'reasoning_steps' in Base.metadata.tables
assert not any(n == 'app' or n.startswith('app.') for n in sys.modules)
'''
    env = os.environ.copy()
    url = "sqlite:///" + path.as_posix()
    env["KESTREL_DATABASE_URL"] = url
    result = subprocess.run([sys.executable, "-B", "-c", f"URL={url!r}\n" + code],
        env=env, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
