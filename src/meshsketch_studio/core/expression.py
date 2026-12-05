"""Safe numeric expression evaluation used by spin boxes.

Only a small AST whitelist is accepted.  ``eval``/``exec`` are never used.
"""

from __future__ import annotations

import ast
import math
from typing import Mapping


class ExpressionError(ValueError):
    pass


_ALLOWED_FUNCTIONS = {
    "sqrt": math.sqrt,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "asin": math.asin,
    "acos": math.acos,
    "atan": math.atan,
    "log": math.log,
    "log10": math.log10,
    "exp": math.exp,
    "abs": abs,
    "min": min,
    "max": max,
    "round": round,
    "floor": math.floor,
    "ceil": math.ceil,
}

_CONSTANTS = {"pi": math.pi, "e": math.e, "tau": math.tau}

_MAX_LENGTH = 200
_MAX_NODES = 100
_MAX_EXPONENT = 12.0


def _eval_node(node: ast.AST, variables: Mapping[str, float]) -> float:
    if isinstance(node, ast.Expression):
        return _eval_node(node.body, variables)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise ExpressionError("only numeric constants are allowed")
        return float(node.value)
    if isinstance(node, ast.BinOp):
        left = _eval_node(node.left, variables)
        right = _eval_node(node.right, variables)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            if abs(right) < 1e-15:
                raise ExpressionError("division by zero")
            return left / right
        if isinstance(node.op, ast.Pow):
            if abs(right) > _MAX_EXPONENT:
                raise ExpressionError("exponent is too large")
            return left**right
        if isinstance(node.op, ast.Mod):
            if abs(right) < 1e-15:
                raise ExpressionError("modulo by zero")
            return left % right
        raise ExpressionError("operator not allowed")
    if isinstance(node, ast.UnaryOp):
        value = _eval_node(node.operand, variables)
        if isinstance(node.op, ast.UAdd):
            return value
        if isinstance(node.op, ast.USub):
            return -value
        raise ExpressionError("operator not allowed")
    if isinstance(node, ast.Name):
        if node.id in variables:
            return float(variables[node.id])
        if node.id in _CONSTANTS:
            return _CONSTANTS[node.id]
        raise ExpressionError(f"unknown name: {node.id}")
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in _ALLOWED_FUNCTIONS:
            raise ExpressionError("function not allowed")
        if node.keywords:
            raise ExpressionError("keyword arguments are not allowed")
        args = [_eval_node(arg, variables) for arg in node.args]
        try:
            return float(_ALLOWED_FUNCTIONS[node.func.id](*args))
        except (TypeError, ValueError) as exc:
            raise ExpressionError(str(exc)) from exc
    raise ExpressionError("expression is not allowed")


def evaluate_expression(text: str, variables: Mapping[str, float] | None = None) -> float:
    """Evaluate *text* and return a finite float.

    Raises :class:`ExpressionError` for anything outside the whitelist.
    """
    source = (text or "").strip()
    if not source:
        raise ExpressionError("empty expression")
    if len(source) > _MAX_LENGTH:
        raise ExpressionError("expression is too long")
    try:
        tree = ast.parse(source, mode="eval")
    except SyntaxError as exc:
        raise ExpressionError("invalid expression") from exc
    nodes = list(ast.walk(tree))
    if len(nodes) > _MAX_NODES:
        raise ExpressionError("expression is too complex")
    value = _eval_node(tree, variables or {})
    if not math.isfinite(value):
        raise ExpressionError("result is not finite")
    return value
