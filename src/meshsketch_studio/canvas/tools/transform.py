"""Direct manipulation tools: resize handles and free rotation."""

from __future__ import annotations

import math

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QMouseEvent

from ...core.entities import Shape
from ...core.mathutil import Vec2
from ..handles import HANDLE_NAMES as HANDLES
from ..handles import handle_points
from .base import CanvasTool

__all__ = ["HANDLES", "ResizeTool", "RotateTool", "handle_points"]


class ResizeTool(CanvasTool):
    name = "resize"
    cursor = Qt.CursorShape.SizeAllCursor

    def __init__(self, view) -> None:
        super().__init__(view)
        self._handle: str | None = None
        self._box: tuple[float, float, float, float] | None = None
        self._originals: list[tuple[str, dict]] = []

    def enter_from_selection(self) -> None:
        box = self.view.shape_selection_box()
        self._box = box
        self.view.set_preview(self.draw_preview)
        self.view.viewport().update()

    def _near_handle(self, point: Vec2) -> str | None:
        if self._box is None:
            return None
        tol = max(self.view.pick_tolerance() * 1.5, 0.5)
        points = handle_points(self._box)
        for name in HANDLES:
            if (points[name] - point).length <= tol:
                return name
        return None

    def mouse_press(self, point: Vec2, event: QMouseEvent) -> None:
        if self._box is None:
            self._box = self.view.shape_selection_box()
        handle = self._near_handle(point)
        if handle is None:
            return
        self._handle = handle
        self.view.begin_edit()
        self._originals = []
        document = self.document
        if document is not None:
            for shape in self.view.selected_shapes():
                self._originals.append((shape.id, shape.to_dict()))

    def _scale_box(self, point: Vec2) -> tuple[float, float, float, float]:
        assert self._box is not None
        x0, y0, x1, y1 = self._box
        handle = self._handle or "br"
        if "l" in handle:
            x0 = min(point.x, x1 - 1.0)
        if "r" in handle:
            x1 = max(point.x, x0 + 1.0)
        if "b" in handle:
            y0 = min(point.y, y1 - 1.0)
        if "t" in handle:
            y1 = max(point.y, y0 + 1.0)
        return (x0, y0, x1, y1)

    def mouse_move(self, point: Vec2, event: QMouseEvent) -> None:
        if self._handle is None or self._box is None:
            return
        target = self.view.snap(point) if self.view.settings.get("snap_enabled", True) else point
        new_box = self._scale_box(target)
        ox0, oy0, ox1, oy1 = self._box
        sx = (new_box[2] - new_box[0]) / max(ox1 - ox0, 1e-9)
        sy = (new_box[3] - new_box[1]) / max(oy1 - oy0, 1e-9)
        handle = self._handle
        anchor = Vec2(ox0 if "r" in handle else ox1, oy0 if "t" in handle else oy1)
        if handle in ("ml", "mr"):
            anchor_y = (oy0 + oy1) / 2
            anchor = Vec2(anchor.x, anchor_y)
        if handle in ("tc", "bc"):
            anchor_x = (ox0 + ox1) / 2
            anchor = Vec2(anchor_x, anchor.y)
        document = self.document
        if document is None:
            return
        for shape_id, data in self._originals:
            shape = document.shape(shape_id)
            if shape is None:
                continue
            restored = Shape.from_dict(data)
            restored.scale_by(sx, sy, anchor)
            shape.pos = restored.pos
            shape.params = restored.params
            shape.rotation = restored.rotation
            shape.type = restored.type
            shape.anchor = restored.anchor
        self.view.liveEdit.emit()
        self.view.viewport().update()

    def mouse_release(self, point: Vec2, event: QMouseEvent) -> None:
        if self._handle is None:
            return
        self._handle = None
        self.view.commit_edit("Resize")
        self._box = self.view.shape_selection_box()
        self.view.viewport().update()
        self.view.tools.set_tool("select")

    def cancel(self) -> bool:
        if self._handle is not None:
            self._handle = None
            self.view.cancel_edit()
            document = self.document
            if document is not None:
                for shape_id, data in self._originals:
                    shape = document.shape(shape_id)
                    if shape is None:
                        continue
                    restored = Shape.from_dict(data)
                    shape.pos = restored.pos
                    shape.params = restored.params
                    shape.rotation = restored.rotation
                    shape.type = restored.type
                    shape.anchor = restored.anchor
            self.view.liveEdit.emit()
            return True
        return False

    def draw_preview(self, painter, scale: float) -> None:
        from PySide6.QtGui import QColor, QPen
        from PySide6.QtCore import QPointF

        if self._box is None:
            return
        pen = QPen(QColor("#2F80ED"))
        pen.setWidthF(1.0 / max(scale, 1e-9))
        painter.setPen(pen)
        painter.setBrush(QColor(255, 255, 255, 230))
        size = 7.0 / max(scale, 1e-9)
        for _name, point in handle_points(self._box).items():
            painter.drawRect(QRectF(point.x - size / 2, point.y - size / 2, size, size))


class RotateTool(CanvasTool):
    name = "rotate"
    cursor = Qt.CursorShape.CrossCursor

    def __init__(self, view) -> None:
        super().__init__(view)
        self._center: Vec2 | None = None
        self._start_angle = 0.0
        self._originals: list[tuple[str, dict]] = []
        self._active = False

    def mouse_press(self, point: Vec2, event: QMouseEvent) -> None:
        shapes = self.view.selected_shapes()
        if not shapes:
            self.view.statusMessage.emit(self.view.tr("status.select_shape_first"))
            return
        box = self.view.shape_selection_box()
        if box is None:
            return
        self._center = Vec2((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
        self._start_angle = math.degrees(math.atan2(point.y - self._center.y, point.x - self._center.x))
        self._originals = [(shape.id, shape.to_dict()) for shape in shapes]
        self._active = True
        self.view.begin_edit()

    def mouse_move(self, point: Vec2, event: QMouseEvent) -> None:
        if not self._active or self._center is None:
            return
        angle = math.degrees(math.atan2(point.y - self._center.y, point.x - self._center.x))
        delta = angle - self._start_angle
        # Free rotation by default; Shift lands the first shape's angle on a
        # multiple of the step (30 degrees, not 10 + 15).
        if event is not None and self.shift(event) and self._originals:
            step = float(self.view.settings.get("snap_angle_deg", 15.0))
            if step > 0:
                base = Shape.from_dict(self._originals[0][1]).rotation
                delta = round((base + delta) / step) * step - base
        document = self.document
        if document is None:
            return
        for shape_id, data in self._originals:
            shape = document.shape(shape_id)
            if shape is None:
                continue
            restored = Shape.from_dict(data)
            restored.rotate_by(delta, self._center)
            shape.pos = restored.pos
            shape.rotation = restored.rotation
        self.view.liveEdit.emit()
        self.view.viewport().update()

    def mouse_release(self, point: Vec2, event: QMouseEvent) -> None:
        if not self._active:
            return
        self._active = False
        self.view.commit_edit("Rotate")
        self.view.tools.set_tool("select")

    def cancel(self) -> bool:
        was = self._active
        if self._active:
            self._active = False
            self.view.cancel_edit()
            # The shapes were changed in place while dragging, so they have
            # to be put back from the copies taken at the start.
            document = self.document
            if document is not None:
                for shape_id, data in self._originals:
                    shape = document.shape(shape_id)
                    if shape is None:
                        continue
                    restored = Shape.from_dict(data)
                    shape.pos = restored.pos
                    shape.rotation = restored.rotation
            self.view.liveEdit.emit()
        return was

    def draw_preview(self, painter, scale: float) -> None:
        pass
