"""Annotation creation tools.

Annotations are lightweight document objects, not geometry: a text label, an
arrow, a dimension line, a sequence number or a magnifier inset.  Each tool is
single-shot: after placing the object the select tool becomes active again.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QMouseEvent, QPen

from ...core.document import Annotation
from ...core.mathutil import Vec2
from .base import CanvasTool

KINDS = ("text", "arrow", "dimension", "numbering", "magnifier")


class AnnotationTool(CanvasTool):
    """Create one annotation of ``kind``."""

    name = "annotate"
    cursor = Qt.CursorShape.CrossCursor
    single_use = True

    def __init__(self, view, kind: str) -> None:
        super().__init__(view)
        self.kind = kind if kind in KINDS else "text"
        self.name = f"annotate_{self.kind}"
        self.start: Vec2 | None = None
        self.current: Vec2 | None = None

    # -- lifecycle -------------------------------------------------------
    def activate(self) -> None:
        self.start = None
        self.current = None
        self._emit_status()

    def cancel(self) -> None:
        self.start = None
        self.current = None
        self.view.set_preview(None)

    def finish(self) -> None:
        self.cancel()

    # -- events ----------------------------------------------------------
    def mouse_press(self, point: Vec2, event: QMouseEvent) -> None:
        if self.kind in ("text", "numbering"):
            self._create_click(point)
            return
        self.start = self.view.snap(point)
        self.current = self.start

    def mouse_move(self, point: Vec2, event: QMouseEvent) -> None:
        if self.start is None:
            return
        self.current = self.view.snap(point)
        if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self.current = self.view.snap_angle(self.start, self.current)
        self.view.set_preview(self.draw_preview)
        self.view.viewport().update()

    def mouse_release(self, point: Vec2, event: QMouseEvent) -> None:
        if self.start is None:
            return
        end = self.view.snap(point)
        start = self.start
        self.start = None
        self.current = None
        self.view.set_preview(None)
        if (end - start).length < 0.01:
            return
        self.view.begin_edit()
        layout = self.view.document
        layer_id = layout.layer_for("annotation").id
        if self.kind == "arrow":
            annotation = Annotation(kind="arrow", pos=start, end=end, layer_id=layer_id,
                                    text="")
        elif self.kind == "dimension":
            annotation = Annotation(kind="dimension", pos=start, end=end,
                                    layer_id=layer_id, text="")
        else:  # magnifier: press at the source area, drag to the inset centre
            scale = 2.5
            radius = max((end - start).length * 0.5, 1.0)
            annotation = Annotation(
                kind="magnifier", pos=end, end=start,
                layer_id=layer_id, text="",
                params={"radius": radius, "scale": scale,
                        "source_radius": max(radius / scale, 0.5)},
            )
        layout.add_annotation(annotation)
        self.view.set_selection({self._ref(annotation)})
        self.view.commit_edit(f"Add {self.kind}")
        self.view.tools.set_tool("select")

    def double_click(self, point: Vec2, event: QMouseEvent) -> None:
        self.finish_interaction()

    def finish_interaction(self) -> None:
        if self.kind in ("text", "numbering") and self.current is not None:
            self._create_click(self.current)

    # -- helpers ---------------------------------------------------------
    def _ref(self, annotation: Annotation):
        from ...core.document import Ref

        return Ref.annotation(annotation.id)

    def _create_click(self, point: Vec2) -> None:
        point = self.view.snap(point)
        layout = self.view.document
        layer_id = layout.layer_for("annotation").id
        if self.kind == "text":
            annotation = Annotation(kind="text", text="Text", pos=point, layer_id=layer_id)
        else:
            index = sum(1 for a in layout.annotations if a.kind == "numbering") + 1
            annotation = Annotation(kind="numbering", text=str(index), pos=point,
                                    layer_id=layer_id, params={"offset": 4.0})
        self.view.begin_edit()
        layout.add_annotation(annotation)
        self.view.set_selection({self._ref(annotation)})
        self.view.commit_edit(f"Add {self.kind}")
        self.view.tools.set_tool("select")

    def draw_preview(self, painter, pixels_per_mm: float) -> None:
        if self.start is None or self.current is None:
            return
        pen = QPen(Qt.GlobalColor.blue, max(1.0 / pixels_per_mm, 0.1))
        pen.setStyle(Qt.PenStyle.DashLine)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        a, b = self.start, self.current
        if self.kind == "magnifier":
            rect = QRectF(a.x, a.y, b.x - a.x, b.y - a.y).normalized()
            painter.drawRect(rect)
        else:
            painter.drawLine(QPointF(a.x, a.y), QPointF(b.x, b.y))
            painter.drawEllipse(QPointF(a.x, a.y), 0.8, 0.8)
            painter.drawEllipse(QPointF(b.x, b.y), 0.8, 0.8)

    def status_text(self) -> str:
        return self.view.tr(f"status.tool.annotation.{self.kind}")
