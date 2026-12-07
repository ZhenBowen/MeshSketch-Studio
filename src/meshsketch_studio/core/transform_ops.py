"""Object-level layout transformations: align, distribute, mirror and scale.

These helpers operate on whole objects (a shape or a complete mesh), never on
individual grid elements.  They are deliberately free of Qt imports so they can
be unit tested without a display.
"""

from __future__ import annotations

from dataclasses import dataclass

from .document import Layout, Ref
from .entities import Shape, ShapeType
from .mathutil import Vec2, rotate
from .mesh import Mesh

Bounds = tuple[float, float, float, float]

ALIGN_MODES = ("left", "right", "hcenter", "top", "bottom", "vcenter")
MIRROR_AXES = ("x", "y")

_X_ANCHORS = {"left": "right", "right": "left", "top_left": "top_right",
              "top_right": "top_left", "bottom_left": "bottom_right",
              "bottom_right": "bottom_left"}
_Y_ANCHORS = {"top": "bottom", "bottom": "top", "top_left": "bottom_left",
              "bottom_left": "top_left", "top_right": "bottom_right",
              "bottom_right": "top_right"}


@dataclass
class ObjectEntry:
    kind: str          # "shape" | "mesh"
    obj: Shape | Mesh
    bounds: Bounds


def object_bounds(obj: Shape | Mesh) -> Bounds:
    return obj.bounding_box() if isinstance(obj, Shape) else obj.bounding_box_world()


def _union_bounds(entries: list["ObjectEntry"]) -> Bounds:
    return (
        min(e.bounds[0] for e in entries),
        min(e.bounds[1] for e in entries),
        max(e.bounds[2] for e in entries),
        max(e.bounds[3] for e in entries),
    )


def move_object(obj: Shape | Mesh, dx: float, dy: float) -> None:
    if isinstance(obj, Shape):
        obj.translate(dx, dy)
    else:
        obj.origin = Vec2(obj.origin.x + dx, obj.origin.y + dy)


def selected_objects(layout: Layout, refs: list[Ref] | set[Ref]) -> list[ObjectEntry]:
    shapes: dict[str, Shape] = {}
    meshes: dict[str, Mesh] = {}
    for ref in refs:
        if ref.shape_id:
            shape = layout.shape(ref.shape_id)
            if shape is not None:
                shapes[shape.id] = shape
        elif ref.mesh_id:
            mesh = layout.mesh(ref.mesh_id)
            if mesh is not None:
                meshes[mesh.id] = mesh
    entries = [ObjectEntry("shape", s, s.bounding_box()) for s in shapes.values()]
    entries += [ObjectEntry("mesh", m, m.bounding_box_world()) for m in meshes.values()]
    return entries


def align_objects(layout: Layout, refs: list[Ref] | set[Ref], mode: str) -> int:
    if mode not in ALIGN_MODES:
        raise ValueError(f"unknown align mode: {mode}")
    entries = selected_objects(layout, refs)
    if len(entries) < 2:
        return 0
    x0 = min(e.bounds[0] for e in entries)
    y0 = min(e.bounds[1] for e in entries)
    x1 = max(e.bounds[2] for e in entries)
    y1 = max(e.bounds[3] for e in entries)
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    changed = 0
    for entry in entries:
        a, b, c, d = entry.bounds
        dx = dy = 0.0
        if mode == "left":
            dx = x0 - a
        elif mode == "right":
            dx = x1 - c
        elif mode == "hcenter":
            dx = cx - (a + c) / 2.0
        elif mode == "top":
            dy = y1 - d
        elif mode == "bottom":
            dy = y0 - b
        elif mode == "vcenter":
            dy = cy - (b + d) / 2.0
        if abs(dx) > 1e-9 or abs(dy) > 1e-9:
            move_object(entry.obj, dx, dy)
            changed += 1
    return changed


