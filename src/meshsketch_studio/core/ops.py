"""Editing operations shared by the UI and tests (pure Python)."""

from __future__ import annotations

import copy
import math
from typing import Iterable

from .document import Annotation, Layout, Ref
from .entities import Shape, ShapeType
from .ids import new_id
from .mathutil import Vec2, bbox, distance, polygon_area
from .mesh import Mesh


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def collect_objects(layout: Layout, refs: Iterable[Ref]) -> tuple[list[Mesh], list[Shape], list[Annotation]]:
    meshes: dict[str, Mesh] = {}
    shapes: dict[str, Shape] = {}
    annotations: dict[str, Annotation] = {}
    for ref in refs:
        if ref.kind == "shape":
            shape = layout.shape(ref.shape_id)
            if shape:
                shapes[shape.id] = shape
        elif ref.kind == "annotation":
            annotation = layout.annotation(ref.annotation_id)
            if annotation:
                annotations[annotation.id] = annotation
        elif ref.kind == "mesh":
            mesh = layout.mesh(ref.mesh_id)
            if mesh:
                meshes[mesh.id] = mesh
    return list(meshes.values()), list(shapes.values()), list(annotations.values())


def refs_bounds(layout: Layout, refs: Iterable[Ref]) -> tuple[float, float, float, float] | None:
    boxes = []
    meshes, shapes, annotations = collect_objects(layout, refs)
    for mesh in meshes:
        boxes.append(mesh.bounding_box_world())
    for shape in shapes:
        boxes.append(shape.bounding_box())
    for annotation in annotations:
        boxes.append(annotation.bounds())
    if not boxes:
        return None
    return (
        min(b[0] for b in boxes),
        min(b[1] for b in boxes),
        max(b[2] for b in boxes),
        max(b[3] for b in boxes),
    )


def object_ids(layout: Layout, refs: Iterable[Ref]) -> set[str]:
    ids: set[str] = set()
    for ref in refs:
        if ref.kind == "shape":
            ids.add(ref.shape_id)
        elif ref.kind == "annotation":
            ids.add(ref.annotation_id)
        elif ref.is_mesh_element:
            ids.add(ref.mesh_id)
    return ids


def expand_groups(layout: Layout, refs: Iterable[Ref]) -> list[Ref]:
    """Add all members of any group touched by *refs*."""
    result = list(dict.fromkeys(refs))
    seen = set(result)
    groups = set()
    for ref in result:
        obj = layout.shape(ref.shape_id) if ref.kind == "shape" else (
            layout.mesh(ref.mesh_id) if ref.kind == "mesh" else None
        )
        if obj is not None and getattr(obj, "group_id", None):
            groups.add(obj.group_id)
    if not groups:
        return result
    for shape in layout.shapes:
        if shape.group_id in groups and Ref.shape(shape.id) not in seen:
            result.append(Ref.shape(shape.id))
            seen.add(Ref.shape(shape.id))
    for mesh in layout.meshes:
        if mesh.group_id in groups and Ref.mesh(mesh.id) not in seen:
            result.append(Ref.mesh(mesh.id))
            seen.add(Ref.mesh(mesh.id))
    return result


def group_objects(layout: Layout, refs: Iterable[Ref]) -> str | None:
    meshes, shapes, _annotations = collect_objects(layout, refs)
    targets: list = [*meshes, *shapes]
    if len(targets) < 2:
        return None
    group_id = new_id("grp_")
    for obj in targets:
        obj.group_id = group_id
    return group_id


def ungroup_objects(layout: Layout, refs: Iterable[Ref]) -> int:
    meshes, shapes, _annotations = collect_objects(layout, refs)
    count = 0
    for obj in [*meshes, *shapes]:
        if obj.group_id:
            obj.group_id = None
            count += 1
    return count


# ---------------------------------------------------------------------------
# Transforms
# ---------------------------------------------------------------------------

def translate(layout: Layout, refs: Iterable[Ref], dx: float, dy: float) -> list[str]:
    warnings: list[str] = []
    meshes, shapes, annotations = collect_objects(layout, refs)
    for mesh in meshes:
        mesh.move(dx, dy)
    for shape in shapes:
        shape.translate(dx, dy)
    for annotation in annotations:
        annotation.pos = Vec2(annotation.pos.x + dx, annotation.pos.y + dy)
        annotation.end = Vec2(annotation.end.x + dx, annotation.end.y + dy)
    for ref in refs:
        if ref.kind in ("node", "hedge", "vedge", "cell"):
            warnings.append(
                "Individual mesh elements cannot be moved; the structured grid must stay regular."
            )
            break
    return warnings


