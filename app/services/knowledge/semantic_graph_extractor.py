"""Compatibility alias for backend.application.knowledge.semantic_graph_extractor."""
import sys
from importlib import import_module
sys.modules[__name__] = import_module("backend.application.knowledge.semantic_graph_extractor")
