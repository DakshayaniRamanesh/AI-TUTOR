"""Subject API tests with temporary SQLite and two synthetic actors."""
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker

from backend.api.v1 import create_app
from backend.application.owned_workspace import OwnedWorkspace
from backend.infrastructure.persistence.database import Base, Material, Subject, User, set_sqlite_pragma


@pytest.fixture
def subjects(tmp_path):
    engine = create_engine('sqlite:///' + (tmp_path / 'owned.db').as_posix())
    event.listen(engine, 'connect', set_sqlite_pragma)
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine)
    with factory.begin() as db:
        db.add_all([User(id='actor', username='synthetic'), User(id='other', username='synthetic-foreign')])
        db.flush()
        db.add_all([Subject(id='a', user_id='actor', name='Alpha'),
                    Subject(id='b', user_id='other', name='Private fixture'),
                    Subject(id='c', user_id='actor', name='Gamma')])
        db.flush()
        db.add(Material(id='material', subject_id='a', filename='fixture.pdf',
                        file_path='/internal/not-a-public-path', ingestion_status='READY'))
    service = OwnedWorkspace(factory, 'actor', tmp_path)
    with TestClient(create_app(workspace_service=service), base_url='http://127.0.0.1') as client:
        yield client, service, factory
    engine.dispose()


def test_default_api_does_not_publish_subjects():
    with TestClient(create_app(), base_url='http://127.0.0.1') as client:
        assert client.get('/api/v1/subjects').status_code == 404


def test_owned_list_and_detail_pagination_and_portable_counts(subjects):
    api, _, _ = subjects
    first = api.get('/api/v1/subjects', params={'limit':1}).json()
    assert [x['id'] for x in first['items']] == ['a']
    assert first['next_after'] == 'a'
    second = api.get('/api/v1/subjects', params={'limit':1,'after':first['next_after']}).json()
    assert [x['id'] for x in second['items']] == ['c'] and second['next_after'] is None
    assert api.get('/api/v1/subjects', params={'after':'z'}).json() == {'items':[], 'next_after':None}
    assert api.get('/api/v1/subjects', params={'limit':101}).status_code == 422
    detail = api.get('/api/v1/subjects/a')
    assert detail.json()['ready_count'] == detail.json()['material_count'] == 1
    assert 'internal' not in detail.text and 'user_id' not in detail.json()
    foreign = api.get('/api/v1/subjects/b')
    missing = api.get('/api/v1/subjects/missing')
    assert foreign.status_code == missing.status_code == 404 and foreign.json() == missing.json()


def test_mutations_resolve_actor_and_share_durable_retry_identity(subjects):
    api, service, factory = subjects
    p = {'request_id':'creation', 'name':'  Optimum  '}
    with ThreadPoolExecutor(max_workers=4) as pool:
        responses = list(pool.map(lambda _:api.post('/api/v1/subjects',json=p), range(4)))
    assert all(r.status_code == 201 for r in responses), [r.text for r in responses]
    ids = {r.json()['id'] for r in responses}
    assert len(ids) == 1
    (created,) = ids
    with factory() as db:
        assert db.get(Subject,created).user_id == 'actor'
        assert db.get(Subject,created).name == 'Optimum'
    assert api.post('/api/v1/subjects',json={**p,'name':'Changed'}).status_code == 409
    assert api.post('/api/v1/subjects',json={**p,'user_id':'other'}).status_code == 422
    assert api.post('/api/v1/subjects',json={'request_id':'blank','name':'   '}).status_code == 422
    with TestClient(create_app(workspace_service=OwnedWorkspace(factory, 'actor', service.root)),
                    base_url='http://127.0.0.1') as restarted:
        assert restarted.post('/api/v1/subjects',json=p).json()['id'] == created
        for _ in range(2):
            assert restarted.request('DELETE',f'/api/v1/subjects/{created}',
                                     json={'request_id':'removal'}).status_code == 204
        assert restarted.post('/api/v1/subjects',json=p).json()['code'] == 'SUBJECT_REMOVED'


