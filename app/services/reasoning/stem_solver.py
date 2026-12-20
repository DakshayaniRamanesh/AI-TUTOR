"""Legacy STEM exports; the Qt worker is imported only when explicitly requested."""
from backend.application.reasoning import stem_solver as _canonical

def __getattr__(name):
    if name == "StemSolverWorker":
        from app.workers.stem_solver_worker import StemSolverWorker
        return StemSolverWorker
    return getattr(_canonical, name)
