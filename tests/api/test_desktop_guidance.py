"""Offline guidance parity and asynchronous desktop transport."""
import builtins
from threading import Event, get_ident

import pytest

from app.workers.local_tutor_transport import (
    LocalTutorTransport, TutorTransportError, select_guidance_processor,
)
from backend.api.tutor import LocalTutorRequest
from backend.infrastructure.persistence.learning import ReasoningStep
from shared.contracts.context import ContextRequest
from test_local_tutor_api import fixture
from test_tutor_receipts import add_evidence


def settings(path):
    return {'KESTREL_DATA_ROOT': str(path.parent), 'KESTREL_API_ACTOR_ID': 'actor',
            'KESTREL_TUTOR_TRANSPORT': 'local-api'}


def bridge(client, calls):
    def post(port, route, body):
        calls.append((route, body, get_ident()))
        result = client.post(route, json=body)
        return result.status_code, result.json()
    return post


@pytest.mark.parametrize('evidence', [False, True])
@pytest.mark.parametrize('mode', ['ASK', 'EXPLAIN'])
def test_offline_guidance_preserves_citations_without_importing_a_provider(fixture, monkeypatch, evidence, mode):
    client, service, factory, body, path, _ = fixture
    if evidence:
        add_evidence(factory)
    request = {**body, 'tutor_mode': mode,
               'user_query': 'Synthetic algebra' if evidence else '2x=4'}
    imported = builtins.__import__
    def guarded(name, *args, **kwargs):
        if name.endswith('.ai_client') or name in {'openai', 'google.genai', 'google.generativeai'}:
            pytest.fail('Offline guidance imported an implicit provider')
        return imported(name, *args, **kwargs)
    monkeypatch.setattr(builtins, '__import__', guarded)
    direct = service.orchestrator.process_request(LocalTutorRequest.model_validate(request))
    response = client.post('/api/v1/tutor', json=request)
    assert response.status_code == 200, response.text
    actual = response.json()
    assert actual['source_mode'] == 'OFFLINE_LOCAL'
    assert actual['verdict'] is None and actual['tutor_mode'] == mode
    assert actual['anchors'][0]['item_ids'] == ['ink-1']
    assert actual['spoken_text'] and actual['socratic_hints']
    assert actual['feedback_text'] == direct.feedback_text
    assert actual['citations'] == [c.model_dump(mode='json') for c in direct.citations]
    if evidence:
        assert actual['feedback_text'].startswith('Offline excerpt from Synthetic algebra')
        assert actual['citations'][0]['material_id'] == 'material'
        assert actual['citations'][0]['page_number'] == 2
        assert actual['citations'][0]['chunk_id'] == 'chunk'
    else:
        assert 'isolate' in actual['feedback_text']
    with factory() as db:
        assert db.query(ReasoningStep).count() == 0


@pytest.mark.parametrize('mode', ['ASK', 'EXPLAIN'])
def test_desktop_guidance_uses_opt_in_transport_and_owns_native_context(fixture, mode):
    client, service, _, body, path, _ = fixture
    direct = service.orchestrator
    assert select_guidance_processor(direct, mode, {}) is direct
    assert isinstance(select_guidance_processor(direct, mode, settings(path)), LocalTutorTransport)
    service.require_snapshot = True
    calls = []
    request = ContextRequest.model_validate({**body, 'tutor_mode':mode, 'canvas_context':None})
    result = LocalTutorTransport(settings(path), bridge(client, calls)).process_request(request)
    assert result.request_id == request.request_id and result.tutor_mode.value == mode
    assert result.canvas_revision == request.canvas_revision and result.source_mode == 'OFFLINE_LOCAL'
    assert calls[-1][1]['canvas_context'] is None
    assert calls[-1][1]['snapshot_id']
    assert calls[-1][1]['attempt_id'] == request.attempt_id


def test_missing_owned_context_is_rejected_before_server_access(fixture):
    _, _, _, body, path, _ = fixture
    request = ContextRequest.model_validate({**body,'notebook_id':None,'tutor_mode':'ASK'})
    def forbidden(*args):
        pytest.fail('Sent an unsaved canvas to the API')
    with pytest.raises(TutorTransportError, match='Open a notebook'):
        LocalTutorTransport(settings(path), forbidden).process_request(request)