def rotate(layout: Layout, refs: Iterable[Ref], degrees: float, center: Vec2) -> None:
    meshes, shapes, annotations = collect_objects(layout, refs)
    for mesh in meshes:
        mesh.set_rotation(mesh.rotation + degrees, center=center)
    for shape in shapes:
        shape.rotate_by(degrees, center)
    for annotation in annotations:
        annotation.pos = center + (annotation.pos - center).rotated(degrees)
        annotation.end = center + (annotation.end - center).rotated(degrees)


def scale(layout: Layout, refs: Iterable[Ref], sx: float, sy: float, center: Vec2) -> list[str]:
    warnings: list[str] = []
    meshes, shapes, annotations = collect_objects(layout, refs)
    for shape in shapes:
        shape.scale_by(sx, sy, center)
    for annotation in annotations:
        annotation.pos = center + Vec2(
            (annotation.pos.x - center.x) * sx, (annotation.pos.y - center.y) * sy
        )
        annotation.end = center + Vec2(
            (annotation.end.x - center.x) * sx, (annotation.end.y - center.y) * sy
        )
    if meshes:
        warnings.append("Meshes are regenerated through the Mesh properties, not by scaling.")
    return warnings


def set_layer(layout: Layout, refs: Iterable[Ref], layer_id: str) -> None:
    if layout.layer(layer_id) is None:
        return
    meshes, shapes, annotations = collect_objects(layout, refs)
    for obj in [*meshes, *shapes, *annotations]:
        obj.layer_id = layer_id


def duplicate_objects(layout: Layout, refs: Iterable[Ref], dx: float = 10.0, dy: float = 10.0) -> list[Ref]:
    meshes, shapes, annotations = collect_objects(layout, refs)
    new_refs: list[Ref] = []
    for mesh in meshes:
        clone = mesh.clone()
        clone.name = layout.unique_name(clone.name)
        clone.move(dx, dy)
        if clone.layer_id and layout.layer(clone.layer_id) is None:
            clone.layer_id = layout.default_layer().id
        layout.meshes.append(clone)
        new_refs.append(Ref.mesh(clone.id))
    for shape in shapes:
        clone = shape.clone()
        clone.name = layout.unique_name(clone.name)
        clone.translate(dx, dy)
        if clone.layer_id and layout.layer(clone.layer_id) is None:
            clone.layer_id = layout.default_layer().id
        layout.shapes.append(clone)
        new_refs.append(Ref.shape(clone.id))
    for annotation in annotations:
        clone = annotation.clone()
        clone.pos = Vec2(clone.pos.x + dx, clone.pos.y + dy)
        clone.end = Vec2(clone.end.x + dx, clone.end.y + dy)
        layout.annotations.append(clone)
        new_refs.append(Ref.annotation(clone.id))
    return new_refs


def delete_objects(layout: Layout, refs: Iterable[Ref]) -> tuple[list[str], list[str]]:
    messages: list[str] = []
    warnings: list[str] = []
    shape_ids = {r.shape_id for r in refs if r.kind == "shape"}
    annotation_ids = {r.annotation_id for r in refs if r.kind == "annotation"}
    mesh_ids = {r.mesh_id for r in refs if r.kind == "mesh"}
    element_count = sum(1 for r in refs if r.kind in ("node", "hedge", "vedge", "cell"))
    if shape_ids:
        layout.shapes = [s for s in layout.shapes if s.id not in shape_ids]
        messages.append(f"Deleted {len(shape_ids)} shape(s)")
    if annotation_ids:
        layout.annotations = [a for a in layout.annotations if a.id not in annotation_ids]
        messages.append(f"Deleted {len(annotation_ids)} annotation(s)")
    if mesh_ids:
        layout.meshes = [m for m in layout.meshes if m.id not in mesh_ids]
        messages.append(f"Deleted {len(mesh_ids)} mesh(es)")
    if element_count:
        warnings.append(
            "Individual mesh nodes/edges/cells are structural and were not deleted. "
            "Use Mesh > Regenerate to change the grid."
        )
    layout._prune_refs()
    return messages, warnings


# ---------------------------------------------------------------------------
# Alignment / distribution
# ---------------------------------------------------------------------------

