import os
from pathlib import Path
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from backend.api.v1 import create_app
from backend.api.tutor import LocalTutorRequest
from backend.application.tutoring.local_api_service import LocalTutorService
from backend.infrastructure.persistence.database import Base, User, Subject, Notebook, Material, SubjectChunk, set_sqlite_pragma
from backend.infrastructure.persistence.learning import ReasoningStep, ValidationEvent, CanvasAnchorRecord
from backend.infrastructure.persistence.repositories import MemoryRepository


@pytest.fixture
def fixture(tmp_path):
    path = tmp_path / 'kestrel.db'
    engine = create_engine('sqlite:///' + path.as_posix())
    event.listen(engine, 'connect', set_sqlite_pragma)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    with factory() as db:
        db.add_all([User(id='actor', username='synthetic-actor'), User(id='other', username='synthetic-other'),
            Subject(id='subject', user_id='actor', name='Synthetic algebra'),
            Subject(id='foreign-subject', user_id='other', name='Foreign fixture'),
            Notebook(id='board', subject_id='subject', name='Synthetic board'),
            Notebook(id='foreign-board', subject_id='foreign-subject', name='Foreign board')])
        db.commit()
    repo = MemoryRepository(factory)
    session = repo.start_learning_session('board', 'actor', 'subject')
    attempt = repo.start_problem_attempt(session)
    other_session = repo.start_learning_session('foreign-board', 'other', 'foreign-subject')
    other_attempt = repo.start_problem_attempt(other_session)
    service = LocalTutorService(factory, 'actor', path, require_snapshot=False)
    app = create_app(tutor_service=service)
    with TestClient(app, base_url='http://127.0.0.1') as client:
        payload = dict(request_id='first-request', user_id='actor', subject_id='subject',
            notebook_id='board', session_id=session, attempt_id=attempt, canvas_revision=7,
            semantic_block_id='block-1', group_revision=1, user_query='2x=4',
            tutor_mode='CHECK_STEP', scope='ACTIVE_BLOCK',
            canvas_context={'board_id':'board', 'canvas_revision':7, 'active_block_id':'block-1',
                'semantic_blocks':[{'block_id':'block-1', 'item_ids':['ink-1'], 'recognized_text':'2x=4'}]})
        yield client, service, factory, payload, path, other_attempt
    engine.dispose()


def test_owned_http_matches_direct_tutor_and_persists_anchors(fixture):
    client, service, factory, payload, path, other = fixture
    response = client.post('/api/v1/tutor', json=payload)
    assert response.status_code == 200, response.text
    direct = service.process_request(LocalTutorRequest.model_validate(payload))
    actual = response.json()
    actual.pop('snapshot_id')
    # Response creation timestamps are not idempotency keys or cached results.
    expected = direct.model_dump(mode='json')
    actual.pop('created_at'); expected.pop('created_at')
    assert actual == expected
    assert actual['verdict'] == 'UNKNOWN'
    for field in ('request_id','subject_id','notebook_id','session_id','attempt_id','canvas_revision','semantic_block_id'):
        assert actual[field] == payload[field]
    assert actual['anchors'][0]['item_ids'] == ['ink-1']
    with factory() as db:
        assert db.query(ReasoningStep).count() == db.query(ValidationEvent).count() == 1
        assert db.query(CanvasAnchorRecord).one().board_revision == '7'


def test_retry_and_next_transition_are_stable(fixture):
    client, service, factory, payload, path, other = fixture
    assert client.post('/api/v1/tutor', json=payload).json()['verdict'] == 'UNKNOWN'
    next_step = {**payload, 'request_id':'next-request','user_query':'x=2',
        'semantic_block_id':'block-2','canvas_context':None}
    assert client.post('/api/v1/tutor', json=next_step).json()['verdict'] == 'VALID'
    assert client.post('/api/v1/tutor', json=payload).json()['verdict'] == 'UNKNOWN'
    conflict = {**payload, 'user_query':'x=3'}
    response = client.post('/api/v1/tutor', json=conflict)
    assert response.status_code == 409
    assert response.json()['code'] == 'CONTEXT_CONFLICT'
    with factory() as db:
        assert db.query(ReasoningStep).count() == db.query(ValidationEvent).count() == 2


