"""Compatibility alias for canonical recognition services."""
import sys
from importlib import import_module
sys.modules[__name__] = import_module("backend.application.recognition.semantic_canvas_builder")
