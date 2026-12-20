"""Compatibility alias for backend.infrastructure.persistence.database."""
import sys
from importlib import import_module

sys.modules[__name__] = import_module("backend.infrastructure.persistence.database")