def test_populated_subject_is_quarantined_without_erasing_its_evidence(subjects):
    api, _, factory = subjects
    reply = api.request('DELETE','/api/v1/subjects/a',json={'request_id':'delete-1'})
    assert reply.status_code == 204, reply.text
    assert api.get('/api/v1/subjects/a').status_code == 404
    assert api.get('/api/v1/subjects/a/resources').status_code == 404
    assert api.get('/api/v1/subjects/a/graph').status_code == 404
    assert api.get('/api/v1/subjects/a/search').status_code in {404, 405}
    assert {n['subject_id'] for n in api.get('/api/v1/graph').json()['nodes']} == {'c'}
    foreign = api.request('DELETE','/api/v1/subjects/b',json={'request_id':'unsafe'})
    missing = api.request('DELETE','/api/v1/subjects/missing',json={'request_id':'unsafe'})
    assert foreign.status_code == missing.status_code == 404 and foreign.json() == missing.json()
    with factory() as db:
        assert db.get(Subject,'a').archived_at is not None and db.get(Subject,'b').archived_at is None
        assert db.get(Material,'material')
    restore = {'request_id':'restore-1','deletion_request_id':'delete-1'}
    assert api.post('/api/v1/subjects/a/restore',json=restore).status_code == 204
    assert api.get('/api/v1/subjects/a').json()['material_count'] == 1
    assert api.request('DELETE','/api/v1/subjects/a',json={'request_id':'delete-1'}).status_code == 204
    assert api.get('/api/v1/subjects/a').status_code == 200
    assert api.request('DELETE','/api/v1/subjects/a',json={'request_id':'delete-2'}).status_code == 204
    assert api.post('/api/v1/subjects/a/restore',json=restore).status_code == 204  # historical replay
    assert api.get('/api/v1/subjects/a').status_code == 404
    assert api.post('/api/v1/subjects/a/restore',json={**restore,'request_id':'new-old'}).json()['code'] == 'ARCHIVE_CHANGED'


def test_failure_before_commit_rolls_back_both_receipt_and_subject(subjects, monkeypatch):
    api, service, factory = subjects
    original = service._receipt
    def fail(db, *args):
        result = original(db, *args)
        if len(args) == 4:
            raise RuntimeError('private raw diagnostic')
        return result
    monkeypatch.setattr(service,'_receipt',fail)
    body = {'request_id':'interrupted','name':'Synthetic retry'}
    result = api.post('/api/v1/subjects',json=body)
    assert result.status_code == 500 and 'diagnostic' not in result.text
    with factory() as db:
        assert db.scalar(select(Subject).where(Subject.name == 'Synthetic retry')) is None
    monkeypatch.setattr(service,'_receipt',original)
    assert api.post('/api/v1/subjects',json=body).status_code == 201


def test_current_bound_actor_must_exist(subjects):
    _, service, factory = subjects
    with TestClient(create_app(workspace_service=OwnedWorkspace(factory, 'missing', service.root)),
                    base_url='http://127.0.0.1') as api:
        assert api.get('/api/v1/subjects').status_code == 403



def test_opt_in_subject_cards_and_create_dialog_keep_their_entry_points(subjects, monkeypatch):
    import time
    from types import SimpleNamespace
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication
    from app.ui.views import subjects_list as ui
    from app.workers.workspace_client import WorkspaceClient

    qt = QApplication.instance() or QApplication([])
    api, service, _ = subjects
    monkeypatch.setenv('KESTREL_WORKSPACE_TRANSPORT', 'local-api')
    monkeypatch.setenv('KESTREL_DATA_ROOT', str(service.root))
    monkeypatch.setenv('KESTREL_API_ACTOR_ID', 'actor')
    monkeypatch.setattr(ui, 'get_existing_user', lambda _: SimpleNamespace(id='actor'))
    monkeypatch.setattr(ui, 'get_or_create_user', lambda *_: pytest.fail('Opt-in created a local actor'))
    monkeypatch.setattr(ui, 'get_user_subjects', lambda *_: pytest.fail('Opt-in fell back to local SQL'))
    monkeypatch.setattr(ui.QMessageBox, 'warning', lambda *args: pytest.fail(str(args[2])))

    def request(self, method, route, body=None):
        assert api
        response = api.request(method, '/api/v1/' + route, **({'json':body} if body else {}))
        assert response.is_success, response.text
        return response.json()
    monkeypatch.setattr(WorkspaceClient, '_request', request)
    monkeypatch.setattr(ui.QInputDialog, 'getText', lambda *args: ('Created in subject dialog', True))
    view = ui.SubjectsListView()
    def settled():
        end = time.monotonic() + 8
        while view._workspace_worker is not None and time.monotonic() < end:
            QTest.qWait(10)
        assert view._workspace_worker is None
    try:
        settled()
        assert view.grid_layout.count() == 2
        view._on_new_subject()
        settled()
        cards = [view.grid_layout.itemAt(i).widget().subject_name for i in range(view.grid_layout.count())]
        assert sorted(cards) == ['Alpha', 'Created in subject dialog', 'Gamma']
        assert not list(service.root.glob('workspace-subject-*.json'))
    finally:
        settled()
        view.close()


