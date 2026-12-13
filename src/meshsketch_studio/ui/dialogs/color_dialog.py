"""Colour picker with a fixed recommended palette and a shared recent list.

The stock Qt colour dialog offers sixteen saturated basic colours and keeps
its "custom colours" only for the lifetime of one dialog.  This one shows a
fixed palette (one column per hue, light to dark) and, separately, the colours
that were actually used recently.  The recent list is stored in the settings
file, so it is the same in every place a colour can be chosen and survives a
restart.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ...core.style import is_valid_color

RECENT_SLOTS = 10
SWATCH = 30
COLUMN_KEYS = ("red", "orange", "yellow", "green", "cyan", "blue", "purple", "grey", "black")


def _mix(colour: str, other: str, amount: float) -> str:
    a, b = QColor(colour), QColor(other)
    mixed = QColor(
        round(a.red() * (1 - amount) + b.red() * amount),
        round(a.green() * (1 - amount) + b.green() * amount),
        round(a.blue() * (1 - amount) + b.blue() * amount),
    )
    return mixed.name().upper()


def _ramp(base: str) -> tuple[str, ...]:
    """Six steps, light to dark: three tints, the colour itself, two shades."""
    return (
        _mix(base, "#FFFFFF", 0.80),
        _mix(base, "#FFFFFF", 0.55),
        _mix(base, "#FFFFFF", 0.25),
        base.upper(),
        _mix(base, "#000000", 0.25),
        _mix(base, "#000000", 0.50),
    )


# One column per hue.  The middle steps of the chromatic columns are the
# NPG ("Nature-style") colours where it has one.
DEFAULT_COLUMNS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("red", _ramp("#E64B35")),
    ("orange", _ramp("#F28E2B")),
    ("yellow", _ramp("#F2C14E")),
    ("green", _ramp("#00A087")),
    ("cyan", _ramp("#4DBBD5")),
    ("blue", _ramp("#3C5488")),
    ("purple", _ramp("#6A4C93")),
    ("grey", ("#F2F2F2", "#D9D9D9", "#BFBFBF", "#A6A6A6", "#8C8C8C", "#737373")),
    ("black", ("#595959", "#404040", "#2B2B2B", "#1A1A1A", "#0D0D0D", "#000000")),
)

DEFAULT_COLOURS = tuple(colour for _key, column in DEFAULT_COLUMNS for colour in column)


def recent_colours(settings) -> list[str]:
    """The recently used colours, most recent first."""
    if settings is None:
        return []
    stored = settings.get("colors.recent", []) or []
    return [c.upper() for c in stored if isinstance(c, str) and is_valid_color(c)][:RECENT_SLOTS]


def remember_colour(settings, colour: str) -> None:
    """Put *colour* at the front of the recent list and save it."""
    if settings is None or not is_valid_color(colour):
        return
    colour = colour.upper()
    recent = [c for c in recent_colours(settings) if c != colour]
    recent.insert(0, colour)
    settings.set("colors.recent", recent[:RECENT_SLOTS], save=True)


class ColorDialog(QDialog):
    def __init__(self, tr, current: str = "#000000", recent: list[str] | None = None,
                 parent=None) -> None:
        super().__init__(parent)
        self.tr = tr
        self._current = current.upper() if is_valid_color(current) else "#000000"
        self._recent = list(recent or [])
        self.setWindowTitle(tr("color.title"))
        self.setModal(True)
        self.setStyleSheet("QDialog { background: #FFFFFF; }")

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)

        root.addWidget(self._heading(tr("color.default"), tr("color.default_hint")))
        grid = QGridLayout()
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(4)
        self._default_buttons: dict[str, QToolButton] = {}
        for column, (key, colours) in enumerate(DEFAULT_COLUMNS):
            header = QLabel(tr(f"color.{key}"), self)
            header.setAlignment(Qt.AlignmentFlag.AlignCenter)
            grid.addWidget(header, 0, column)
            for row, colour in enumerate(colours, start=1):
                grid.addWidget(self._swatch(colour, self._default_buttons), row, column)
        root.addLayout(grid)

        root.addWidget(self._heading(tr("color.recent"), tr("color.recent_hint")))
        recent_row = QHBoxLayout()
        recent_row.setSpacing(6)
        self._recent_buttons: dict[str, QToolButton] = {}
        for colour in self._recent:
            recent_row.addWidget(self._swatch(colour, self._recent_buttons))
        for _ in range(RECENT_SLOTS - len(self._recent)):
            slot = QLabel(self)
            slot.setFixedSize(SWATCH, SWATCH)
            slot.setStyleSheet("border: 1px dashed #CBD5E1; border-radius: 3px;")
            recent_row.addWidget(slot)
        recent_row.addStretch(1)
        root.addLayout(recent_row)

        line = QFrame(self)
        line.setFrameShape(QFrame.Shape.HLine)
        line.setStyleSheet("color: #E5EAF1;")
        root.addWidget(line)

        bottom = QHBoxLayout()
        bottom.setSpacing(8)
        bottom.addWidget(QLabel(tr("color.current"), self))
        self.preview = QLabel(self)
        self.preview.setFixedSize(60, 26)
        bottom.addWidget(self.preview)
        self.hex_edit = QLineEdit(self._current, self)
        self.hex_edit.setFixedWidth(110)
        self.hex_edit.textChanged.connect(self._on_hex_edited)
        bottom.addWidget(self.hex_edit)
        bottom.addStretch(1)
        more = QPushButton(tr("color.more"), self)
        more.clicked.connect(self._more_colours)
        bottom.addWidget(more)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, self
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr("color.ok"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("color.cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        bottom.addWidget(buttons)
        root.addLayout(bottom)

        self._show_current()

    # ------------------------------------------------------------------
    def _heading(self, title: str, hint: str) -> QWidget:
        row = QWidget(self)
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        label = QLabel(title, row)
        font = label.font()
        font.setBold(True)
        label.setFont(font)
        layout.addWidget(label)
        note = QLabel(hint, row)
        note.setProperty("hint", True)
        layout.addWidget(note)
        layout.addStretch(1)
        return row

    def _swatch(self, colour: str, registry: dict[str, QToolButton]) -> QToolButton:
        button = QToolButton(self)
        button.setFixedSize(SWATCH, SWATCH)
        button.setToolTip(colour)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(lambda _checked=False, c=colour: self.select(c))
        registry[colour] = button
        return button

    def _show_current(self) -> None:
        self.preview.setStyleSheet(
            f"background: {self._current}; border: 1px solid #CBD5E1; border-radius: 3px;"
        )
        for colour, button in {**self._default_buttons, **self._recent_buttons}.items():
            chosen = colour == self._current
            border = "2px solid #2F80ED" if chosen else "1px solid #CBD5E1"
            button.setStyleSheet(
                f"QToolButton {{ background: {colour}; border: {border}; border-radius: 3px; }}"
            )

    # ------------------------------------------------------------------
    def select(self, colour: str) -> None:
        """Choose *colour* (a ``#RRGGBB`` string) without closing the dialog."""
        if not is_valid_color(colour):
            return
        self._current = colour.upper()
        if self.hex_edit.text().upper() != self._current:
            self.hex_edit.setText(self._current)
        self._show_current()

    def colour(self) -> str:
        """The chosen colour as ``#RRGGBB``."""
        return self._current

    def recent(self) -> list[str]:
        """The recent colours this dialog was opened with."""
        return list(self._recent)

    def _on_hex_edited(self, text: str) -> None:
        value = text.strip()
        if len(value) == 6 and not value.startswith("#"):
            value = "#" + value
        if is_valid_color(value):
            self._current = value.upper()
            self._show_current()

    def _more_colours(self) -> None:
        from PySide6.QtWidgets import QColorDialog

        chosen = QColorDialog.getColor(QColor(self._current), self, self.tr("color.title"))
        if chosen.isValid():
            self.select(chosen.name())


def pick_color(tr, current: str, settings=None, parent=None) -> str | None:
    """Ask for a colour; ``None`` if the dialog was cancelled.

    A chosen colour is remembered in *settings*, so every other place that
    picks a colour offers it under "recently used".
    """
    dialog = ColorDialog(tr, current, recent_colours(settings), parent)
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return None
    colour = dialog.colour()
    remember_colour(settings, colour)
    return colour
