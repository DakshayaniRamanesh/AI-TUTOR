"""Desktop pilot: real API/SQLite, synthetic data, injected connection failures."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event, get_ident

import pytest

from app.workers.local_tutor_transport import (
    LocalTutorTransport, TutorTransportError, select_step_processor,
)
from backend.infrastructure.persistence.learning import ReasoningStep
from shared.contracts.context import ContextRequest
from test_local_tutor_api import fixture


def settings(path):
    return {'KESTREL_DATA_ROOT': str(path.parent), 'KESTREL_API_ACTOR_ID': 'actor',
            'KESTREL_TUTOR_TRANSPORT': 'local-api'}


def adapter(client, service, path, calls):
    service.require_snapshot = True

    def post(port, route, body):
        calls.append((route, body['request_id'], get_ident()))
        response = client.post(route, json=body)
        return response.status_code, response.json()

    return LocalTutorTransport(settings(path), post), post


def test_flag_disabled_and_other_actions_keep_direct_path(fixture):
    _, direct, _, _, path, _ = fixture
    assert select_step_processor(direct, 'CHECK_STEP', {}) is direct
    assert isinstance(select_step_processor(direct, 'AUTO_CHECK', settings(path)), LocalTutorTransport)
    assert select_step_processor(direct, 'ASK', settings(path)) is direct
    assert isinstance(select_step_processor(direct, 'CHECK_STEP', settings(path)), LocalTutorTransport)


def test_worker_transport_preserves_verdict_anchors_and_request_identity(fixture):
    client, service, factory, payload, path, _ = fixture
    calls = []
    transport, _ = adapter(client, service, path, calls)
    request = ContextRequest.model_validate(payload)
    response = transport.process_request(request)
    assert response.request_id == request.request_id
    assert response.verdict.value == 'UNKNOWN'
    assert response.anchors[0].item_ids == ['ink-1']
    assert [route for route, _, _ in calls] == [
        '/api/v1/boards/snapshots/current', '/api/v1/boards/snapshots', '/api/v1/tutor',
    ]
    with factory() as db:
        assert db.query(ReasoningStep).count() == 1
    assert not list(path.parent.glob('desktop-tutor-pending-*.json'))


def test_server_unavailable_before_submission_creates_no_journal(fixture):
    _, _, factory, payload, path, _ = fixture

    def unavailable(*args):
        raise ConnectionRefusedError()

    with pytest.raises(TutorTransportError, match='did not return'):
        LocalTutorTransport(settings(path), unavailable).process_request(ContextRequest.model_validate(payload))
    assert not list(path.parent.glob('desktop-tutor-pending-*.json'))
    with factory() as db:
        assert db.query(ReasoningStep).count() == 0


def test_lost_success_response_survives_desktop_restart_without_a_second_write(fixture):
    client, service, factory, payload, path, _ = fixture
    calls = []
    transport, post = adapter(client, service, path, calls)

    def lose_reply(port, route, body):
        status, response = post(port, route, body)
        if route.endswith('/tutor'):
            assert status == 200
            raise TimeoutError()
        return status, response

    transport.post = lose_reply
    original = ContextRequest.model_validate(payload)
    with pytest.raises(TutorTransportError, match='unresolved'):
        transport.process_request(original)
    assert len(list(path.parent.glob('desktop-tutor-pending-*.json'))) == 1
    restarted = LocalTutorTransport(settings(path), post)
    with pytest.raises(TutorTransportError, match='No new request was sent'):
        restarted.process_request(original.model_copy(update={'request_id':'new-click'}))
    assert [route for route, _, _ in calls].count('/api/v1/tutor') == 1
    assert calls[-1][:2] == ('/api/v1/tutor/status', original.request_id)
    assert not list(path.parent.glob('desktop-tutor-pending-*.json'))
    with factory() as db:
        assert db.query(ReasoningStep).count() == 1


def test_unrecorded_lost_request_remains_unresolved(fixture):
    client, service, factory, payload, path, _ = fixture
    calls = []
    transport, post = adapter(client, service, path, calls)

    def lose_request(port, route, body):
        if route.endswith('/tutor'):
            raise TimeoutError()
        return post(port, route, body)

    transport.post = lose_request
    original = ContextRequest.model_validate(payload)
    with pytest.raises(TutorTransportError, match='unresolved'):
        transport.process_request(original)
    restarted = LocalTutorTransport(settings(path), post)
    with pytest.raises(TutorTransportError, match='unresolved'):
        restarted.process_request(original.model_copy(update={'request_id':'new-click'}))
    assert calls[-1][:2] == ('/api/v1/tutor/status', original.request_id)
    assert not any(route == '/api/v1/tutor' for route, _, _ in calls)
    with factory() as db:
        assert db.query(ReasoningStep).count() == 0


def test_concurrent_desktop_worker_cannot_bypass_the_original_request(fixture):
    client, service, factory, payload, path, _ = fixture
    calls = []
    transport, post = adapter(client, service, path, calls)
    started, release = Event(), Event()

    def slow(port, route, body):
        if route.endswith('/tutor'):
            started.set()
            assert release.wait(10)
        return post(port, route, body)

    transport.post = slow
    original = ContextRequest.model_validate(payload)
    with ThreadPoolExecutor() as pool:
        active = pool.submit(transport.process_request, original)
        try:
            assert started.wait(5)
            other = LocalTutorTransport(settings(path), post)
            with pytest.raises(TutorTransportError, match='already using'):
                other.process_request(original.model_copy(update={'request_id':'other-click'}))
        finally:
            release.set()
        assert active.result(timeout=8).request_id == original.request_id


def test_actual_qt_worker_runs_http_adapter_off_ui_thread_and_cancels_presentation(fixture):
    from PyQt6.QtCore import QPointF
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication
    from app.workers.tutor_worker import TutorWorker

    app = QApplication.instance() or QApplication([])
    client, service, factory, payload, path, _ = fixture
    ui_thread = get_ident()
    calls, results, finished = [], [], []
    accepted, release = Event(), Event()
    transport, post = adapter(client, service, path, calls)

    def pause_after_response(port, route, body):
        response = post(port, route, body)
        if route.endswith('/tutor'):
            accepted.set()
            assert release.wait(10)
        return response

    transport.post = pause_after_response
    worker = TutorWorker(ContextRequest.model_validate(payload), QPointF(0, 0), transport, ['ink-1'])
    worker.finished.connect(lambda *args: results.append(args))
    worker.completed.connect(lambda: finished.append(True))
    worker.start()
    try:
        assert accepted.wait(5)
        worker.requestInterruption()
    finally:
        release.set()
        assert worker.wait(5000)
        QTest.qWait(50)
    assert results == [] and finished == [True]
    assert calls and all(thread != ui_thread for _, _, thread in calls)
    with factory() as db:
        assert db.query(ReasoningStep).count() == 1



def test_auto_check_uses_the_api_and_keeps_its_canonical_response_mode(fixture):
    client, service, factory, payload, path, _ = fixture
    calls = []
    transport, _ = adapter(client, service, path, calls)
    auto = ContextRequest.model_validate({**payload, 'tutor_mode': 'AUTO_CHECK'})
    response = transport.process_request(auto)
    assert response.tutor_mode.value == 'AUTO_CHECK'
    assert response.verdict.value == 'UNKNOWN'
    assert response.anchors[0].item_ids == ['ink-1']
    assert calls[-1][:2] == ('/api/v1/tutor', auto.request_id)


def test_automatic_ink_event_cannot_poll_or_replace_an_ambiguous_manual_write(fixture):
    client, service, factory, payload, path, _ = fixture
    calls = []
    transport, post = adapter(client, service, path, calls)

    def lost(port, route, body):
        result = post(port, route, body)
        if route.endswith('/tutor'):
            assert result[0] == 200
            raise TimeoutError()
        return result

    transport.post = lost
    original = ContextRequest.model_validate(payload)
    with pytest.raises(TutorTransportError, match='unresolved'):
        transport.process_request(original)
    restarted = LocalTutorTransport(settings(path), post)
    before = list(calls)
    auto = original.model_copy(update={'tutor_mode': 'AUTO_CHECK', 'request_id': 'auto-later'})
    with pytest.raises(TutorTransportError, match='Use Check Step'):
        restarted.process_request(auto)
    assert calls == before
    assert len(list(path.parent.glob('desktop-tutor-pending-*.json'))) == 1
    with factory() as db:
        assert db.query(ReasoningStep).count() == 1
