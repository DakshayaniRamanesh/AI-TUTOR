"""Compatibility alias for backend.infrastructure.providers.handwriting_ocr."""
import sys
from importlib import import_module
sys.modules[__name__] = import_module("backend.infrastructure.providers.handwriting_ocr")