def distribute_objects(layout: Layout, refs: list[Ref] | set[Ref], axis: str = "horizontal") -> int:
    if axis not in ("horizontal", "vertical"):
        raise ValueError(f"unknown axis: {axis}")
    entries = selected_objects(layout, refs)
    if len(entries) < 3:
        return 0
    if axis == "horizontal":
        entries.sort(key=lambda e: e.bounds[0])
        span_start = min(e.bounds[0] for e in entries)
        span_end = max(e.bounds[2] for e in entries)
        sizes = [e.bounds[2] - e.bounds[0] for e in entries]
        start_index, end_index = 0, 2
    else:
        entries.sort(key=lambda e: e.bounds[1])
        span_start = min(e.bounds[1] for e in entries)
        span_end = max(e.bounds[3] for e in entries)
        sizes = [e.bounds[3] - e.bounds[1] for e in entries]
        start_index, end_index = 1, 3
    gap = (span_end - span_start - sum(sizes)) / (len(entries) - 1)
    cursor = span_start
    changed = 0
    for entry, size in zip(entries, sizes):
        target = cursor
        current = entry.bounds[start_index]
        delta = target - current
        if abs(delta) > 1e-9:
            if axis == "horizontal":
                move_object(entry.obj, delta, 0.0)
            else:
                move_object(entry.obj, 0.0, delta)
            changed += 1
        cursor += size + gap
    return changed


def _mirror_shape(shape: Shape, axis: str, coordinate: float) -> None:
    data = shape.to_dict()
    params = data["params"]
    points = params.get("points")
    if isinstance(points, list) and points:
        params["points"] = [
            [-(p[0]), p[1]] if axis == "x" else [p[0], -(p[1])] for p in points
        ]
    offset = params.get("anchor_offset")
    if isinstance(offset, list) and len(offset) == 2:
        params["anchor_offset"] = (
            [-offset[0], offset[1]] if axis == "x" else [offset[0], -offset[1]]
        )
    anchor = str(data.get("anchor", "center"))
    data["anchor"] = (_X_ANCHORS if axis == "x" else _Y_ANCHORS).get(anchor, anchor)
    if axis == "x":
        data["pos"][0] = 2.0 * coordinate - float(data["pos"][0])
    else:
        data["pos"][1] = 2.0 * coordinate - float(data["pos"][1])
    data["rotation"] = (-float(data.get("rotation", 0.0))) % 360.0
    if data.get("type") == "arc":
        start = float(params.get("start", 0.0))
        end = float(params.get("end", 90.0))
        if axis == "x":
            a, b = (180.0 - end) % 360.0, (180.0 - start) % 360.0
        else:
            a, b = (-end) % 360.0, (-start) % 360.0
        params["start"], params["end"] = (a, b) if a <= b else (b, a)
    updated = Shape.from_dict(data)
    shape.params = updated.params
    shape.anchor = updated.anchor
    shape.pos = updated.pos
    shape.rotation = updated.rotation


def mirror_objects(layout: Layout, refs: list[Ref] | set[Ref], axis: str = "x") -> int:
    """Mirror selected shapes about the selection bounding-box centre."""
    if axis not in MIRROR_AXES:
        raise ValueError(f"unknown mirror axis: {axis}")
    entries = selected_objects(layout, refs)
    shapes = [e.obj for e in entries if e.kind == "shape"]
    if len(shapes) < 1:
        return 0
    box = _union_bounds([e for e in entries if e.kind == "shape"])
    coordinate = (box[0] + box[2]) / 2.0 if axis == "x" else (box[1] + box[3]) / 2.0
    for shape in shapes:
        _mirror_shape(shape, axis, coordinate)
    return len(shapes)


class ScaleConversionRequired(ValueError):
    """Non-uniform scaling would change an object's type.

    TR-02 allows either rejecting the operation or converting explicitly, but
    never converting silently, so the caller decides.
    """

    def __init__(self, kind: str, count: int) -> None:
        super().__init__(f"non-uniform scaling would convert {count} {kind} object(s)")
        self.kind = kind
        self.count = count


