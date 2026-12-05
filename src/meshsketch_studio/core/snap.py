"""Snapping helpers (grid, nodes, vertices, object alignment)."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .document import Layout, Ref
from .mathutil import EPS, Vec2, distance, normalize_angle


@dataclass
class SnapGuide:
    kind: str  # vertical | horizontal | point
    a: Vec2
    b: Vec2
    label: str = ""


@dataclass
class SnapResult:
    point: Vec2
    guides: list[SnapGuide] = field(default_factory=list)
    snapped: bool = False


@dataclass
class MoveSnapResult:
    dx: float
    dy: float
    guides: list[SnapGuide] = field(default_factory=list)


class SnapEngine:
    def __init__(self, layout: Layout) -> None:
        self.layout = layout

    # -- point snapping ----------------------------------------------
    def _candidates(self, exclude_ids: set[str]) -> list[tuple[Vec2, str]]:
        candidates: list[tuple[Vec2, str]] = []
        for mesh in self.layout.meshes:
            if mesh.id in exclude_ids:
                continue
            layer = self.layout.object_layer(mesh)
            if not mesh.visible or not layer.visible:
                continue
            for corner in mesh.corners_world():
                candidates.append((corner, "mesh.corner"))
            for j in (0, mesh.ny):
                for i in range(0, mesh.nx + 1, max(1, mesh.nx // 12)):
                    candidates.append((mesh.node_world(i, j), "mesh.node"))
            for i in (0, mesh.nx):
                for j in range(0, mesh.ny + 1, max(1, mesh.ny // 12)):
                    candidates.append((mesh.node_world(i, j), "mesh.node"))
        for shape in self.layout.shapes:
            if shape.id in exclude_ids:
                continue
            layer = self.layout.object_layer(shape)
            if not shape.visible or not layer.visible:
                continue
            for _key, local in shape.anchor_catalog():
                candidates.append((shape._world_of_local(local), "shape.anchor"))
            for point in shape.display_vertices_world():
                candidates.append((point, "shape.vertex"))
        for annotation in self.layout.annotations:
            if annotation.id in exclude_ids or not annotation.visible:
                continue
            candidates.append((annotation.pos, "annotation.anchor"))
        return candidates

    def nearest_node(self, point: Vec2, tolerance: float, exclude_ids: set[str]) -> tuple[Vec2, str] | None:
        """O(1) nearest mesh node lookup per mesh."""
        best: tuple[Vec2, str] | None = None
        best_dist = tolerance
        for mesh in self.layout.meshes:
            if mesh.id in exclude_ids:
                continue
            layer = self.layout.object_layer(mesh)
            if not mesh.visible or not layer.visible:
                continue
            local = mesh.world_to_local(point)
            i = max(0, min(mesh.nx, int(round(local.x / mesh.dx))))
            j = max(0, min(mesh.ny, int(round(local.y / mesh.dy))))
            node = mesh.node_world(i, j)
            d = distance(node, point)
            if d <= best_dist:
                best_dist = d
                best = (node, f"N{i},{j}")
        return best

    def snap_point(
        self,
        point: Vec2,
        pixels_per_mm: float,
        threshold_px: float = 8.0,
        exclude_ids: set[str] | None = None,
        grid_step: float = 0.0,
        snap_to_grid: bool = False,
        snap_to_objects: bool = True,
    ) -> SnapResult:
        exclude_ids = exclude_ids or set()
        tolerance = max(0.0, threshold_px) / max(pixels_per_mm, 1e-9)
        if tolerance <= 0:
            return SnapResult(point, [], False)
        if snap_to_objects:
            node = self.nearest_node(point, tolerance, exclude_ids)
            if node is not None:
                target, label = node
                size = max(6.0, tolerance * 2)
                return SnapResult(
                    target,
                    [
                        SnapGuide("vertical", Vec2(target.x, target.y - size), Vec2(target.x, target.y + size), label),
                        SnapGuide("horizontal", Vec2(target.x - size, target.y), Vec2(target.x + size, target.y), label),
                    ],
                    True,
                )
            nearest: tuple[float, Vec2, str] | None = None
            for candidate, label in self._candidates(exclude_ids):
                d = distance(candidate, point)
                if d <= tolerance and (nearest is None or d < nearest[0]):
                    nearest = (d, candidate, label)
            if nearest is not None:
                _, target, label = nearest
                size = max(6.0, tolerance * 2)
                return SnapResult(
                    target,
                    [
                        SnapGuide("vertical", Vec2(target.x, target.y - size), Vec2(target.x, target.y + size), label),
                        SnapGuide("horizontal", Vec2(target.x - size, target.y), Vec2(target.x + size, target.y), label),
                    ],
                    True,
                )
        if snap_to_grid and grid_step > 0:
            gx = round(point.x / grid_step) * grid_step
            gy = round(point.y / grid_step) * grid_step
            if distance(Vec2(gx, gy), point) <= tolerance:
                return SnapResult(
                    Vec2(gx, gy),
                    [SnapGuide("point", Vec2(gx, gy), Vec2(gx, gy), "grid")],
                    True,
                )
        return SnapResult(point, [], False)

    # -- object alignment --------------------------------------------
    def _object_boxes(self, exclude_ids: set[str]) -> list[tuple[float, float, float, float]]:
        boxes = []
        for mesh in self.layout.meshes:
            if mesh.id in exclude_ids:
                continue
            layer = self.layout.object_layer(mesh)
            if mesh.visible and layer.visible:
                boxes.append(mesh.bounding_box_world())
        for shape in self.layout.shapes:
            if shape.id in exclude_ids:
                continue
            layer = self.layout.object_layer(shape)
            if shape.visible and layer.visible:
                boxes.append(shape.bounding_box())
        return boxes

    def snap_move(
        self,
        bounds: tuple[float, float, float, float],
        dx: float,
        dy: float,
        pixels_per_mm: float,
        threshold_px: float = 8.0,
        exclude_ids: set[str] | None = None,
    ) -> MoveSnapResult:
        exclude_ids = exclude_ids or set()
        tolerance = max(0.0, threshold_px) / max(pixels_per_mm, 1e-9)
        if tolerance <= 0:
            return MoveSnapResult(dx, dy)
        x0, y0, x1, y1 = bounds
        targets = self._object_boxes(exclude_ids)
        best_x: tuple[float, float] | None = None
        best_y: tuple[float, float] | None = None
        for bx0, by0, bx1, by1 in targets:
            for source, target in (
                (x0 + dx, bx0),
                ((x0 + x1) / 2 + dx, (bx0 + bx1) / 2),
                (x1 + dx, bx1),
            ):
                diff = target - source
                if abs(diff) <= tolerance and (best_x is None or abs(diff) < abs(best_x[0])):
                    best_x = (diff, target)
            for source, target in (
                (y0 + dy, by0),
                ((y0 + y1) / 2 + dy, (by0 + by1) / 2),
                (y1 + dy, by1),
            ):
                diff = target - source
                if abs(diff) <= tolerance and (best_y is None or abs(diff) < abs(best_y[0])):
                    best_y = (diff, target)
        guides: list[SnapGuide] = []
        if best_x is not None:
            dx += best_x[0]
            guides.append(
                SnapGuide(
                    "vertical",
                    Vec2(best_x[1], -1e6),
                    Vec2(best_x[1], 1e6),
                    "align",
                )
            )
        if best_y is not None:
            dy += best_y[0]
            guides.append(
                SnapGuide(
                    "horizontal",
                    Vec2(-1e6, best_y[1]),
                    Vec2(1e6, best_y[1]),
                    "align",
                )
            )
        return MoveSnapResult(dx, dy, guides)

    @staticmethod
    def snap_angle(
        center: Vec2,
        point: Vec2,
        step: float = 15.0,
        tolerance_deg: float = 3.0,
        reference: float = 0.0,
    ) -> tuple[Vec2, bool]:
        if step <= 0:
            return point, False
        angle = math.degrees(math.atan2(point.y - center.y, point.x - center.x))
        snapped = round((angle - reference) / step) * step + reference
        diff = abs((snapped - angle + 180) % 360 - 180)
        if diff <= tolerance_deg:
            length = distance(center, point)
            rad = math.radians(snapped)
            return Vec2(center.x + length * math.cos(rad), center.y + length * math.sin(rad)), True
        return point, False
