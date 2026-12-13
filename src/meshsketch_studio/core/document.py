"""Document model: references, annotations, highlights and projects."""

from __future__ import annotations

import copy
import math
from dataclasses import dataclass, field
from typing import Iterable, Iterator
from datetime import datetime, timezone

from .entities import Shape, ShapeType
from .ids import new_id, unique_name
from .layers import Layer
from .mathutil import EPS, Vec2, bbox, distance, point_segment_distance
from .mesh import Mesh
from .style import AnnotationStyle, normalize_color


# ---------------------------------------------------------------------------
# Element references
# ---------------------------------------------------------------------------

REF_KINDS = ("node", "hedge", "vedge", "cell", "mesh", "shape", "annotation")


@dataclass(frozen=True)
class Ref:
    kind: str
    mesh_id: str = ""
    shape_id: str = ""
    annotation_id: str = ""
    i: int = 0
    j: int = 0

    @staticmethod
    def node(mesh_id: str, i: int, j: int) -> "Ref":
        return Ref("node", mesh_id=mesh_id, i=i, j=j)

    @staticmethod
    def hedge(mesh_id: str, i: int, j: int) -> "Ref":
        return Ref("hedge", mesh_id=mesh_id, i=i, j=j)

    @staticmethod
    def vedge(mesh_id: str, i: int, j: int) -> "Ref":
        return Ref("vedge", mesh_id=mesh_id, i=i, j=j)

    @staticmethod
    def cell(mesh_id: str, i: int, j: int) -> "Ref":
        return Ref("cell", mesh_id=mesh_id, i=i, j=j)

    @staticmethod
    def mesh(mesh_id: str) -> "Ref":
        return Ref("mesh", mesh_id=mesh_id)

    @staticmethod
    def shape(shape_id: str) -> "Ref":
        return Ref("shape", shape_id=shape_id)

    @staticmethod
    def annotation(annotation_id: str) -> "Ref":
        return Ref("annotation", annotation_id=annotation_id)

    @property
    def is_mesh_element(self) -> bool:
        return self.kind in ("node", "hedge", "vedge", "cell", "mesh")

    @property
    def is_shape(self) -> bool:
        return self.kind == "shape"

    @property
    def is_annotation(self) -> bool:
        return self.kind == "annotation"

    def to_dict(self) -> dict:
        data: dict = {"type": self.kind}
        if self.mesh_id:
            data["mesh"] = self.mesh_id
        if self.shape_id:
            data["shape"] = self.shape_id
        if self.annotation_id:
            data["annotation"] = self.annotation_id
        if self.kind in ("node", "hedge", "vedge", "cell"):
            data["i"] = self.i
            data["j"] = self.j
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "Ref":
        kind = str(data.get("type", data.get("kind", "")))
        if kind not in REF_KINDS:
            raise ValueError(f"unknown reference type: {kind}")
        return cls(
            kind,
            mesh_id=str(data.get("mesh", data.get("mesh_id", ""))),
            shape_id=str(data.get("shape", data.get("shape_id", ""))),
            annotation_id=str(data.get("annotation", data.get("annotation_id", ""))),
            i=int(data.get("i", 0)),
            j=int(data.get("j", 0)),
        )


def refs_to_dict(refs: Iterable[Ref]) -> list[dict]:
    return [r.to_dict() for r in refs]


def refs_from_dict(data: Iterable[dict]) -> list[Ref]:
    result = []
    for item in data or []:
        try:
            result.append(Ref.from_dict(item))
        except (ValueError, TypeError):
            continue
    return result


# ---------------------------------------------------------------------------
# Annotations
# ---------------------------------------------------------------------------

ANNOTATION_KINDS = ("text", "arrow", "dimension", "numbering", "magnifier")


@dataclass
class Annotation:
    id: str = field(default_factory=lambda: new_id("an_"))
    kind: str = "text"
    text: str = ""
    pos: Vec2 = field(default_factory=Vec2)
    end: Vec2 = field(default_factory=Vec2)
    style: AnnotationStyle = field(default_factory=AnnotationStyle)
    layer_id: str = ""
    visible: bool = True
    locked: bool = False
    params: dict = field(default_factory=dict)
    attach: Ref | None = None
    attach_offset: Vec2 = field(default_factory=Vec2)

    def __post_init__(self) -> None:
        if not self.id:
            self.id = new_id("an_")
        if self.kind not in ANNOTATION_KINDS:
            self.kind = "text"
        self.params.setdefault("offset", 4.0)
        self.params.setdefault("radius", 18.0)
        self.params.setdefault("scale", 2.5)
        self.params.setdefault("source_radius", 18.0)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "kind": self.kind,
            "text": self.text,
            "pos": [self.pos.x, self.pos.y],
            "end": [self.end.x, self.end.y],
            "style": self.style.to_dict(),
            "layer_id": self.layer_id,
            "visible": self.visible,
            "locked": self.locked,
            "params": copy.deepcopy(self.params),
            "attach": self.attach.to_dict() if self.attach else None,
            "attach_offset": [self.attach_offset.x, self.attach_offset.y],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Annotation":
        pos = data.get("pos", [0.0, 0.0])
        end = data.get("end", [0.0, 0.0])
        return cls(
            id=str(data.get("id") or new_id("an_")),
            kind=str(data.get("kind", "text")),
            text=str(data.get("text", "")),
            pos=Vec2(float(pos[0]), float(pos[1])),
            end=Vec2(float(end[0]), float(end[1])),
            style=AnnotationStyle.from_dict(data.get("style")),
            layer_id=str(data.get("layer_id", "")),
            visible=bool(data.get("visible", True)),
            locked=bool(data.get("locked", False)),
            params=copy.deepcopy(data.get("params") or {}),
            attach=Ref.from_dict(data["attach"]) if data.get("attach") else None,
            attach_offset=Vec2(
                float((data.get("attach_offset") or [0.0, 0.0])[0]),
                float((data.get("attach_offset") or [0.0, 0.0])[1]),
            ),
        )

    def bounds(self) -> tuple[float, float, float, float]:
        if self.kind == "text":
            width = float(self.params.get("width", max(12.0, len(self.text) * self.style.font_size * 0.6)))
            height = float(self.params.get("height", self.style.font_size * 1.5))
            return (self.pos.x, self.pos.y - height, self.pos.x + width, self.pos.y)
        if self.kind == "magnifier":
            r = float(self.params.get("radius", 18.0))
            return (self.pos.x - r, self.pos.y - r, self.pos.x + r, self.pos.y + r)
        if self.kind == "numbering":
            r = float(self.params.get("radius", 5.0))
            return (self.pos.x - r, self.pos.y - r, self.pos.x + r, self.pos.y + r)
        x0, y0 = self.pos.x, self.pos.y
        x1, y1 = self.end.x, self.end.y
        return (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))

    def hit_test(self, point: Vec2, tolerance: float) -> bool:
        if self.kind == "text":
            x0, y0, x1, y1 = self.bounds()
            return x0 - tolerance <= point.x <= x1 + tolerance and y0 - tolerance <= point.y <= y1 + tolerance
        if self.kind == "magnifier":
            return distance(point, self.pos) <= float(self.params.get("radius", 18.0)) + tolerance
        if self.kind == "numbering":
            return distance(point, self.pos) <= float(self.params.get("radius", 5.0)) + tolerance
        return point_segment_distance(point, self.pos, self.end) <= tolerance + 1.0

    def clone(self) -> "Annotation":
        data = self.to_dict()
        data["id"] = new_id("an_")
        return Annotation.from_dict(data)