def test_ask_and_step_checks_share_the_same_interruption_fence(fixture):
    client, service, _, body, path, _ = fixture
    service.require_snapshot = True
    calls = []
    post = bridge(client, calls)
    def lost(port, route, payload):
        result = post(port, route, payload)
        if route == '/api/v1/tutor':
            raise TimeoutError()
        return result
    request = ContextRequest.model_validate({**body,'tutor_mode':'ASK','canvas_context':None})
    with pytest.raises(TutorTransportError, match='unresolved'):
        LocalTutorTransport(settings(path), lost).process_request(request)
    for mode in ('AUTO_CHECK', 'CHECK_STEP'):
        other = request.model_copy(update={'tutor_mode':mode,'request_id':'not-submitted-' + mode})
        with pytest.raises(TutorTransportError):
            LocalTutorTransport(settings(path), post).process_request(other)
    assert sum(route == '/api/v1/tutor' for route, _, _ in calls) == 1
    assert calls[-1][0].endswith('/status') and calls[-1][1]['request_id'] == request.request_id


def test_mismatched_returned_mode_never_reaches_presentation(fixture):
    client, service, _, body, path, _ = fixture
    service.require_snapshot = True
    calls = []
    post = bridge(client, calls)
    def mismatched(port, route, payload):
        status, result = post(port, route, payload)
        if route == '/api/v1/tutor' and status == 200:
            result['tutor_mode'] = 'EXPLAIN'
        return status, result
    request = ContextRequest.model_validate({**body,'tutor_mode':'ASK'})
    with pytest.raises(TutorTransportError, match='unresolved'):
        LocalTutorTransport(settings(path), mismatched).process_request(request)
    assert list(path.parent.glob('desktop-tutor-pending-*.json'))


@pytest.mark.parametrize('mode', ['ASK', 'EXPLAIN'])
def test_guidance_worker_cancellation_suppresses_accepted_response(fixture, mode):
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication
    from app.workers.tutor_worker import TutorAskWorker

    app = QApplication.instance() or QApplication([])
    client, service, _, body, path, _ = fixture
    service.require_snapshot = True
    calls, replies, errors, complete = [], [], [], []
    accepted, release = Event(), Event()
    post = bridge(client, calls)
    def pause(port, route, payload):
        result = post(port, route, payload)
        if route == '/api/v1/tutor':
            accepted.set()
            assert release.wait(7)
        return result
    request = ContextRequest.model_validate({**body, 'tutor_mode':mode})
    worker = TutorAskWorker(request, LocalTutorTransport(settings(path), pause))
    worker.finished.connect(replies.append)
    worker.error.connect(errors.append)
    worker.completed.connect(lambda: complete.append(True))
    worker.start()
    try:
        assert accepted.wait(5)
        worker.requestInterruption()
    finally:
        release.set()
        assert worker.wait(5000)
        QTest.qWait(50)
    assert not replies and not errors and complete == [True]
    assert calls and all(thread != get_ident() for _, _, thread in calls)



def test_explain_cannot_replace_an_unresolved_check_step(fixture):
    client, service, _, body, path, _ = fixture
    service.require_snapshot = True
    calls = []
    post = bridge(client, calls)
    def lost(port, route, payload):
        result = post(port, route, payload)
        if route == '/api/v1/tutor':
            assert result[0] == 200
            raise TimeoutError()
        return result
    request = ContextRequest.model_validate(body)
    with pytest.raises(TutorTransportError, match='unresolved'):
        LocalTutorTransport(settings(path), lost).process_request(request)
    other = request.model_copy(update={'tutor_mode':'EXPLAIN', 'request_id':'not-submitted-explain'})
    with pytest.raises(TutorTransportError, match='No new request'):
        LocalTutorTransport(settings(path), post).process_request(other)
    assert sum(route == '/api/v1/tutor' for route, _, _ in calls) == 1
    assert calls[-1][0].endswith('/status') and calls[-1][1]['request_id'] == request.request_id
