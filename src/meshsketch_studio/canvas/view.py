"""Interactive canvas: QGraphicsView with one rendering item and tool dispatch."""

from __future__ import annotations

import math
from typing import Iterable

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QKeyEvent, QMouseEvent, QPainter, QPainterPath, QPen, QTransform
from PySide6.QtWidgets import QFrame, QGraphicsScene, QGraphicsView, QMenu

from ..core.document import Document, Ref
from ..core.mathutil import Vec2, bbox
from ..core.snap import SnapEngine
from ..core.undo import UndoStack
from ..services.naming import display_name
from .item import DocumentItem
from .renderer import DocumentRenderer, qcolor
from .tools.manager import ToolManager


class CanvasView(QGraphicsView):
    documentChanged = Signal(str)
    documentReplaced = Signal()
    selectionChanged = Signal()
    hoverChanged = Signal(object)
    zoomChanged = Signal(float)
    mouseWorldMoved = Signal(float, float)
    statusMessage = Signal(str)
    # Raised while a drag changes the selected objects (move, resize, rotate),
    # so panels can follow without a full rebuild.
    liveEdit = Signal()

    SCENE_RECT = QRectF(-5000, -5000, 20000, 15000)

    def __init__(self, settings: dict | None = None, tr=None) -> None:
        super().__init__()
        self.settings = settings or {}
        self.tr = tr or (
            lambda text, **kwargs: text.format(**kwargs) if kwargs else text
        )
        self.document: Document | None = None
        self.undo_stack = UndoStack(capacity=int(self.settings.get("undo_capacity", 100)))
        self.undo_stack.add_listener(self._on_undo_changed)
        self.renderer = DocumentRenderer(Document())
        self.scene = QGraphicsScene(self)
        self.setScene(self.scene)
        self.setSceneRect(self.SCENE_RECT)
        self.setRenderHints(
            QPainter.RenderHint.Antialiasing
            | QPainter.RenderHint.TextAntialiasing
            | QPainter.RenderHint.SmoothPixmapTransform
        )
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.FullViewportUpdate)
        self.setOptimizationFlag(QGraphicsView.OptimizationFlag.DontSavePainterState, False)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.NoAnchor)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.item = DocumentItem(self, self.SCENE_RECT)
        self.scene.addItem(self.item)

        self.theme = {
            "background": "#F5F7FA",
            "grid": "#D8DEE8",
            "axes": "#A7B0BF",
            "selection": "#2F80ED",
            "hover": "#F2994A",
        }
        self._panning = False
        self._pan_button = Qt.MouseButton.NoButton
        self._pan_start = QPointF()
        self._pan_h = 0
        self._pan_v = 0
        self._pan_moved = False
        self._rubber_band: QRectF | None = None
        self._preview = None
        self._snap_guides: list = []
        self._last_mouse = Vec2()
        self._context_menu_callback = None
        self._zoom_min = 0.002
        self._zoom_max = 400.0
        self.tools = ToolManager(self)
        self._edit_before: dict | None = None
        self._applying_undo = False
        # True only while commit_edit pushes onto the history.  The push
        # notifies the stack listeners, and the listeners must not raise a
        # second documentChanged for the same commit.
        self._committing = False

    # ------------------------------------------------------------------
    # Document lifecycle
    # ------------------------------------------------------------------
    def set_document(self, document: Document, keep_view: bool = True) -> None:
        self.document = document
        self.renderer.layout = document
        self.snap_engine = SnapEngine(document)
        self.item.update()
        self.selectionChanged.emit()
        self.documentReplaced.emit()
        if not keep_view:
            self.zoom_to_fit()

    def new_document(self, document: Document) -> None:
        self.undo_stack.clear()
        self.set_document(document, keep_view=False)
        self.tools.set_tool("select")
        self.zoom_to_fit()
        self.documentReplaced.emit()

    def set_undo_stack(self, stack: UndoStack) -> None:
        """Bind another history stack, so each layout keeps its own (HIST-01)."""
        if stack is self.undo_stack:
            return
        self.undo_stack = stack
        self.undo_stack.add_listener(self._on_undo_changed)
        self.documentChanged.emit("")

    def capture_camera(self) -> None:
        """Store the current view in the document so it can be restored."""
        if self.document is None:
            return
        centre = self.mapToScene(self.viewport().rect().center())
        camera = self.document.camera
        camera.center_x = float(centre.x())
        camera.center_y = float(centre.y())
        camera.scale = float(self.pixels_per_mm)
        camera.stored = True

    def restore_camera(self) -> bool:
        """Apply a previously captured view; returns False when none is stored."""
        if self.document is None:
            return False
        camera = self.document.camera
        if not camera.stored or camera.scale <= 0:
            return False
        scale = max(self._zoom_min, min(self._zoom_max, camera.scale))
        self.setTransform(QTransform(scale, 0.0, 0.0, -scale, 0.0, 0.0))
        self.centerOn(QPointF(camera.center_x, camera.center_y))
        self.zoomChanged.emit(self.pixels_per_mm)
        self.viewport().update()
        return True

    def _on_undo_changed(self) -> None:
        if self.document is None:
            return
        if self._committing:
            # commit_edit emits documentChanged once, itself, with the label.
            # Emitting here as well would make every commit refresh the whole
            # window twice.
            return
        self.documentChanged.emit("")
        if not self._applying_undo:
            self.viewport().update()

    def begin_edit(self) -> None:
        if self.document is not None:
            self._edit_before = self.document.to_dict()

    def commit_edit(self, label: str) -> bool:
        if self._edit_before is None or self.document is None:
            return False
        before = self._edit_before
        self._edit_before = None
        self.document.prune_invalid_refs()
        self.document.refresh_shape_highlights()
        self.document.refresh_attachments()
        after = self.document.to_dict()
        if before == after:
            return False
        self._committing = True
        try:
            self.undo_stack.push(before, after, label)
        finally:
            self._committing = False
        self._prune_selection()
        self.documentChanged.emit(label)
        self.viewport().update()
        return True

    def cancel_edit(self) -> None:
        self._edit_before = None

    def undo(self) -> None:
        snapshot = self.undo_stack.undo()
        if snapshot is not None:
            self._restore_snapshot(snapshot)

    def redo(self) -> None:
        snapshot = self.undo_stack.redo()
        if snapshot is not None:
            self._restore_snapshot(snapshot)

    def _restore_snapshot(self, snapshot: dict) -> None:
        self._applying_undo = True
        try:
            document = Document.from_dict(snapshot)
            self.set_document(document)
            self._prune_selection()
            self.documentChanged.emit("")
        finally:
            self._applying_undo = False

    def mark_saved(self) -> None:
        self.undo_stack.mark_saved()
        self.documentChanged.emit("")

    def is_dirty(self) -> bool:
        return bool(self.undo_stack.is_dirty)

    # ------------------------------------------------------------------
    # Selection / hover
    # ------------------------------------------------------------------
    @property
    def selection(self) -> set[Ref]:
        return self.renderer.state.selection

    @property
    def hover(self) -> Ref | None:
        return self.renderer.state.hover

    def set_selection(self, refs: Iterable[Ref]) -> None:
        items = list(refs)
        if self.document is not None:
            items = self.document.expand_refs(items)
        self.renderer.state.selection = set(items)
        self.selectionChanged.emit()
        self.viewport().update()

    def toggle_selection(self, ref: Ref) -> None:
        selection = set(self.renderer.state.selection)
        added = self.document.expand_refs([ref]) if self.document is not None else [ref]
        if added and all(item in selection for item in added):
            for item in added:
                selection.discard(item)
        else:
            selection.update(added)
        self.renderer.state.selection = selection
        self.selectionChanged.emit()
        self.viewport().update()

    def clear_selection(self) -> None:
        if self.renderer.state.selection:
            self.renderer.state.selection = set()
            self.selectionChanged.emit()
            self.viewport().update()

    def set_hover(self, ref: Ref | None) -> None:
        if self.renderer.state.hover != ref:
            self.renderer.state.hover = ref
            self.hoverChanged.emit(ref)
            self.viewport().update()

    def _prune_selection(self) -> None:
        if self.document is None:
            self.renderer.state.selection = set()
            return
        valid = set()
        for ref in self.renderer.state.selection:
            fixed = self.document.normalize_ref(ref)
            if fixed is not None:
                valid.add(fixed)
        if valid != self.renderer.state.selection:
            self.renderer.state.selection = valid
            self.selectionChanged.emit()

    def selected_shapes(self) -> list:
        if self.document is None:
            return []
        shapes = []
        for ref in self.selection:
            if ref.kind == "shape":
                shape = self.document.shape(ref.shape_id)
                if shape and shape not in shapes:
                    shapes.append(shape)
        return shapes

    def selected_meshes(self) -> list:
        if self.document is None:
            return []
        meshes = []
        for ref in self.selection:
            if ref.kind in ("mesh", "node", "hedge", "vedge", "cell"):
                mesh = self.document.mesh(ref.mesh_id)
                if mesh and mesh not in meshes:
                    meshes.append(mesh)
        return meshes

    # ------------------------------------------------------------------
    # Snapping helpers
    # ------------------------------------------------------------------
    def snap(self, point: Vec2, exclude: set[str] | None = None) -> Vec2:
        engine = getattr(self, "snap_engine", None)
        if engine is None or not self.settings.get("snap_enabled", True):
            return point
        try:
            result = engine.snap_point(
                point,
                max(self.pixels_per_mm, 1e-9),
                threshold_px=float(self.settings.get("snap_threshold_px", 8.0)),
                exclude_ids=exclude,
                grid_step=float(self.settings.get("grid_spacing_mm", 10.0)),
                snap_to_grid=bool(self.settings.get("snap_to_grid", False)),
                snap_to_objects=bool(self.settings.get("snap_to_objects", True)),
            )
            self._snap_guides = list(result.guides)
            return result.point
        except Exception:
            return point

    def snap_angle(self, anchor: Vec2, point: Vec2) -> Vec2:
        try:
            snapped, _ = SnapEngine.snap_angle(
                anchor,
                point,
                step=float(self.settings.get("snap_angle_deg", 15.0)),
            )
            return snapped
        except Exception:
            return point

    # ------------------------------------------------------------------
    # Tools / overlays
    # ------------------------------------------------------------------
    def set_context_menu_callback(self, callback) -> None:
        self._context_menu_callback = callback

    def set_preview(self, preview) -> None:
        self._preview = preview
        self.viewport().update()

    def set_rubber_band(self, rect: QRectF | None) -> None:
        self._rubber_band = QRectF(rect) if rect is not None else None
        self.viewport().update()

    def filter_enabled(self, group: str, kind: str) -> bool:
        filters = self.settings.get("selection_filters", {})
        return bool(filters.get(group, {}).get(kind, True))

    def pick_tolerance(self) -> float:
        px = float(self.settings.get("pick_tolerance_px", 6))
        return px / max(self.pixels_per_mm, 1e-9)

    # ------------------------------------------------------------------
    # Zoom / pan
    # ------------------------------------------------------------------
    @property
    def pixels_per_mm(self) -> float:
        return max(self.transform().m11(), 1e-9)

    def zoom_to_fit(self) -> None:
        if self.document is None:
            return
        box = self.document.content_bounds()
        if box[2] - box[0] < 1e-6 or box[3] - box[1] < 1e-6:
            box = (0.0, 0.0, 300.0, 200.0)
        width, height = box[2] - box[0], box[3] - box[1]
        self._fit_box(box[0] - width * 0.08, box[1] - height * 0.08, width * 1.16, height * 1.16)

    def zoom_to_rect(self, rect: QRectF) -> None:
        if rect.width() <= 0 or rect.height() <= 0:
            return
        self._fit_box(rect.left() - rect.width() * 0.05, rect.top() - rect.height() * 0.05,
                      rect.width() * 1.10, rect.height() * 1.10)

    def _fit_box(self, x: float, y: float, width: float, height: float) -> None:
        viewport = self.viewport().rect()
        available_w = max(viewport.width() - 16, 40)
        available_h = max(viewport.height() - 16, 40)
        scale = min(available_w / max(width, 1e-6), available_h / max(height, 1e-6))
        scale = max(self._zoom_min, min(self._zoom_max, scale))
        self.setTransform(QTransform(scale, 0.0, 0.0, -scale, 0.0, 0.0))
        self.centerOn(QPointF(x + width / 2.0, y + height / 2.0))
        self.zoomChanged.emit(self.pixels_per_mm)

    def shape_selection_box(self) -> tuple[float, float, float, float] | None:
        """The frame drawn around the selected shapes and used by their handles."""
        from .handles import selection_box

        return selection_box(self.selected_shapes())

    def zoom_to_selection(self) -> None:
        box = self.selection_bounds()
        if box is None:
            self.zoom_to_fit()
            return
        self.zoom_to_rect(QRectF(box[0], box[1], max(box[2] - box[0], 1.0), max(box[3] - box[1], 1.0)))

    def selection_bounds(self) -> tuple[float, float, float, float] | None:
        if self.document is None or not self.selection:
            return None
        points: list[Vec2] = []
        for ref in self.selection:
            if ref.kind == "shape":
                shape = self.document.shape(ref.shape_id)
                if shape:
                    points.extend(shape.outline_world())
            elif ref.kind == "annotation":
                annotation = self.document.annotation(ref.annotation_id)
                if annotation:
                    x0, y0, x1, y1 = annotation.bounds()
                    points.extend([Vec2(x0, y0), Vec2(x1, y1)])
            else:
                mesh = self.document.mesh(ref.mesh_id)
                if mesh:
                    if ref.kind == "mesh":
                        points.extend(mesh.corners_world())
                    elif ref.kind == "node":
                        points.append(mesh.node_world(ref.i, ref.j))
                    elif ref.kind == "cell":
                        points.extend(mesh.cell_world(ref.i, ref.j))
                    elif ref.kind in ("hedge", "vedge"):
                        a, b = mesh.edge_world("H" if ref.kind == "hedge" else "V", ref.i, ref.j)
                        points.extend([a, b])
        if not points:
            return None
        return bbox(points)

    def zoom_in(self) -> None:
        self._zoom_by(1.25)

    def zoom_out(self) -> None:
        self._zoom_by(1 / 1.25)

    def set_zoom(self, pixels_per_mm: float) -> None:
        target = max(self._zoom_min, min(self._zoom_max, pixels_per_mm))
        factor = target / self.pixels_per_mm
        self._zoom_by(factor)

    def _zoom_by(self, factor: float) -> None:
        target = max(self._zoom_min, min(self._zoom_max, self.pixels_per_mm * factor))
        if abs(target / self.pixels_per_mm - 1.0) < 1e-9:
            return
        center = self.mapToScene(self.viewport().rect().center())
        self.setTransform(QTransform(target, 0.0, 0.0, -target, 0.0, 0.0))
        self.centerOn(center)
        self.zoomChanged.emit(self.pixels_per_mm)
        self.viewport().update()

    def _clamp_zoom(self) -> None:
        scale = self.pixels_per_mm
        if scale < self._zoom_min:
            self.scale(self._zoom_min / scale, self._zoom_min / scale)
        elif scale > self._zoom_max:
            self.scale(self._zoom_max / scale, self._zoom_max / scale)

    def zoom_at(self, viewport_pos: QPoint, factor: float) -> None:
        anchor = self.mapToScene(viewport_pos)
        current = self.pixels_per_mm
        target = max(self._zoom_min, min(self._zoom_max, current * factor))
        if abs(target / current - 1.0) < 1e-9:
            return
        center = self.mapToScene(self.viewport().rect().center())
        self.setTransform(QTransform(target, 0.0, 0.0, -target, 0.0, 0.0))
        self.centerOn(center)
        moved = self.mapToScene(viewport_pos)
        delta = moved - anchor
        self.centerOn(self.mapToScene(self.viewport().rect().center()) - delta)
        self.zoomChanged.emit(self.pixels_per_mm)
        self.viewport().update()

    # ------------------------------------------------------------------
    # Events
    # ------------------------------------------------------------------
    def apply_theme(self, theme: dict) -> None:
        self.theme.update(theme)
        self.viewport().update()

    def wheelEvent(self, event) -> None:  # noqa: N802
        delta = event.angleDelta().y()
        if delta == 0:
            return
        factor = math.pow(1.18, delta / 120.0)
        self.zoom_at(event.position().toPoint(), factor)
        event.accept()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() in (Qt.MouseButton.RightButton, Qt.MouseButton.MiddleButton):
            self._panning = True
            self._pan_button = event.button()
            self._pan_start = event.position()
            self._pan_h = self.horizontalScrollBar().value()
            self._pan_v = self.verticalScrollBar().value()
            self._pan_moved = False
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            world = self.mapToScene(event.position().toPoint())
            self.tools.mouse_press(Vec2(world.x(), world.y()), event)
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._panning:
            delta = event.position() - self._pan_start
            if abs(delta.x()) > 3 or abs(delta.y()) > 3:
                self._pan_moved = True
            self.horizontalScrollBar().setValue(self._pan_h - int(delta.x()))
            self.verticalScrollBar().setValue(self._pan_v - int(delta.y()))
            event.accept()
            return
        world = self.mapToScene(event.position().toPoint())
        point = Vec2(world.x(), world.y())
        self._last_mouse = point
        self.mouseWorldMoved.emit(point.x, point.y)
        self.tools.mouse_move(point, event)
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._panning and event.button() == self._pan_button:
            self._panning = False
            self.setCursor(self.tools.current_cursor())
            if self._pan_button == Qt.MouseButton.RightButton and not self._pan_moved:
                if self._context_menu_callback is not None:
                    self._context_menu_callback(event.globalPosition().toPoint())
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            world = self.mapToScene(event.position().toPoint())
            self.tools.mouse_release(Vec2(world.x(), world.y()), event)
            event.accept()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            world = self.mapToScene(event.position().toPoint())
            self.tools.mouse_double_click(Vec2(world.x(), world.y()), event)
            event.accept()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self.set_hover(None)
        super().leaveEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            if self.tools.active_name not in ("select", "pan"):
                self.tools.set_tool("select")
                event.accept()
                return
            if self.tools.active_tool is not None and hasattr(self.tools.active_tool, "cancel"):
                if self.tools.active_tool.cancel():
                    event.accept()
                    return
            self.clear_selection()
            event.accept()
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if self.tools.handle_return():
                event.accept()
                return
        if self.tools.handle_key(event):
            event.accept()
            return
        super().keyPressEvent(event)

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:  # noqa: N802
        """Paint a flat canvas background.

        There is deliberately no infinite reference grid: the only grid on the
        canvas is the mesh object the user created, sized exactly nx × ny.
        """
        painter.fillRect(rect, QColor(self.theme.get("background", "#F5F7FA")))

    def drawForeground(self, painter: QPainter, rect: QRectF) -> None:  # noqa: N802
        if self._snap_guides:
            pen = QPen(qcolor(self.theme.get("snap", "#00A0A0"), 0.85))
            pen.setWidthF(1.0 / max(self.pixels_per_mm, 1e-9))
            pen.setStyle(Qt.PenStyle.DashLine)
            painter.setPen(pen)
            for guide in self._snap_guides:
                painter.drawLine(QPointF(guide.a.x, guide.a.y), QPointF(guide.b.x, guide.b.y))
        if self._rubber_band is not None:
            pen = QPen(qcolor(self.theme.get("selection", "#2F80ED"), 0.9))
            pen.setWidthF(1.2 / self.pixels_per_mm)
            pen.setStyle(Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.setBrush(qcolor(self.theme.get("selection", "#2F80ED"), 0.08))
            painter.drawRect(self._rubber_band)
            painter.setBrush(Qt.BrushStyle.NoBrush)
        if self._preview is not None:
            try:
                self._preview(painter, self.pixels_per_mm)
            except Exception:
                pass
        if self.settings.get("show_rulers", True):
            self._draw_rulers(painter)
        self._draw_scale_bar(painter)
        self._draw_legend(painter)

    def _draw_scale_bar(self, painter: QPainter) -> None:
        """A bar in the lower-left corner showing a round world length."""
        scale = self.pixels_per_mm
        if scale <= 0:
            return
        target = 120.0 / scale                     # aim for roughly 120 px
        steps = (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000)
        length = min(steps, key=lambda s: abs(s - target))
        viewport = self.viewport().rect()
        x0 = 40.0
        y0 = viewport.height() - 30.0
        painter.save()
        painter.resetTransform()
        pen = QPen(QColor("#1F2933"))
        pen.setWidthF(2.0)
        painter.setPen(pen)
        width = length * scale
        painter.drawLine(QPointF(x0, y0), QPointF(x0 + width, y0))
        painter.drawLine(QPointF(x0, y0 - 6), QPointF(x0, y0 + 6))
        painter.drawLine(QPointF(x0 + width, y0 - 6), QPointF(x0 + width, y0 + 6))
        font = QFont()
        font.setPointSizeF(9.0)
        painter.setFont(font)
        painter.drawText(QPointF(x0 + 8, y0 - 8), f"{length:g} mm")
        painter.restore()

    def legend_entries(self) -> list[tuple[str, str]]:
        """``(colour, label)`` for every visible highlight group."""
        if self.document is None:
            return []
        return [(g.color, display_name(self.tr, g.name))
                for g in self.document.highlights if g.visible]

    def _draw_legend(self, painter: QPainter) -> None:
        """Colour key for the visible highlight groups, lower-right corner."""
        entries = self.legend_entries()
        if not entries:
            return
        font = QFont()
        font.setPointSizeF(9.0)
        painter.save()
        painter.resetTransform()
        painter.setFont(font)
        # painter.fontMetrics() is bound to the paint device; a standalone
        # QFontMetricsF has no device and crashes on the offscreen platform.
        metrics = painter.fontMetrics()
        viewport = self.viewport().rect()
        row_height = 18.0
        width = max(metrics.horizontalAdvance(label) for _colour, label in entries) + 34.0
        height = row_height * len(entries) + 10.0
        x0 = viewport.width() - width - 16.0
        y0 = viewport.height() - height - 16.0
        painter.setPen(QPen(QColor("#CBD5E1")))
        painter.setBrush(QColor(255, 255, 255, 235))
        painter.drawRoundedRect(QRectF(x0, y0, width, height), 5, 5)
        for index, (colour, label) in enumerate(entries):
            y = y0 + 8.0 + index * row_height
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(colour))
            painter.drawRect(QRectF(x0 + 8, y, 14, 11))
            painter.setPen(QColor("#1F2933"))
            painter.drawText(QPointF(x0 + 28, y + 10), label)
        painter.restore()

    @staticmethod
    def _ruler_step(scale: float, target_px: float = 72.0) -> float:
        raw = max(target_px / max(scale, 1e-9), 1e-6)
        magnitude = 10.0 ** math.floor(math.log10(raw))
        for factor in (1.0, 2.0, 5.0, 10.0):
            step = factor * magnitude
            if step >= raw:
                return step
        return 10.0 * magnitude

    def _draw_rulers(self, painter: QPainter) -> None:
        """Draw fixed screen-space rulers along the top and left edges."""
        viewport = self.viewport().rect()
        width, height = viewport.width(), viewport.height()
        if width < 90 or height < 90:
            return
        size = 22
        painter.save()
        painter.resetTransform()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        bg = QColor(self.theme.get("ruler_bg", "#F2F5FA"))
        fg = QColor(self.theme.get("ruler_fg", "#5B6577"))
        painter.fillRect(QRectF(0, 0, width, size), bg)
        painter.fillRect(QRectF(0, 0, size, height), bg)
        painter.fillRect(QRectF(0, 0, size, size), bg.darker(104))
        pen = QPen(fg, 1)
        painter.setPen(pen)
        painter.drawLine(QPointF(0, size), QPointF(width, size))
        painter.drawLine(QPointF(size, 0), QPointF(size, height))
        font = QFont("Segoe UI", 7)
        painter.setFont(font)
        scale = max(self.pixels_per_mm, 1e-9)
        step = self._ruler_step(scale)
        decimals = 0 if step >= 1.0 else 1
        # horizontal ruler
        left = self.mapToScene(QPoint(size, size)).x()
        right = self.mapToScene(QPoint(width, size)).x()
        start = math.floor(left / step) * step
        value = start
        while value <= right + step * 0.01:
            px = self.mapFromScene(QPointF(value, 0)).x()
            if size < px < width:
                painter.drawLine(QPointF(px, size - 5), QPointF(px, size))
                painter.drawText(QRectF(px - 26, 2, 52, 12),
                                 Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
                                 f"{value:.{decimals}f}")
            value += step
        # vertical ruler
        y_a = self.mapToScene(QPoint(size, size)).y()
        y_b = self.mapToScene(QPoint(size, height)).y()
        low, high = sorted((y_a, y_b))
        start = math.ceil(low / step) * step
        value = start
        while value <= high + step * 0.01:
            py = self.mapFromScene(QPointF(0, value)).y()
            if size < py < height:
                painter.drawLine(QPointF(size - 5, py), QPointF(size, py))
                painter.drawText(QRectF(0, py - 6, size - 4, 12),
                                 Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                                 f"{value:.{decimals}f}")
            value += step
        # origin marker
        origin = self.mapFromScene(QPointF(0.0, 0.0))
        painter.setPen(QPen(QColor(self.theme.get("selection", "#2F80ED")), 1))
        if 0 <= origin.x() <= width:
            painter.drawLine(QPointF(origin.x(), 0), QPointF(origin.x(), size))
        if 0 <= origin.y() <= height:
            painter.drawLine(QPointF(0, origin.y()), QPointF(size, origin.y()))
        painter.restore()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self.viewport().update()
