"""Non-destructive geometry checks used by the check panel and status bar.

The checks are intentionally conservative and operate on axis-aligned bounding
boxes, matching the behaviour of the selection and transform tools.  They never
mutate a document.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .document import Layout, Ref
from .mathutil import Vec2, bbox


@dataclass(frozen=True)
class Measurement:
    width: float
    height: float
    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def centre(self) -> Vec2:
        return Vec2((self.x0 + self.x1) / 2, (self.y0 + self.y1) / 2)


@dataclass
class CheckIssue:
    kind: str
    message: str
    refs: list[Ref] = field(default_factory=list)
    area: float = 0.0
    approximate: bool = False


def _signed_area(points: list[Vec2]) -> float:
    total = 0.0
    for index, point in enumerate(points):
        nxt = points[(index + 1) % len(points)]
        total += point.x * nxt.y - nxt.x * point.y
    return total / 2.0


def _is_convex(points: list[Vec2]) -> bool:
    if len(points) < 3:
        return False
    sign = 0.0
    for index in range(len(points)):
        a = points[index]
        b = points[(index + 1) % len(points)]
        c = points[(index + 2) % len(points)]
        cross = (b.x - a.x) * (c.y - b.y) - (b.y - a.y) * (c.x - b.x)
        if abs(cross) <= 1e-12:
            continue
        if sign == 0.0:
            sign = 1.0 if cross > 0 else -1.0
        elif cross * sign < 0:
            return False
    return True


def _ccw(points: list[Vec2]) -> list[Vec2]:
    return points if _signed_area(points) >= 0 else list(reversed(points))


def _clip_polygon(subject: list[Vec2], clip: list[Vec2]) -> list[Vec2]:
    output = list(subject)
    for index in range(len(clip)):
        a = clip[index]
        b = clip[(index + 1) % len(clip)]

        def inside(point: Vec2) -> bool:
            return (b.x - a.x) * (point.y - a.y) - (b.y - a.y) * (point.x - a.x) >= -1e-12

        input_list = output
        output = []
        if not input_list:
            break
        previous = input_list[-1]
        for current in input_list:
            if inside(current):
                if not inside(previous):
                    output.append(_intersection(previous, current, a, b))
                output.append(current)
            elif inside(previous):
                output.append(_intersection(previous, current, a, b))
            previous = current
    return output


def _intersection(p: Vec2, q: Vec2, a: Vec2, b: Vec2) -> Vec2:
    rx, ry = q.x - p.x, q.y - p.y
    sx, sy = b.x - a.x, b.y - a.y
    denominator = rx * sy - ry * sx
    if abs(denominator) <= 1e-15:
        return q
    t = ((a.x - p.x) * sy - (a.y - p.y) * sx) / denominator
    return Vec2(p.x + t * rx, p.y + t * ry)


def polygon_intersection_area(first: list[Vec2], second: list[Vec2]) -> float | None:
    """Exact area for convex pairs; *None* when either outline is concave."""
    if len(first) < 3 or len(second) < 3:
        return None
    if not (_is_convex(first) and _is_convex(second)):
        return None
    clipped = _clip_polygon(_ccw(first), _ccw(second))
    if len(clipped) < 3:
        return 0.0
    return abs(_signed_area(clipped))


def measure_refs(layout: Layout, refs: set[Ref]) -> Measurement | None:
    boxes: list[tuple[float, float, float, float]] = []
    for ref in refs:
        if ref.kind == "shape":
            shape = layout.shape(ref.shape_id)
            if shape is not None:
                boxes.append(shape.bounding_box())
        elif ref.kind == "annotation":
            annotation = layout.annotation(ref.annotation_id)
            if annotation is not None:
                boxes.append(annotation.bounds())
        elif ref.kind == "mesh" or ref.is_mesh_element:
            mesh = layout.mesh(ref.mesh_id)
            if mesh is not None:
                boxes.append(mesh.bounding_box_world())
    if not boxes:
        return None
    x0 = min(b[0] for b in boxes)
    y0 = min(b[1] for b in boxes)
    x1 = max(b[2] for b in boxes)
    y1 = max(b[3] for b in boxes)
    return Measurement(x1 - x0, y1 - y0, x0, y0, x1, y1)


def _shape_boxes(layout: Layout):
    for shape in layout.shapes:
        layer = layout.object_layer(shape)
        if not shape.visible or not layer.visible:
            continue
        yield shape, shape.bounding_box()


def overlapping_shapes(layout: Layout, tolerance: float = 1e-6) -> list[CheckIssue]:
    shapes = list(_shape_boxes(layout))
    issues: list[CheckIssue] = []
    for index, (left, a) in enumerate(shapes):
        for right, b in shapes[index + 1:]:
            overlap_x = min(a[2], b[2]) - max(a[0], b[0])
            overlap_y = min(a[3], b[3]) - max(a[1], b[1])
            if overlap_x <= tolerance or overlap_y <= tolerance:
                continue
            area = polygon_intersection_area(left.outline_world(), right.outline_world())
            if area is None:
                area = overlap_x * overlap_y
                approximate = True
            else:
                approximate = False
            if area > tolerance:
                issues.append(
                    CheckIssue(
                        "overlap",
                        f"{left.name} overlaps {right.name} ({area:.3f} mm²"
                        + (", bounding box)" if approximate else ")"),
                        [Ref.shape(left.id), Ref.shape(right.id)],
                        area=area,
                        approximate=approximate,
                    )
                )
    return issues


def out_of_plate(layout: Layout, tolerance: float = 1e-6) -> list[CheckIssue]:
    meshes = [mesh for mesh in layout.meshes if mesh.visible]
    if not meshes:
        return []
    plate = meshes[0]
    px0, py0, px1, py1 = plate.bounding_box_world()
    issues: list[CheckIssue] = []
    for shape, box in _shape_boxes(layout):
        if (
            box[0] < px0 - tolerance
            or box[1] < py0 - tolerance
            or box[2] > px1 + tolerance
            or box[3] > py1 + tolerance
        ):
            issues.append(
                CheckIssue(
                    "outside",
                    f"{shape.name} is outside the plate",
                    [Ref.shape(shape.id)],
                )
            )
    return issues


def run_checks(layout: Layout) -> list[CheckIssue]:
    return overlapping_shapes(layout) + out_of_plate(layout)
