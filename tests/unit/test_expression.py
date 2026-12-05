"""Safe numeric expression evaluation (CFG-04)."""

import pytest

from meshsketch_studio.core.expression import ExpressionError, evaluate, evaluate_or


def test_arithmetic_and_parentheses():
    assert evaluate("20*5") == 100
    assert evaluate("100/3") == pytest.approx(100 / 3)
    assert evaluate("(2+3)*4") == 20
    assert evaluate("-2**3") == -8
    assert evaluate("7//2") == 3
    assert evaluate("7%4") == 3


def test_rejects_names_calls_and_attributes():
    for source in ("__import__('os')", "abs(-3)", "2 + x", "open('a')", "1e999"):
        with pytest.raises(ExpressionError):
            evaluate(source)


def test_zero_division_and_length_limits():
    with pytest.raises(ExpressionError):
        evaluate("1/0")
    with pytest.raises(ExpressionError):
        evaluate("1+" * 120 + "1")
    with pytest.raises(ExpressionError):
        evaluate("")


def test_evaluate_or_uses_default():
    assert evaluate_or("4*4", -1) == 16
    assert evaluate_or("nope", 12.5) == 12.5
