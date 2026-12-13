"""Qt painter that renders the document without per-element QGraphicsItems.

A single scene item delegates here.  This keeps a 1000x1000 mesh interactive:
grid lines are painted in one pass and element numbers are only drawn for the
visible range when they would be legible.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Iterable

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
    QTransform,
)

from ..core.document import Annotation, Layout, Ref
from ..core.entities import Shape, ShapeType
from ..core.mathutil import Vec2, bbox, distance
from ..core.mesh import Mesh
from .handles import handle_points, rotate_button_center, rotate_button_radius, selection_box


def qcolor(value: str, alpha: float = 1.0) -> QColor:
    color = QColor(value)
    if not color.isValid():
        color = QColor("#000000")
    color.setAlphaF(max(0.0, min(1.0, alpha)))
    return color


def qpoint(point: Vec2) -> QPointF:
    return QPointF(point.x, point.y)


def polygon_q(points: Iterable[Vec2]) -> QPolygonF:
    return QPolygonF([qpoint(p) for p in points])


DASH_PATTERNS = {
    "solid": Qt.PenStyle.SolidLine,
    "dash": Qt.PenStyle.DashLine,
    "dot": Qt.PenStyle.DotLine,
    "dashdot": Qt.PenStyle.DashDotLine,
}


@dataclass
class RenderState:
    selection: set[Ref] = field(default_factory=set)
    hover: Ref | None = None
    highlight_colors: dict[str, str] = field(default_factory=dict)
    selection_color: str = "#2F80ED"
    hover_color: str = "#F2994A"
    show_handles: bool = False
    show_anchors: bool = False
    export_mode: bool = False
    y_up: bool = False
    scale: float = 3.0


class DocumentRenderer:
    def __init__(self, layout: Layout) -> None:
        self.layout = layout
        self.state = RenderState()

    # ------------------------------------------------------------------
    # Public entry point
    # ------------------------------------------------------------------
    def draw(
        self,
        painter: QPainter,
        world_rect: QRectF,
        scale: float,
        export_mode: bool = False,
        include_annotations: bool = True,
        include_highlights: bool = False,
        include_selection: bool = True,
        draw_handles: bool = True,
        include_meshes: bool = True,
        include_nodes: bool = True,
        include_shapes: bool = True,
        include_numbering: bool = True,
        include_markers: bool = True,
    ) -> None:
        """Paint the document.

        The ``include_*`` switches are the EXP-02 content toggles; they only
        affect what is drawn and never change the model.  Objects are painted
        in the document's stacking order, bottom to top, whatever their kind
        or layer; the selection overlay always goes last.
        """
        self.state.scale = max(scale, 1e-6)
        self.state.export_mode = export_mode
        painter.save()
        if export_mode:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        self._draw_objects(
            painter, world_rect,
            include_meshes=include_meshes,
            include_nodes=include_nodes,
            include_shapes=include_shapes,
            include_numbering=include_numbering,
            include_markers=include_markers,
            include_highlights=include_highlights,
            include_annotations=include_annotations,
        )
        if include_selection and not export_mode:
            self._draw_selection(painter, world_rect, draw_handles)
        painter.restore()

    def _draw_objects(
        self,
        painter: QPainter,
        world_rect: QRectF,
        include_meshes: bool = True,
        include_nodes: bool = True,
        include_shapes: bool = True,
        include_numbering: bool = True,
        include_markers: bool = True,
        include_highlights: bool = False,
        include_annotations: bool = True,
        skip_magnifiers: bool = False,
    ) -> None:
        """Paint every object in the document's stacking order, bottom to top."""
        export_mode = self.state.export_mode
        # A highlight belongs to the mesh, not to the mesh's layer: hiding
        # the grid layer leaves the highlighted cells visible, as before.
        highlighted_mesh_ids = {mesh.id for mesh in self.layout.meshes if mesh.visible}
        for key in self.layout.stack_order():
            kind, _, object_id = key.partition(":")
            if kind == "mesh":
                mesh = self.layout.mesh(object_id)
                if include_meshes and mesh is not None and self._mesh_visible(mesh, export_mode):
                    self._draw_mesh(painter, mesh, world_rect, include_nodes, include_numbering)
            elif kind == "shape":
                shape = self.layout.shape(object_id)
                if include_shapes and shape is not None and self._shape_visible(shape, export_mode):
                    if not self._shape_culled(shape, world_rect):
                        self._draw_shape(painter, shape, include_markers)
            elif kind == "highlight":
                group = next((g for g in self.layout.highlights if g.id == object_id), None)
                if include_highlights and group is not None and self._highlight_visible(group, export_mode):
                    self._draw_highlight_group(painter, group, highlighted_mesh_ids)
            elif kind == "annotation":
                annotation = self.layout.annotation(object_id)
                if include_annotations and annotation is not None:
                    self._draw_annotation_item(
                        painter, annotation, world_rect, include_highlights, skip_magnifiers
                    )

    # ------------------------------------------------------------------
    # Meshes
    # ------------------------------------------------------------------
    def _layer_opacity(self, layer_id: str) -> float:
        layer = self.layout.layer(layer_id)
        return layer.opacity if layer else 1.0

    def _mesh_visible(self, mesh: Mesh, export_mode: bool) -> bool:
        layer = self.layout.object_layer(mesh)
        if not mesh.visible or not layer.visible:
            return False
        if export_mode and not layer.export_enabled:
            return False
        return True

    def _draw_mesh(self, painter: QPainter, mesh: Mesh, world_rect: QRectF,
                   include_nodes: bool = True, include_numbering: bool = True) -> None:
        state = self.state
        scale = state.scale
        opacity = self._layer_opacity(mesh.layer_id)
        painter.save()
        painter.setOpacity(opacity)
        painter.translate(mesh.origin.x, mesh.origin.y)
        painter.rotate(mesh.rotation)

        # Visible local rectangle for culling / LOD.
        corners = [
            mesh.world_to_local(Vec2(world_rect.left(), world_rect.top())),
            mesh.world_to_local(Vec2(world_rect.right(), world_rect.top())),
            mesh.world_to_local(Vec2(world_rect.right(), world_rect.bottom())),
            mesh.world_to_local(Vec2(world_rect.left(), world_rect.bottom())),
        ]
        lx0, ly0, lx1, ly1 = bbox(corners)
        lx0 = max(0.0, lx0)
        ly0 = max(0.0, ly0)
        lx1 = min(mesh.width, lx1)
        ly1 = min(mesh.height, ly1)
        if lx1 < lx0 or ly1 < ly0:
            painter.restore()
            return

        cell_px = mesh.dx * scale
        grid_pen = QPen(qcolor(mesh.style.line_color, mesh.style.line_opacity))
        grid_pen.setWidthF(max(mesh.style.line_width, 1.0 / scale))
        grid_pen.setStyle(DASH_PATTERNS.get(mesh.style.line_style, Qt.PenStyle.SolidLine))
        grid_pen.setCapStyle(Qt.PenCapStyle.FlatCap)

        if mesh.style.fill_enabled:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(qcolor(mesh.style.fill_color, mesh.style.fill_opacity))
            painter.drawRect(QRectF(0, 0, mesh.width, mesh.height))
            painter.setBrush(Qt.BrushStyle.NoBrush)

        painter.setPen(grid_pen)
        if cell_px >= 1.8:
            j_start = max(0, int(math.floor(ly0 / mesh.dy)))
            j_end = min(mesh.ny, int(math.ceil(ly1 / mesh.dy)))
            i_start = max(0, int(math.floor(lx0 / mesh.dx)))
            i_end = min(mesh.nx, int(math.ceil(lx1 / mesh.dx)))
            # Full grid lines; clipping is handled by the view transform.
            if cell_px >= 4.0:
                for j in range(mesh.ny + 1):
                    y = j * mesh.dy
                    painter.drawLine(QPointF(0, y), QPointF(mesh.width, y))
                for i in range(mesh.nx + 1):
                    x = i * mesh.dx
                    painter.drawLine(QPointF(x, 0), QPointF(x, mesh.height))
            else:
                # Dense view: only draw lines close to the viewport to keep
                # interaction smooth.
                for j in range(j_start, j_end + 1):
                    y = j * mesh.dy
                    painter.drawLine(QPointF(0, y), QPointF(mesh.width, y))
                for i in range(i_start, i_end + 1):
                    x = i * mesh.dx
                    painter.drawLine(QPointF(x, 0), QPointF(x, mesh.height))

        # Local refinement sub-cells.
        for i, j, si, sj in self._visible_refined(mesh, lx0, ly0, lx1, ly1):
            f = float(mesh.refinement_factor(i, j))
            x0 = (i + si / f) * mesh.dx
            y0 = (j + sj / f) * mesh.dy
            painter.drawRect(QRectF(x0, y0, mesh.dx / f, mesh.dy / f))

        # Outer border.
        outer_pen = QPen(qcolor(mesh.style.outer_color, 1.0))
        outer_pen.setWidthF(max(mesh.style.outer_width, 1.0 / scale))
        painter.setPen(outer_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(QRectF(0, 0, mesh.width, mesh.height))

        # Node markers.
        if include_nodes and mesh.style.node_visible and cell_px >= 2.0:
            node_r = max(mesh.style.node_size / 2, 1.4 / scale)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(qcolor(mesh.style.node_color))
            step_i = max(1, int(math.ceil(4.0 / max(cell_px, 0.1))))
            step_j = step_i
            i0 = max(0, int(math.floor(lx0 / mesh.dx)))
            i1 = min(mesh.nx, int(math.ceil(lx1 / mesh.dx)))
            j0 = max(0, int(math.floor(ly0 / mesh.dy)))
            j1 = min(mesh.ny, int(math.ceil(ly1 / mesh.dy)))
            for j in range(j0, j1 + 1, step_j):
                for i in range(i0, i1 + 1, step_i):
                    x, y = i * mesh.dx, j * mesh.dy
                    shape = mesh.style.node_shape
                    if shape == "square":
                        painter.drawRect(QRectF(x - node_r, y - node_r, 2 * node_r, 2 * node_r))
                    elif shape == "cross":
                        painter.setPen(QPen(qcolor(mesh.style.node_color), max(0.2, node_r / 2)))
                        painter.drawLine(QPointF(x - node_r, y), QPointF(x + node_r, y))
                        painter.drawLine(QPointF(x, y - node_r), QPointF(x, y + node_r))
                        painter.setPen(Qt.PenStyle.NoPen)
                    elif shape == "diamond":
                        painter.drawPolygon(
                            polygon_q([
                                Vec2(x, y + node_r), Vec2(x + node_r, y),
                                Vec2(x, y - node_r), Vec2(x - node_r, y),
                            ])
                        )
                    else:
                        painter.drawEllipse(QPointF(x, y), node_r, node_r)
            painter.setBrush(Qt.BrushStyle.NoBrush)

        # Optional triangular split (MESH-07): one diagonal per cell.
        if mesh.show_triangulation and mesh.cell_count <= 200000:
            painter.setPen(QPen(qcolor(mesh.style.line_color, 0.7),
                                max(mesh.style.line_width, 0.8 / scale)))
            for j in range(mesh.ny):
                for i in range(mesh.nx):
                    x0, y0 = i * mesh.dx, j * mesh.dy
                    x1, y1 = x0 + mesh.dx, y0 + mesh.dy
                    if (i + j) % 2:
                        painter.drawLine(QPointF(x0, y0), QPointF(x1, y1))
                    else:
                        painter.drawLine(QPointF(x1, y0), QPointF(x0, y1))

        # Numbering (only when legible).
        if include_numbering and any((mesh.style.show_node_numbers, mesh.style.show_cell_numbers, mesh.style.show_edge_numbers)):
            self._draw_mesh_numbers(painter, mesh, (lx0, ly0, lx1, ly1), cell_px)
        painter.restore()

    def _visible_refined(self, mesh: Mesh, lx0, ly0, lx1, ly1):
        if not mesh.has_refinement:
            return
        for j in range(mesh.ny):
            for i in range(mesh.nx):
                if mesh.refinement_factor(i, j) <= 1:
                    continue
                x0, y0 = i * mesh.dx, j * mesh.dy
                if x0 > lx1 or x0 + mesh.dx < lx0 or y0 > ly1 or y0 + mesh.dy < ly0:
                    continue
                f = mesh.refinement_factor(i, j)
                for sj in range(f):
                    for si in range(f):
                        yield i, j, si, sj

    def _draw_mesh_numbers(self, painter: QPainter, mesh: Mesh, local_rect, cell_px: float) -> None:
        lx0, ly0, lx1, ly1 = local_rect
        font = QFont()
        font.setPixelSize(max(1, round(mesh.style.number_font_size)))
        painter.setFont(font)
        painter.setPen(QPen(qcolor(mesh.style.line_color)))
        # Bound to the paint device; a standalone QFontMetricsF crashes
        # when no font database is available.
        metrics = painter.fontMetrics()
        if mesh.style.show_node_numbers and cell_px >= 14:
            i0 = max(0, int(math.floor(lx0 / mesh.dx)))
            i1 = min(mesh.nx, int(math.ceil(lx1 / mesh.dx)))
            j0 = max(0, int(math.floor(ly0 / mesh.dy)))
            j1 = min(mesh.ny, int(math.ceil(ly1 / mesh.dy)))
            if (i1 - i0 + 1) * (j1 - j0 + 1) <= 4000:
                for j in range(j0, j1 + 1):
                    for i in range(i0, i1 + 1):
                        text = mesh.node_label(i, j)
                        width = metrics.horizontalAdvance(text)
                        x = i * mesh.dx + 1.2 / self.state.scale
                        y = j * mesh.dy - 1.2 / self.state.scale
                        self._text_at(painter, x, y, text)
        if mesh.style.show_cell_numbers and cell_px >= 26:
            i0 = max(0, int(math.floor(lx0 / mesh.dx)))
            i1 = min(mesh.nx - 1, int(math.floor(lx1 / mesh.dx)))
            j0 = max(0, int(math.floor(ly0 / mesh.dy)))
            j1 = min(mesh.ny - 1, int(math.floor(ly1 / mesh.dy)))
            if (i1 - i0 + 1) * (j1 - j0 + 1) <= 2500:
                for j in range(j0, j1 + 1):
                    for i in range(i0, i1 + 1):
                        text = mesh.cell_label(i, j)
                        width = metrics.horizontalAdvance(text)
                        self._text_at(painter, (i + 0.5) * mesh.dx - width / 2, (j + 0.5) * mesh.dy + metrics.ascent() / 3, text)
        if mesh.style.show_edge_numbers and cell_px >= 30 and mesh.nx * mesh.ny < 5000:
            for j in range(mesh.ny + 1):
                for i in range(mesh.nx):
                    text = mesh.hedge_label(i, j)
                    self._text_at(painter, (i + 0.5) * mesh.dx, j * mesh.dy - 1.5 / self.state.scale, text)
            for j in range(mesh.ny):
                for i in range(mesh.nx + 1):
                    painter.save()
                    painter.translate(i * mesh.dx - 1.1 / self.state.scale, (j + 0.5) * mesh.dy)
                    painter.rotate(-90)
                    painter.drawText(QPointF(0, 0), mesh.vedge_label(i, j))
                    painter.restore()

    def _text_at(self, painter: QPainter, x: float, y: float, text: str) -> None:
        """Draw baseline text that stays upright in a Y-up scene."""
        if self.state.y_up and not self.state.export_mode:
            painter.save()
            painter.translate(x, y)
            painter.scale(1.0, -1.0)
            painter.drawText(QPointF(0.0, 0.0), text)
            painter.restore()
        else:
            painter.drawText(QPointF(x, y), text)

    # ------------------------------------------------------------------
    # Shapes
    # ------------------------------------------------------------------
    def _shape_visible(self, shape: Shape, export_mode: bool) -> bool:
        layer = self.layout.object_layer(shape)
        if not shape.visible or not layer.visible:
            return False
        if export_mode and not layer.export_enabled:
            return False
        return True

    def _apply_shape_transform(self, painter: QPainter, shape: Shape) -> None:
        painter.translate(shape.pos.x, shape.pos.y)
        painter.rotate(shape.rotation)
        anchor = shape.local_anchor()
        painter.translate(-anchor.x, -anchor.y)

    def _shape_path(self, shape: Shape) -> QPainterPath:
        path = QPainterPath()
        t = shape.type
        p = shape.params
        if t in (ShapeType.RECT.value, ShapeType.SQUARE.value):
            w, h = float(p["w"]), float(p["h"])
            path.addRect(QRectF(-w / 2, -h / 2, w, h))
        elif t == ShapeType.CIRCLE.value:
            r = float(p["r"])
            path.addEllipse(QPointF(0, 0), r, r)
        elif t == ShapeType.ELLIPSE.value:
            path.addEllipse(QPointF(0, 0), float(p["rx"]), float(p["ry"]))
        elif t == ShapeType.ARC.value:
            r = float(p["r"])
            start = float(p["start"])
            end = float(p["end"])
            span = (end - start) % 360.0
            if span < 0.01:
                span = 360.0
            rect = QRectF(-r, -r, 2 * r, 2 * r)
            path.arcMoveTo(rect, start)
            path.arcTo(rect, start, span)
        elif t == ShapeType.POINT.value:
            path.addEllipse(QPointF(0, 0), 0.6, 0.6)
        else:
            points = shape.local_points()
            if points:
                path.moveTo(qpoint(points[0]))
                for point in points[1:]:
                    path.lineTo(qpoint(point))
                if shape.is_closed():
                    path.closeSubpath()
        return path

    @staticmethod
    def _shape_culled(shape: Shape, world_rect: QRectF) -> bool:
        """True when the shape lies completely outside the painted rectangle."""
        box = shape.bounding_box()
        return (
            box[2] < world_rect.left() - 2
            or box[0] > world_rect.right() + 2
            or box[3] < world_rect.top() - 2
            or box[1] > world_rect.bottom() + 2
        )

    def _draw_shape(self, painter: QPainter, shape: Shape, include_markers: bool = True) -> None:
        style = shape.style
        scale = self.state.scale
        layer_opacity = self._layer_opacity(shape.layer_id)
        painter.save()
        painter.setOpacity(layer_opacity)
        self._apply_shape_transform(painter, shape)
        path = self._shape_path(shape)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if style.fill_enabled and shape.is_closed() and shape.type != ShapeType.ARC.value:
            color = qcolor(style.fill_color, style.fill_opacity)
            painter.setBrush(QBrush(color))
        if style.stroke_enabled:
            pen = QPen(qcolor(style.stroke_color, style.stroke_opacity))
            pen.setWidthF(max(style.stroke_width, 0.7 / scale))
            pen.setStyle(DASH_PATTERNS.get(style.line_style, Qt.PenStyle.SolidLine))
            pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
            painter.setPen(pen)
        else:
            painter.setPen(Qt.PenStyle.NoPen)
        painter.drawPath(path)
        if shape.type == ShapeType.POINT.value:
            painter.setBrush(qcolor(style.stroke_color, style.stroke_opacity))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QPointF(0, 0), max(0.8, 2.0 / scale), max(0.8, 2.0 / scale))
        elif shape.type == ShapeType.ARC.value:
            painter.setBrush(Qt.BrushStyle.NoBrush)
        if include_markers:
            self._draw_shape_markers(painter, shape)
        painter.restore()

    def _draw_shape_markers(self, painter: QPainter, shape: Shape) -> None:
        style = shape.style
        if not style.stroke_enabled:
            return
        if style.marker_start == "none" and style.marker_mid == "none" and style.marker_end == "none":
            return
        points = shape.outline_local()
        if len(points) < 2:
            return
        size = max(style.marker_size, 1.5 / self.state.scale)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(qcolor(style.stroke_color))
        placements: list[tuple[str, Vec2, Vec2]] = []
        if style.marker_start != "none":
            placements.append((style.marker_start, points[0], points[1]))
        if style.marker_end != "none":
            placements.append((style.marker_end, points[-1], points[-2]))
        if style.marker_mid != "none":
            mid_index = len(points) // 2
            mid = points[mid_index]
            before = points[mid_index - 1] if mid_index > 0 else points[-1]
            placements.append((style.marker_mid, mid, before))
        for marker, point, other in placements:
            if marker == "none":
                continue
            direction = (point - other).normalized()
            if direction.length < 1e-9:
                continue
            angle = math.degrees(math.atan2(direction.y, direction.x))
            painter.save()
            painter.translate(point.x, point.y)
            painter.rotate(angle)
            if marker == "arrow":
                path = QPainterPath()
                path.moveTo(size, 0)
                path.lineTo(-size * 0.5, size * 0.45)
                path.lineTo(-size * 0.5, -size * 0.45)
                path.closeSubpath()
                painter.drawPath(path)
            elif marker == "triangle":
                painter.drawPolygon(
                    polygon_q([Vec2(size, 0), Vec2(-size, size * 0.6), Vec2(-size, -size * 0.6)])
                )
            elif marker == "circle":
                painter.drawEllipse(QPointF(0, 0), size * 0.5, size * 0.5)
            elif marker == "square":
                painter.drawRect(QRectF(-size / 2, -size / 2, size, size))
            elif marker == "bar":
                painter.drawRect(QRectF(-size / 6, -size / 2, size / 3, size))
            painter.restore()
        painter.setBrush(Qt.BrushStyle.NoBrush)

    # ------------------------------------------------------------------
    # Overlays
    # ------------------------------------------------------------------
    def _ref_polygon(self, ref: Ref) -> QPolygonF | None:
        if ref.kind == "shape":
            shape = self.layout.shape(ref.shape_id)
            if shape is None:
                return None
            return polygon_q(shape.outline_world())
        mesh = self.layout.mesh(ref.mesh_id)
        if mesh is None:
            return None
        if ref.kind == "cell":
            return polygon_q(mesh.cell_world(ref.i, ref.j))
        if ref.kind == "mesh":
            return polygon_q(mesh.corners_world())
        return None

    def _draw_overlay(self, painter: QPainter, refs: Iterable[Ref], color: str, alpha: float, width_px: float = 2.0) -> None:
        scale = self.state.scale
        pen = QPen(qcolor(color, 0.95))
        pen.setWidthF(max(width_px / scale, 0.08))
        painter.save()
        for ref in refs:
            if ref.kind in ("node",):
                mesh = self.layout.mesh(ref.mesh_id)
                if mesh and mesh.visible:
                    point = mesh.node_world(ref.i, ref.j)
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(qcolor(color, 1.0))
                    r = max(2.2 / scale, 0.35)
                    painter.drawEllipse(qpoint(point), r, r)
                    continue
            if ref.kind in ("hedge", "vedge"):
                mesh = self.layout.mesh(ref.mesh_id)
                if mesh and mesh.visible:
                    a, b = mesh.edge_world("H" if ref.kind == "hedge" else "V", ref.i, ref.j)
                    painter.setPen(QPen(qcolor(color, 0.95), max(3.0 / scale, 0.15)))
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawLine(qpoint(a), qpoint(b))
                    continue
            if ref.kind == "annotation":
                annotation = self.layout.annotation(ref.annotation_id)
                if annotation:
                    x0, y0, x1, y1 = annotation.bounds()
                    painter.setPen(pen)
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawRect(QRectF(x0, y0, x1 - x0, y1 - y0))
                    continue
            polygon = self._ref_polygon(ref)
            if polygon is not None:
                painter.setPen(pen)
                painter.setBrush(QBrush(qcolor(color, alpha)))
                painter.drawPolygon(polygon)
        painter.restore()

    def _highlight_visible(self, group, export_mode: bool) -> bool:
        if not group.visible:
            return False
        if group.kind == "shape":
            shape = self.layout.shape(group.shape_id)
            # A group owned by a hidden shape is hidden with it.
            if shape is None or not self._shape_visible(shape, export_mode):
                return False
        return True

    def _draw_highlight_group(self, painter: QPainter, group, visible_mesh_ids: set[str]) -> None:
        """Paint one highlight group.

        A highlighted cell gets a filled interior while its four edges stay
        ordinary grid lines, and each of its corners gets an enlarged dot.
        An edge or node highlighted on its own is drawn as a thick coloured
        line or a single enlarged dot.  Overlapping groups stack, so a cell in
        two groups shows both colours.
        """
        scale = self.state.scale
        colour = group.color
        inset = 0.8 / scale
        dot_radius = max(3.2 / scale, 0.6)
        painter.save()

        # Cell interiors only; the grid lines around them stay untouched.
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(qcolor(colour, 0.6)))
        corner_nodes: list[Vec2] = []
        for ref in group.refs:
            if ref.kind == "cell" and ref.mesh_id in visible_mesh_ids:
                mesh = self.layout.mesh(ref.mesh_id)
                if mesh is None:
                    continue
                corners = mesh.cell_world(ref.i, ref.j)
                centre = mesh.cell_center_world(ref.i, ref.j)
                shrunk = [p + (centre - p).normalized() * min(inset, 0.45 * min(mesh.dx, mesh.dy))
                          for p in corners]
                painter.drawPolygon(polygon_q(shrunk))
                corner_nodes.extend(corners)
            elif ref.kind == "shape":
                shape = self.layout.shape(ref.shape_id)
                if shape is not None:
                    painter.drawPolygon(polygon_q(shape.outline_world()))

        # Edges highlighted on their own become thick coloured lines.
        edge_pen = QPen(qcolor(colour, 0.95), max(4.0 / scale, 0.3))
        edge_pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        painter.setPen(edge_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for ref in group.refs:
            if ref.kind in ("hedge", "vedge") and ref.mesh_id in visible_mesh_ids:
                mesh = self.layout.mesh(ref.mesh_id)
                if mesh is None:
                    continue
                a, b = mesh.edge_world("H" if ref.kind == "hedge" else "V", ref.i, ref.j)
                painter.drawLine(qpoint(a), qpoint(b))

        # Enlarged dots on the corners of highlighted cells and on single nodes.
        painter.setPen(QPen(QColor("#FFFFFF"), max(0.8 / scale, 0.05)))
        painter.setBrush(qcolor(colour, 1.0))
        for point in corner_nodes:
            painter.drawEllipse(qpoint(point), dot_radius, dot_radius)
        for ref in group.refs:
            if ref.kind == "node" and ref.mesh_id in visible_mesh_ids:
                mesh = self.layout.mesh(ref.mesh_id)
                if mesh is not None:
                    point = mesh.node_world(ref.i, ref.j)
                    painter.drawEllipse(qpoint(point), dot_radius, dot_radius)
        painter.restore()

    def _draw_selection(self, painter: QPainter, world_rect: QRectF, draw_handles: bool) -> None:
        refs = list(self.state.selection)
        # A selected shape is shown selected by the frame around it alone: the
        # shape itself is left exactly as it is.  Grid elements and
        # annotations have no frame of their own, so they keep their mark.
        marked = [ref for ref in refs if ref.kind != "shape"]
        if marked:
            self._draw_overlay(painter, marked, self.state.selection_color, 0.18, 1.8)
        if self.state.hover and self.state.hover not in self.state.selection:
            self._draw_overlay(painter, [self.state.hover], self.state.hover_color, 0.18, 1.8)
        if not draw_handles or not refs:
            return
        shapes: list[Shape] = []
        for ref in refs:
            if ref.kind == "shape":
                shape = self.layout.shape(ref.shape_id)
                if shape and shape not in shapes:
                    shapes.append(shape)
            elif ref.kind in ("mesh", "node", "hedge", "vedge", "cell"):
                mesh = self.layout.mesh(ref.mesh_id)
                if mesh:
                    self._draw_mesh_outline(painter, mesh)
        if not shapes:
            return
        # One frame around all selected shapes, at the same place the tools
        # hit-test its handles.
        self._draw_selection_frame(painter, selection_box(shapes))
        if self.state.show_anchors:
            for shape in shapes:
                self._draw_anchor_marker(painter, shape)
        if len(shapes) == 1 and not self.state.export_mode:
            self._draw_vertex_labels(painter, shapes[0])

    def _draw_vertex_labels(self, painter: QPainter, shape: Shape) -> None:
        x0, y0, x1, y1 = shape.bounding_box()
        offset = 3.0 / max(self.state.scale, 1e-9)
        font = QFont(painter.font())
        font.setPixelSize(max(1, round(8.0 / max(self.state.scale, 1e-9))))
        old_font = painter.font()
        painter.setFont(font)
        painter.setPen(QPen(qcolor("#334155")))
        metrics = painter.fontMetrics()
        for x, y, align_right, above in (
            (x0, y0, False, False),
            (x1, y0, True, False),
            (x0, y1, False, True),
            (x1, y1, True, True),
        ):
            text = f"({x:.2f}, {y:.2f})"
            width = metrics.horizontalAdvance(text)
            tx = x - width if align_right else x
            ty = y + offset if above else y - offset
            self._text_at(painter, tx, ty, text)
        painter.setFont(old_font)

    def _draw_mesh_outline(self, painter: QPainter, mesh: Mesh) -> None:
        pen = QPen(qcolor(self.state.selection_color, 0.9))
        pen.setWidthF(max(1.5 / self.state.scale, 0.08))
        pen.setStyle(Qt.PenStyle.DashLine)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPolygon(polygon_q(mesh.corners_world()))

    def _draw_selection_frame(self, painter: QPainter, box) -> None:
        """The dashed frame with its eight handles and the rotate button."""
        scale = self.state.scale
        colour = qcolor(self.state.selection_color)
        pen = QPen(colour, 0.9)
        pen.setWidthF(max(1.2 / scale, 0.06))
        pen.setStyle(Qt.PenStyle.DashLine)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(QRectF(box[0], box[1], box[2] - box[0], box[3] - box[1]))
        if self.state.export_mode:
            return
        handle_size = 7.0 / scale
        painter.setPen(QPen(qcolor("#FFFFFF"), max(1.0 / scale, 0.05)))
        painter.setBrush(colour)
        for _key, point in handle_points(box).items():
            painter.drawRect(
                QRectF(point.x - handle_size / 2, point.y - handle_size / 2, handle_size, handle_size)
            )
        self._draw_rotate_button(painter, box)

    def _draw_rotate_button(self, painter: QPainter, box) -> None:
        """A round button above the frame; dragging it rotates the selection."""
        scale = self.state.scale
        colour = qcolor(self.state.selection_color)
        centre = rotate_button_center(box, scale)
        radius = rotate_button_radius(scale)
        # stem from the frame up to the button
        painter.setPen(QPen(colour, max(1.2 / scale, 0.06)))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawLine(QPointF(centre.x, box[3]), QPointF(centre.x, centre.y - radius))
        painter.setBrush(qcolor("#FFFFFF"))
        painter.drawEllipse(qpoint(centre), radius, radius)
        # the icon: three quarters of a circle with an arrow head on its end
        icon = radius * 0.5
        start, span = 60.0, 270.0
        rect = QRectF(centre.x - icon, centre.y - icon, 2 * icon, 2 * icon)
        path = QPainterPath()
        path.arcMoveTo(rect, start)
        path.arcTo(rect, start, span)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
        # Qt measures arc angles counter-clockwise from 3 o'clock, so the
        # point at an angle is (cx + r cos, cy - r sin) in painter coordinates.
        end = math.radians(start + span)
        tip = Vec2(centre.x + icon * math.cos(end), centre.y - icon * math.sin(end))
        direction = Vec2(-math.sin(end), -math.cos(end))
        normal = Vec2(direction.y, -direction.x)
        head = radius * 0.36
        base = tip - direction * head
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(colour)
        painter.drawPolygon(polygon_q([
            tip + direction * head * 0.4,
            base + normal * head * 0.6,
            base - normal * head * 0.6,
        ]))

    def _draw_anchor_marker(self, painter: QPainter, shape: Shape) -> None:
        scale = self.state.scale
        anchor = shape.world_anchor()
        r = 4.0 / scale
        painter.setPen(QPen(qcolor("#C00000"), max(1.0 / scale, 0.05)))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(qpoint(anchor), r, r)
        painter.drawLine(QPointF(anchor.x - r * 1.8, anchor.y), QPointF(anchor.x + r * 1.8, anchor.y))
        painter.drawLine(QPointF(anchor.x, anchor.y - r * 1.8), QPointF(anchor.x, anchor.y + r * 1.8))

    # ------------------------------------------------------------------
    # Annotations
    # ------------------------------------------------------------------
    def _draw_annotation_item(self, painter: QPainter, annotation: Annotation, world_rect: QRectF,
                              include_highlights: bool = False, skip_magnifiers: bool = False) -> None:
        layer = self.layout.object_layer(annotation)
        if not annotation.visible or not layer.visible:
            return
        if self.state.export_mode and not layer.export_enabled:
            return
        if skip_magnifiers and annotation.kind == "magnifier":
            return
        painter.save()
        painter.setOpacity(layer.opacity)
        try:
            self._draw_annotation(painter, annotation, world_rect, include_highlights)
        finally:
            painter.restore()

    def _font(self, annotation: Annotation) -> QFont:
        font = QFont(annotation.style.font_family or "")
        font.setPixelSize(max(1, round(annotation.style.font_size)))
        font.setBold(annotation.style.bold)
        font.setItalic(annotation.style.italic)
        return font

    def _draw_annotation(self, painter: QPainter, annotation: Annotation, world_rect: QRectF, include_highlights: bool) -> None:
        style = annotation.style
        if annotation.kind == "text":
            self._draw_text(painter, annotation)
        elif annotation.kind == "arrow":
            self._draw_arrow(painter, annotation)
        elif annotation.kind == "dimension":
            self._draw_dimension(painter, annotation)
        elif annotation.kind == "numbering":
            self._draw_numbering(painter, annotation)
        elif annotation.kind == "magnifier":
            self._draw_magnifier(painter, annotation, world_rect, include_highlights)

    def _draw_text(self, painter: QPainter, annotation: Annotation) -> None:
        style = annotation.style
        font = self._font(annotation)
        painter.setFont(font)
        # Bound to the paint device; a standalone QFontMetricsF crashes
        # when no font database is available.
        metrics = painter.fontMetrics()
        lines = (annotation.text or " ").split("\n")
        line_height = metrics.lineSpacing()
        x = annotation.pos.x
        y = annotation.pos.y
        if style.background:
            width = max(metrics.horizontalAdvance(line) for line in lines) if lines else 0
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(qcolor(style.background_color, 0.9))
            painter.drawRect(QRectF(x - 1, y - (len(lines) - 1) * line_height - metrics.descent(),
                                    width + 2, (len(lines) - 1) * line_height + metrics.ascent() + metrics.descent()))
        painter.setPen(qcolor(style.color))
        for index, line in enumerate(lines):
            draw_x = x
            if style.align == "center":
                draw_x = x - metrics.horizontalAdvance(line) / 2
            elif style.align == "right":
                draw_x = x - metrics.horizontalAdvance(line)
            self._text_at(painter, draw_x, y - index * line_height, line)

    def _draw_arrow(self, painter: QPainter, annotation: Annotation) -> None:
        style = annotation.style
        a, b = annotation.pos, annotation.end
        pen = QPen(qcolor(style.color))
        pen.setWidthF(max(style.line_width, 0.7 / self.state.scale))
        painter.setPen(pen)
        painter.drawLine(qpoint(a), qpoint(b))
        self._arrow_head(painter, a, b, style.color, max(style.font_size * 0.6, 1.5))
        if annotation.text:
            font = self._font(annotation)
            painter.setFont(font)
            painter.setPen(qcolor(style.color))
            mid = (a + b) / 2
            self._text_at(painter, mid.x, mid.y + style.font_size * 0.4, annotation.text)

    def _arrow_head(self, painter: QPainter, a: Vec2, b: Vec2, color: str, size: float) -> None:
        direction = (b - a).normalized()
        if direction.length < 1e-9:
            return
        angle = math.degrees(math.atan2(direction.y, direction.x))
        painter.save()
        painter.translate(b.x, b.y)
        painter.rotate(angle)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(qcolor(color))
        path = QPainterPath()
        path.moveTo(0, 0)
        path.lineTo(-size, size * 0.4)
        path.lineTo(-size, -size * 0.4)
        path.closeSubpath()
        painter.drawPath(path)
        painter.restore()

    def _draw_dimension(self, painter: QPainter, annotation: Annotation) -> None:
        style = annotation.style
        p1, p2 = annotation.pos, annotation.end
        direction = (p2 - p1).normalized()
        if direction.length < 1e-9:
            return
        normal = direction.perpendicular()
        offset = float(annotation.params.get("offset", 4.0))
        offset_point = normal * offset
        a, b = p1 + offset_point, p2 + offset_point
        pen = QPen(qcolor(style.color))
        pen.setWidthF(max(style.line_width, 0.7 / self.state.scale))
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawLine(qpoint(p1), qpoint(p1 + normal * (offset + 1.5)))
        painter.drawLine(qpoint(p2), qpoint(p2 + normal * (offset + 1.5)))
        painter.drawLine(qpoint(a), qpoint(b))
        self._arrow_head(painter, b, a, style.color, max(style.font_size * 0.4, 1.2))
        self._arrow_head(painter, a, b, style.color, max(style.font_size * 0.4, 1.2))
        length = distance(p1, p2)
        text = annotation.text or f"{length:.2f} mm"
        font = self._font(annotation)
        painter.setFont(font)
        painter.setPen(qcolor(style.color))
        mid = (a + b) / 2
        # Bound to the paint device; a standalone QFontMetricsF crashes
        # when no font database is available.
        metrics = painter.fontMetrics()
        self._text_at(painter, mid.x - metrics.horizontalAdvance(text) / 2, mid.y + style.font_size * 0.25, text)

    def _draw_numbering(self, painter: QPainter, annotation: Annotation) -> None:
        style = annotation.style
        radius = float(annotation.params.get("radius", 5.0))
        painter.setPen(QPen(qcolor(style.color), max(style.line_width, 0.7 / self.state.scale)))
        painter.setBrush(qcolor(style.background_color, 0.95))
        painter.drawEllipse(qpoint(annotation.pos), radius, radius)
        font = self._font(annotation)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(qcolor(style.color))
        # Bound to the paint device; a standalone QFontMetricsF crashes
        # when no font database is available.
        metrics = painter.fontMetrics()
        text = annotation.text or "1"
        self._text_at(
            painter,
            annotation.pos.x - metrics.horizontalAdvance(text) / 2,
            annotation.pos.y + metrics.ascent() / 2 - metrics.descent() / 3,
            text,
        )

    def _draw_magnifier(self, painter: QPainter, annotation: Annotation, world_rect: QRectF, include_highlights: bool) -> None:
        style = annotation.style
        radius = float(annotation.params.get("radius", 18.0))
        source_radius = float(annotation.params.get("source_radius", radius / max(annotation.params.get("scale", 2.5), 0.1)))
        scale = max(float(annotation.params.get("scale", 2.5)), 0.1)
        source = annotation.end if annotation.end.length > 0 else annotation.pos - Vec2(radius * 2.5, 0)
        centre = annotation.pos
        painter.save()
        clip = QPainterPath()
        clip.addEllipse(qpoint(centre), radius, radius)
        painter.setClipPath(clip, Qt.ClipOperation.IntersectClip)
        painter.save()
        painter.translate(centre.x, centre.y)
        painter.scale(scale, scale)
        painter.translate(-source.x, -source.y)
        self._draw_content_only(painter, world_rect, include_highlights)
        painter.restore()
        painter.setClipping(False)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(qcolor(style.color), max(style.line_width * 2, 1.0 / self.state.scale)))
        painter.drawEllipse(qpoint(centre), radius, radius)
        # Leader line and source indicator.
        painter.setPen(QPen(qcolor(style.color), max(style.line_width, 0.7 / self.state.scale), Qt.PenStyle.DashLine))
        direction = (centre - source).normalized()
        if direction.length > 1e-9:
            painter.drawLine(
                qpoint(source + direction * source_radius),
                qpoint(centre - direction * radius),
            )
        painter.drawEllipse(qpoint(source), source_radius, source_radius)
        if annotation.text:
            font = self._font(annotation)
            painter.setFont(font)
            painter.setPen(qcolor(style.color))
            self._text_at(painter, centre.x + radius + 2, centre.y, annotation.text)
        painter.restore()

    def _draw_content_only(self, painter: QPainter, world_rect: QRectF, include_highlights: bool) -> None:
        self._draw_objects(
            painter, world_rect,
            include_highlights=include_highlights,
            skip_magnifiers=True,
        )
