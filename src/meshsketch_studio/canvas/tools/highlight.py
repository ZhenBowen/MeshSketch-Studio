"""Highlight picking tool.

Active while a highlight group is selected in the project tree.  Every click
toggles the element under the cursor in that group; the element is resolved
from the cursor position, so a click inside a cell highlights the cell, a
click near an edge highlights the edge and a click near a node highlights the
node.
"""

from __future__ import annotations

from ...services.naming import display_name

from PySide6.QtCore import Qt
from PySide6.QtGui import QMouseEvent

from ...core.highlight import describe, resolve_target, toggle
from ...core.mathutil import Vec2
from .base import CanvasTool


class HighlightTool(CanvasTool):
    name = "highlight"
    cursor = Qt.CursorShape.PointingHandCursor

    def __init__(self, view) -> None:
        super().__init__(view)
        self.group_id = ""

    def _group(self):
        document = self.document
        if document is None or not self.group_id:
            return None
        return next((g for g in document.highlights if g.id == self.group_id), None)

    def status_text(self) -> str:
        group = self._group()
        name = display_name(self.view.tr, group.name) if group is not None else "?"
        return self.view.tr("status.highlight_mode", name=name)

    def _target(self, point: Vec2):
        document = self.document
        if document is None:
            return None
        return resolve_target(document, point, self.view.pick_tolerance())

    def mouse_press(self, point: Vec2, event: QMouseEvent) -> None:
        group = self._group()
        if group is None:
            return
        target = self._target(point)
        if target is None:
            return
        document = self.document
        self.view.begin_edit()
        result = toggle(document, group, target)
        if result == "locked":
            self.view.cancel_edit()
            self.view.statusMessage.emit(self.view.tr("status.highlight_locked"))
            return
        self.view.commit_edit("Highlight")
        self.view.statusMessage.emit(
            self.view.tr(f"status.highlight_{result}", item=describe(document, target))
        )

    def mouse_move(self, point: Vec2, event: QMouseEvent) -> None:
        self.view.set_hover(self._target(point))

    def mouse_release(self, point: Vec2, event: QMouseEvent) -> None:
        return

    def cancel(self) -> bool:
        return False

    def draw_preview(self, painter, scale: float) -> None:
        return
