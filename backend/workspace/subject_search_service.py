"""Compatibility alias for canonical subject retrieval."""
import sys
from importlib import import_module
sys.modules[__name__] = import_module("backend.infrastructure.retrieval.subject_search_service")
