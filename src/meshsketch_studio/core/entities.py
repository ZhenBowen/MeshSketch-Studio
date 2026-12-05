"""Geometric shape entities.

A shape keeps its geometry in a local, unrotated frame.  The document stores
an anchor point plus rotation, and every local point is mapped to world space
with ``world = pos + R(local - local_anchor)``.  Changing the anchor therefore
never moves the object; changing a size keeps the anchor's world coordinate
fixed.
"""

from __future__ import annotations

import copy
import math
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Iterable

from .ids import new_id
from .mathutil import (
    EPS,
    Vec2,
    angle_between,
    arc_points,
    bbox,
    circle_points,
    distance,
    ellipse_points,
    point_in_polygon,
    point_segment_distance,
    polygon_area,
    polygon_centroid,
    rotate,
)
from .style import ShapeStyle


class ShapeType(str, Enum):
    RECT = "rect"
    SQUARE = "square"
    CIRCLE = "circle"
    ELLIPSE = "ellipse"
    TRIANGLE = "triangle"
    POLYGON = "polygon"
    POINT = "point"
    LINE = "line"
    POLYLINE = "polyline"
    ARC = "arc"


CLOSED_TYPES = {
    ShapeType.RECT,
    ShapeType.SQUARE,
    ShapeType.CIRCLE,
    ShapeType.ELLIPSE,
    ShapeType.TRIANGLE,
    ShapeType.POLYGON,
}
POINT_TYPES = {ShapeType.LINE, ShapeType.POLYLINE}
CURVE_TYPES = {ShapeType.CIRCLE, ShapeType.ELLIPSE, ShapeType.ARC}


def _regular_polygon(radius: float, count: int) -> list[list[float]]:
    return [
        [
            radius * math.cos(math.pi / 2 + 2 * math.pi * i / count),
            radius * math.sin(math.pi / 2 + 2 * math.pi * i / count),
        ]
        for i in range(count)
    ]


