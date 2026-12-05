"""Safe arithmetic expression evaluation for numeric input fields.

Only numbers, parentheses, unary +/- and the operators + - * / // % ** are
accepted.  Nothing is evaluated with ``eval``/``exec``; the AST is walked
explicitly, so a pasted formula can never call functions or touch globals.
"""

from __future__ import annotations

import ast
import math
import operator

_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARY_OPS = {ast.UAdd: operator.pos, ast.USub: operator.neg}
_MAX_EXPRESSION = 200
_MAX_POWER = 12.0


class ExpressionError(ValueError):
    """Raised when a formula is invalid or outside the allowed subset."""


def _eval(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise ExpressionError("only numbers are allowed")
        return float(node.value)
    if isinstance(node, ast.BinOp):
        op = _BIN_OPS.get(type(node.op))
        if op is None:
            raise ExpressionError("operator not allowed")
        left = _eval(node.left)
        right = _eval(node.right)
        if op is operator.pow and (abs(right) > _MAX_POWER or abs(left) > 1e12):
            raise ExpressionError("exponent too large")
        try:
            value = float(op(left, right))
        except ZeroDivisionError as exc:
            raise ExpressionError("division by zero") from exc
        if not math.isfinite(value):
            raise ExpressionError("result is not finite")
        return value
    if isinstance(node, ast.UnaryOp):
        op = _UNARY_OPS.get(type(node.op))
        if op is None:
            raise ExpressionError("operator not allowed")
        return float(op(_eval(node.operand)))
    raise ExpressionError("expression not allowed")


def evaluate(text: str) -> float:
    """Evaluate a small arithmetic expression and return a finite float."""
    source = str(text).strip()
    if not source:
        raise ExpressionError("empty expression")
    if len(source) > _MAX_EXPRESSION:
        raise ExpressionError("expression too long")
    try:
        tree = ast.parse(source, mode="eval")
    except SyntaxError as exc:
        raise ExpressionError(str(exc)) from exc
    value = _eval(tree)
    if not math.isfinite(value):
        raise ExpressionError("result is not finite")
    return value


def evaluate_or(text: str, default: float) -> float:
    """Return ``default`` instead of raising when the formula is invalid."""
    try:
        return evaluate(text)
    except (ExpressionError, ValueError, TypeError):
        return default
