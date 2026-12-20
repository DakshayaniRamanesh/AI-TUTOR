"""Extraction boundaries: identity, unchanged signatures and pure imports."""
import inspect
import subprocess
import sys

import pytest

from app.services.reasoning import math_parser as legacy_parser
from app.services.reasoning import math_validator as legacy_validator
from backend.domain.reasoning import math_parser, math_validator
from app.services.tutoring import orchestrator
from shared.contracts.reasoning import ValidationResult


def test_legacy_and_production_callers_share_canonical_objects():
    assert legacy_parser.parse_math is math_parser.parse_math
    assert legacy_parser.ParsedMath is math_parser.ParsedMath
    assert legacy_validator.validate_transition is math_validator.validate_transition
    assert math_validator.ParsedMath is math_parser.ParsedMath
    assert orchestrator.parse_math is math_parser.parse_math
    assert orchestrator.ParsedMath is math_parser.ParsedMath
    assert orchestrator.validate_transition is math_validator.validate_transition
    assert math_parser.ParsedMath.__module__ == "backend.domain.reasoning.math_parser"
    assert inspect.signature(legacy_parser.parse_math) == inspect.signature(math_parser.parse_math)
    assert inspect.signature(legacy_validator.validate_transition) == inspect.signature(math_validator.validate_transition)
    assert type(legacy_validator.validate_transition(
        legacy_parser.parse_math("2x=4"), math_parser.parse_math("x=2"))) is ValidationResult


@pytest.mark.parametrize("namespace", ["backend.domain.reasoning", "app.services.reasoning"])
def test_fresh_import_blocks_infrastructure(namespace):
    # The canonical package must work even if the desktop namespace is absent.
    code = '''
import importlib.abc, sys, socket
preloaded = set(sys.modules)
denied = {'PyQt6', 'sqlalchemy', 'requests', 'httpx', 'google', 'groq',
          'manim', 'qdrant_client', 'shared.ai_client', 'backend.config'}
if NAMESPACE.startswith('backend.'):
    denied.add('app')
class DenyInfrastructure(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if any(fullname == name or fullname.startswith(name + '.') for name in denied):
            raise ImportError('Forbidden dependency: ' + fullname)
sys.meta_path.insert(0, DenyInfrastructure())
def blocked(*args, **kwargs):
    raise AssertionError('No sockets allowed')
socket.socket.connect = blocked
socket.socket.connect_ex = blocked
socket.create_connection = blocked
from importlib import import_module
parser = import_module(NAMESPACE + '.math_parser')
validator = import_module(NAMESPACE + '.math_validator')
result = validator.validate_transition(parser.parse_math('2x=4'), parser.parse_math('x=2'))
assert result.verdict.value == 'VALID', result.model_dump()
unexpected = [n for n in set(sys.modules) - preloaded
              if any(n == d or n.startswith(d + '.') for d in denied)]
assert not unexpected, unexpected
'''
    result = subprocess.run([sys.executable, "-B", "-c", "NAMESPACE=" + repr(namespace) + "\n" + code],
        capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
