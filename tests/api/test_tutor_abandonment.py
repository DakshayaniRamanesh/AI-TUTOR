"""Explicit recovery preserves durable evidence and never replays an operation."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from fastapi.testclient import TestClient

from app.workers.local_tutor_transport import LocalTutorTransport, TutorTransportError
from backend.api.tutor import LocalTutorRequest
from backend.api.v1 import create_app
from backend.application.tutoring.local_api_service import LocalTutorService
from backend.infrastructure.persistence.api_state import ApiRequestReceipt
from backend.infrastructure.persistence.learning import ReasoningStep
from shared.contracts.context import ContextRequest
from test_local_tutor_api import fixture


TUTOR = '/api/v1/tutor'
STATUS = TUTOR + '/status'
ABANDON = TUTOR + '/abandon'
CONTINUE = TUTOR + '/continue'


@pytest.mark.parametrize('reserved', [False, True])
def test_abandon_before_execution_fences_late_delivery_and_rekeying(fixture, reserved):
    client, service, factory, body, path, _ = fixture
    if reserved:
        service.state.begin_request(LocalTutorRequest.model_validate(body), False)
    state = client.post(ABANDON, json=body)
    assert state.status_code == 200, state.text
    assert state.json()['state'] == 'ABANDONED'
    assert state.json()['abandonment'] == 'BEFORE_EXECUTION'
    assert client.post(ABANDON, json=body).json() == state.json()
    assert client.post(STATUS, json=body).json() == state.json()
    assert client.post(ABANDON, json={**body, 'user_query':'changed'}).status_code == 409
    assert client.post(ABANDON, json={**body, 'user_id':'other'}).status_code == 403
    for replay in (body, {**body, 'request_id':'replacement', 'tutor_mode':'AUTO_CHECK'}):
        assert client.post(TUTOR, json=replay).json()['code'] == 'REQUEST_ABANDONED'
    with factory() as db:
        assert db.query(ReasoningStep).count() == 0
    distinct = {**body, 'request_id':'different-work', 'user_query':'y=10', 'canvas_context':None}
    assert client.post(TUTOR, json=distinct).status_code == 200


def test_guarded_interruption_retains_write_and_quarantines_attempt(fixture, monkeypatch):
    client, service, factory, body, path, _ = fixture
    def interrupted(*args, **kwargs):
        raise RuntimeError('synthetic failure after writes')
    monkeypatch.setattr(service.state, 'finish_request', interrupted)
    assert client.post(TUTOR, json=body).status_code == 500
    restarted = LocalTutorService(factory, 'actor', path, require_snapshot=False)
    with TestClient(create_app(tutor_service=restarted), base_url='http://127.0.0.1') as api:
        state = api.post(ABANDON, json=body).json()
        assert state['state'] == 'ABANDONED' and state['abandonment'] == 'OUTCOME_UNCERTAIN'
        assert api.post(TUTOR, json=body).json()['code'] == 'REQUEST_ABANDONED'
        assert api.post(TUTOR, json={**body,'request_id':'new','user_query':'x=2'}).json()['code'] == 'ATTEMPT_UNCERTAIN'
    with factory() as db:
        receipt = db.query(ApiRequestReceipt).one()
        assert receipt.status == 'RUNNING'
        assert db.query(ReasoningStep).count() == 1


    with TestClient(create_app(tutor_service=restarted), base_url='http://127.0.0.1') as api:
        assert api.post(CONTINUE, json={**body, 'user_query': 'changed'}).status_code == 409
        assert api.post(CONTINUE, json={**body, 'user_id': 'foreign'}).status_code == 403
        reply = api.post(CONTINUE, json=body)
        assert reply.status_code == 200, reply.text
        assert api.post(CONTINUE, json=body).json() == reply.json()
        different_attempt = reply.json()['continuation_attempt_id']
        assert different_attempt != body['attempt_id']
        assert restarted.repo.get_or_create_active_attempt(body['session_id'], tutor_recovery=True) == different_attempt
        with factory() as db:
            from backend.infrastructure.persistence.learning import ProblemAttempt
            assert db.query(ReasoningStep).count() == 1
            assert db.get(ProblemAttempt, different_attempt).source_reference == body['attempt_id']
        same_intent = {**body, 'attempt_id':different_attempt, 'request_id':'copied-to-new-attempt'}
        result = api.post(TUTOR, json=same_intent)
        assert result.status_code == 409 and result.json()['code'] == 'REQUEST_ABANDONED'
        distinct = {**same_intent, 'user_query':'y=10', 'canvas_context':None, 'request_id':'different-attempt-work'}
        assert api.post(TUTOR, json=distinct).status_code == 200
    with factory() as db:
        assert db.query(ReasoningStep).count() == 2
        assert db.query(ReasoningStep).filter_by(attempt_id=body['attempt_id']).count() == 1


def test_legacy_pending_cannot_be_declared_stopped(fixture):
    client, service, factory, body, path, _ = fixture
    service.state.begin_request(LocalTutorRequest.model_validate(body), False)
    with factory() as db:
        db.query(ApiRequestReceipt).one().status = 'PENDING'
        db.commit()
    assert client.post(ABANDON, json=body).json()['code'] == 'LEGACY_REQUEST_UNCERTAIN'
    status = client.post(STATUS, json=body).json()
    assert status['state'] == 'UNRESOLVED' and status['error_code'] == 'LEGACY_REQUEST_UNCERTAIN'
    assert client.post(CONTINUE, json=body).json()['code'] == 'RECOVERY_NOT_AVAILABLE'
    replacement = service.repo.start_problem_attempt(body['session_id'])
    fenced = client.post(TUTOR, json={**body, 'request_id': 'new-id', 'attempt_id': replacement})
    assert fenced.status_code == 409 and fenced.json()['code'] == 'LEGACY_REQUEST_UNCERTAIN'
    with factory() as db:
        receipt = db.query(ApiRequestReceipt).one()
        assert receipt.status == 'PENDING' and receipt.abandonment is None


def test_completed_operation_survives_abandonment_request_while_live_work_cannot_be_abandoned(fixture, monkeypatch):
    client, service, factory, body, path, _ = fixture
    entered, release = Event(), Event()
    run = service.orchestrator.process_request
    def pause(request):
        entered.set()
        assert release.wait(10)
        return run(request)
    monkeypatch.setattr(service.orchestrator, 'process_request', pause)
    other = LocalTutorService(factory, 'actor', path, require_snapshot=False)
    with ThreadPoolExecutor() as pool, TestClient(create_app(tutor_service=other), base_url='http://127.0.0.1') as api:
        work = pool.submit(client.post, TUTOR, json=body)
        try:
            assert entered.wait(5)
            assert api.post(STATUS, json=body).json()['state'] == 'UNRESOLVED'
            assert api.post(ABANDON, json=body).json()['code'] == 'REQUEST_ACTIVE_OR_LOCKED'
        finally:
            release.set()
        response = work.result(timeout=8)
        settled = api.post(ABANDON, json=body).json()
        assert settled['state'] == 'COMPLETED' and settled['response'] == response.json()
    with factory() as db:
        assert db.query(ReasoningStep).count() == 1


def test_desktop_restart_abandons_original_without_deleting_evidence(fixture):
    client, service, factory, body, path, _ = fixture
    service.require_snapshot = True
    settings = {'KESTREL_DATA_ROOT': str(path.parent), 'KESTREL_API_ACTOR_ID': 'actor'}

    def post(port, route, data):
        reply = client.post(route, json=data)
        return reply.status_code, reply.json()

    def drop(port, route, data):
        if route == '/api/v1/tutor':
            raise TimeoutError()
        return post(port, route, data)

    req = ContextRequest.model_validate(body)
    with pytest.raises(TutorTransportError, match='unresolved'):
        LocalTutorTransport(settings, drop).process_request(req)
    assert len(list(path.parent.glob('desktop-tutor-pending-*.json'))) == 1
    response = LocalTutorTransport(settings, post).abandon_pending(
        ContextRequest(request_id='explicit-abandon', user_id='actor', tutor_mode='ASK'))
    assert 'before tutor work began' in response.feedback_text
    assert not list(path.parent.glob('desktop-tutor-pending-*.json'))
    with factory() as db:
        assert db.query(ApiRequestReceipt).one().request_id == body['request_id']
        assert db.query(ReasoningStep).count() == 0



def test_desktop_uncertain_continuation_recovers_a_lost_reply(fixture, monkeypatch):
    client, service, factory, body, path, _ = fixture
    service.require_snapshot = True
    settings = {'KESTREL_DATA_ROOT': str(path.parent), 'KESTREL_API_ACTOR_ID': 'actor'}
    finish = service.state.finish_request

    def interrupted(*args, **kwargs):
        raise RuntimeError('synthetic interruption after committed reasoning')

    monkeypatch.setattr(service.state, 'finish_request', interrupted)
    lost = False

    def post(port, route, data):
        nonlocal lost
        reply = client.post(route, json=data)
        if route == CONTINUE and not lost:
            lost = True
            assert reply.status_code == 200
            raise TimeoutError('continuation reply withheld after commit')
        return reply.status_code, reply.json()

    original = ContextRequest.model_validate(body)
    from backend.infrastructure.persistence.learning import ProblemAttempt
    with pytest.raises(TutorTransportError, match='unresolved'):
        LocalTutorTransport(settings, post).process_request(original)
    monkeypatch.setattr(service.state, 'finish_request', finish)
    action = original.model_copy(update={'request_id':'desktop-continue', 'tutor_mode':'ASK'})
    with pytest.raises(TutorTransportError, match='did not return'):
        LocalTutorTransport(settings, post).abandon_pending(action)
    assert len(list(path.parent.glob('desktop-tutor-pending-*.json'))) == 1
    fresh = service.repo.get_or_create_active_attempt(original.session_id, tutor_recovery=True)
    assert fresh != original.attempt_id
    reopened = action.model_copy(update={'attempt_id':fresh})
    result = LocalTutorTransport(settings, post).abandon_pending(reopened)
    assert result.attempt_id == fresh and 'different work' in result.feedback_text
    assert not list(path.parent.glob('desktop-tutor-pending-*.json'))
    with factory() as db:
        assert db.query(ProblemAttempt).filter_by(learning_session_id=original.session_id).count() == 2
        assert db.query(ReasoningStep).count() == 1
        receipt = db.query(ApiRequestReceipt).one()
        assert receipt.status == 'RUNNING' and receipt.abandonment == 'OUTCOME_UNCERTAIN'


def test_new_request_id_does_not_bypass_a_durable_reservation(fixture):
    client, service, factory, body, path, _ = fixture
    service.state.begin_request(LocalTutorRequest.model_validate(body), False)
    for candidate in ({**body, 'request_id':'new-id'},
                      {**body, 'request_id':'new-mode', 'tutor_mode':'AUTO_CHECK'}):
        reply = client.post(TUTOR, json=candidate)
        assert reply.status_code == 409 and reply.json()['code'] == 'REQUEST_PENDING'


def test_journal_lock_excludes_a_second_desktop_process(tmp_path):
    import subprocess
    import sys
    from app.workers.local_tutor_transport import _journal_lock

    journal = tmp_path / 'synthetic-desktop-journal.json'
    script = """
from pathlib import Path
import sys
from app.workers.local_tutor_transport import TutorTransportError, _journal_lock
try:
    with _journal_lock(Path(sys.argv[1])):
        print('acquired')
except TutorTransportError:
    print('busy')
"""
    with _journal_lock(journal):
        blocked = subprocess.run([sys.executable, '-c', script, str(journal)],
                                 capture_output=True, text=True, timeout=15, check=True)
        assert blocked.stdout.strip() == 'busy'
    available = subprocess.run([sys.executable, '-c', script, str(journal)],
                               capture_output=True, text=True, timeout=15, check=True)
    assert available.stdout.strip() == 'acquired'
