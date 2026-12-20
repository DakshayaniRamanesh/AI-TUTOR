"""Compatibility alias for backend.infrastructure.providers.image_extraction."""
import sys
from importlib import import_module
sys.modules[__name__] = import_module("backend.infrastructure.providers.image_extraction")