ALIGN_MODES = ("left", "hcenter", "right", "top", "vcenter", "bottom")


def _object_infos(layout: Layout, refs: Iterable[Ref]):
    meshes, shapes, annotations = collect_objects(layout, refs)
    infos = []
    for mesh in meshes:
        infos.append((mesh, mesh.bounding_box_world(), "mesh"))
    for shape in shapes:
        infos.append((shape, shape.bounding_box(), "shape"))
    for ann in annotations:
        infos.append((ann, ann.bounds(), "annotation"))
    return infos


def _move_object(obj, dx: float, dy: float) -> None:
    if isinstance(obj, Mesh):
        obj.move(dx, dy)
    elif isinstance(obj, Shape):
        obj.translate(dx, dy)
    elif isinstance(obj, Annotation):
        obj.pos = Vec2(obj.pos.x + dx, obj.pos.y + dy)
        obj.end = Vec2(obj.end.x + dx, obj.end.y + dy)


def align_objects(layout: Layout, refs: Iterable[Ref], mode: str) -> None:
    infos = _object_infos(layout, refs)
    if len(infos) < 1 or mode not in ALIGN_MODES:
        return
    overall = (
        min(i[1][0] for i in infos),
        min(i[1][1] for i in infos),
        max(i[1][2] for i in infos),
        max(i[1][3] for i in infos),
    )
    for obj, box, _kind in infos:
        dx = dy = 0.0
        if mode == "left":
            dx = overall[0] - box[0]
        elif mode == "right":
            dx = overall[2] - box[2]
        elif mode == "hcenter":
            dx = (overall[0] + overall[2]) / 2 - (box[0] + box[2]) / 2
        elif mode == "bottom":
            dy = overall[1] - box[1]
        elif mode == "top":
            dy = overall[3] - box[3]
        elif mode == "vcenter":
            dy = (overall[1] + overall[3]) / 2 - (box[1] + box[3]) / 2
        _move_object(obj, dx, dy)


def distribute_objects(layout: Layout, refs: Iterable[Ref], axis: str = "h") -> None:
    infos = _object_infos(layout, refs)
    if len(infos) < 3:
        return
    horizontal = axis.startswith("h")
    infos.sort(key=lambda item: (item[1][0] + item[1][2]) / 2 if horizontal else (item[1][1] + item[1][3]) / 2)
    first, last = infos[0], infos[-1]
    if horizontal:
        start = first[1][0]
        end = last[1][2]
        total_width = sum(box[2] - box[0] for _obj, box, _k in infos)
        gap = (end - start - total_width) / (len(infos) - 1)
        cursor = start
        for obj, box, _kind in infos:
            _move_object(obj, cursor - box[0], 0)
            cursor += (box[2] - box[0]) + gap
    else:
        start = first[1][1]
        end = last[1][3]
        total_height = sum(box[3] - box[1] for _obj, box, _k in infos)
        gap = (end - start - total_height) / (len(infos) - 1)
        cursor = start
        for obj, box, _kind in infos:
            _move_object(obj, 0, cursor - box[1])
            cursor += (box[3] - box[1]) + gap


# ---------------------------------------------------------------------------
# Measure / checks
# ---------------------------------------------------------------------------

def describe_ref(layout: Layout, ref: Ref) -> str:
    if ref.kind == "shape":
        shape = layout.shape(ref.shape_id)
        if shape is None:
            return ""
        if shape.type in (ShapeType.CIRCLE.value, ShapeType.ELLIPSE.value):
            size = f"{shape.width:.3f} x {shape.height:.3f} mm"
        elif shape.type in (ShapeType.RECT.value, ShapeType.SQUARE.value):
            size = f"{shape.params['w']:.3f} x {shape.params['h']:.3f} mm"
        else:
            size = ""
        return (
            f"{shape.name}: area={shape.area_mm2():.3f} mm2, perimeter={shape.perimeter_mm():.3f} mm"
            + (f", {size}" if size else "")
        )
    if ref.kind == "annotation":
        annotation = layout.annotation(ref.annotation_id)
        return f"Annotation: {annotation.text}" if annotation else ""
    mesh = layout.mesh(ref.mesh_id)
    if mesh is None:
        return ""
    if ref.kind == "node":
        point = mesh.node_world(ref.i, ref.j)
        return f"{mesh.node_label(ref.i, ref.j)}: ({point.x:.3f}, {point.y:.3f}) mm"
    if ref.kind == "hedge":
        return f"{mesh.hedge_label(ref.i, ref.j)}: length={mesh.dx:.3f} mm"
    if ref.kind == "vedge":
        return f"{mesh.vedge_label(ref.i, ref.j)}: length={mesh.dy:.3f} mm"
    if ref.kind == "cell":
        return f"{mesh.cell_label(ref.i, ref.j)}: {mesh.dx:.3f} x {mesh.dy:.3f} mm, area={mesh.dx * mesh.dy:.3f} mm2"
    return (
        f"{mesh.name}: {mesh.nx} x {mesh.ny} cells, {mesh.width:.3f} x {mesh.height:.3f} mm, "
        f"h={mesh.dx:.3f}"
    )


