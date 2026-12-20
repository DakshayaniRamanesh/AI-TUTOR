"""Compatibility alias for backend.application.knowledge.tag_graph_parser."""
import sys
from importlib import import_module
sys.modules[__name__] = import_module("backend.application.knowledge.tag_graph_parser")
