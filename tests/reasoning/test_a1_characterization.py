"""Pre-extraction behavior; limitations belong in the separate defect suite."""
import inspect
import json
import subprocess
import sys

import pytest
import sympy

from app.services.reasoning import math_validator
from app.services.reasoning.math_parser import ParsedMath, parse_math
from app.services.reasoning.math_validator import validate_transition
from shared.contracts.reasoning import ValidationResult, ValidationVerdict


@pytest.mark.parametrize("text", ["", " \t\n"])
def test_empty_input_fields(text):
    result = parse_math(text)
    assert result.model_dump() == dict(is_valid=False, is_equation=False,
        lhs=None, rhs=None, expr=None, raw_text=text, error_message="Empty input")


@pytest.mark.parametrize("text,normal", [
    ("x−2", "x-2"), ("x–2", "x-2"), ("2×x", "2*x"),
    ("2·x", "2*x"), ("x÷2", "x/2"), (r"2\times x", "2*x"),
    (r"2\cdot x", "2*x"), (r"x\div 2", "x/2"),
    (r"\left(x+1\right)", "(x+1)"), ("x²", "x^2"),
    (r"\frac{x}{2}", "x/2"), (" 2×x = 4 ", "2*x=4"),
])
def test_normalization_and_raw_text(text, normal):
    actual, expected = parse_math(text), parse_math(normal)
    assert actual.is_valid and expected.is_valid
    assert actual.raw_text == text
    assert actual.is_equation == expected.is_equation
    for field in ("lhs", "rhs") if actual.is_equation else ("expr",):
        assert sympy.simplify(getattr(actual, field) - getattr(expected, field)) == 0
    assert actual.error_message is None
    if actual.is_equation:
        assert actual.expr is None
    else:
        assert actual.lhs is actual.rhs is None


def test_malformed_expression_retains_input():
    result = parse_math("x + (")
    assert not result.is_valid
    assert result.raw_text == "x + ("
    assert result.error_message
    assert result.expr is result.lhs is result.rhs is None


@pytest.mark.parametrize("previous,current,verdict,explanation", [
    ("2x+6", "2*(x+3)", "VALID", "Expressions are equivalent."),
    ("2x+6", "2x+5", "INVALID", "Expressions are not equivalent."),
    ("2x=4", "x=2", "VALID", "Solution sets are identical."),
    ("x=2", "x=3", "INVALID", "Wait, that doesn't mathematically follow from the previous step."),
    ("x", "x=2", "INVALID", "Cannot compare an expression directly to an equation."),
    ("4=4", "2+2=4", "VALID", "Numeric statements are equivalent."),
    ("4=4", "4=5", "INVALID", "Numeric statements are not equivalent."),
    ("x+y=2", "x=2-y", "UNKNOWN", "Multi-variable equations are not fully supported yet."),
    ("x=", "x=2", "UNKNOWN", "One or both expressions could not be parsed safely."),
    ("x=2", "x=", "UNKNOWN", "One or both expressions could not be parsed safely."),
])
def test_result_contract(previous, current, verdict, explanation):
    result = validate_transition(parse_math(previous), parse_math(current), "step-a1")
    assert type(result) is ValidationResult
    assert json.loads(result.model_dump_json()) == dict(step_id="step-a1",
        verdict=verdict, explanation=explanation, schema_version="1.0.0")


@pytest.mark.parametrize("error,message", [
    (NotImplementedError(), "SymPy cannot solve this equation."),
    (RuntimeError("controlled A1 failure"), "Validation failed: controlled A1 failure"),
])
def test_validation_exception_is_unknown(monkeypatch, error, message):
    previous, current = parse_math("x=2"), parse_math("2x=4")
    def fail(*args, **kwargs):
        raise error
    monkeypatch.setattr(math_validator.sympy, "solveset", fail)
    result = validate_transition(previous, current, "exception-step")
    assert result.verdict is ValidationVerdict.UNKNOWN
    assert result.step_id == "exception-step"
    assert result.explanation == message


def test_public_signatures_and_default_identity():
    parser = inspect.signature(parse_math)
    validator = inspect.signature(validate_transition)
    assert list(parser.parameters) == ["text"]
    assert parser.parameters["text"].annotation is str
    assert parser.return_annotation is ParsedMath
    assert list(validator.parameters) == ["previous", "current", "step_id"]
    assert validator.parameters["previous"].annotation is ParsedMath
    assert validator.parameters["current"].annotation is ParsedMath
    assert validator.parameters["step_id"].default == "dummy_id"
    assert validator.return_annotation is ValidationResult
    assert validate_transition(parse_math("x"), parse_math("x")).step_id == "dummy_id"


def test_current_reasoning_imports_without_infrastructure():
    # Root conftest imports SQLAlchemy in pytest; use a genuinely fresh process.
    code = '''
import importlib.abc, sys
class DenyInfrastructure(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'PyQt6', 'sqlalchemy', 'requests', 'httpx',
            'google', 'groq', 'manim', 'qdrant_client'}:
            raise ImportError('A1 forbidden dependency: ' + fullname)
sys.meta_path.insert(0, DenyInfrastructure())
from app.services.reasoning.math_parser import parse_math
from app.services.reasoning.math_validator import validate_transition
assert validate_transition(parse_math('2x=4'), parse_math('x=2')).verdict.value == 'VALID'
print('reasoning import and operation passed without infrastructure')
'''
    result = subprocess.run([sys.executable, "-B", "-c", code],
        capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