def measure_selection(layout: Layout, refs: Iterable[Ref]) -> list[str]:
    refs = list(refs)
    lines = [describe_ref(layout, ref) for ref in refs]
    if len(refs) == 2:
        bounds = refs_bounds(layout, refs)
        if bounds:
            lines.append(
                f"Bounding box: {bounds[2] - bounds[0]:.3f} x {bounds[3] - bounds[1]:.3f} mm"
            )
        first, second = refs
        p1 = ref_point(layout, first)
        p2 = ref_point(layout, second)
        if p1 and p2:
            d = distance(p1, p2)
            lines.append(f"Centre distance: {d:.3f} mm")
    return [line for line in lines if line]


def ref_point(layout: Layout, ref: Ref) -> Vec2 | None:
    if ref.kind == "shape":
        shape = layout.shape(ref.shape_id)
        return shape.centroid_world() if shape else None
    if ref.kind == "annotation":
        annotation = layout.annotation(ref.annotation_id)
        return annotation.pos if annotation else None
    mesh = layout.mesh(ref.mesh_id)
    if mesh is None:
        return None
    if ref.kind == "node":
        return mesh.node_world(ref.i, ref.j)
    if ref.kind == "hedge":
        a, b = mesh.hedge_world(ref.i, ref.j)
        return (a + b) / 2
    if ref.kind == "vedge":
        a, b = mesh.vedge_world(ref.i, ref.j)
        return (a + b) / 2
    if ref.kind == "cell":
        return mesh.cell_center_world(ref.i, ref.j)
    return mesh.origin + Vec2(mesh.width / 2, mesh.height / 2)


def find_overlaps(layout: Layout) -> list[str]:
    items: list[tuple[str, tuple[float, float, float, float]]] = []
    for mesh in layout.meshes:
        if mesh.visible:
            items.append((mesh.name, mesh.bounding_box_world()))
    for shape in layout.shapes:
        if shape.visible:
            items.append((shape.name, shape.bounding_box()))
    findings = []
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            a, b = items[i][1], items[j][1]
            if not (a[2] <= b[0] or a[0] >= b[2] or a[3] <= b[1] or a[1] >= b[3]):
                findings.append(f"Overlap: {items[i][0]} <-> {items[j][0]}")
    return findings


def find_outside_plate(layout: Layout) -> list[str]:
    findings = []
    for mesh in layout.meshes:
        mb = mesh.bounding_box_world()
        for shape in layout.shapes:
            sb = shape.bounding_box()
            if not (sb[0] >= mb[0] - 1e-6 and sb[2] <= mb[2] + 1e-6 and sb[1] >= mb[1] - 1e-6 and sb[3] <= mb[3] + 1e-6):
                findings.append(f"{shape.name} is outside the plate of {mesh.name}")
    return findings


def cells_covered_by_shape(layout: Layout, mesh: Mesh, shape: Shape) -> list[Ref]:
    refs: list[Ref] = []
    box = shape.bounding_box()
    local0 = mesh.world_to_local(Vec2(box[0], box[1]))
    local1 = mesh.world_to_local(Vec2(box[2], box[3]))
    i0 = max(0, int(math.floor(min(local0.x, local1.x) / mesh.dx)))
    i1 = min(mesh.nx - 1, int(math.floor(max(local0.x, local1.x) / mesh.dx)))
    j0 = max(0, int(math.floor(min(local0.y, local1.y) / mesh.dy)))
    j1 = min(mesh.ny - 1, int(math.floor(max(local0.y, local1.y) / mesh.dy)))
    for j in range(j0, j1 + 1):
        for i in range(i0, i1 + 1):
            if shape.contains_world(mesh.cell_center_world(i, j)):
                refs.append(Ref.cell(mesh.id, i, j))
    return refs