@pytest.mark.parametrize('change', [
    {'user_id':'other'}, {'subject_id':'foreign-subject'}, {'notebook_id':'foreign-board'},
    {'session_id':'missing'}, {'attempt_id':'missing'},
])
def test_scope_rejection_does_not_write_or_reveal_existence(fixture, change):
    client, service, factory, payload, path, other = fixture
    # Remove the canvas descriptor so this test reaches the ownership check.
    response = client.post('/api/v1/tutor', json={**payload,'canvas_context':None,**change})
    assert response.status_code == 403
    assert response.json() == dict(code='CONTEXT_FORBIDDEN',
        detail='Request is outside the configured local user context.',
        request_id=payload['request_id'], retryable=False)
    with factory() as db:
        assert db.query(ReasoningStep).count() == 0


def test_other_attempt_and_inconsistent_canvas_are_rejected(fixture):
    client, service, factory, payload, path, other = fixture
    response = client.post('/api/v1/tutor', json={**payload,'attempt_id':other})
    assert response.status_code == 403
    response = client.post('/api/v1/tutor', json={**payload,'canvas_revision':8})
    assert response.status_code == 409


def test_new_stale_group_revision_is_rejected(fixture):
    client, service, factory, payload, path, other = fixture
    response = client.post('/api/v1/tutor', json={**payload,'group_revision':3})
    assert response.status_code == 200
    response = client.post('/api/v1/tutor', json={**payload,'request_id':'late-request','group_revision':2})
    assert response.status_code == 409


def test_malformed_math_is_unknown_but_invalid_transport_is_not(fixture):
    client, service, factory, payload, path, other = fixture
    response = client.post('/api/v1/tutor', json={**payload,'user_query':'x==2'})
    assert response.status_code == 200 and response.json()['verdict'] == 'UNKNOWN'
    response = client.post('/api/v1/tutor', json={**payload,'canvas_revision':'seven'})
    assert response.status_code == 422 and 'verdict' not in response.json()
    with factory() as db:
        assert db.query(ReasoningStep).count() == 0


@pytest.mark.parametrize('mode', ['EXPLAIN','ASK','SUMMARIZE'])
def test_provider_modes_are_not_silently_enabled(fixture, mode):
    client, service, factory, payload, path, other = fixture
    response = client.post('/api/v1/tutor', json={**payload,'tutor_mode':mode})
    if mode == 'SUMMARIZE':
        assert response.status_code == 422
    else:
        assert response.status_code == 200
        assert response.json()['source_mode'] == 'OFFLINE_LOCAL'
        assert response.json()['verdict'] is None


def test_hint_does_not_append_a_reasoning_step(fixture):
    client, service, factory, payload, path, other = fixture
    response = client.post('/api/v1/tutor', json={**payload,'tutor_mode':'HINT'})
    assert response.status_code == 200
    assert response.json()['verdict'] is None
    with factory() as db:
        assert db.query(ReasoningStep).count() == 0


def test_internal_failure_is_redacted_and_not_a_verdict(fixture, monkeypatch):
    client, service, factory, payload, path, other = fixture
    def fail(*args): raise RuntimeError('synthetic secret diagnostic')
    monkeypatch.setattr(service.orchestrator, 'process_request', fail)
    response = client.post('/api/v1/tutor', json=payload)
    assert response.status_code == 500
    assert response.json()['code'] == 'TUTOR_INTERNAL_ERROR'
    assert 'secret' not in response.text and 'verdict' not in response.json()


def test_default_factory_remains_stateless_and_tutor_is_opt_in():
    with TestClient(create_app(), base_url='http://127.0.0.1') as client:
        assert client.get('/api/v1/capabilities').json()['tutor'] == 'not_exposed'
        assert client.post('/api/v1/tutor', json={}).status_code == 404


