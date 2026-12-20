"""Desired correctness checks, separate from behavior-preservation acceptance.

Strict xfails expose confirmed limitations without endorsing them as correct.
An unexpected fix must be reviewed rather than silently changing the baseline.
"""
import pytest
from app.services.reasoning.math_parser import parse_math
from app.services.reasoning.math_validator import validate_transition
from shared.contracts.reasoning import ValidationVerdict


@pytest.mark.xfail(strict=True, reason="A1-L01: two false numeric equations compare equal")
def test_false_numeric_statements_are_not_accepted_as_valid_steps():
    result = validate_transition(parse_math("2+2=5"), parse_math("3+3=7"))
    assert result.verdict is not ValidationVerdict.VALID


@pytest.mark.xfail(strict=True, reason="A1-L02: simplification discards x=1 domain exclusion")
def test_expression_comparison_preserves_excluded_domain():
    result = validate_transition(parse_math("(x^2-1)/(x-1)"), parse_math("x+1"))
    assert result.verdict is not ValidationVerdict.VALID