@dataclass
class Shape:
    id: str = field(default_factory=lambda: new_id("sh_"))
    name: str = "Shape"
    type: str = ShapeType.RECT.value
    params: dict[str, Any] = field(default_factory=dict)
    anchor: str = "center"
    pos: Vec2 = field(default_factory=Vec2)
    rotation: float = 0.0
    style: ShapeStyle = field(default_factory=ShapeStyle)
    layer_id: str = ""
    visible: bool = True
    locked: bool = False
    group_id: str | None = None

    def __post_init__(self) -> None:
        if not self.id:
            self.id = new_id("sh_")
        try:
            ShapeType(self.type)
        except ValueError:
            self.type = ShapeType.RECT.value
        defaults = self._default_params()
        for key, value in defaults.items():
            self.params.setdefault(key, value)
        self.rotation = float(self.rotation) % 360.0
        self.pos = Vec2(float(self.pos.x), float(self.pos.y))
        if self.type == ShapeType.SQUARE.value:
            self.params["w"] = max(EPS, float(self.params.get("w", 40.0)))
            self.params["h"] = self.params["w"]
        self._validate_params()

    # -- construction -------------------------------------------------
    @staticmethod
    def _default_params() -> dict[str, Any]:
        return {
            "w": 40.0,
            "h": 25.0,
            "r": 20.0,
            "rx": 25.0,
            "ry": 15.0,
            "points": [[-20.0, -12.0], [20.0, -12.0], [0.0, 18.0]],
            "start": 0.0,
            "end": 90.0,
        }

    @classmethod
    def create(cls, shape_type: str, **kwargs: Any) -> "Shape":
        defaults = cls._default_params()
        params = kwargs.pop("params", None)
        shape = cls(type=shape_type, params={**defaults, **(params or {})}, **kwargs)
        shape.params = {**defaults, **(params or {})}
        if shape_type == ShapeType.SQUARE.value:
            shape.params["h"] = shape.params["w"]
        return shape

    @classmethod
    def from_world_rect(
        cls,
        p1: Vec2,
        p2: Vec2,
        shape_type: str = ShapeType.RECT.value,
        style: ShapeStyle | None = None,
        layer_id: str = "",
    ) -> "Shape":
        center = Vec2((p1.x + p2.x) / 2, (p1.y + p2.y) / 2)
        w = max(abs(p2.x - p1.x), EPS)
        h = max(abs(p2.y - p1.y), EPS)
        if shape_type == ShapeType.SQUARE.value:
            side = max(w, h)
            w = h = side
        return cls(
            name=shape_type.capitalize(),
            type=shape_type,
            params={"w": w, "h": h},
            anchor="center",
            pos=center,
            style=style or ShapeStyle(),
            layer_id=layer_id,
        )

    @classmethod
    def from_center_radius(
        cls, center: Vec2, radius: float, style: ShapeStyle | None = None, layer_id: str = ""
    ) -> "Shape":
        return cls(
            name="Circle",
            type=ShapeType.CIRCLE.value,
            params={"r": max(radius, EPS)},
            pos=center,
            style=style or ShapeStyle(),
            layer_id=layer_id,
        )

    @classmethod
    def from_ellipse(
        cls, center: Vec2, rx: float, ry: float, style: ShapeStyle | None = None, layer_id: str = ""
    ) -> "Shape":
        return cls(
            name="Ellipse",
            type=ShapeType.ELLIPSE.value,
            params={"rx": max(rx, EPS), "ry": max(ry, EPS)},
            pos=center,
            style=style or ShapeStyle(),
            layer_id=layer_id,
        )

    @classmethod
    def from_world_points(
        cls,
        points: Iterable[Vec2],
        shape_type: str = ShapeType.POLYGON.value,
        style: ShapeStyle | None = None,
        layer_id: str = "",
    ) -> "Shape":
        world = [Vec2(float(p.x), float(p.y)) for p in points]
        if shape_type == ShapeType.LINE.value and len(world) > 2:
            world = [world[0], world[-1]]
        centroid = polygon_centroid(world) if len(world) > 2 else Vec2(
            sum(p.x for p in world) / max(len(world), 1),
            sum(p.y for p in world) / max(len(world), 1),
        )
        local = [[p.x - centroid.x, p.y - centroid.y] for p in world]
        return cls(
            name=ShapeType(shape_type).name.capitalize(),
            type=shape_type,
            params={"points": local},
            anchor="centroid",
            pos=centroid,
            style=style or ShapeStyle(),
            layer_id=layer_id,
        )

    @classmethod
    def from_arc(
        cls,
        center: Vec2,
        radius: float,
        start_deg: float,
        end_deg: float,
        style: ShapeStyle | None = None,
        layer_id: str = "",
    ) -> "Shape":
        return cls(
            name="Arc",
            type=ShapeType.ARC.value,
            params={"r": max(radius, EPS), "start": float(start_deg), "end": float(end_deg)},
            pos=center,
            style=style or ShapeStyle(),
            layer_id=layer_id,
        )

    @classmethod
    def from_point(
        cls, pos: Vec2, style: ShapeStyle | None = None, layer_id: str = ""
    ) -> "Shape":
        return cls(
            name="Point",
            type=ShapeType.POINT.value,
            params={},
            pos=pos,
            style=style or ShapeStyle(),
            layer_id=layer_id,
        )

    # -- validation ---------------------------------------------------
    def _validate_params(self) -> None:
        params = self.params
        for key in ("w", "h"):
            if key in params:
                params[key] = max(EPS, float(params[key]))
        if self.type == ShapeType.SQUARE.value:
            params["h"] = params["w"]
        for key in ("r", "rx", "ry"):
            if key in params:
                params[key] = max(EPS, float(params[key]))
        if "points" in params:
            pts = params["points"]
            if not isinstance(pts, list):
                pts = list(pts)
            clean: list[list[float]] = []
            for p in pts:
                if isinstance(p, (list, tuple)) and len(p) >= 2:
                    clean.append([float(p[0]), float(p[1])])
            minimum = 2 if self.type in (ShapeType.LINE.value, ShapeType.POLYLINE.value) else 3
            if len(clean) < minimum:
                clean = self._default_params()["points"]
            params["points"] = clean
        if self.type == ShapeType.ARC.value:
            params["start"] = float(params.get("start", 0.0)) % 360.0
            params["end"] = float(params.get("end", 90.0)) % 360.0

    # -- anchors ------------------------------------------------------
    def _outline_for_bbox(self) -> list[Vec2]:
        return list(self.outline_local())

    def anchor_catalog(self) -> list[tuple[str, Vec2]]:
        t = self.type
        params = self.params
        if t in (ShapeType.RECT.value, ShapeType.SQUARE.value):
            w = float(params["w"])
            h = float(params.get("h", w))
            return [
                ("center", Vec2(0, 0)),
                ("top", Vec2(0, h / 2)),
                ("bottom", Vec2(0, -h / 2)),
                ("left", Vec2(-w / 2, 0)),
                ("right", Vec2(w / 2, 0)),
                ("top_left", Vec2(-w / 2, h / 2)),
                ("top_right", Vec2(w / 2, h / 2)),
                ("bottom_left", Vec2(-w / 2, -h / 2)),
                ("bottom_right", Vec2(w / 2, -h / 2)),
            ]
        if t in (ShapeType.CIRCLE.value, ShapeType.ELLIPSE.value):
            rx = float(params.get("r", params.get("rx", 20.0)))
            ry = float(params.get("r", params.get("ry", 20.0)))
            return [
                ("center", Vec2(0, 0)),
                ("top", Vec2(0, ry)),
                ("bottom", Vec2(0, -ry)),
                ("left", Vec2(-rx, 0)),
                ("right", Vec2(rx, 0)),
                ("top_left", Vec2(-rx, ry)),
                ("top_right", Vec2(rx, ry)),
                ("bottom_left", Vec2(-rx, -ry)),
                ("bottom_right", Vec2(rx, -ry)),
            ]
        if t == ShapeType.ARC.value:
            r = float(params["r"])
            start = float(params["start"])
            end = float(params["end"])
            return [
                ("center", Vec2(0, 0)),
                ("start_point", rotate(Vec2(r, 0), start)),
                ("end_point", rotate(Vec2(r, 0), end)),
                ("mid_point", rotate(Vec2(r, 0), (start + end) / 2)),
            ]
        if t == ShapeType.POINT.value:
            return [("center", Vec2(0, 0))]
        points = self.points_local()
        if t == ShapeType.LINE.value and len(points) >= 2:
            mid = (points[0] + points[1]) / 2
            return [
                ("start_point", points[0]),
                ("end_point", points[1]),
                ("mid_point", mid),
                ("centroid", mid),
            ]
        catalog = [("centroid", Vec2(0, 0))]
        catalog.extend((f"vertex:{i}", p) for i, p in enumerate(points))
        if points:
            x0, y0, x1, y1 = bbox(points)
            catalog.extend(
                [
                    ("bbox_top_left", Vec2(x0, y1)),
                    ("bbox_top_right", Vec2(x1, y1)),
                    ("bbox_bottom_left", Vec2(x0, y0)),
                    ("bbox_bottom_right", Vec2(x1, y0)),
                ]
            )
        if self.anchor == "custom" and "anchor_offset" in params:
            offset = params["anchor_offset"]
            catalog.append(("custom", Vec2(float(offset[0]), float(offset[1]))))
        return catalog

    def local_anchor(self, key: str | None = None) -> Vec2:
        name = key if key is not None else self.anchor
        if name == "custom":
            offset = self.params.get("anchor_offset", [0.0, 0.0])
            return Vec2(float(offset[0]), float(offset[1]))
        for catalog_key, point in self.anchor_catalog():
            if catalog_key == name:
                return point
        return Vec2(0, 0)

    def world_anchor(self) -> Vec2:
        return self.pos

    def set_anchor(self, key: str, keep_position: bool = True) -> None:
        """Change the anchor reference point.

        With ``keep_position`` the shape does not move; the anchor's world
        coordinate simply becomes the selected reference point.
        """
        if key == "custom" and "anchor_offset" not in self.params:
            local = self.pos - Vec2(0, 0)
            self.params["anchor_offset"] = [local.x, local.y]
        target = self._world_of_local(self.local_anchor(key)) if keep_position else self.pos
        self.anchor = key
        self.pos = target

    def move_anchor_to(self, world: Vec2) -> None:
        self.pos = Vec2(float(world.x), float(world.y))

    # -- transforms ---------------------------------------------------
    def _world_of_local(self, local: Vec2) -> Vec2:
        return self.pos + rotate(local - self.local_anchor(), self.rotation)

    def world_to_local(self, world: Vec2) -> Vec2:
        return rotate(world - self.pos, -self.rotation) + self.local_anchor()

    def local_points(self) -> list[Vec2]:
        return [Vec2(float(p[0]), float(p[1])) for p in self.params.get("points", [])]

    def points_local(self) -> list[Vec2]:
        return self.local_points()

    def outline_local(self) -> list[Vec2]:
        t = self.type
        p = self.params
        if t in (ShapeType.RECT.value, ShapeType.SQUARE.value):
            w = float(p["w"]) / 2.0
            h = float(p.get("h", p["w"])) / 2.0
            return [Vec2(-w, -h), Vec2(w, -h), Vec2(w, h), Vec2(-w, h)]
        if t == ShapeType.CIRCLE.value:
            return circle_points(Vec2(0, 0), float(p["r"]), 96)
        if t == ShapeType.ELLIPSE.value:
            return ellipse_points(Vec2(0, 0), float(p["rx"]), float(p["ry"]), 96)
        if t in (ShapeType.TRIANGLE.value, ShapeType.POLYGON.value, ShapeType.POINT.value):
            return self.local_points()
        if t in (ShapeType.LINE.value, ShapeType.POLYLINE.value):
            return self.local_points()
        if t == ShapeType.ARC.value:
            return arc_points(
                Vec2(0, 0), float(p["r"]), float(p["start"]), float(p["end"]), 72
            )
        return []

    def outline_world(self) -> list[Vec2]:
        return [self._world_of_local(q) for q in self.outline_local()]

    def is_closed(self) -> bool:
        return self.type in {t.value for t in CLOSED_TYPES}

    def is_point_like(self) -> bool:
        return self.type == ShapeType.POINT.value

    def translate(self, dx: float, dy: float) -> None:
        self.pos = Vec2(self.pos.x + dx, self.pos.y + dy)

    def move_to(self, world: Vec2) -> None:
        self.pos = Vec2(world.x, world.y)

    def rotate_by(self, degrees: float, center: Vec2 | None = None) -> None:
        if center is None:
            self.rotation = (self.rotation + degrees) % 360.0
            return
        new_pos = center + rotate(self.pos - center, degrees)
        self.pos = new_pos
        self.rotation = (self.rotation + degrees) % 360.0

    def scale_by(self, sx: float, sy: float, center: Vec2) -> None:
        """Scale in the shape's local axes around *center* (world).

        For unrotated shapes this is ordinary world-axis scaling.  For rotated
        shapes the axes follow the object, which avoids shear (a rotated
        rectangle stays a rectangle).
        """
        if abs(sx) < EPS or abs(sy) < EPS:
            raise ValueError("scale factors must be non-zero")
        original_anchor = self.anchor
        if original_anchor not in ("center", "centroid", "custom"):
            # Use a stable local origin while scaling, then restore the anchor.
            self.set_anchor("center" if self.type not in (ShapeType.TRIANGLE.value, ShapeType.POLYGON.value, ShapeType.POLYLINE.value, ShapeType.LINE.value) else "centroid", True)
        a = self.local_anchor()
        rel = rotate(self.pos - center, -self.rotation)
        new_rel = Vec2(rel.x * sx, rel.y * sy)
        self.pos = center + rotate(new_rel, self.rotation)
        t = self.type
        if t in (ShapeType.RECT.value, ShapeType.SQUARE.value):
            self.params["w"] = max(EPS, float(self.params["w"]) * abs(sx))
            self.params["h"] = max(EPS, float(self.params.get("h", self.params["w"])) * abs(sy))
            if t == ShapeType.SQUARE.value and abs(abs(sx) - abs(sy)) > 1e-9:
                self.type = ShapeType.RECT.value
        elif t == ShapeType.CIRCLE.value:
            if abs(abs(sx) - abs(sy)) > 1e-9:
                self.type = ShapeType.ELLIPSE.value
                self.params["rx"] = float(self.params["r"]) * abs(sx)
                self.params["ry"] = float(self.params["r"]) * abs(sy)
                self.anchor = "center"
            else:
                self.params["r"] = max(EPS, float(self.params["r"]) * abs(sx))
        elif t == ShapeType.ELLIPSE.value:
            self.params["rx"] = max(EPS, float(self.params["rx"]) * abs(sx))
            self.params["ry"] = max(EPS, float(self.params["ry"]) * abs(sy))
        elif t == ShapeType.ARC.value:
            self.params["r"] = max(EPS, float(self.params["r"]) * ((abs(sx) + abs(sy)) / 2))
        elif t in (ShapeType.TRIANGLE.value, ShapeType.POLYGON.value, ShapeType.POINT.value, ShapeType.LINE.value, ShapeType.POLYLINE.value):
            self.params["points"] = [
                [a.x + (float(px) - a.x) * sx, a.y + (float(py) - a.y) * sy]
                for px, py in self.params["points"]
            ]
        if original_anchor in ("center", "centroid"):
            self.anchor = original_anchor
        elif original_anchor != self.anchor:
            self.set_anchor(original_anchor, keep_position=True)

    def resize_from_anchor(self, anchor: str, local_mouse: Vec2) -> None:
        """Resize a rect/square/circle/ellipse from an anchor to the cursor.

        ``local_mouse`` is expressed in the shape-local frame *after* the
        anchor was switched; the anchor itself stays fixed.
        """
        t = self.type
        a = self.local_anchor(anchor)
        if t in (ShapeType.RECT.value, ShapeType.SQUARE.value):
            if anchor in ("top_left", "top_right", "bottom_left", "bottom_right"):
                w = abs(local_mouse.x - a.x)
                h = abs(local_mouse.y - a.y)
            elif anchor in ("left", "right"):
                w = abs(local_mouse.x - a.x)
                h = float(self.params["h"])
            elif anchor in ("top", "bottom"):
                w = float(self.params["w"])
                h = abs(local_mouse.y - a.y)
            else:
                w = abs(local_mouse.x) * 2
                h = abs(local_mouse.y) * 2
            if t == ShapeType.SQUARE.value:
                side = max(w, h)
                self.params["w"] = max(EPS, side)
                self.params["h"] = self.params["w"]
            else:
                self.params["w"] = max(EPS, w)
                self.params["h"] = max(EPS, h)
        elif t in (ShapeType.CIRCLE.value, ShapeType.ELLIPSE.value):
            if anchor == "center":
                rx = abs(local_mouse.x)
                ry = abs(local_mouse.y)
            else:
                rx = max(abs(local_mouse.x), abs(local_mouse.y) * 0.0 + abs(local_mouse.x))
                ry = abs(local_mouse.y) if abs(local_mouse.y) > EPS else abs(local_mouse.x)
                rx = max(rx, EPS)
                ry = max(ry, EPS)
            if t == ShapeType.CIRCLE.value:
                r = max(rx, ry)
                self.params["r"] = max(EPS, r)
            else:
                self.params["rx"] = max(EPS, rx)
                self.params["ry"] = max(EPS, ry)

    # -- measurements -------------------------------------------------
    def area_mm2(self) -> float:
        t = self.type
        if t == ShapeType.CIRCLE.value:
            return math.pi * float(self.params["r"]) ** 2
        if t == ShapeType.ELLIPSE.value:
            return math.pi * float(self.params["rx"]) * float(self.params["ry"])
        if self.is_closed():
            return abs(polygon_area(self.outline_local()))
        return 0.0

    def perimeter_mm(self) -> float:
        t = self.type
        if t == ShapeType.CIRCLE.value:
            return 2 * math.pi * float(self.params["r"])
        pts = self.outline_local()
        if len(pts) < 2:
            return 0.0
        total = sum(distance(pts[i], pts[i + 1]) for i in range(len(pts) - 1))
        if self.is_closed():
            total += distance(pts[-1], pts[0])
        return total

    def centroid_world(self) -> Vec2:
        if self.type in (ShapeType.CIRCLE.value, ShapeType.ELLIPSE.value):
            return self.pos
        outline = self.outline_world()
        if len(outline) < 3:
            return self.pos
        c = polygon_centroid(outline)
        if abs(polygon_area(outline)) < EPS:
            return Vec2(
                sum(p.x for p in outline) / len(outline),
                sum(p.y for p in outline) / len(outline),
            )
        return c

    def bounding_box(self) -> tuple[float, float, float, float]:
        if self.is_point_like():
            return (self.pos.x, self.pos.y, self.pos.x, self.pos.y)
        return bbox(self.outline_world())

    def contains_world(self, point: Vec2, tolerance: float = 0.0, interior: bool = True) -> bool:
        if self.is_point_like():
            return distance(point, self.pos) <= max(tolerance, EPS)
        local = self.world_to_local(point)
        outline_local = self.outline_local()
        if interior and self.is_closed() and point_in_polygon(local, outline_local):
            return True
        return self.distance_to_outline_world(point) <= max(tolerance, 0.0)

    def distance_to_outline_world(self, point: Vec2) -> float:
        local = self.world_to_local(point)
        pts = self.outline_local()
        if not pts:
            return distance(local, Vec2(0, 0))
        if len(pts) == 1:
            return distance(local, pts[0])
        best = float("inf")
        for i in range(len(pts) - 1):
            best = min(best, point_segment_distance(local, pts[i], pts[i + 1]))
        if self.is_closed():
            best = min(best, point_segment_distance(local, pts[-1], pts[0]))
        return best

    # -- geometry edits ----------------------------------------------
    @property
    def width(self) -> float:
        if self.type in (ShapeType.RECT.value, ShapeType.SQUARE.value):
            return float(self.params["w"])
        if self.type in (ShapeType.CIRCLE.value, ShapeType.ELLIPSE.value):
            return float(self.params.get("r", self.params.get("rx", 0))) * 2
        if self.type == ShapeType.ARC.value:
            return float(self.params["r"]) * 2
        box = bbox(self.outline_local())
        return box[2] - box[0]

    @property
    def height(self) -> float:
        if self.type in (ShapeType.RECT.value, ShapeType.SQUARE.value):
            return float(self.params["h"])
        if self.type in (ShapeType.CIRCLE.value, ShapeType.ELLIPSE.value):
            return float(self.params.get("r", self.params.get("ry", 0))) * 2
        if self.type == ShapeType.ARC.value:
            return float(self.params["r"]) * 2
        box = bbox(self.outline_local())
        return box[3] - box[1]

    def set_vertex(self, index: int, world: Vec2) -> None:
        pts = self.local_points()
        if 0 <= index < len(pts):
            pts[index] = self.world_to_local(world)
            self.params["points"] = [[p.x, p.y] for p in pts]
            if self.anchor in ("centroid", "custom"):
                self._recenter_points()

    def insert_vertex(self, index: int, world: Vec2) -> None:
        pts = self.local_points()
        index = max(0, min(index, len(pts)))
        pts.insert(index, self.world_to_local(world))
        self.params["points"] = [[p.x, p.y] for p in pts]

    def delete_vertex(self, index: int) -> bool:
        pts = self.local_points()
        minimum = 2 if self.type in (ShapeType.LINE.value, ShapeType.POLYLINE.value) else 3
        if len(pts) <= minimum or not (0 <= index < len(pts)):
            return False
        del pts[index]
        self.params["points"] = [[p.x, p.y] for p in pts]
        return True

    def _recenter_points(self) -> None:
        pts = self.local_points()
        if not pts:
            return
        if self.is_closed():
            center = polygon_centroid(pts)
        else:
            center = Vec2(
                sum(p.x for p in pts) / len(pts), sum(p.y for p in pts) / len(pts)
            )
        self.params["points"] = [[p.x - center.x, p.y - center.y] for p in pts]
        self.pos = self._world_of_local(self.local_anchor() + center)

    def set_size(self, width: float | None = None, height: float | None = None) -> None:
        if self.type in (ShapeType.RECT.value, ShapeType.SQUARE.value):
            if width is not None:
                self.params["w"] = max(EPS, float(width))
            if height is not None:
                self.params["h"] = max(EPS, float(height))
            if self.type == ShapeType.SQUARE.value:
                side = self.params["w"] if width is not None else self.params["h"]
                self.params["w"] = self.params["h"] = max(EPS, side)
        elif self.type == ShapeType.CIRCLE.value and width is not None:
            self.params["r"] = max(EPS, float(width) / 2)
        elif self.type == ShapeType.ELLIPSE.value:
            if width is not None:
                self.params["rx"] = max(EPS, float(width) / 2)
            if height is not None:
                self.params["ry"] = max(EPS, float(height) / 2)

    def display_vertices_world(self) -> list[Vec2]:
        pts = self.local_points()
        return [self._world_of_local(p) for p in pts]

    # -- serialisation ------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "type": self.type,
            "params": copy.deepcopy(self.params),
            "anchor": self.anchor,
            "pos": [self.pos.x, self.pos.y],
            "rotation": self.rotation,
            "style": self.style.to_dict(),
            "layer_id": self.layer_id,
            "visible": self.visible,
            "locked": self.locked,
            "group_id": self.group_id,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Shape":
        pos = data.get("pos", [0.0, 0.0])
        shape = cls(
            id=str(data.get("id") or new_id("sh_")),
            name=str(data.get("name", "Shape")),
            type=str(data.get("type", "rect")),
            params=copy.deepcopy(data.get("params") or {}),
            anchor=str(data.get("anchor", "center")),
            pos=Vec2(float(pos[0]), float(pos[1])),
            rotation=float(data.get("rotation", 0.0)),
            style=ShapeStyle.from_dict(data.get("style")),
            layer_id=str(data.get("layer_id", "")),
            visible=bool(data.get("visible", True)),
            locked=bool(data.get("locked", False)),
            group_id=data.get("group_id"),
        )
        shape._validate_params()
        return shape

    def clone(self) -> "Shape":
        data = self.to_dict()
        data["id"] = new_id("sh_")
        data["name"] = self.name
        return Shape.from_dict(data)

    def set_param(self, key: str, value: Any) -> None:
        if key in ("w", "h", "r", "rx", "ry"):
            if float(value) <= 0:
                raise ValueError("size must be positive")
        self.params[key] = value
        self._validate_params()


def shape_edges(shape: Shape) -> list[tuple[Vec2, Vec2]]:
    pts = shape.outline_world()
    if len(pts) < 2:
        return []
    edges = [(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]
    if shape.is_closed():
        edges.append((pts[-1], pts[0]))
    return edges


def shape_from_dict(data: dict[str, Any]) -> Shape:
    return Shape.from_dict(data)