def test_opt_in_factory_uses_only_explicit_existing_synthetic_store(fixture, tmp_path):
    client, service, factory, payload, path, other = fixture
    env = os.environ.copy()
    env['KESTREL_DATA_ROOT'] = str(path.parent)
    env['KESTREL_DATABASE_URL'] = 'sqlite:///' + path.as_posix()
    env['KESTREL_API_ACTOR_ID'] = 'actor'
    script = '''
import importlib.abc, sys
class NoDesktopProvider(importlib.abc.MetaPathFinder):
    def find_spec(self,name,path=None,target=None):
        if name.split('.')[0] in {'app','PyQt6','groq','manim'} or name in {'google.generativeai','google.genai'} or name.startswith(('google.generativeai.','google.genai.')):
            raise AssertionError('Unexpected dependency: '+name)
sys.meta_path.insert(0,NoDesktopProvider())
from backend.api.local_tutor import create_local_tutor_app
from fastapi.testclient import TestClient
with TestClient(create_local_tutor_app(),base_url='http://127.0.0.1') as client:
    assert client.get('/api/v1/health').status_code==200
    assert client.get('/api/v1/capabilities').json()['tutor']=='available_locally'
'''
    result = subprocess.run([sys.executable,'-B','-c',script],env=env,capture_output=True,text=True,timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr


def test_factory_does_not_create_missing_database(tmp_path, monkeypatch):
    from backend.api.local_tutor import create_local_tutor_app
    monkeypatch.setenv('KESTREL_DATA_ROOT',str(tmp_path))
    monkeypatch.setenv('KESTREL_API_ACTOR_ID','actor')
    monkeypatch.delenv('KESTREL_DATABASE_URL',raising=False)
    with pytest.raises(RuntimeError,match='already exist'):
        create_local_tutor_app()
    assert not list(tmp_path.iterdir())


def test_hint_citations_preserve_synthetic_material_page_and_chunk(fixture):
    client, service, factory, payload, path, other = fixture
    with factory() as db:
        db.add(Material(id='fixture-material', subject_id='subject', filename='Tutorial 1.pdf', file_path='synthetic-only'))
        db.flush()
        db.add(SubjectChunk(id='fixture-chunk', subject_id='subject', material_id='fixture-material',
            chunk_index=0, document_title='Tutorial 1', page_number=5, text='Divide both sides by 2.'))
        db.commit()
    response = client.post('/api/v1/tutor', json={**payload,'tutor_mode':'HINT','user_query':'Tutorial 1'})
    assert response.status_code == 200, response.text
    citation = response.json()['citations'][0]
    assert citation['chunk_id'] == 'fixture-chunk'
    assert citation['material_id'] == 'fixture-material'
    assert citation['page_number'] == 5
    assert citation['snippet'] == 'Divide both sides by 2.'
    with factory() as db:
        assert db.query(ReasoningStep).count() == 0


def test_unexpected_value_error_is_internal_not_a_revision_conflict(fixture, monkeypatch):
    client, service, factory, payload, path, other = fixture
    def fail(*args): raise ValueError('controlled internal value failure')
    monkeypatch.setattr(service.orchestrator, 'process_request', fail)
    response = client.post('/api/v1/tutor', json=payload)
    assert response.status_code == 500
    assert response.json()['code'] == 'TUTOR_INTERNAL_ERROR'


def test_incomplete_group_identity_is_not_written(fixture):
    client, service, factory, payload, path, other = fixture
    response = client.post('/api/v1/tutor', json={**payload,'group_revision':None})
    assert response.status_code == 422
    assert response.json()['code'] == 'INVALID_TUTOR_REQUEST'
    with factory() as db:
        assert db.query(ReasoningStep).count() == 0


def test_factory_refuses_database_outside_explicit_root(tmp_path, monkeypatch):
    from backend.api.local_tutor import create_local_tutor_app
    root = tmp_path / 'allowed'
    root.mkdir()
    outside = tmp_path / 'outside.db'
    outside.write_bytes(b'synthetic sentinel, never opened as a database')
    monkeypatch.setenv('KESTREL_DATA_ROOT',str(root))
    monkeypatch.setenv('KESTREL_API_ACTOR_ID','actor')
    monkeypatch.setenv('KESTREL_DATABASE_URL','sqlite:///' + outside.as_posix())
    with pytest.raises(RuntimeError,match='inside the explicit data root'):
        create_local_tutor_app()
    assert outside.read_bytes() == b'synthetic sentinel, never opened as a database'
    assert not list(root.iterdir())


@pytest.mark.parametrize('headers,status', [
    ({'origin':'http://other.invalid'},403),
    ({'content-type':'text/plain'},415),
])
def test_tutor_reuses_browser_boundary_before_dispatch(fixture, monkeypatch, headers, status):
    client, service, factory, payload, path, other = fixture
    def fail(*args): pytest.fail('Rejected request reached the tutor service')
    monkeypatch.setattr(service,'process_request',fail)
    response = client.post('/api/v1/tutor', json=payload, headers=headers)
    assert response.status_code == status


def test_concurrent_http_retries_append_one_step(fixture):
    client, service, factory, payload, path, other = fixture
    with ThreadPoolExecutor(max_workers=4) as workers:
        responses = list(workers.map(lambda _: client.post('/api/v1/tutor',json=payload),range(4)))
    assert all(response.status_code == 200 for response in responses)
    assert all(response.json()['verdict'] == 'UNKNOWN' for response in responses)
    with factory() as db:
        assert db.query(ReasoningStep).count() == db.query(ValidationEvent).count() == 1
