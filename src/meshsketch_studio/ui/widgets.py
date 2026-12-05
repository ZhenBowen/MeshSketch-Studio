"""Small reusable widgets."""

from __future__ import annotations

from PySide6.QtGui import QValidator
from PySide6.QtWidgets import QDoubleSpinBox, QWidget

from ..core.expression import ExpressionError, evaluate


class MathDoubleSpinBox(QDoubleSpinBox):
    """A spin box whose text may contain a safe arithmetic expression.

    Typing ``20*5`` and pressing Enter/Tab commits 100.  Invalid formulas fall
    back to the normal Qt parser, which simply keeps the previous value.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

    def _expression_text(self, text: str) -> str:
        value = text
        prefix = self.prefix()
        suffix = self.suffix()
        if prefix and value.startswith(prefix):
            value = value[len(prefix):]
        if suffix and value.endswith(suffix):
            value = value[: -len(suffix)]
        return value.strip()

    def validate(self, text: str, pos: int):  # noqa: N802 - Qt API
        raw = self._expression_text(text)
        if not raw:
            return QValidator.State.Intermediate, text, pos
        if any(ch.isalpha() or ch == "_" for ch in raw):
            return QValidator.State.Invalid, text, pos
        try:
            evaluate(raw)
        except ExpressionError:
            return QValidator.State.Intermediate, text, pos
        return QValidator.State.Acceptable, text, pos

    def valueFromText(self, text: str):  # noqa: N802 - Qt API
        try:
            value = evaluate(self._expression_text(text))
        except ExpressionError:
            return super().valueFromText(text)
        return max(self.minimum(), min(self.maximum(), value))
