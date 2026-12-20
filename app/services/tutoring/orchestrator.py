"""Compatibility alias for backend.application.tutoring.orchestrator."""
import sys
from importlib import import_module
sys.modules[__name__] = import_module("backend.application.tutoring.orchestrator")