# ---------------------------------------------------------------------------
# Highlights / selection sets
# ---------------------------------------------------------------------------

@dataclass
class HighlightGroup:
    id: str = field(default_factory=lambda: new_id("hi_"))
    name: str = "Highlight"
    color: str = "#FF7700"
    refs: list[Ref] = field(default_factory=list)
    visible: bool = True
    # "manual" groups are filled by clicking; "shape" groups are owned by a
    # shape and recomputed whenever that shape moves.
    kind: str = "manual"
    shape_id: str = ""
    # Fingerprint of the owning shape and the meshes when the refs were last
    # computed; a change means the overlap must be recomputed and any manual
    # edits to this group are dropped.
    source_signature: str = ""

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "color": self.color,
            "visible": self.visible,
            "kind": self.kind,
            "shape_id": self.shape_id,
            "source_signature": self.source_signature,
            "refs": refs_to_dict(self.refs),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "HighlightGroup":
        kind = str(data.get("kind", "manual"))
        return cls(
            id=str(data.get("id") or new_id("hi_")),
            name=str(data.get("name", "Highlight")),
            color=normalize_color(str(data.get("color", "#FF7700")), "#FF7700"),
            refs=refs_from_dict(data.get("refs", [])),
            visible=bool(data.get("visible", True)),
            kind=kind if kind in ("manual", "shape") else "manual",
            shape_id=str(data.get("shape_id", "")),
            source_signature=str(data.get("source_signature", "")),
        )


@dataclass
class SelectionSet:
    id: str = field(default_factory=lambda: new_id("ss_"))
    name: str = "Selection"
    refs: list[Ref] = field(default_factory=list)
    description: str = ""

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "refs": refs_to_dict(self.refs),
            "description": self.description,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "SelectionSet":
        return cls(
            id=str(data.get("id") or new_id("ss_")),
            name=str(data.get("name", "Selection")),
            refs=refs_from_dict(data.get("refs", [])),
            description=str(data.get("description", "")),
        )


@dataclass
class Group:
    """A named editing group.

    Membership lives on the objects themselves via ``group_id`` so existing
    entity serialisation keeps working; this table only stores the name.
    """

    id: str = field(default_factory=lambda: new_id("gr_"))
    name: str = "Group"

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name}

    @classmethod
    def from_dict(cls, data: dict) -> "Group":
        return cls(
            id=str(data.get("id") or new_id("gr_")),
            name=str(data.get("name", "Group")),
        )



# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------

@dataclass
class Camera:
    center_x: float = 0.0
    center_y: float = 0.0
    scale: float = 3.0  # pixels per millimetre
    stored: bool = False  # True once a view has actually been captured

    def to_dict(self) -> dict:
        return {
            "cx": self.center_x,
            "cy": self.center_y,
            "scale": self.scale,
            "stored": self.stored,
        }

    @classmethod
    def from_dict(cls, data: dict | None) -> "Camera":
        data = data or {}
        return cls(
            float(data.get("cx", 0.0)),
            float(data.get("cy", 0.0)),
            float(data.get("scale", 3.0)),
            bool(data.get("stored", False)),
        )


