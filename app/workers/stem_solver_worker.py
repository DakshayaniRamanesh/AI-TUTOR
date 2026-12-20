"""Desktop adapter for the canonical STEM service."""
from backend.application.reasoning.stem_solver import solve_stem_question
from PyQt6.QtCore import QThread, pyqtSignal

class StemSolverWorker(QThread):
    finished = pyqtSignal(str, dict)

    def __init__(self, question: str, mode: str = "study", parent=None):
        super().__init__(parent)
        self.question = question
        self.mode = mode

    def run(self):
        res = solve_stem_question(self.question, mode=self.mode)
        self.finished.emit(self.question, res)