def scale_objects(layout: Layout, refs: list[Ref] | set[Ref], factor: float,
                  center: Vec2 | None = None, *, sx: float | None = None,
                  sy: float | None = None, allow_conversion: bool = False) -> int:
    """Scale selected shapes and whole meshes about their common centre.

    Uniform scaling is always allowed.  Non-uniform scaling is supported
    (TR-02 MUST) but would turn a circle into an ellipse, a square into a
    rectangle and a square-cell mesh into a rectangular one, so it raises
    :class:`ScaleConversionRequired` unless ``allow_conversion`` is set.
    Grid counts are never changed, so element references stay valid.
    """
    sx = factor if sx is None else float(sx)
    sy = factor if sy is None else float(sy)
    if sx <= 0.0 or sy <= 0.0 or factor <= 0.0:
        raise ValueError("scale factor must be positive")
    non_uniform = abs(sx - sy) > 1e-12
    entries = selected_objects(layout, refs)
    if not entries:
        return 0
    shapes = [e.obj for e in entries if e.kind == "shape"]
    meshes = [e.obj for e in entries if e.kind == "mesh"]

    if non_uniform and not allow_conversion:
        circles = [s for s in shapes if s.type == ShapeType.CIRCLE.value]
        squares = [s for s in shapes if s.type == ShapeType.SQUARE.value]
        square_meshes = [m for m in meshes if m.mode == "square"]
        if circles:
            raise ScaleConversionRequired("circle", len(circles))
        if squares:
            raise ScaleConversionRequired("square", len(squares))
        if square_meshes:
            raise ScaleConversionRequired("mesh", len(square_meshes))

    if center is None:
        box = _union_bounds(entries)
        center = Vec2((box[0] + box[2]) / 2.0, (box[1] + box[3]) / 2.0)

    for shape in shapes:
        shape.scale_by(sx, sy, center)
    for mesh in meshes:
        # Cell sizes change, counts do not, so node/edge/cell references keep
        # pointing at the same element (MESH-04).
        world_centre = mesh.local_to_world(Vec2(mesh.width / 2.0, mesh.height / 2.0))
        target = Vec2(
            center.x + (world_centre.x - center.x) * sx,
            center.y + (world_centre.y - center.y) * sy,
        )
        original_dx, original_dy = mesh.dx, mesh.dy
        if non_uniform and mesh.mode == "square":
            # The caller accepted the conversion to a rectangular mesh.
            mesh.set_mode("rect")
        mesh.set_dx(original_dx * sx)
        mesh.set_dy(original_dy * sy)
        new_local_centre = Vec2(mesh.width / 2.0, mesh.height / 2.0)
        mesh.origin = target - rotate(new_local_centre, mesh.rotation)
    return len(shapes) + len(meshes)


def array_objects(layout: Layout, refs: list[Ref] | set[Ref], rows: int, cols: int,
                  dx: float, dy: float) -> int:
    """Create a rectangular array of selected shapes (source stays in place)."""
    rows = max(1, int(rows))
    cols = max(1, int(cols))
    entries = selected_objects(layout, refs)
    sources = [e.obj for e in entries if e.kind == "shape"]
    created = 0
    for shape in sources:
        for row in range(rows):
            for col in range(cols):
                if row == 0 and col == 0:
                    continue
                clone = shape.clone()
                clone.pos = Vec2(shape.pos.x + col * dx, shape.pos.y + row * dy)
                layout.add_shape(clone)
                created += 1
    return created


def polar_array_objects(layout: Layout, refs: list[Ref] | set[Ref], count: int,
                        center: Vec2, radius: float, total_angle: float = 360.0,
                        rotate_items: bool = True) -> int:
    """Create a circular array of selected shapes around ``center``."""
    import math

    count = max(2, int(count))
    entries = selected_objects(layout, refs)
    sources = [e.obj for e in entries if e.kind == "shape"]
    if not sources:
        return 0
    step = math.radians(total_angle) / count
    created = 0
    for index in range(1, count):
        for shape in sources:
            base = math.atan2(shape.pos.y - center.y, shape.pos.x - center.x)
            angle = base + step * index
            target = Vec2(center.x + radius * math.cos(angle), center.y + radius * math.sin(angle))
            clone = shape.clone()
            delta = target - clone.pos
            clone.translate(delta.x, delta.y)
            if rotate_items:
                clone.rotate_by(math.degrees(step) * index)
            layout.add_shape(clone)
            created += 1
    return created