@dataclass
class Layout:
    id: str = field(default_factory=lambda: new_id("lyt_"))
    name: str = "Layout 1"
    meshes: list[Mesh] = field(default_factory=list)
    shapes: list[Shape] = field(default_factory=list)
    annotations: list[Annotation] = field(default_factory=list)
    layers: list[Layer] = field(default_factory=list)
    highlights: list[HighlightGroup] = field(default_factory=list)
    selection_sets: list[SelectionSet] = field(default_factory=list)
    groups: list[Group] = field(default_factory=list)
    camera: Camera = field(default_factory=Camera)
    description: str = ""
    # Stacking order of every drawable object, bottom to top, as
    # "<kind>:<id>" keys (mesh / shape / highlight / annotation).  An empty
    # list means "no explicit order yet" and yields the default: meshes, then
    # shapes, then highlights, then annotations.
    stack: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.id:
            self.id = new_id("lyt_")
        if not self.layers:
            self.layers = [
                Layer(name=name, order=order, role=role)
                for order, (role, name) in enumerate(self.DEFAULT_LAYERS)
            ]
        self._sort_layers()

    def _sort_layers(self) -> None:
        self.layers.sort(key=lambda layer: layer.order)
        for index, layer in enumerate(self.layers):
            layer.order = index

    # Bottom to top, as required by UI-07.
    DEFAULT_LAYERS = (
        ("plate", "平板 / 背景"),
        ("grid_line", "网格线"),
        ("grid_node", "网格节点"),
        ("component", "组件"),
        ("highlight", "永久高亮"),
        ("annotation", "标注"),
    )

    def default_layer(self) -> Layer:
        if not self.layers:
            self.layers = [Layer(name="Default")]
        return min(self.layers, key=lambda layer: layer.order)

    def layer_for(self, role: str) -> Layer:
        """The layer meant for *role*, falling back to the lowest layer."""
        for layer in self.layers:
            if layer.role == role:
                return layer
        return self.default_layer()

    def layer(self, layer_id: str) -> Layer | None:
        return next((ly for ly in self.layers if ly.id == layer_id), None)

    def mesh(self, mesh_id: str) -> Mesh | None:
        return next((m for m in self.meshes if m.id == mesh_id), None)

    def shape(self, shape_id: str) -> Shape | None:
        return next((s for s in self.shapes if s.id == shape_id), None)

    def annotation(self, annotation_id: str) -> Annotation | None:
        return next((a for a in self.annotations if a.id == annotation_id), None)

    def layer_of(self, layer_id: str) -> Layer:
        return self.layer(layer_id) or self.default_layer()

    def object_layer(self, obj: Mesh | Shape | Annotation) -> Layer:
        return self.layer(obj.layer_id) or self.default_layer()

    def all_names(self) -> set[str]:
        names = {m.name for m in self.meshes}
        names.update(s.name for s in self.shapes)
        names.update(a.text[:40] for a in self.annotations if a.kind == "text")
        names.update(l.name for l in self.layers)
        names.update(h.name for h in self.highlights)
        names.update(s.name for s in self.selection_sets)
        names.update(g.name for g in self.groups)
        return names

    def unique_name(self, base: str) -> str:
        return unique_name(base, self.all_names())

    # -- objects ------------------------------------------------------
    def add_mesh(self, mesh: Mesh) -> Mesh:
        mesh.layer_id = mesh.layer_id or self.layer_for("grid_line").id
        mesh.name = unique_name(mesh.name, self.all_names())
        self.meshes.append(mesh)
        return mesh

    def add_shape(self, shape: Shape) -> Shape:
        shape.layer_id = shape.layer_id or self.layer_for("component").id
        shape.name = unique_name(shape.name, self.all_names())
        self.shapes.append(shape)
        return shape

    def add_annotation(self, annotation: Annotation) -> Annotation:
        annotation.layer_id = annotation.layer_id or self.layer_for("annotation").id
        self.annotations.append(annotation)
        return annotation

    # -- stacking order ----------------------------------------------
    # Layers decide what is visible, locked, selectable, how opaque and
    # whether it exports.  What covers what is decided here instead: one
    # sequence over every object, whatever layer it is on.
    STACK_KINDS = ("mesh", "shape", "highlight", "annotation")

    def _default_stack_keys(self) -> list[str]:
        """Every live object's key, in the default order."""
        return (
            [f"mesh:{m.id}" for m in self.meshes]
            + [f"shape:{s.id}" for s in self.shapes]
            + [f"highlight:{g.id}" for g in self.highlights]
            + [f"annotation:{a.id}" for a in self.annotations]
        )

    def stack_order(self) -> list[str]:
        """The stacking order, bottom to top, with every live object in it once.

        Entries in ``stack`` that no longer name a live object are dropped.  An
        object that is not in ``stack`` yet goes directly above the highest
        object of its own kind (at the bottom when there is none), so adding
        an object never changes the order of the objects already there.
        """
        live = set(self._default_stack_keys())
        order: list[str] = []
        seen: set[str] = set()
        for key in self.stack:
            if key in live and key not in seen:
                seen.add(key)
                order.append(key)
        for key in self._default_stack_keys():
            if key in seen:
                continue
            kind = key.split(":", 1)[0]
            prefix = kind + ":"
            position = -1
            for index in range(len(order) - 1, -1, -1):
                if order[index].startswith(prefix):
                    position = index
                    break
            if position < 0:
                # First object of its kind: it goes above the kinds that are
                # below it by default (a first mesh under any shape), never
                # above the kinds that are above it.
                lower = set(self.STACK_KINDS[:self.STACK_KINDS.index(kind) + 1])
                for index in range(len(order) - 1, -1, -1):
                    if order[index].split(":", 1)[0] in lower:
                        position = index
                        break
            order.insert(position + 1, key)
            seen.add(key)
        return order

    def stack_position(self, key: str) -> tuple[int, int]:
        """``(index from the bottom, total)`` for *key*; ``(-1, total)`` if unknown."""
        order = self.stack_order()
        return (order.index(key) if key in order else -1, len(order))

    def stack_name(self, key: str) -> str:
        """A display name for the object *key* names."""
        kind, _, object_id = key.partition(":")
        if kind == "mesh":
            mesh = self.mesh(object_id)
            return mesh.name if mesh else key
        if kind == "shape":
            shape = self.shape(object_id)
            return shape.name if shape else key
        if kind == "highlight":
            group = next((g for g in self.highlights if g.id == object_id), None)
            return group.name if group else key
        if kind == "annotation":
            annotation = self.annotation(object_id)
            return annotation.text or annotation.kind if annotation else key
        return key

    def stack_move(self, key: str, where: str) -> bool:
        """Move one object in the stacking order; ``False`` if it is already there.

        ``where`` is ``up`` (one step towards the top), ``down`` (one step
        towards the bottom), ``top`` or ``bottom``.  Only *key* moves.
        """
        order = self.stack_order()
        if key not in order:
            return False
        index = order.index(key)
        if where == "up":
            target = min(index + 1, len(order) - 1)
        elif where == "down":
            target = max(index - 1, 0)
        elif where == "top":
            target = len(order) - 1
        elif where == "bottom":
            target = 0
        else:
            return False
        if target == index:
            return False
        order.pop(index)
        order.insert(target, key)
        self.stack = order
        return True

    # -- groups -------------------------------------------------------
    def group(self, group_id: str) -> Group | None:
        return next((g for g in self.groups if g.id == group_id), None)

    def _object_by_ref(self, ref: Ref) -> Mesh | Shape | None:
        if ref.kind == "shape":
            return self.shape(ref.shape_id)
        if ref.kind == "mesh":
            return self.mesh(ref.mesh_id)
        return None

    def group_objects(self, name: str, refs: Iterable[Ref]) -> Group:
        """Bind every shape/mesh in *refs* to a new named group."""
        members: list[Mesh | Shape] = []
        seen: set[Ref] = set()
        for ref in refs:
            if ref in seen:
                continue
            seen.add(ref)
            obj = self._object_by_ref(ref)
            if obj is not None and obj not in members:
                members.append(obj)
        if not members:
            raise ValueError("group_objects requires at least one shape or mesh")
        group = Group(name=self.unique_name(name))
        self.groups.append(group)
        for obj in members:
            obj.group_id = group.id
        return group

    def members_of(self, group_id: str) -> list[Ref]:
        refs: list[Ref] = []
        for mesh in self.meshes:
            if mesh.group_id == group_id:
                refs.append(Ref.mesh(mesh.id))
        for shape in self.shapes:
            if shape.group_id == group_id:
                refs.append(Ref.shape(shape.id))
        return refs

    def expand_refs(self, refs: Iterable[Ref]) -> list[Ref]:
        """Expand shape/mesh references to their complete groups."""
        result: list[Ref] = []
        seen: set[Ref] = set()
        for ref in refs:
            obj = self._object_by_ref(ref)
            expanded = [ref]
            if obj is not None and obj.group_id:
                expanded = self.members_of(obj.group_id) or [ref]
            for item in expanded:
                if item not in seen:
                    seen.add(item)
                    result.append(item)
        return result

    def ungroup_refs(self, refs: Iterable[Ref]) -> int:
        """Detach grouped objects in *refs*; drop groups that become empty."""
        group_ids: set[str] = set()
        for ref in refs:
            obj = self._object_by_ref(ref)
            if obj is not None and obj.group_id:
                group_ids.add(obj.group_id)
                obj.group_id = ""
        if group_ids:
            for gid in group_ids:
                if not self.members_of(gid):
                    self.groups = [g for g in self.groups if g.id != gid]
        return len(group_ids)

    # -- annotation attachment ---------------------------------------
    def _attachment_anchor(self, ref: Ref) -> Vec2 | None:
        obj = self._object_by_ref(ref)
        if obj is None:
            return None
        if isinstance(obj, Shape):
            return obj.pos
        return obj.origin

    def attach_annotation(self, annotation: Annotation, ref: Ref) -> None:
        """Bind *annotation* to a shape/mesh, preserving its current offset."""
        anchor = self._attachment_anchor(ref)
        if anchor is None:
            raise ValueError("annotations can only attach to shapes or meshes")
        annotation.attach = ref
        annotation.attach_offset = annotation.pos - anchor

    def detach_annotation(self, annotation: Annotation) -> None:
        annotation.attach = None
        annotation.attach_offset = Vec2()

    def move_annotation(self, annotation: Annotation, pos: Vec2) -> None:
        """Move an annotation, updating its offset when it is attached."""
        annotation.pos = pos
        if annotation.attach is not None:
            anchor = self._attachment_anchor(annotation.attach)
            if anchor is not None:
                annotation.attach_offset = pos - anchor

    def refresh_attachments(self) -> int:
        """Move attached annotations with their target objects."""
        moved = 0
        for annotation in self.annotations:
            if annotation.attach is None:
                continue
            anchor = self._attachment_anchor(annotation.attach)
            if anchor is None:
                annotation.attach = None
                continue
            target = anchor + annotation.attach_offset
            delta = target - annotation.pos
            if abs(delta.x) > 1e-9 or abs(delta.y) > 1e-9:
                annotation.pos = target
                annotation.end = annotation.end + delta
                moved += 1
        return moved

    def remove_refs(self, refs: Iterable[Ref]) -> None:
        mesh_ids: set[str] = set()
        shape_ids: set[str] = set()
        annotation_ids: set[str] = set()
        whole_mesh: set[str] = set()
        cell_keys: dict[str, set[tuple[int, int]]] = {}
        for ref in refs:
            if ref.kind == "shape":
                shape_ids.add(ref.shape_id)
            elif ref.kind == "annotation":
                annotation_ids.add(ref.annotation_id)
            elif ref.kind == "mesh":
                whole_mesh.add(ref.mesh_id)
            elif ref.kind == "cell":
                cell_keys.setdefault(ref.mesh_id, set()).add((ref.i, ref.j))
            elif ref.kind in ("node", "hedge", "vedge"):
                mesh_ids.add(ref.mesh_id)
        self.meshes = [m for m in self.meshes if m.id not in whole_mesh]
        self.shapes = [s for s in self.shapes if s.id not in shape_ids]
        # A highlight group owned by a deleted shape goes with it.
        if shape_ids:
            self.highlights = [
                g for g in self.highlights
                if not (g.kind == "shape" and g.shape_id in shape_ids)
            ]
        self.annotations = [a for a in self.annotations if a.id not in annotation_ids]
        live_groups = {g.id for g in self.groups}
        for obj in [*self.meshes, *self.shapes]:
            if obj.group_id and obj.group_id not in live_groups:
                obj.group_id = ""
        for gid in {g.id for g in self.groups}:
            if not self.members_of(gid):
                self.groups = [g for g in self.groups if g.id != gid]
        # Cell deletion removes the parent cells by collapsing them from the grid?
        # Deleting individual cells would break the structured grid invariant, so
        # a cell deletion request is ignored here (callers should warn instead).
        self._prune_refs()

    def _prune_refs(self) -> None:
        mesh_ids = {m.id for m in self.meshes}
        shape_ids = {s.id for s in self.shapes}
        annotation_ids = {a.id for a in self.annotations}
        for group in self.highlights:
            group.refs = [
                r
                for r in group.refs
                if (r.is_mesh_element and r.mesh_id in mesh_ids)
                or (r.kind == "shape" and r.shape_id in shape_ids)
                or (r.kind == "annotation" and r.annotation_id in annotation_ids)
            ]
        for sset in self.selection_sets:
            sset.refs = [
                r
                for r in sset.refs
                if (r.is_mesh_element and r.mesh_id in mesh_ids)
                or (r.kind == "shape" and r.shape_id in shape_ids)
                or (r.kind == "annotation" and r.annotation_id in annotation_ids)
            ]

    # -- hit testing --------------------------------------------------
    def hit_test(
        self,
        point: Vec2,
        tolerance: float,
        filters: set[str],
        ignore_locked: bool = False,
    ) -> list[Ref]:
        """Return selectable references at *point*, ordered by priority.

        Shape interiors never hide mesh elements (requirement SEL-02); both are
        returned so Alt+Click can cycle between overlapping candidates.
        """
        candidates: list[tuple[float, int, Ref]] = []
        geo_object = "geo.object" in filters
        geo_edge = "geo.edge" in filters
        geo_point = "geo.point" in filters
        grid_node = "grid.node" in filters
        grid_edge = "grid.edge" in filters
        grid_cell = "grid.cell" in filters
        grid_mesh = "grid.mesh" in filters
        any_geo = geo_object or geo_edge or geo_point
        any_grid = grid_node or grid_edge or grid_cell or grid_mesh

        if any_geo:
            for shape in reversed(self.shapes):
                layer = self.object_layer(shape)
                if not shape.visible or not layer.visible or not layer.selectable:
                    continue
                if ignore_locked and shape.locked:
                    continue
                priority = 7
                hit = False
                if geo_point:
                    for vertex in shape.display_vertices_world():
                        if distance(vertex, point) <= tolerance:
                            hit = True
                            break
                    if not hit:
                        for _key, local in shape.anchor_catalog():
                            if distance(shape._world_of_local(local), point) <= tolerance:
                                hit = True
                                break
                if not hit and geo_edge and shape.type not in (ShapeType.POINT.value,):
                    if shape.distance_to_outline_world(point) <= tolerance:
                        hit = True
                        priority = 6
                if not hit and geo_object:
                    if shape.type == ShapeType.POINT.value:
                        if distance(point, shape.pos) <= max(tolerance, 0.5):
                            hit = True
                            priority = 6
                    elif shape.contains_world(point, tolerance=0.0):
                        hit = True
                        priority = 5
                if hit:
                    candidates.append((priority, len(candidates), Ref.shape(shape.id)))
            for annotation in reversed(self.annotations):
                layer = self.object_layer(annotation)
                if not annotation.visible or not layer.visible or not layer.selectable:
                    continue
                if annotation.hit_test(point, tolerance):
                    candidates.append((4, len(candidates), Ref.annotation(annotation.id)))

        if any_grid:
            for mesh in reversed(self.meshes):
                layer = self.object_layer(mesh)
                if not mesh.visible or not layer.visible or not layer.selectable:
                    continue
                if ignore_locked and mesh.locked:
                    continue
                local = mesh.world_to_local(point)
                inside = mesh.contains_local(local)
                box = mesh.bounding_box_world()
                if not (
                    box[0] - tolerance <= point.x <= box[2] + tolerance
                    and box[1] - tolerance <= point.y <= box[3] + tolerance
                ):
                    continue
                result = mesh.hit_test_local(
                    local, tolerance, grid_node, grid_edge, False
                )
                if result is not None:
                    kind, i, j, d = result
                    priority = {"node": 8, "hedge": 7, "vedge": 7}.get(kind, 6)
                    ref = Ref("hedge" if kind == "hedge" else kind, mesh_id=mesh.id, i=i, j=j)
                    candidates.append((priority, len(candidates), ref))
                elif grid_cell and inside:
                    i = int(math.floor(local.x / mesh.dx))
                    j = int(math.floor(local.y / mesh.dy))
                    candidates.append(
                        (3, len(candidates), Ref.cell(mesh.id, min(i, mesh.nx - 1), min(j, mesh.ny - 1)))
                    )
                if grid_mesh and inside:
                    candidates.append((2, len(candidates), Ref.mesh(mesh.id)))
        candidates.sort(key=lambda item: (-item[0], item[1]))
        return [ref for _p, _order, ref in candidates]

    # -- bounds -------------------------------------------------------
    def bounding_box(self, export_only: bool = False, include_annotations: bool = True) -> tuple[float, float, float, float]:
        points: list[Vec2] = []
        for mesh in self.meshes:
            layer = self.object_layer(mesh)
            if not mesh.visible or (export_only and not layer.export_enabled):
                continue
            points.extend(mesh.cell_world(0, 0))
            points.extend(mesh.cell_world(mesh.nx - 1, mesh.ny - 1))
            points.extend(
                [
                    mesh.local_to_world(Vec2(0, mesh.height)),
                    mesh.local_to_world(Vec2(mesh.width, 0)),
                ]
            )
        for shape in self.shapes:
            layer = self.object_layer(shape)
            if not shape.visible or (export_only and not layer.export_enabled):
                continue
            points.extend(shape.outline_world())
            if shape.is_point_like():
                points.append(shape.pos)
        if include_annotations:
            for annotation in self.annotations:
                layer = self.object_layer(annotation)
                if not annotation.visible or (export_only and not layer.export_enabled):
                    continue
                x0, y0, x1, y1 = annotation.bounds()
                points.extend([Vec2(x0, y0), Vec2(x1, y1)])
        if not points:
            return (-20.0, -20.0, 20.0, 20.0)
        return bbox(points)

    def content_bounds(self, include_annotations: bool = True) -> tuple[float, float, float, float]:
        """Bounds used for zoom-to-fit / export (delegates to bounding_box)."""
        return self.bounding_box(include_annotations=include_annotations)

    @staticmethod
    def index_valid(kind: str, i: int, j: int, nx: int, ny: int) -> bool:
        """True when a mesh element index exists in an ``nx`` × ``ny`` grid."""
        if kind == "node":
            return 0 <= i <= nx and 0 <= j <= ny
        if kind == "hedge":
            return 0 <= i < nx and 0 <= j <= ny
        if kind == "vedge":
            return 0 <= i <= nx and 0 <= j < ny
        if kind == "cell":
            return 0 <= i < nx and 0 <= j < ny
        return False

    def ref_exists(self, ref: Ref) -> bool:
        if ref.kind == "shape":
            return self.shape(ref.shape_id) is not None
        if ref.kind == "annotation":
            return self.annotation(ref.annotation_id) is not None
        mesh = self.mesh(ref.mesh_id)
        if mesh is None:
            return False
        if ref.kind == "mesh":
            return True
        return self.index_valid(ref.kind, ref.i, ref.j, mesh.nx, mesh.ny)

    def normalize_ref(self, ref: Ref) -> Ref | None:
        """Return the reference if it still points at an existing element.

        Shapes/annotations that vanished become ``None``.  Mesh indices outside
        the current topology also become ``None``: clamping them to the nearest
        valid index would silently re-point a highlight at a different element
        (requirement MESH-04 forbids exactly that).
        """
        if ref.kind in ("shape", "annotation", "mesh"):
            return ref if self.ref_exists(ref) else None
        mesh = self.mesh(ref.mesh_id)
        if mesh is None:
            return None
        return ref if self.ref_exists(ref) else None

    def predict_topology_impact(self, mesh_id: str, nx: int, ny: int) -> dict[str, int]:
        """Count stored references that would be lost if *mesh_id* became ``nx`` × ``ny``.

        Pure prediction: nothing is mutated, so the UI can warn before applying.
        """
        lost = {"highlights": 0, "selection_sets": 0}
        for group in self.highlights:
            lost["highlights"] += sum(
                1 for ref in group.refs
                if ref.mesh_id == mesh_id
                and ref.kind in ("node", "hedge", "vedge", "cell")
                and not self.index_valid(ref.kind, ref.i, ref.j, nx, ny)
            )
        for selection_set in self.selection_sets:
            lost["selection_sets"] += sum(
                1 for ref in selection_set.refs
                if ref.mesh_id == mesh_id
                and ref.kind in ("node", "hedge", "vedge", "cell")
                and not self.index_valid(ref.kind, ref.i, ref.j, nx, ny)
            )
        return lost

    def topology_impact(self, mesh_id: str) -> dict[str, int]:
        """Count stored references that would be lost for *mesh_id*.

        Used to warn before a mesh is regenerated with a different topology.
        Annotations attach to whole shapes/meshes, so they survive topology
        changes and are not counted here.
        """
        lost = {"highlights": 0, "selection_sets": 0}
        for group in self.highlights:
            lost["highlights"] += sum(
                1 for ref in group.refs
                if ref.is_mesh_element and ref.mesh_id == mesh_id and self.normalize_ref(ref) is None
            )
        for selection_set in self.selection_sets:
            lost["selection_sets"] += sum(
                1 for ref in selection_set.refs
                if ref.is_mesh_element and ref.mesh_id == mesh_id and self.normalize_ref(ref) is None
            )
        return lost

    def refresh_shape_highlights(self) -> int:
        """Recompute the overlap of every shape-owned highlight group.

        A group is only recomputed when its owning shape or one of the meshes
        actually changed, so manual edits survive while the shape is still and
        are dropped as soon as it moves.  Returns the number of groups reset.
        """
        from .coverage import coverage_refs, shape_signature

        if not any(group.kind == "shape" for group in self.highlights):
            return 0
        reset = 0
        for group in self.highlights:
            if group.kind != "shape":
                continue
            shape = self.shape(group.shape_id)
            if shape is None:
                continue
            signature = shape_signature(self, shape)
            if signature != group.source_signature:
                group.refs = coverage_refs(self, shape)
                group.source_signature = signature
                reset += 1
        return reset

    def prune_invalid_refs(self) -> int:
        """Drop every stored reference that no longer resolves; returns the count."""
        changed = 0
        for group in self.highlights:
            refs: list[Ref] = []
            seen: set[Ref] = set()
            for ref in group.refs:
                fixed = self.normalize_ref(ref)
                if fixed is None:
                    changed += 1
                    continue
                if fixed not in seen:
                    seen.add(fixed)
                    refs.append(fixed)
            group.refs = refs
        for selection_set in self.selection_sets:
            refs = []
            seen = set()
            for ref in selection_set.refs:
                fixed = self.normalize_ref(ref)
                if fixed is None:
                    changed += 1
                    continue
                if fixed not in seen:
                    seen.add(fixed)
                    refs.append(fixed)
            selection_set.refs = refs
        return changed

    def hit_test_all(
        self,
        point: Vec2,
        tolerance: float,
        filters: set[str],
        ignore_locked: bool = False,
    ) -> list[Ref]:
        return self.hit_test(point, tolerance, filters, ignore_locked)

    def query_rect(
        self,
        rect: tuple[float, float, float, float],
        filters: set[str],
        require_inside: bool = False,
    ) -> list[Ref]:
        """Select references intersecting (or contained by) an axis-aligned box."""
        x0, y0, x1, y1 = rect
        if x1 < x0:
            x0, x1 = x1, x0
        if y1 < y0:
            y0, y1 = y1, y0
        result: list[Ref] = []
        geo_object = "geo.object" in filters
        geo_edge = "geo.edge" in filters
        geo_point = "geo.point" in filters
        grid_node = "grid.node" in filters
        grid_edge = "grid.edge" in filters
        grid_cell = "grid.cell" in filters
        grid_mesh = "grid.mesh" in filters

        def inside(point: Vec2) -> bool:
            return x0 <= point.x <= x1 and y0 <= point.y <= y1

        if geo_object or geo_edge or geo_point:
            for shape in self.shapes:
                layer = self.object_layer(shape)
                if not shape.visible or not layer.visible or not layer.selectable:
                    continue
                box = shape.bounding_box()
                if box[2] < x0 or box[0] > x1 or box[3] < y0 or box[1] > y1:
                    continue
                if require_inside:
                    outline = shape.outline_world() or [shape.pos]
                    if not all(inside(point) for point in outline):
                        continue
                result.append(Ref.shape(shape.id))
            for annotation in self.annotations:
                layer = self.object_layer(annotation)
                if not annotation.visible or not layer.visible or not layer.selectable:
                    continue
                ax0, ay0, ax1, ay1 = annotation.bounds()
                if ax1 < x0 or ax0 > x1 or ay1 < y0 or ay0 > y1:
                    continue
                if require_inside and not (x0 <= ax0 and ax1 <= x1 and y0 <= ay0 and ay1 <= y1):
                    continue
                result.append(Ref.annotation(annotation.id))

        if grid_node or grid_edge or grid_cell or grid_mesh:
            for mesh in self.meshes:
                layer = self.object_layer(mesh)
                if not mesh.visible or not layer.visible or not layer.selectable:
                    continue
                box = mesh.bounding_box_world()
                if box[2] < x0 or box[0] > x1 or box[3] < y0 or box[1] > y1:
                    continue
                if grid_mesh and (not require_inside or (
                    x0 <= box[0] and box[2] <= x1 and y0 <= box[1] and box[3] <= y1
                )):
                    result.append(Ref.mesh(mesh.id))
                local_corners = [
                    mesh.world_to_local(Vec2(x0, y0)), mesh.world_to_local(Vec2(x1, y0)),
                    mesh.world_to_local(Vec2(x1, y1)), mesh.world_to_local(Vec2(x0, y1)),
                ]
                lx0 = max(0.0, min(p.x for p in local_corners))
                lx1 = min(mesh.width, max(p.x for p in local_corners))
                ly0 = max(0.0, min(p.y for p in local_corners))
                ly1 = min(mesh.height, max(p.y for p in local_corners))
                if lx1 < lx0 or ly1 < ly0:
                    continue
                if grid_node:
                    i0 = max(0, int(math.ceil(lx0 / mesh.dx)))
                    i1 = min(mesh.nx, int(math.floor(lx1 / mesh.dx)))
                    j0 = max(0, int(math.ceil(ly0 / mesh.dy)))
                    j1 = min(mesh.ny, int(math.floor(ly1 / mesh.dy)))
                    for j in range(j0, j1 + 1):
                        for i in range(i0, i1 + 1):
                            result.append(Ref.node(mesh.id, i, j))
                if grid_edge:
                    i0 = max(0, int(math.floor(lx0 / mesh.dx)))
                    i1 = min(mesh.nx - 1, int(math.floor(lx1 / mesh.dx)))
                    j0 = max(0, int(math.floor(ly0 / mesh.dy)))
                    j1 = min(mesh.ny, int(math.floor(ly1 / mesh.dy)))
                    for j in range(j0, j1 + 1):
                        for i in range(i0, i1 + 1):
                            if i < mesh.nx:
                                result.append(Ref.hedge(mesh.id, i, j))
                                if j < mesh.ny:
                                    result.append(Ref.hedge(mesh.id, i, j + 1))
                            if j < mesh.ny:
                                result.append(Ref.vedge(mesh.id, i, j))
                                if i < mesh.nx:
                                    result.append(Ref.vedge(mesh.id, i + 1, j))
                if grid_cell:
                    i0 = max(0, int(math.floor(lx0 / mesh.dx)))
                    i1 = min(mesh.nx - 1, int(math.floor(lx1 / mesh.dx)))
                    j0 = max(0, int(math.floor(ly0 / mesh.dy)))
                    j1 = min(mesh.ny - 1, int(math.floor(ly1 / mesh.dy)))
                    for j in range(j0, j1 + 1):
                        for i in range(i0, i1 + 1):
                            result.append(Ref.cell(mesh.id, i, j))
        # Deduplicate while keeping deterministic order.
        seen: set[Ref] = set()
        unique: list[Ref] = []
        for ref in result:
            if ref not in seen:
                seen.add(ref)
                unique.append(ref)
        return unique

    # -- copy / serialisation ----------------------------------------
    def clone(self, new_name: str | None = None) -> "Layout":
        data = self.to_dict()
        copy_layout = Layout.from_dict(data)
        copy_layout.id = new_id("lyt_")
        copy_layout.name = new_name or f"{self.name} copy"
        layer_map: dict[str, str] = {}
        for layer in copy_layout.layers:
            old_id = layer.id
            layer.id = new_id("ly_")
            layer_map[old_id] = layer.id
        mesh_map: dict[str, str] = {}
        for mesh in copy_layout.meshes:
            old_id = mesh.id
            mesh.id = new_id("me_")
            mesh_map[old_id] = mesh.id
            mesh.layer_id = layer_map.get(mesh.layer_id, mesh.layer_id)
        shape_map: dict[str, str] = {}
        for shape in copy_layout.shapes:
            old_id = shape.id
            shape.id = new_id("sh_")
            shape_map[old_id] = shape.id
            shape.layer_id = layer_map.get(shape.layer_id, shape.layer_id)
        annotation_map: dict[str, str] = {}
        for annotation in copy_layout.annotations:
            old_id = annotation.id
            annotation.id = new_id("an_")
            annotation_map[old_id] = annotation.id
            annotation.layer_id = layer_map.get(annotation.layer_id, annotation.layer_id)

        def remap(ref: Ref) -> Ref | None:
            if ref.kind == "shape":
                sid = shape_map.get(ref.shape_id)
                return Ref.shape(sid) if sid else None
            if ref.kind == "annotation":
                aid = annotation_map.get(ref.annotation_id)
                return Ref.annotation(aid) if aid else None
            mid = mesh_map.get(ref.mesh_id)
            if not mid:
                return None
            return Ref(ref.kind, mesh_id=mid, i=ref.i, j=ref.j)

        for group in copy_layout.highlights:
            group.id = new_id("hi_")
            group.refs = [r for r in (remap(ref) for ref in group.refs) if r is not None]
        for sset in copy_layout.selection_sets:
            sset.id = new_id("ss_")
            sset.refs = [r for r in (remap(ref) for ref in sset.refs) if r is not None]

        # Every id in the clone is new, so the stacking order has to follow.
        # Highlight ids are regenerated above, one per group, in list order.
        id_map = {**mesh_map, **shape_map, **annotation_map}
        for old_group, new_group in zip(self.highlights, copy_layout.highlights):
            id_map[old_group.id] = new_group.id

        def remap_key(key: str) -> str | None:
            kind, _, object_id = key.partition(":")
            new_id = id_map.get(object_id)
            return f"{kind}:{new_id}" if new_id else None

        copy_layout.stack = [
            remapped
            for remapped in (remap_key(key) for key in copy_layout.stack)
            if remapped is not None
        ]
        return copy_layout

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "meshes": [m.to_dict() for m in self.meshes],
            "shapes": [s.to_dict() for s in self.shapes],
            "annotations": [a.to_dict() for a in self.annotations],
            "layers": [l.to_dict() for l in self.layers],
            "highlights": [h.to_dict() for h in self.highlights],
            "selection_sets": [s.to_dict() for s in self.selection_sets],
            "groups": [g.to_dict() for g in self.groups],
            "camera": self.camera.to_dict(),
            "stack": list(self.stack),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Layout":
        layout = cls(id=str(data.get("id") or new_id("lyt_")), name=str(data.get("name", "Layout")))
        layout.description = str(data.get("description", ""))
        layout.meshes = [Mesh.from_dict(item) for item in data.get("meshes", [])]
        layout.shapes = [Shape.from_dict(item) for item in data.get("shapes", [])]
        layout.annotations = [Annotation.from_dict(item) for item in data.get("annotations", [])]
        layout.layers = [Layer.from_dict(item) for item in data.get("layers", [])]
        layout.highlights = [HighlightGroup.from_dict(item) for item in data.get("highlights", [])]
        layout.selection_sets = [SelectionSet.from_dict(item) for item in data.get("selection_sets", [])]
        layout.groups = [Group.from_dict(item) for item in data.get("groups", [])]
        layout.camera = Camera.from_dict(data.get("camera"))
        stack = data.get("stack")
        layout.stack = [str(key) for key in stack] if isinstance(stack, list) else []
        if not layout.layers:
            layout.layers = [
                Layer(name=name, order=order, role=role)
                for order, (role, name) in enumerate(Layout.DEFAULT_LAYERS)
            ]
        layout._sort_layers()
        default_layer_id = layout.default_layer().id
        for obj in [*layout.meshes, *layout.shapes, *layout.annotations]:
            if not layout.layer(obj.layer_id):
                obj.layer_id = default_layer_id
        layout._prune_refs()
        return layout

    def validate(self) -> list[str]:
        errors: list[str] = []
        if not self.layers:
            errors.append("Layout has no layers")
        layer_ids = {l.id for l in self.layers}
        mesh_ids = {m.id for m in self.meshes}
        shape_ids = {s.id for s in self.shapes}
        annotation_ids = {a.id for a in self.annotations}
        if len(mesh_ids) != len(self.meshes):
            errors.append("Duplicate mesh ids")
        for obj in [*self.meshes, *self.shapes, *self.annotations]:
            if obj.layer_id not in layer_ids:
                errors.append(f"{obj.name}: unknown layer")
        group_ids = {g.id for g in self.groups}
        for obj in [*self.meshes, *self.shapes]:
            if obj.group_id and obj.group_id not in group_ids:
                errors.append(f"{obj.name}: unknown group")
        for mesh in self.meshes:
            if mesh.mode == "square" and abs(mesh.dx - mesh.dy) > 1e-6:
                errors.append(f"{mesh.name}: square mesh has dx != dy")
            if mesh.nx < 1 or mesh.ny < 1:
                errors.append(f"{mesh.name}: invalid grid count")
        for group in self.highlights:
            for ref in group.refs:
                if ref.kind == "shape" and ref.shape_id not in shape_ids:
                    errors.append(f"{group.name}: dangling shape reference")
                if ref.is_mesh_element and ref.mesh_id not in mesh_ids:
                    errors.append(f"{group.name}: dangling mesh reference")
        return errors