def test_subject_desktop_retry_after_lost_reply_keeps_the_request_id(subjects, monkeypatch):
    from app.workers.workspace_client import WorkspaceClient, WorkspaceClientError

    api, service, factory = subjects
    settings = {'KESTREL_API_ACTOR_ID':'actor','KESTREL_DATA_ROOT':str(service.root)}
    ids = []
    def request(self, method, route, body=None):
        ids.append(body['request_id'])
        result = api.post('/api/v1/' + route, json=body)
        assert result.status_code == 201
        if len(ids) == 1:
            raise WorkspaceClientError('simulated response loss')
        return result.json()
    monkeypatch.setattr(WorkspaceClient,'_request',request)
    with pytest.raises(WorkspaceClientError):
        WorkspaceClient('actor', settings).create_subject('Same promise')
    retry = WorkspaceClient('actor', settings).create_subject('Same promise')
    assert len(set(ids)) == 1
    with factory() as db:
        assert db.get(Subject,retry['id']).name == 'Same promise'
        assert len(list(db.scalars(select(Subject).where(Subject.name == 'Same promise')))) == 1

def test_subject_quarantine_refuses_active_media_and_keeps_notebook_and_scope(subjects):
    import json
    from backend.infrastructure.persistence.database import Notebook
    from backend.infrastructure.persistence.media_jobs import MediaJob

    api, _, factory = subjects
    with factory.begin() as db:
        db.add(Notebook(id='archive-nb', name='Preserved notebook', subject_id='a'))
        db.add(MediaJob(id='media', actor_id='actor', request_id='media-submit', kind='compilation',
                        target='local', fingerprint='fixture', payload=json.dumps({'notebook_id':'archive-nb'}),
                        state='RUNNING', created_at='fixture', updated_at='fixture'))
    delete = {'request_id':'delete-retry'}
    response = api.request('DELETE','/api/v1/subjects/a',json=delete)
    assert response.status_code == 409 and response.json()['code'] == 'DELETION_BLOCKED_BY_WORK'
    with factory.begin() as db:
        db.get(MediaJob,'media').state = 'SUCCEEDED'
    assert api.request('DELETE','/api/v1/subjects/a',json=delete).status_code == 204
    with factory() as db:
        assert db.get(Notebook,'archive-nb').subject_id == 'a'
        assert db.get(MediaJob,'media').state == 'SUCCEEDED'
    assert api.post('/api/v1/subjects/a/search',json={'query':'example'}).status_code == 404


def test_subject_quarantine_retries_after_execution_lock_releases(subjects):
    from pathlib import Path
    from shared.local_file_lock import exclusive_file_lock

    api, _, factory = subjects
    with factory() as db:
        path = Path(db.get_bind().url.database)
    body = {'request_id':'locked-archive'}
    with exclusive_file_lock(Path(str(path) + '.tutor-execution.lock')):
        response = api.request('DELETE','/api/v1/subjects/a',json=body)
    assert response.status_code == 409 and response.json()['code'] == 'DELETION_BLOCKED_BY_WORK'
    assert api.get('/api/v1/subjects/a').status_code == 200
    assert api.request('DELETE','/api/v1/subjects/a',json=body).status_code == 204
