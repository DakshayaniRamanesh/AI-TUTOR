"""Persistence behavior before/after canonical ownership moves; synthetic data only."""
import shutil
import sqlite3
from unittest.mock import Mock

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.storage import database
from app.storage.models.learning import LearningSession, ProblemAttempt, ReasoningStep, ValidationEvent
from app.services.memory.repositories import MemoryRepository


def migrate(path, revision="head"):
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", "sqlite:///" + path.as_posix())
    command.upgrade(config, revision)
    return config


def test_fresh_database_migration(tmp_path):
    path = tmp_path / "fresh.db"
    config = migrate(path)
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT version_num FROM alembic_version").fetchone()[0] == ScriptDirectory.from_config(config).get_current_head()
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert set(database.Base.metadata.tables) <= tables
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []


def test_copied_older_database_upgrade_preserves_records(tmp_path):
    original = tmp_path / "old-synthetic.db"
    copied = tmp_path / "copied-synthetic.db"
    migrate(original, "03d582597c20")
    with sqlite3.connect(original) as db:
        db.execute("INSERT INTO users (id,username) VALUES ('old-user','Synthetic learner')")
        db.execute("INSERT INTO subjects (id,user_id,name) VALUES ('old-subject','old-user','Algebra')")
        db.execute("INSERT INTO notebooks (id,subject_id,name) VALUES ('old-board','old-subject','Synthetic notebook')")
        db.execute("INSERT INTO learning_sessions (id,user_id,notebook_id,subject_id,status) VALUES ('old-session','old-user','old-board','old-subject','ACTIVE')")
        db.execute("INSERT INTO problem_attempts (id,learning_session_id,status) VALUES ('old-attempt','old-session','IN_PROGRESS')")
        db.execute("INSERT INTO reasoning_steps (id,attempt_id,sequence_number,recognized_text,validation_verdict) VALUES ('old-step','old-attempt',1,'2x=4','UNKNOWN')")
    shutil.copy2(original, copied)
    config = migrate(copied)
    with sqlite3.connect(copied) as db:
        assert db.execute("SELECT version_num FROM alembic_version").fetchone()[0] == ScriptDirectory.from_config(config).get_current_head()
        assert db.execute("SELECT id,name,subject_id FROM notebooks").fetchall() == [("old-board", "Synthetic notebook", "old-subject")]
        assert db.execute("SELECT id,attempt_id,recognized_text,validation_verdict FROM reasoning_steps").fetchall() == [("old-step", "old-attempt", "2x=4", "UNKNOWN")]
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
    with sqlite3.connect(original) as db:
        assert db.execute("SELECT version_num FROM alembic_version").fetchone()[0] == "03d582597c20"


@pytest.fixture
def store(tmp_path):
    engine = create_engine("sqlite:///" + (tmp_path / "injected.db").as_posix())
    event.listen(engine, "connect", database.set_sqlite_pragma)
    database.Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    with factory() as db:
        db.add_all([database.User(id="fixture-user", username="fixture-user"),
            database.Subject(id="fixture-subject", user_id="fixture-user", name="Synthetic subject"),
            database.Notebook(id="fixture-board", subject_id="fixture-subject", name="Fixture")])
        db.commit()
    yield engine, factory
    engine.dispose()


def test_engine_configuration_and_foreign_keys(store):
    engine, factory = store
    with engine.connect() as connection:
        assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
        assert connection.exec_driver_sql("PRAGMA journal_mode").scalar() == "wal"
        assert connection.exec_driver_sql("PRAGMA busy_timeout").scalar() == 5000
    with factory() as db:
        db.add(database.Subject(id="invalid", user_id="missing", name="Invalid"))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()


def test_injected_repository_history_and_subject_deletion(store, monkeypatch):
    engine, factory = store
    repo = MemoryRepository(session_factory=factory)
    session = repo.get_or_create_active_session("fixture-board", "fixture-user", "fixture-subject")
    attempt = repo.get_or_create_active_attempt(session)
    first = repo.append_reasoning_step(attempt, "2x=4", group_id="ink-1", group_revision=1)
    repo.update_step_validation(first, "UNKNOWN", "First capture")
    wrong = repo.append_reasoning_step(attempt, "x=3", previous_step_id=first)
    repo.update_step_validation(wrong, "INVALID", "Incorrect")
    corrected = repo.append_reasoning_step(attempt, "x=2", previous_step_id=first, replaces_step_id=wrong)
    repo.update_step_validation(corrected, "VALID", "Corrected")
    with factory() as db:
        step = db.get(ReasoningStep, corrected)
        assert (step.previous_step_id, step.replaces_step_id) == (first, wrong)
        assert db.query(ValidationEvent).count() == 3
    from app.storage import database_ops
    from app.storage.notebook_storage import NotebookStorage
    # This test covers SQL cleanup; never touch checkout notebook JSON/index files.
    local_cleanup = Mock(return_value=True)
    monkeypatch.setattr(NotebookStorage, "delete_notebook", local_cleanup)
    monkeypatch.setattr(database_ops, "SessionLocal", factory)
    database_ops.delete_subject("fixture-subject")
    local_cleanup.assert_called_once_with("fixture-board")
    with factory() as db:
        for model in (database.Subject, database.Notebook, LearningSession, ProblemAttempt,
                      ReasoningStep, ValidationEvent):
            assert db.query(model).count() == 0
        assert db.query(database.User).count() == 1
    with engine.connect() as connection:
        assert connection.exec_driver_sql("PRAGMA foreign_key_check").all() == []
