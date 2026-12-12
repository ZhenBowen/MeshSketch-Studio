"""Shape creation tools (rectangle, circle, line, polygon, arc, point)."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPen, QPolygonF

from ...core.document import Ref
from ...core.entities import Shape, ShapeType
from ...core.mathutil import Vec2, distance
from .base import CanvasTool


class CreateShapeTool(CanvasTool):
    """Draws one shape.  Drag tools finish on release; multi-click tools keep
    collecting points until double click / Enter."""

    def __init__(self, view, shape_type: str) -> None:
        super().__init__(view)
        self.shape_type = shape_type
        self.name = shape_type
        self.cursor = Qt.CursorShape.CrossCursor
        self._points: list[Vec2] = []
        self._start: Vec2 | None = None
        self._current: Vec2 | None = None
        self._started = False

    def status_text(self) -> str:
        labels = {
            "rect": "Rectangle: drag to draw",
            "square": "Square: drag to draw",
            "circle": "Circle: drag from center",
            "ellipse": "Ellipse: drag from center",
            "line": "Line: drag to draw",
            "arrow": "Arrow: drag to draw",
            "polyline": "Polyline: click points, double click or Enter to finish",
            "polygon": "Polygon: click points, double click or Enter to close",
            "triangle": "Triangle: click three points",
            "arc": "Arc: click center, start point and end point",
            "point": "Point: click to place",
        }
        return self.view.tr(labels.get(self.shape_type, "Draw"))

    # -- helpers ------------------------------------------------------
    def _snapped(self, point: Vec2, event: QMouseEvent) -> Vec2:
        if not self.view.settings.get("snap_enabled", True):
            return point
        anchor = self._points[0] if self._points else (self._start or point)
        if self.shift(event):
            return self.view.snap_angle(anchor, point)
        return self.view.snap(point)

    def _begin(self) -> None:
        if not self._started:
            self._started = True
            self.view.begin_edit()

    def _add(self, shape: Shape) -> None:
        document = self.document
        if document is None:
            return
        # Let the document route the shape to the layer meant for components.
        document.add_shape(shape)
        self.view.set_selection([Ref.shape(shape.id)])

    # -- events -------------------------------------------------------
    def mouse_press(self, point: Vec2, event: QMouseEvent) -> None:
        if self.document is None:
            return
        point = self._snapped(point, event)
        self._begin()
        if self.shape_type in ("rect", "square", "circle", "ellipse", "line", "arrow"):
            self._start = point
            self._current = point
            return
        if self.shape_type == "point":
            self._add(Shape.from_point(point))
            self._complete()
            return
        self._points.append(point)
        self._current = point
        if self.shape_type == "triangle" and len(self._points) >= 3:
            self._finish_path(close=True)
            return
        self.view.viewport().update()

    def mouse_move(self, point: Vec2, event: QMouseEvent) -> None:
        point = self._snapped(point, event)
        self._current = point
        self.view.set_preview(self.draw_preview)
        self.view.viewport().update()

    def mouse_release(self, point: Vec2, event: QMouseEvent) -> None:
        if self._start is None or self._current is None:
            return
        end = self._snapped(point, event)
        start = self._start
        dtype = self.shape_type
        if (end - start).length < max(self.view.pick_tolerance() * 2, 0.5):
            self.cancel()
            return
        if dtype in ("rect", "square"):
            shape = Shape.from_world_rect(start, end, dtype)
        elif dtype == "circle":
            shape = Shape.from_center_radius(start, distance(start, end))
        elif dtype == "ellipse":
            shape = Shape.from_ellipse(start, abs(end.x - start.x), abs(end.y - start.y))
        elif dtype in ("line", "arrow"):
            shape = Shape.from_world_points([start, end], ShapeType.LINE.value)
            if dtype == "arrow":
                shape.params["arrow"] = True
                shape.name = "Arrow"
        else:
            self.cancel()
            return
        self._add(shape)
        self._complete()

    def double_click(self, point: Vec2, event: QMouseEvent) -> None:
        if self.shape_type in ("polygon", "polyline"):
            self._finish_path(close=self.shape_type == "polygon")
            return
        if self.shape_type == "arc" and len(self._points) >= 3:
            self._finish_path(close=False)

    def key_press(self, event) -> bool:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            return self.finish_interaction()
        return False

    def finish_interaction(self) -> bool:
        if self.shape_type in ("polygon", "polyline") and len(self._points) >= 2:
            self._finish_path(close=self.shape_type == "polygon")
            return True
        if self.shape_type == "arc" and len(self._points) >= 3:
            self._finish_path(close=False)
            return True
        return False

    def cancel(self) -> bool:
        had = bool(self._points) or self._start is not None
        self._points.clear()
        self._start = None
        self._current = None
        if self._started:
            self.view.cancel_edit()
            self._started = False
        self.view.set_preview(None)
        self.view.viewport().update()
        return had

    def _complete(self) -> None:
        self._started = False
        self._points.clear()
        self._start = None
        self._current = None
        self.view.set_preview(None)
        self.view.commit_edit("Create " + self.shape_type)
        self.view.statusMessage.emit(self.view.tr("Shape created"))
        self.view.tools.set_tool("select")

    def _finish_path(self, close: bool) -> None:
        points = list(self._points)
        if self._current is not None and (not points or distance(points[-1], self._current) > 1e-6):
            points.append(self._current)
        if self.shape_type == "arc" and len(points) >= 3:
            center, start, end = points[0], points[1], points[2]
            radius = distance(center, start)
            a0 = math.degrees(math.atan2(start.y - center.y, start.x - center.x))
            a1 = math.degrees(math.atan2(end.y - center.y, end.x - center.x))
            if a1 <= a0:
                a1 += 360.0
            self._add(Shape.from_arc(center, radius, a0, a1))
            self._complete()
            return
        if len(points) < 2:
            self.cancel()
            return
        if self.shape_type == "triangle":
            kind = ShapeType.TRIANGLE.value
        else:
            kind = ShapeType.POLYGON.value if close else ShapeType.POLYLINE.value
        self._add(Shape.from_world_points(points, kind))
        self._complete()

    # -- preview ------------------------------------------------------
    def draw_preview(self, painter: QPainter, scale: float) -> None:
        if self._current is None:
            return
        pen = QPen(QColor("#2F80ED"))
        pen.setWidthF(1.5 / max(scale, 1e-9))
        pen.setStyle(Qt.PenStyle.DashLine)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        cur = QPointF(self._current.x, self._current.y)
        if self.shape_type in ("rect", "square") and self._start is not None:
            from PySide6.QtCore import QRectF

            rect = QRectF(self._start.x, self._start.y, self._current.x - self._start.x,
                          self._current.y - self._start.y).normalized()
            painter.drawRect(rect)
        elif self.shape_type in ("circle", "ellipse") and self._start is not None:
            from PySide6.QtCore import QRectF

            rx = abs(self._current.x - self._start.x)
            ry = abs(self._current.y - self._start.y)
            if self.shape_type == "circle":
                rx = ry = distance(self._start, self._current)
            painter.drawEllipse(QPointF(self._start.x, self._start.y), rx, ry)
        elif self.shape_type in ("line", "arrow") and self._start is not None:
            start = QPointF(self._start.x, self._start.y)
            painter.drawLine(start, cur)
        elif self.shape_type == "arc" and self._points:
            center = self._points[0]
            radius = distance(center, self._current)
            painter.drawEllipse(QPointF(center.x, center.y), radius, radius)
        elif self._points:
            polygon = QPolygonF([QPointF(p.x, p.y) for p in self._points] + [cur])
            painter.drawPolyline(polygon)
