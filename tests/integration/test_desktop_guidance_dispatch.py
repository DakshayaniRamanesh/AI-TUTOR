"""Offscreen tests of the actual Ask bar dispatch and bubble callback."""
from types import MethodType, SimpleNamespace

import pytest
from PyQt6.QtCore import QPointF
from PyQt6.QtWidgets import QApplication

from app.workers.local_tutor_transport import LocalTutorTransport
from shared.contracts.tutoring import CitationChip, TutorResponse


@pytest.mark.parametrize(('question', 'mode'), [('What is the rule?', 'ASK'), ('Explain this rule', 'EXPLAIN')])
@pytest.mark.parametrize('enabled', [False, True])
def test_existing_ask_dispatch_use_of_identity_and_bubble(fixture_factory, monkeypatch, question, mode, enabled):
    host, worker, bubble, direct = fixture_factory(monkeypatch, question, enabled)
    assert worker.request.tutor_mode == mode
    assert isinstance(worker.processor, LocalTutorTransport) if enabled else worker.processor is direct
    assert worker.request.canvas_revision == (7 if enabled else None)
    assert worker.request.user_id == ('actor' if enabled else None)
    assert worker.request.canvas_context is None
    assert worker.request.session_id == 'session' and worker.request.attempt_id == 'attempt'
    worker.finished.emit(TutorResponse(
        request_id=worker.request.request_id, tutor_mode=mode, feedback_text='Synthetic answer',
        spoken_text='Synthetic narration', socratic_hints=['Synthetic hint'],
        citations=[CitationChip(material_id='material', chunk_id='chunk', page_number=2)],
    ))
    assert bubble.updates[0][1]['full_solution'] == 'Synthetic answer'
    assert bubble.updates[0][1]['spoken_text'] == 'Synthetic narration'
    assert bubble.updates[0][1]['citations'][0]['page_number'] == 2
    assert bubble.updates[0][1]['verdict'] is None


@pytest.mark.parametrize('signal', ['finished', 'error'])
def test_old_error_or_success_never_updates_a_bubble(fixture_factory, monkeypatch, signal):
    host, worker, bubble, _ = fixture_factory(monkeypatch, 'Explain this rule', True)
    host.scene.revision += 1
    getattr(worker, signal).emit(TutorResponse(
        request_id=worker.request.request_id, tutor_mode='EXPLAIN', feedback_text='Late answer',
    ) if signal == 'finished' else 'Late error')
    assert not bubble.updates and bubble not in host.scene.items


@pytest.fixture
def fixture_factory():
    qt = QApplication.instance() or QApplication([])
    from app.ui import main_window
    from app.workers import tutor_worker
    from app.ui.items.interactive_widgets import dynamic_builder

    class Signal:
        def __init__(self):
            self.callbacks = []
        def connect(self, callback):
            self.callbacks.append(callback)
        def emit(self, *args):
            for callback in self.callbacks:
                callback(*args)

    class Bubble:
        def __init__(self, **kwargs):
            self.updates = []
            self.bubble = SimpleNamespace(citation_clicked=Signal())
            self.parent_scene = None
        def setPos(self, pos):
            pass
        def scene(self):
            return self.parent_scene
        def update_solution(self, *args):
            self.updates.append(args)

    class Worker:
        def __init__(self, request, processor, parent):
            self.request, self.processor = request, processor
            self.finished, self.error, self.completed = Signal(), Signal(), Signal()
        def start(self):
            pass

    class Scene:
        revision = 7
        def __init__(self):
            self.items = []
        def addItem(self, bubble):
            self.items.append(bubble)
            bubble.parent_scene = self
        def removeItem(self, bubble):
            self.items.remove(bubble)
            bubble.parent_scene = None

    def make(monkeypatch, question, enabled):
        monkeypatch.setenv('KESTREL_TUTOR_TRANSPORT', 'local-api' if enabled else 'direct')
        monkeypatch.setattr(main_window, 'AnswerBubble', Bubble)
        monkeypatch.setattr(tutor_worker, 'TutorAskWorker', Worker)
        monkeypatch.setattr(dynamic_builder, 'match_instant_interactive_preset', lambda _: None)
        monkeypatch.setattr(dynamic_builder, 'is_interactive_build_request', lambda _: False)
        direct = object()
        host = SimpleNamespace(
            _active_requests={}, _solver_workers=[], current_user_id='actor', current_subject_id='subject',
            _current_notebook_id='board', current_learning_session_id='session', current_attempt_id='attempt',
            tutor_orchestrator=direct, scene=Scene(), _on_citation_clicked=lambda *_: None,
            view=SimpleNamespace(mapToScene=lambda pos: pos,
                viewport=lambda: SimpleNamespace(rect=lambda: SimpleNamespace(center=lambda: QPointF(2, 2)))),
            _find_non_overlapping_pos=lambda position, **kwargs: position,
        )
        for name in ('_register_active_request', '_complete_active_request', '_is_request_stale', '_discard_tutor_bubble'):
            setattr(host, name, MethodType(getattr(main_window.MainWindow, name), host))
        main_window.MainWindow._on_stem_question_asked(host, question, QPointF(2, 2))
        return host, host._solver_workers[0], host.scene.items[0], direct
    yield make


def test_explicit_recovery_command_reuses_the_existing_bubble(fixture_factory, monkeypatch):
    host, worker, bubble, _ = fixture_factory(monkeypatch, '/abandon-tutor', True)
    assert worker.processor.process_request.__name__ == 'abandon_pending'
    worker.finished.emit(TutorResponse(request_id=worker.request.request_id, tutor_mode='ASK',
                                      feedback_text='No operation was abandoned.'))
    assert bubble.updates == [('Tutor recovery', 'No operation was abandoned.')]
