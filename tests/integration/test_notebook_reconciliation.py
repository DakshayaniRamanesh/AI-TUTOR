import json
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.infrastructure.persistence.database import Base, Notebook
from backend.infrastructure.persistence.json_files import write_json, read_json
from backend.infrastructure.persistence.notebook_recovery import NotebookRecovery


@pytest.fixture
def catalog(tmp_path):
    engine = create_engine('sqlite:///' + (tmp_path / 'fixture.db').as_posix())
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    write_json(tmp_path / 'boards' / 'synthetic.json',
        {'board_id': 'synthetic', 'title': 'Fixture', 'subject_id': None, 'items': [{'ink': '2x=4'}]}, dict)
    yield NotebookRecovery(tmp_path, factory), factory, tmp_path
    engine.dispose()


def test_inspection_is_read_only_and_repair_is_idempotent(catalog):
    service, factory, root = catalog
    before = (root / 'boards/synthetic.json').read_bytes()
    assert service.inspect()[0]['indexed'] is False
    assert not (root / 'notebooks_index.json').exists()
    with factory() as db:
        assert db.query(Notebook).count() == 0
    assert service.repair_missing('synthetic') == dict(notebook_id='synthetic', index_added=True, sql_added=True)
    assert service.repair_missing('synthetic') == dict(notebook_id='synthetic', index_added=False, sql_added=False)
    assert (root / 'boards/synthetic.json').read_bytes() == before


def test_sql_failure_leaves_retryable_index(catalog):
    service, factory, root = catalog
    with patch('sqlalchemy.orm.Session.commit', side_effect=RuntimeError('controlled SQL commit failure')):
        with pytest.raises(RuntimeError):
            service.repair_missing('synthetic')
    assert read_json(root / 'notebooks_index.json', list)[0]['id'] == 'synthetic'
    assert service.repair_missing('synthetic')['sql_added']
    with factory() as db:
        assert db.query(Notebook).count() == 1


def test_index_failure_does_not_commit_sql(catalog, monkeypatch):
    service, factory, root = catalog
    def fail(*args):
        raise OSError('controlled index failure')
    monkeypatch.setattr('backend.infrastructure.persistence.notebook_recovery.write_json', fail)
    with pytest.raises(OSError):
        service.repair_missing('synthetic')
    with factory() as db:
        assert db.query(Notebook).count() == 0


def test_conflicts_and_missing_content_are_not_guessed(catalog):
    service, factory, root = catalog
    with factory() as db:
        db.add(Notebook(id='synthetic', name='Conflicting name'))
        db.add(Notebook(id='missing', name='Missing content'))
        db.commit()
    with pytest.raises(ValueError, match='Conflicting SQL'):
        service.repair_missing('synthetic')
    with pytest.raises(FileNotFoundError):
        service.repair_missing('missing')
    assert not (root / 'notebooks_index.json').exists()
    assert not next(row for row in service.inspect() if row['notebook_id'] == 'missing')['readable_board']


def test_backup_only_orphan_requires_explicit_primary_restoration(catalog):
    service,factory,root=catalog
    primary=root/'boards/synthetic.json'
    primary.rename(root/'boards/synthetic.json.bak')
    row=service.inspect()[0]
    assert row['backup_present'] and not row['readable_board']
    with pytest.raises(FileNotFoundError):
        service.repair_missing('synthetic')
    assert not (root/'notebooks_index.json').exists()
