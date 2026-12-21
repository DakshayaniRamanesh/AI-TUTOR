"""Desktop notebook saves with disposable SQLite and canonical board/index files."""
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
import pytest

from app.storage import database, database_ops, notebook_storage
from app.storage.models.learning import LearningSession


@pytest.fixture
def storage(tmp_path, monkeypatch):
    root = tmp_path / "fixture"
    engine = create_engine("sqlite:///" + (tmp_path / "desktop.db").as_posix())
    event.listen(engine, "connect", database.set_sqlite_pragma)
    database.Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr(database_ops, "SessionLocal", factory)
    monkeypatch.setattr(notebook_storage, "BOARDS_DIR", str(root / "boards"))
    monkeypatch.setattr(notebook_storage, "INDEX_FILE", str(root / "notebooks_index.json"))
    with factory.begin() as db:
        db.add_all([database.User(id="mine", username="mine"), database.User(id="other", username="other")])
        db.add(database.Subject(id="subject", name="Fixture subject", user_id="mine"))
    try:
        yield factory
    finally:
        engine.dispose()


def test_standalone_and_subject_round_trip_and_actor_filter(storage):
    ns = notebook_storage.NotebookStorage
    save = database_ops.save_desktop_notebook
    save("blank", "Blank fixture", [{"text": "one"}], None, create=True)
    save("linked", "Subject fixture", [], "subject", create=True)
    save("elsewhere", "Other fixture", [], None, create=True)
    with storage.begin() as db:
        db.add_all([LearningSession(id="s1", user_id="mine", notebook_id="blank"),
                    LearningSession(id="s2", user_id="other", notebook_id="elsewhere"),
                    LearningSession(id="s3", user_id="mine", notebook_id="linked", subject_id="subject")])
    assert database_ops.owned_standalone_notebook_ids("mine") == {"blank"}
    assert database_ops.owned_standalone_notebook_ids("other") == {"elsewhere"}
    assert database_ops.owned_standalone_notebook_ids(None) == set()
    save("blank", "Renamed", [{"text": "two"}], None)
    save("blank", "Renamed", [{"text": "two"}], None)
    save("linked", "Linked new name", [{"text": "three"}], "subject")
    assert len([x for x in ns.get_index() if x["id"] == "blank"]) == 1
    assert ns.load_notebook("blank")["items"] == [{"text": "two"}]
    assert ns.load_notebook("linked")["subject_id"] == "subject"
    with storage() as db:
        assert db.get(database.Notebook, "blank").name == "Renamed"
        assert db.get(database.Notebook, "linked").name == "Linked new name"
    with pytest.raises(ValueError, match="subject"):
        save("linked", "Wrong board", [], None)
    assert ns.load_notebook("linked")["title"] == "Linked new name"


def test_failed_sql_or_index_is_not_a_success_and_retry_keeps_identity(storage, monkeypatch):
    ns = notebook_storage.NotebookStorage
    save = database_ops.save_desktop_notebook
    from sqlalchemy.exc import IntegrityError

    with pytest.raises(IntegrityError):
        save("bad-subject", "Fixture", [], "missing", create=True)
    with pytest.raises(FileNotFoundError):
        ns.load_notebook("bad-subject")
    with monkeypatch.context() as current:
        def fail(_index):
            raise OSError("synthetic index failure")
        current.setattr(ns, "_save_index", staticmethod(fail))
        with pytest.raises(OSError, match="synthetic index failure"):
            save("retry", "Fixture", [{"text": "retain evidence"}], None, create=True)
    with storage() as db:
        assert db.get(database.Notebook, "retry") is None
    assert ns.load_notebook("retry")["items"] == [{"text": "retain evidence"}]
    save("retry", "Fixture", [{"text": "retain evidence"}], None, create=True)
    with storage() as db:
        assert db.get(database.Notebook, "retry").subject_id is None
    assert [row["id"] for row in ns.get_index()] == ["retry"]
