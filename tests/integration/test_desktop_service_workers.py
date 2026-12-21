import threading
from types import SimpleNamespace

import pytest
from PyQt6.QtCore import QPointF
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from app.workers.tutor_worker import TutorWorker
from shared.contracts.context import ContextRequest
from shared.contracts.tutoring import TutorResponse


@pytest.fixture
def qt_app():
    app=QApplication.instance() or QApplication([])
    yield app


def test_tutor_worker_snapshots_request_and_suppresses_cancelled_result(qt_app):
    entered=threading.Event();release=threading.Event();success=[];completed=[]
    def process(request):
        entered.set();release.wait(5)
        return TutorResponse(request_id=request.request_id,feedback_text='Synthetic only')
    request=ContextRequest(request_id='worker-r',user_query='2x=4')
    worker=TutorWorker(request,QPointF(0,0),SimpleNamespace(process_request=process),['ink'])
    request.user_query='changed after dispatch'
    assert worker.request.user_query=='2x=4'
    worker.finished.connect(lambda *args:success.append(args))
    worker.completed.connect(lambda:completed.append(True))
    worker.start()
    try:
        assert entered.wait(2)
        worker.requestInterruption()
    finally:
        release.set();assert worker.wait(3000)
        QTest.qWait(30)
    assert success==[]
    assert completed==[True]


def test_cancelled_channel_is_stale_even_in_same_notebook(qt_app):
    from app.ui.main_window import MainWindow
    request=ContextRequest(request_id='r',notebook_id='same-board',attempt_id='same-attempt')
    state=SimpleNamespace(_active_requests={},_current_notebook_id='same-board',
        current_attempt_id='same-attempt',current_subject_id=None)
    assert MainWindow._is_request_stale(state,'check_step',request)


def test_stem_core_runs_without_provider_and_renders_headlessly(tmp_path,monkeypatch):
    from backend.application.reasoning import stem_solver
    monkeypatch.setattr(stem_solver,'PLOTS_DIR',str(tmp_path))
    assert stem_solver.to_pretty_math('x**2')=='x²'
    plot=stem_solver.generate_function_plot('x**2')
    assert plot
    assert (tmp_path / plot.split('\\')[-1].split('/')[-1]).read_bytes().startswith(b'\x89PNG')


def test_recognition_worker_cancel_does_not_emit_a_late_result(qt_app):
    from app.workers.recognition_worker import RecognitionWorker
    from backend.application.recognition.vision_recognizer import VisionRecognizer
    from shared.contracts.recognition import RecognitionRequest
    entered=threading.Event();release=threading.Event();results=[];completed=[]
    def execute(image):
        entered.set();release.wait(5)
        return {'text':'2x=4','content_type':'EQUATION','confidence':0.99}
    req=RecognitionRequest(request_id='cancelled-ocr',board_id='b',group_id='g',group_revision=1,
        source_stroke_ids=['ink'],image_b64='synthetic')
    worker=RecognitionWorker(VisionRecognizer(SimpleNamespace(execute=execute)),req)
    worker.success_emitted.connect(results.append)
    worker.failure_emitted.connect(results.append)
    worker.completed.connect(lambda:completed.append(True))
    worker.start()
    try:
        assert entered.wait(2)
        worker.requestInterruption()
    finally:
        release.set();assert worker.wait(3000);QTest.qWait(30)
    assert results==[] and completed==[True]


def test_close_guard_defers_destruction_of_a_running_thread(qt_app):
    from PyQt6 import sip
    from PyQt6.QtGui import QCloseEvent
    from app.services.tutoring.video_gen_client import ManimVideoPollWorker, _ACTIVE_WORKERS
    from app.ui.main_window import MainWindow
    entered=threading.Event();release=threading.Event();invalidated=[];retries=[]
    def process(request):
        entered.set();release.wait(5)
        return TutorResponse(request_id=request.request_id,feedback_text='Synthetic only')
    worker=TutorWorker(ContextRequest(request_id='close-r'),QPointF(0,0),
        SimpleNamespace(process_request=process),[])
    host=SimpleNamespace(findChildren=lambda kind:[worker],
        _clear_active_requests=lambda reason:invalidated.append(reason),close=lambda:retries.append(True))
    retired = ManimVideoPollWorker("media_disposed_fixture", "synthetic")
    sip.delete(retired)
    assert retired in _ACTIVE_WORKERS
    worker.start()
    try:
        assert entered.wait(2)
        event=QCloseEvent()
        MainWindow.closeEvent(host,event)
        assert not event.isAccepted()
        assert retired not in _ACTIVE_WORKERS
        assert worker.isInterruptionRequested()
    finally:
        release.set();assert worker.wait(3000);QTest.qWait(150)
    assert invalidated==['window_close'] and retries==[True]
