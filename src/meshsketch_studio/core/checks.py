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
            if overlap_x > tolerance and overlap_y > tolerance:
                issues.append(
                    CheckIssue(
                        "overlap",
                        f"{left.name} overlaps {right.name}",
                        [Ref.shape(left.id), Ref.shape(right.id)],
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
