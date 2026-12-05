"""Base class for canvas interaction tools."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent, QMouseEvent, QPainter

from ...core.mathutil import Vec2


class CanvasTool:
    """A small state machine converting mouse events into document edits.

    Tools receive world coordinates already mapped from the viewport.  They
    call ``view.begin_edit`` / ``commit_edit`` around mutations so every tool
    action becomes one undo step.
    """

    name = "tool"
    cursor = Qt.CursorShape.ArrowCursor
    single_use = False

    def __init__(self, view) -> None:
        self.view = view
        self.active = False

    # -- lifecycle ----------------------------------------------------
    def activate(self) -> None:
        self.active = True
        self.view.setCursor(self.cursor)
        self.view.statusMessage.emit(self.status_text())

    def deactivate(self) -> None:
        self.active = False
        self.cancel()
        self.view.set_preview(None)
        self.view.set_rubber_band(None)

    def cancel(self) -> bool:
        """Abort the in-progress operation.  Returns True if something was
        discarded, False when there was nothing to cancel."""
        if getattr(self, "_editing", False):
            self._editing = False
            self.view.cancel_edit()
        return False

    def finish(self) -> None:
        pass

    def finish_interaction(self) -> bool:
        """Finish a multi-click interaction (Enter).  Returns True if it did."""
        return False

    def status_text(self) -> str:
        return ""

    # -- events -------------------------------------------------------
    def mouse_press(self, point: Vec2, event: QMouseEvent) -> None:
        pass

    def mouse_move(self, point: Vec2, event: QMouseEvent) -> None:
        pass

    def mouse_release(self, point: Vec2, event: QMouseEvent) -> None:
        pass

    def double_click(self, point: Vec2, event: QMouseEvent) -> None:
        pass

    def key_press(self, event: QKeyEvent) -> bool:
        return False

    # -- helpers ------------------------------------------------------
    @property
    def document(self):
        return self.view.document

    def filters(self) -> set[str]:
        nested = self.view.settings.get("selection_filters") or {}
        result: set[str] = set()
        for group in ("geo", "grid"):
            kinds = nested.get(group) or {}
            for kind, enabled in kinds.items():
                if enabled:
                    result.add(f"{group}.{kind}")
        if not result:
            result = {
                "geo.object",
                "geo.edge",
                "geo.point",
                "grid.node",
                "grid.edge",
                "grid.cell",
                "grid.mesh",
            }
        return result

    def shift(self, event) -> bool:
        return bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)

    def control(self, event) -> bool:
        return bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)

    def draw_preview(self, painter: QPainter, scale: float) -> None:
        pass

    def _emit_status(self) -> None:
        self.view.statusMessage.emit(self.status_text())
