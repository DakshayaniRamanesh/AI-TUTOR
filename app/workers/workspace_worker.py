"""Thread boundary for optional desktop workspace requests."""
from PyQt6.QtCore import QThread, pyqtSignal
from .workspace_client import WorkspaceClientError


class WorkspaceWorker(QThread):
    result = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(self, action, parent=None):
        super().__init__(parent)
        self.action = action

    def run(self):
        try:
            if self.isInterruptionRequested():
                return
            result = self.action()
            if not self.isInterruptionRequested():
                self.result.emit(result)
        except Exception as error:
            if not self.isInterruptionRequested():
                self.error.emit(str(error) if isinstance(error, WorkspaceClientError)
                                else 'The local workspace operation could not be completed.')
