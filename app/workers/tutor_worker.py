"""Qt scheduling only; tutoring policy belongs to the canonical backend."""
from PyQt6.QtCore import QThread, pyqtSignal, QPointF


class TutorWorker(QThread):
    finished = pyqtSignal(object, QPointF, list)
    error = pyqtSignal(str)
    completed = pyqtSignal()

    def __init__(self, request, pos, orchestrator, source_stroke_ids, parent=None):
        super().__init__(parent)
        self.request = request.model_copy(deep=True)
        self.pos = QPointF(pos)
        self.orchestrator = orchestrator
        self.source_stroke_ids = list(source_stroke_ids)

    def run(self):
        try:
            if self.isInterruptionRequested():
                return
            response = self.orchestrator.process_request(self.request)
            if not self.isInterruptionRequested():
                self.finished.emit(response, self.pos, self.source_stroke_ids)
        except Exception as error:
            if not self.isInterruptionRequested():
                self.error.emit(str(error))
        finally:
            self.completed.emit()


class TutorAskWorker(QThread):
    finished = pyqtSignal(object)
    error = pyqtSignal(str)
    completed = pyqtSignal()

    def __init__(self, request, orchestrator, parent=None):
        super().__init__(parent)
        self.request = request.model_copy(deep=True)
        self.orchestrator = orchestrator

    def run(self):
        try:
            if self.isInterruptionRequested():
                return
            response = self.orchestrator.process_request(self.request)
            if not self.isInterruptionRequested():
                self.finished.emit(response)
        except Exception as error:
            if not self.isInterruptionRequested():
                self.error.emit(str(error))
        finally:
            self.completed.emit()
