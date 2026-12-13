"""Selection, rubber band and mouse-move tool."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QMouseEvent, QPainter, QPen

from ...core.document import Ref
from ...core.mathutil import Vec2
from .base import CanvasTool


class SelectTool(CanvasTool):
    name = "select"
    cursor = Qt.CursorShape.ArrowCursor

    def __init__(self, view) -> None:
        super().__init__(view)
        self._start: Vec2 | None = None
        self._current: Vec2 | None = None
        self._moving = False
        self._banding = False
        self._hits: list[Ref] = []
        self._cycle_index = 0
        self._originals: dict[str, Vec2] = {}
        self._mesh_originals: dict[str, Vec2] = {}
        self._pending_mesh: Ref | None = None
        self._pending_hits: list[Ref] = []

    # -- helpers ------------------------------------------------------
    def _movable(self, ref: Ref) -> bool:
        document = self.document
        if document is None:
            return False
        if ref.kind == "shape":
            shape = document.shape(ref.shape_id)
            return bool(shape) and not document.layer_of(shape.layer_id).edit_locked
        if ref.kind == "mesh":
            mesh = document.mesh(ref.mesh_id)
            return bool(mesh) and not document.layer_of(mesh.layer_id).edit_locked
        return False

    def _movable_refs(self) -> list[Ref]:
        return [ref for ref in self.view.selection if self._movable(ref)]

    def _remember_originals(self) -> None:
        document = self.document
        self._originals.clear()
        self._mesh_originals.clear()
        if document is None:
            return
        for ref in self._movable_refs():
            if ref.kind == "shape":
                shape = document.shape(ref.shape_id)
                if shape is not None:
                    self._originals[ref.shape_id] = shape.pos
            elif ref.kind == "mesh":
                mesh = document.mesh(ref.mesh_id)
                if mesh is not None:
                    self._mesh_originals[ref.mesh_id] = mesh.origin

    def _apply_delta(self, dx: float, dy: float) -> None:
        document = self.document
        if document is None:
            return
        for shape_id, origin in self._originals.items():
            shape = document.shape(shape_id)
            if shape is not None:
                shape.pos = Vec2(origin.x + dx, origin.y + dy)
        for mesh_id, origin in self._mesh_originals.items():
            mesh = document.mesh(mesh_id)
            if mesh is not None:
                mesh.origin = Vec2(origin.x + dx, origin.y + dy)

    def _delta_for(self, point: Vec2, event: QMouseEvent) -> tuple[float, float]:
        """Movement delta for a drag; the mouse position is what gets snapped.

        The objects being moved are left out of the snap candidates, so the
        mouse cannot snap to the vertices of the very object it is carrying.
        """
        assert self._start is not None
        target = point
        if self.shift(event) and self.view.settings.get("snap_enabled", True):
            target = self.view.snap_angle(self._start, point)
        else:
            moving = set(self._originals) | set(self._mesh_originals)
            target = self.view.snap(target, exclude=moving)
        return target.x - self._start.x, target.y - self._start.y

    # -- events -------------------------------------------------------
    def _begin_handle_drag(self, point: Vec2, tolerance: float) -> bool:
        """Turn a press on the rotate button or a resize handle into a drag."""
        from ..handles import (
            ROTATE_BUTTON_RADIUS_PX,
            handle_points,
            rotate_button_center,
        )

        box = self.view.shape_selection_box()
        if box is None:
            return False
        scale = max(self.view.pixels_per_mm, 1e-9)
        # The rotate button first: it sits above the frame and is the larger
        # target, so a press that reaches it must not be taken as a resize.
        button = rotate_button_center(box, scale)
        reach_px = max(ROTATE_BUTTON_RADIUS_PX + 3.0, tolerance * 1.6 * scale)
        if (button - point).length <= reach_px / scale:
            self._start_tool_drag("rotate", point)
            return True
        for _name, handle in handle_points(box).items():
            if (handle - point).length <= tolerance * 1.6:
                self._start_tool_drag("resize", point)
                return True
        return False

    def _start_tool_drag(self, tool_name: str, point: Vec2) -> None:
        self.view.tools.set_tool(tool_name)
        tool = self.view.tools.active_tool
        if tool is not None:
            tool.mouse_press(point, None)

    def mouse_press(self, point: Vec2, event: QMouseEvent) -> None:
        document = self.document
        if document is None:
            return
        self._start = point
        self._current = point
        self._moving = False
        self._banding = False
        self._pending_mesh = None
        self._pending_hits: list[Ref] = []
        tolerance = self.view.pick_tolerance()
        if self._begin_handle_drag(point, tolerance):
            return
        hits = document.hit_test_all(point, tolerance, self.filters())
        self._hits = hits

        alt = bool(event.modifiers() & Qt.KeyboardModifier.AltModifier)
        # A click that only lands on a whole mesh or a cell (background faces)
        # starts a rubber band.  A click without dragging still selects the
        # object on release.  A shape/node/edge hit blocks the band.
        # Ctrl keeps the band so Ctrl+drag can extend the selection (VIEW-02).
        blocking = [ref for ref in hits if ref.kind not in ("mesh", "cell")]
        if hits and not blocking and not alt:
            self._pending_hits = hits
            self._banding = True
            self.view.set_rubber_band(QRectF(point.x, point.y, 0, 0))
            return

        if hits:
            index = 0
            alt = bool(event.modifiers() & Qt.KeyboardModifier.AltModifier)
            if alt:
                self._cycle_index = (self._cycle_index + 1) % len(hits)
                index = self._cycle_index
            else:
                self._cycle_index = 0
            ref = hits[index]
            if self.control(event):
                self.view.toggle_selection(ref)
            elif ref not in self.view.selection:
                self.view.set_selection([ref])
            if not self.control(event) and self._movable_refs():
                self._moving = True
                self._remember_originals()
                self.view.begin_edit()
            self.view.viewport().update()
            return

        # Empty space: start a rubber band selection.
        if not self.control(event):
            self.view.clear_selection()
        self._banding = True
        self.view.set_rubber_band(QRectF(point.x, point.y, 0, 0))

    def mouse_move(self, point: Vec2, event: QMouseEvent) -> None:
        self._current = point
        if self._moving and self._start is not None:
            dx, dy = self._delta_for(point, event)
            self._apply_delta(dx, dy)
            self.view.liveEdit.emit()
            self.view.viewport().update()
            return
        if self._banding and self._start is not None:
            rect = QRectF(self._start.x, self._start.y, point.x - self._start.x, point.y - self._start.y).normalized()
            self.view.set_rubber_band(rect)
            return
        document = self.document
        if document is not None:
            hits = document.hit_test_all(point, self.view.pick_tolerance(), self.filters())
            self.view.set_hover(hits[0] if hits else None)

    def mouse_release(self, point: Vec2, event: QMouseEvent) -> None:
        if self._moving:
            self._moving = False
            self.view.commit_edit("Move")
            self.view.set_preview(None)
            return
        if self._banding and self._start is not None:
            self._banding = False
            self.view.set_rubber_band(None)
            if (point - self._start).length < max(self.view.pick_tolerance(), 1e-6):
                if self._pending_hits:
                    if self.control(event):
                        self.view.set_selection(set(self.view.selection) | set(self._pending_hits))
                    else:
                        self.view.set_selection(self._pending_hits)
                self._pending_hits = []
                return
            self._pending_hits = []
            x0, y0 = min(self._start.x, point.x), min(self._start.y, point.y)
            x1, y1 = max(self._start.x, point.x), max(self._start.y, point.y)
            document = self.document
            if document is None:
                return
            refs = document.query_rect((x0, y0, x1, y1), self.filters())
            if self.control(event):
                self.view.set_selection(self.view.selection | set(refs))
            else:
                self.view.set_selection(refs)

    def double_click(self, point: Vec2, event: QMouseEvent) -> None:
        # Double clicking an object is the entry point for inline renaming;
        # the window resolves it through the properties panel.
        document = self.document
        if document is None:
            return
        hits = document.hit_test_all(point, self.view.pick_tolerance(), self.filters())
        if hits:
            self.view.set_selection([hits[0]])

    def cancel(self) -> bool:
        was = self._moving or self._banding
        if self._moving:
            self.view.cancel_edit()
            self._restore()
        self._moving = False
        self._banding = False
        self.view.set_rubber_band(None)
        return bool(was)

    def _restore(self) -> None:
        self._apply_delta(0.0, 0.0)

    def status_text(self) -> str:
        return self.view.tr("status.tool.select")