# ---------------------------------------------------------------------------
# Project
# ---------------------------------------------------------------------------

SCHEMA_VERSION = 1


@dataclass
class Project:
    id: str = field(default_factory=lambda: new_id("prj_"))
    name: str = "Untitled"
    layouts: list[Layout] = field(default_factory=list)
    active_layout_id: str = ""
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    modified_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    metadata: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.id:
            self.id = new_id("prj_")
        if not self.layouts:
            self.layouts = [Layout(name="Layout 1")]
        if not self.active_layout_id or not any(l.id == self.active_layout_id for l in self.layouts):
            self.active_layout_id = self.layouts[0].id

    @property
    def active_layout(self) -> Layout:
        layout = next((l for l in self.layouts if l.id == self.active_layout_id), None)
        if layout is None:
            layout = self.layouts[0]
            self.active_layout_id = layout.id
        return layout

    def layout(self, layout_id: str) -> Layout | None:
        return next((l for l in self.layouts if l.id == layout_id), None)

    def add_layout(self, layout: Layout | None = None) -> Layout:
        layout = layout or Layout(name=unique_name("Layout", {l.name for l in self.layouts}))
        layout.name = unique_name(layout.name, {l.name for l in self.layouts})
        self.layouts.append(layout)
        self.active_layout_id = layout.id
        self.touch()
        return layout

    def remove_layout(self, layout_id: str) -> bool:
        if len(self.layouts) <= 1:
            return False
        self.layouts = [l for l in self.layouts if l.id != layout_id]
        if self.active_layout_id == layout_id:
            self.active_layout_id = self.layouts[0].id
        self.touch()
        return True

    def duplicate_layout(self, layout_id: str) -> Layout | None:
        source = self.layout(layout_id)
        if source is None:
            return None
        clone = source.clone(unique_name(f"{source.name} copy", {l.name for l in self.layouts}))
        self.layouts.append(clone)
        self.active_layout_id = clone.id
        self.touch()
        return clone

    def touch(self) -> None:
        self.modified_at = datetime.now(timezone.utc).isoformat()

    def to_dict(self) -> dict:
        self.touch()
        return {
            "id": self.id,
            "name": self.name,
            "active_layout_id": self.active_layout_id,
            "created_at": self.created_at,
            "modified_at": self.modified_at,
            "metadata": copy.deepcopy(self.metadata),
            "layouts": [layout.to_dict() for layout in self.layouts],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Project":
        project = cls(
            id=str(data.get("id") or new_id("prj_")),
            name=str(data.get("name", "Untitled")),
            active_layout_id=str(data.get("active_layout_id", "")),
            created_at=str(data.get("created_at", datetime.now(timezone.utc).isoformat())),
            modified_at=str(data.get("modified_at", datetime.now(timezone.utc).isoformat())),
            metadata=copy.deepcopy(data.get("metadata") or {}),
        )
        project.layouts = [Layout.from_dict(item) for item in data.get("layouts", [])]
        if not project.layouts:
            project.layouts = [Layout(name="Layout 1")]
        if not any(l.id == project.active_layout_id for l in project.layouts):
            project.active_layout_id = project.layouts[0].id
        return project

    def validate(self) -> list[str]:
        errors: list[str] = []
        if not self.layouts:
            errors.append("Project has no layouts")
        layout_ids = {l.id for l in self.layouts}
        if len(layout_ids) != len(self.layouts):
            errors.append("Duplicate layout ids")
        if self.active_layout_id not in layout_ids:
            errors.append("Active layout is missing")
        for layout in self.layouts:
            errors.extend(f"{layout.name}: {e}" for e in layout.validate())
        return errors


def project_from_dict(data: dict) -> Project:
    return Project.from_dict(data)


# The canvas and services use "Document" as the layout-level editing unit.
Document = Layout

