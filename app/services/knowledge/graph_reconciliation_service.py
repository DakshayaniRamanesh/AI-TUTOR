"""Compatibility alias for backend.application.knowledge.graph_reconciliation_service."""
import sys
from importlib import import_module
sys.modules[__name__] = import_module("backend.application.knowledge.graph_reconciliation_service")
