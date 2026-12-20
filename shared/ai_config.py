"""Compatibility alias for canonical provider configuration/client."""
import sys
from importlib import import_module
sys.modules[__name__] = import_module("backend.infrastructure.providers.ai_config")
