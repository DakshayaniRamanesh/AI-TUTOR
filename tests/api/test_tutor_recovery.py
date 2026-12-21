"""Receipt reconciliation through ASGI against disposable SQLite."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from fastapi.testclient import TestClient

from backend.api.tutor import LocalTutorRequest
from backend.api.v1 import create_app
from backend.application.tutoring.local_api_service import LocalTutorService
from backend.infrastructure.persistence.api_state import ApiBoardSnapshot, ApiRequestReceipt
from backend.infrastructure.persistence.learning import ReasoningStep, ValidationEvent
from shared.contracts.reasoning import ValidationResult, ValidationVerdict
from test_local_tutor_api import fixture
from test_tutor_receipts import add_evidence, publish


STATUS = '/api/v1/tutor/status'
TUTOR = '/api/v1/tutor'


def forbid_execution(*args, **kwargs):
    pytest.fail('Receipt reconciliation re-executed tutoring')


def test_read_only_status_is_opt_in_and_does_not_reserve(fixture):
    client, service, factory, body, path, _ = fixture
    with TestClient(create_app(), base_url='http://127.0.0.1') as default:
        assert default.post(STATUS, json=body).status_code == 404
    response = client.post(STATUS, json=body)
    assert response.status_code == 200
    assert response.json()['state'] == 'NOT_RECORDED'
    assert response.json()['retryable'] is False
    with factory() as db:
        assert db.query(ApiRequestReceipt).count() == 0


def test_completed_status_after_restart_reports_the_original_context(fixture, monkeypatch):
    client, service, factory, body, path, _ = fixture
    service.require_snapshot = True
    token = publish(client, body)
    request = {**body, **token}
    result = client.post(TUTOR, json=request)
    assert result.status_code == 200, result.text
    newer = {**body, 'request_id': 'publication-2', 'canvas_revision': 8,
             'canvas_context': {**body['canvas_context'], 'canvas_revision': 8}}
    publish(client, newer, request_id='publication-2', expected_snapshot_id=token['snapshot_id'])
    restarted = LocalTutorService(factory, 'actor', path)
    monkeypatch.setattr(restarted.orchestrator, 'process_request', forbid_execution)
    with TestClient(create_app(tutor_service=restarted), base_url='http://127.0.0.1') as api:
        status = api.post(STATUS, json=request)
        assert status.status_code == 200, status.text
        state = status.json()
        assert state['state'] == 'COMPLETED'
        assert state['response'] == result.json()
        for key in ('snapshot_id', 'canvas_revision', 'semantic_block_id', 'group_revision'):
            assert state[key] == request[key]
        assert api.post(TUTOR, json=request).json() == result.json()
        assert api.post(STATUS, json={**request, 'group_revision': 2}).status_code == 409
        assert api.post(STATUS, json={**request, 'user_query': 'x=2'}).status_code == 409
        foreign = api.post(STATUS, json={**request, 'user_id': 'other'})
        missing = api.post(STATUS, json={**request, 'attempt_id': 'missing'})
        assert foreign.status_code == missing.status_code == 403
        assert foreign.json() == missing.json()
    with factory() as db:
        assert db.query(ReasoningStep).count() == 1


@pytest.mark.parametrize('point', ['before_work', 'after_writes', 'after_receipt_commit'])
def test_interruption_never_causes_reexecution(fixture, monkeypatch, point):
    client, service, factory, body, path, _ = fixture
    if point == 'before_work':
        service.state.begin_request(LocalTutorRequest.model_validate(body), False)
    else:
        finish = service.state.finish_request

        def interrupted(*args, **kwargs):
            if point == 'after_receipt_commit':
                finish(*args, **kwargs)
            raise RuntimeError('simulated receipt boundary interruption')

        monkeypatch.setattr(service.state, 'finish_request', interrupted)
        assert client.post(TUTOR, json=body).status_code == 500
    restarted = LocalTutorService(factory, 'actor', path, require_snapshot=False)
    monkeypatch.setattr(restarted.orchestrator, 'process_request', forbid_execution)
    with TestClient(create_app(tutor_service=restarted), base_url='http://127.0.0.1') as api:
        status = api.post(STATUS, json=body).json()
        again = api.post(TUTOR, json=body)
        if point == 'after_receipt_commit':
            assert status['state'] == 'COMPLETED'
            assert again.json() == status['response']
        else:
            assert status['state'] == 'UNRESOLVED' and status['error_code'] == 'REQUEST_PENDING'
            assert again.status_code == 409
    with factory() as db:
        assert db.query(ReasoningStep).count() == db.query(ValidationEvent).count() == (point != 'before_work')


def test_pending_status_is_visible_during_execution_and_blocks_another_service(fixture, monkeypatch):
    client, service, factory, body, path, _ = fixture
    entered, release = Event(), Event()
    run = service.orchestrator.process_request

    def wait(request):
        entered.set()
        assert release.wait(timeout=15)
        return run(request)

    monkeypatch.setattr(service.orchestrator, 'process_request', wait)
    another = LocalTutorService(factory, 'actor', path, require_snapshot=False)
    monkeypatch.setattr(another.orchestrator, 'process_request', forbid_execution)
    with ThreadPoolExecutor() as pool, TestClient(
        create_app(tutor_service=another), base_url='http://127.0.0.1',
    ) as other:
        in_progress = pool.submit(client.post, TUTOR, json=body)
        try:
            assert entered.wait(timeout=5)
            status = pool.submit(client.post, STATUS, json=body).result(timeout=5)
            assert status.json()['state'] == 'UNRESOLVED'
            assert other.post(TUTOR, json=body).json()['code'] == 'REQUEST_PENDING'
        finally:
            release.set()
        assert in_progress.result(timeout=5).status_code == 200
        assert other.post(STATUS, json=body).json()['state'] == 'COMPLETED'


def test_known_preexecution_rejections_are_distinct(fixture, monkeypatch):
    client, service, factory, body, path, _ = fixture
    payload = {**body, 'tutor_mode': 'ASK'}
    monkeypatch.setattr(service.orchestrator, 'process_request', forbid_execution)
    # A durable negative receipt from the previous provider-required policy.
    service.state.begin_request(LocalTutorRequest.model_validate(payload), False)
    service.state.finish_request(LocalTutorRequest.model_validate(payload), error_code='PROVIDER_NOT_CONFIGURED')
    assert client.post(TUTOR, json=payload).status_code == 503
    status = client.post(STATUS, json=payload).json()
    assert status['state'] == 'REJECTED' and status['error_code'] == 'PROVIDER_NOT_CONFIGURED'


@pytest.mark.parametrize('mode', ['ASK', 'EXPLAIN'])
def test_provider_timeout_is_unresolved_and_redacted(fixture, mode):
    client, old, factory, body, path, _ = fixture
    add_evidence(factory)

    class TimeoutProvider:
        calls = 0

        def generate_content(self, *args, **kwargs):
            self.calls += 1
            raise TimeoutError('synthetic provider diagnostic')

    provider = TimeoutProvider()
    service = LocalTutorService(factory, 'actor', path, provider=provider, require_snapshot=False)
    payload = {**body, 'tutor_mode': mode, 'user_query': 'Synthetic algebra'}
    with TestClient(create_app(tutor_service=service), base_url='http://127.0.0.1') as api:
        assert api.post(TUTOR, json=payload).status_code == 503
        response = api.post(STATUS, json=payload)
        assert response.json()['state'] == 'UNRESOLVED'
        assert response.json()['error_code'] == 'PROVIDER_FAILED'
        assert 'diagnostic' not in response.text and response.json()['response'] is None
        assert api.post(TUTOR, json=payload).status_code == 503
    assert provider.calls == 1


def test_snapshot_binds_group_and_does_not_accept_an_older_revision(fixture):
    client, service, factory, body, path, _ = fixture
    service.require_snapshot = True
    token = publish(client, body)
    assert client.post(TUTOR, json={**body, **token, 'group_revision': 2}).status_code == 409
    older = {**body, 'request_id': 'older-publication', 'canvas_revision': 6,
             'canvas_context': {**body['canvas_context'], 'canvas_revision': 6},
             'expected_snapshot_id': token['snapshot_id']}
    assert client.post('/api/v1/boards/snapshots', json=older).status_code == 409
    assert client.post(TUTOR, json={**body, **token}).status_code == 200


def test_precheckpoint_snapshot_requires_republication_for_new_work(fixture):
    client, service, factory, body, path, _ = fixture
    service.require_snapshot = True
    token = publish(client, body)
    # Simulate the earlier format, which stored only the canvas document.
    import json
    with factory() as db:
        stored = db.get(ApiBoardSnapshot, token['snapshot_id'])
        stored.context_json = json.dumps(body['canvas_context'])
        db.commit()
    assert client.post(TUTOR, json={**body, **token}).status_code == 409
    fresh = publish(client, body, request_id='publication-2', expected_snapshot_id=token['snapshot_id'])
    assert client.post(TUTOR, json={**body, **fresh}).status_code == 200


def test_internal_validator_failure_does_not_persist_a_math_unknown(fixture, monkeypatch):
    client, service, factory, body, path, _ = fixture
    assert client.post(TUTOR, json=body).status_code == 200
    from backend.application.tutoring import orchestrator
    monkeypatch.setattr(orchestrator, 'validate_transition', lambda *args, **kwargs:
        ValidationResult(step_id='fake', verdict=ValidationVerdict.UNKNOWN,
                         explanation='Validation failed: synthetic internal diagnostic'))
    next_body = {**body, 'request_id': 'second', 'user_query': 'x=2', 'canvas_context': None}
    failed = client.post(TUTOR, json=next_body)
    assert failed.status_code == 500 and 'diagnostic' not in failed.text
    assert client.post(STATUS, json=next_body).json()['state'] == 'UNRESOLVED'
    with factory() as db:
        assert db.query(ReasoningStep).count() == db.query(ValidationEvent).count() == 1



def test_owned_completed_receipt_is_visible_after_session_ends(fixture):
    client, service, factory, body, path, _ = fixture
    from backend.infrastructure.persistence.learning import LearningSession, SessionStatus
    completed = client.post(TUTOR, json=body).json()
    with factory() as db:
        db.get(LearningSession, body['session_id']).status = SessionStatus.COMPLETED
        db.commit()
    status = client.post(STATUS, json=body)
    assert status.status_code == 200 and status.json()['response'] == completed
    assert client.post(TUTOR, json=body).status_code == 409


def test_group_rejected_before_work_has_a_stable_receipt(fixture):
    client, service, factory, body, path, _ = fixture
    assert client.post(TUTOR, json={**body, 'group_revision': 3}).status_code == 200
    stale = {**body, 'request_id': 'stale-group', 'group_revision': 2}
    for _ in range(2):
        assert client.post(TUTOR, json=stale).json()['code'] == 'CONTEXT_CONFLICT'
    status = client.post(STATUS, json=stale).json()
    assert status['state'] == 'REJECTED' and status['error_code'] == 'CONTEXT_CONFLICT'
    with factory() as db:
        assert db.query(ReasoningStep).count() == 1
