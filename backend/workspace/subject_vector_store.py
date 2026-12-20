"""Compatibility alias for canonical subject vector storage."""
import sys
from importlib import import_module
sys.modules[__name__] = import_module("backend.infrastructure.retrieval.subject_vector_store")
