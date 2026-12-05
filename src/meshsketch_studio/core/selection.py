"""Selection state and filters (pure Python)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

from .document import Layout, Ref

FILTER_KEYS = (
    "grid.node",
    "grid.edge",
    "grid.cell",
    "grid.mesh",
    "geo.point",
    "geo.edge",
    "geo.object",
)

FILTER_LABEL_KEYS = {
    "grid.node": "filter.grid_node",
    "grid.edge": "filter.grid_edge",
    "grid.cell": "filter.grid_cell",
    "grid.mesh": "filter.grid_mesh",
    "geo.point": "filter.geo_point",
    "geo.edge": "filter.geo_edge",
    "geo.object": "filter.geo_object",
}


def default_filters() -> dict[str, bool]:
    return {
        "grid.node": True,
        "grid.edge": True,
        "grid.cell": True,
        "grid.mesh": False,
        "geo.point": True,
        "geo.edge": True,
        "geo.object": True,
    }


@dataclass
class SelectionModel:
    refs: list[Ref] = field(default_factory=list)
    filters: dict[str, bool] = field(default_factory=default_filters)
    max_objects: int = 20000
    truncated: bool = False

    def enabled_filters(self) -> set[str]:
        return {key for key, value in self.filters.items() if value}

    def set_filters(self, filters: dict[str, bool]) -> None:
        for key in FILTER_KEYS:
            if key in filters:
                self.filters[key] = bool(filters[key])

    def clear(self) -> None:
        self.refs.clear()
        self.truncated = False

    def set_refs(self, refs: Iterable[Ref]) -> None:
        unique: list[Ref] = []
        seen: set[Ref] = set()
        for ref in refs:
            if ref in seen:
                continue
            seen.add(ref)
            unique.append(ref)
        if len(unique) > self.max_objects:
            unique = unique[: self.max_objects]
            self.truncated = True
        else:
            self.truncated = False
        self.refs = unique

    def replace(self, ref: Ref) -> None:
        self.set_refs([ref])

    def add(self, ref: Ref) -> None:
        if ref in self.refs:
            return
        if len(self.refs) >= self.max_objects:
            self.truncated = True
            return
        self.refs.append(ref)

    def remove(self, ref: Ref) -> None:
        if ref in self.refs:
            self.refs.remove(ref)

    def toggle(self, ref: Ref) -> None:
        if ref in self.refs:
            self.remove(ref)
        else:
            self.add(ref)

    def extend(self, refs: Iterable[Ref]) -> None:
        self.set_refs([*self.refs, *refs])

    def contains(self, ref: Ref) -> bool:
        return ref in self.refs

    @property
    def primary(self) -> Ref | None:
        return self.refs[-1] if self.refs else None

    @property
    def count(self) -> int:
        return len(self.refs)

    def counts_by_kind(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for ref in self.refs:
            counts[ref.kind] = counts.get(ref.kind, 0) + 1
        return counts

    def mesh_refs(self) -> list[Ref]:
        return [r for r in self.refs if r.is_mesh_element]

    def shape_refs(self) -> list[Ref]:
        return [r for r in self.refs if r.kind == "shape"]

    def annotation_refs(self) -> list[Ref]:
        return [r for r in self.refs if r.kind == "annotation"]

    def resolve_layout(self, layout: Layout) -> None:
        """Drop references that no longer exist after undo / deletion."""
        valid: list[Ref] = []
        for ref in self.refs:
            if ref.kind == "shape":
                if layout.shape(ref.shape_id):
                    valid.append(ref)
            elif ref.kind == "annotation":
                if layout.annotation(ref.annotation_id):
                    valid.append(ref)
            else:
                mesh = layout.mesh(ref.mesh_id)
                if mesh is None:
                    continue
                if ref.kind == "node":
                    if 0 <= ref.i <= mesh.nx and 0 <= ref.j <= mesh.ny:
                        valid.append(ref)
                elif ref.kind == "hedge":
                    if 0 <= ref.i < mesh.nx and 0 <= ref.j <= mesh.ny:
                        valid.append(ref)
                elif ref.kind == "vedge":
                    if 0 <= ref.i <= mesh.nx and 0 <= ref.j < mesh.ny:
                        valid.append(ref)
                elif ref.kind == "cell":
                    if 0 <= ref.i < mesh.nx and 0 <= ref.j < mesh.ny:
                        valid.append(ref)
                else:
                    valid.append(ref)
        self.refs = valid

    def to_dict(self) -> dict:
        return {
            "filters": dict(self.filters),
            "refs": [r.to_dict() for r in self.refs],
        }

    def restore(self, data: dict) -> None:
        self.set_filters(data.get("filters", {}))
        from .document import refs_from_dict

        self.set_refs(refs_from_dict(data.get("refs", [])))
