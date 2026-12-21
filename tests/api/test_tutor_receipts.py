"""Synthetic stores only; providers are deterministic doubles, never live SDKs."""
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from test_local_tutor_api import fixture
from backend.api.v1 import create_app
from backend.api.tutor import LocalTutorRequest
from backend.application.tutoring.local_api_service import LocalTutorService
from backend.infrastructure.persistence.api_state import ApiRequestReceipt
from backend.infrastructure.persistence.database import Material, SubjectChunk
from backend.infrastructure.persistence.learning import ReasoningStep


def publish(client, payload, **changes):
    body = {**payload, 'request_id': 'publication-1', **changes}
    response = client.post('/api/v1/boards/snapshots', json=body)
    assert response.status_code == 200, response.text
    return response.json()


def test_snapshot_required_and_context_is_bound(fixture):
    client, service, factory, payload, path, _ = fixture
    service.require_snapshot = True
    assert client.post('/api/v1/tutor', json=payload).status_code == 409
    state = publish(client, payload)
    response = client.post('/api/v1/tutor', json={**payload, **state})
    assert response.status_code == 200, response.text
    assert response.json()['snapshot_id'] == state['snapshot_id']
    changed = {**payload, **state, 'request_id':'changed-context',
        'canvas_context':{**payload['canvas_context'], 'selected_item_ids':['unpublished']}}
    assert client.post('/api/v1/tutor', json=changed).status_code == 409


def test_snapshot_publication_retries_and_compare_and_swap(fixture):
    client, service, factory, payload, path, _ = fixture
    first = publish(client, payload)
    assert publish(client, payload) == first
    response = client.post('/api/v1/boards/snapshots', json={**payload,
        'request_id':'publication-1', 'user_query':'changed'})
    assert response.status_code == 409
    response = client.post('/api/v1/boards/snapshots', json={**payload, 'request_id':'publication-2'})
    assert response.status_code == 409
    second = publish(client, payload, request_id='publication-2', expected_snapshot_id=first['snapshot_id'])
    assert second['snapshot_id'] != first['snapshot_id']
    assert client.post('/api/v1/boards/snapshots/current',json=payload).json() == second
    assert client.post('/api/v1/tutor',json={**payload,**first}).status_code == 409
    # A duplicated older publication cannot move the current head backwards.
    assert publish(client,payload) == first
    assert client.post('/api/v1/boards/snapshots/current',json=payload).json() == second


def test_snapshot_owner_and_context_failures_do_not_publish(fixture):
    client, service, factory, payload, path, _ = fixture
    assert client.post('/api/v1/boards/snapshots',json={**payload,'user_id':'other'}).status_code == 403
    assert client.post('/api/v1/boards/snapshots',json={**payload,'canvas_revision':8}).status_code == 409
    assert client.post('/api/v1/boards/snapshots/current',json=payload).json()['snapshot_id'] is None


def test_concurrent_publications_have_one_winner(fixture):
    client, service, factory, payload, path, _ = fixture
    with ThreadPoolExecutor(max_workers=4) as pool:
        responses = list(pool.map(lambda i: client.post('/api/v1/boards/snapshots',
            json={**payload,'request_id':f'publication-{i}'}),range(4)))
    assert sorted(r.status_code for r in responses) == [200,409,409,409]


def test_receipt_replay_survives_service_restart_and_keeps_timestamp(fixture, monkeypatch):
    client, service, factory, payload, path, _ = fixture
    first = client.post('/api/v1/tutor',json=payload)
    assert first.status_code == 200
    restarted = LocalTutorService(factory,'actor',path,require_snapshot=False)
    def forbidden(*args): pytest.fail('A completed request was executed again')
    monkeypatch.setattr(restarted.orchestrator,'process_request',forbidden)
    with TestClient(create_app(tutor_service=restarted),base_url='http://127.0.0.1') as new_client:
        assert new_client.post('/api/v1/tutor',json=payload).json() == first.json()
        assert new_client.post('/api/v1/tutor',json={**payload,'tutor_mode':'HINT'}).status_code == 409
        assert new_client.post('/api/v1/tutor',json={**payload,'selected_item_ids':['changed']}).status_code == 409
    with factory() as db:
        assert db.query(ReasoningStep).count() == 1


def test_pending_operation_is_not_automatically_repeated_after_restart(fixture, monkeypatch):
    client, service, factory, payload, path, _ = fixture
    service.state.begin_request(LocalTutorRequest.model_validate(payload),False)
    restarted = LocalTutorService(factory,'actor',path,require_snapshot=False)
    def forbidden(*args): pytest.fail('An unresolved request was executed again')
    monkeypatch.setattr(restarted.orchestrator,'process_request',forbidden)
    with TestClient(create_app(tutor_service=restarted),base_url='http://127.0.0.1') as new_client:
        response = new_client.post('/api/v1/tutor',json=payload)
    assert response.status_code == 409
    assert response.json()['code'] == 'REQUEST_PENDING'
    assert response.json()['retryable'] is False


class FakeProvider:
    def __init__(self,fail=False):
        self.calls = 0
        self.fail = fail

    def generate_content(self,*args,**kwargs):
        self.calls += 1
        if self.fail:
            raise RuntimeError('synthetic private provider diagnostic')
        return 'Use the uploaded rule [1].'


def add_evidence(factory):
    with factory() as db:
        db.add(Material(id='material',subject_id='subject',filename='Synthetic.pdf',file_path='synthetic'))
        db.flush()
        db.add(SubjectChunk(id='chunk',subject_id='subject',material_id='material',chunk_index=0,
            document_title='Synthetic algebra',page_number=2,text='Divide both sides by 2.'))
        db.commit()


@pytest.mark.parametrize('mode',['EXPLAIN','ASK'])
def test_injected_provider_success_is_cached_with_citations(fixture,mode):
    client, old, factory, payload, path, _ = fixture
    add_evidence(factory)
    provider = FakeProvider()
    service = LocalTutorService(factory,'actor',path,provider=provider,require_snapshot=False)
    body = {**payload,'tutor_mode':mode,'user_query':'Synthetic algebra'}
    with TestClient(create_app(tutor_service=service),base_url='http://127.0.0.1') as api:
        first = api.post('/api/v1/tutor',json=body)
        assert first.status_code == 200,first.text
        assert first.json()['feedback_text'] == 'Use the uploaded rule [1].'
        assert first.json()['verdict'] is None
        assert first.json()['citations'][0]['chunk_id'] == 'chunk'
        assert api.post('/api/v1/tutor',json=body).json() == first.json()
    assert provider.calls == 1


def test_injected_provider_failure_is_redacted_and_never_silently_retried(fixture):
    client, old, factory, payload, path, _ = fixture
    add_evidence(factory)
    provider = FakeProvider(fail=True)
    service = LocalTutorService(factory,'actor',path,provider=provider,require_snapshot=False)
    body = {**payload,'tutor_mode':'ASK','user_query':'Synthetic algebra'}
    with TestClient(create_app(tutor_service=service),base_url='http://127.0.0.1') as api:
        for _ in range(2):
            response = api.post('/api/v1/tutor',json=body)
            assert response.status_code == 503,response.text
            assert response.json()['code'] == 'PROVIDER_FAILED'
            assert 'private' not in response.text
            assert 'verdict' not in response.json()
    assert provider.calls == 1
    with factory() as db:
        assert db.query(ApiRequestReceipt).one().status == 'FAILED'
        assert db.query(ReasoningStep).count() == 0
