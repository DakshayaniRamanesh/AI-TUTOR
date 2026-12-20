"""Compatibility alias for backend.infrastructure.persistence.learning."""
import sys
from importlib import import_module

sys.modules[__name__] = import_module("backend.infrastructure.persistence.learning")
