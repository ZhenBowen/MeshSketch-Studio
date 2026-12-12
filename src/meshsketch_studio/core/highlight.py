"""Highlight-group rules.

A group stores the references the user actually clicked.  Highlighting a cell
also highlights its four edges and four nodes, but those are *derived* rather
than stored, so they cannot be toggled on their own and they disappear
together with the cell.

Everything here is pure Python so it can be unit tested without a display.
"""

from __future__ import annotations

from .document import HighlightGroup, Layout, Ref
from .mathutil import Vec2
from .mesh import Mesh

MESH_ELEMENT_KINDS = ("node", "hedge", "vedge", "cell")


def _cell_boundary(mesh: Mesh, i: int, j: int) -> list[Ref]:
    """The four edges and four nodes around cell (i, j)."""
    refs: list[Ref] = []
    for di, dj in ((0, 0), (1, 0), (1, 1), (0, 1)):
        refs.append(Ref.node(mesh.id, i + di, j + dj))
    for (kind, ei, ej) in (
        ("hedge", i, j), ("hedge", i, j + 1), ("vedge", i, j), ("vedge", i + 1, j),
    ):
        refs.append(Ref(kind, mesh_id=mesh.id, i=ei, j=ej))
    return refs


def boundary_of(layout: Layout, ref: Ref) -> list[Ref]:
    """Edges and nodes implied by one highlighted cell (empty for other kinds)."""
    if ref.kind != "cell":
        return []
    mesh = layout.mesh(ref.mesh_id)
    if mesh is None:
        return []
    return _cell_boundary(mesh, ref.i, ref.j)


def effective_refs(layout: Layout, group: HighlightGroup) -> list[Ref]:
    """Stored references plus everything implied by the highlighted cells."""
    result: list[Ref] = []
    seen: set[Ref] = set()
    for ref in group.refs:
        for item in (ref, *boundary_of(layout, ref)):
            if item not in seen:
                seen.add(item)
                result.append(item)
    return result


def owns(layout: Layout, group: HighlightGroup, ref: Ref) -> bool:
    """True when *ref* is highlighted by this group, directly or through a cell."""
    if ref in group.refs:
        return True
    if ref.kind not in ("node", "hedge", "vedge"):
        return False
    return any(ref in boundary_of(layout, cell) for cell in group.refs if cell.kind == "cell")


def toggle(layout: Layout, group: HighlightGroup, ref: Ref) -> str:
    """Add or remove *ref* from the group.

    Returns ``"added"``, ``"removed"`` or ``"locked"``.  A node or edge that
    is already highlighted through a cell cannot be toggled on its own.
    """
    if ref in group.refs:
        group.refs = [item for item in group.refs if item != ref]
        return "removed"
    if owns(layout, group, ref):
        return "locked"
    group.refs.append(ref)
    return "added"


def resolve_target(layout: Layout, point: Vec2, tolerance: float,
                   mesh_id: str | None = None) -> Ref | None:
    """Pick the element under *point*: node first, then edge, then cell.

    The mesh is inspected in its own local coordinates, so a rotated mesh
    behaves exactly like an axis-aligned one.
    """
    best: tuple[float, Ref] | None = None
    for mesh in layout.meshes:
        if mesh_id is not None and mesh.id != mesh_id:
            continue
        if not mesh.visible:
            continue
        local = mesh.world_to_local(point)
        if not mesh.contains_local(local) and not _near_mesh(mesh, local, tolerance):
            continue

        i = int(round(local.x / mesh.dx))
        j = int(round(local.y / mesh.dy))
        if 0 <= i <= mesh.nx and 0 <= j <= mesh.ny:
            distance = (local - Vec2(i * mesh.dx, j * mesh.dy)).length
            if distance <= tolerance and (best is None or distance < best[0]):
                best = (distance, Ref.node(mesh.id, i, j))

        edge = _closest_edge(mesh, local, tolerance)
        if edge is not None and (best is None or edge[0] < best[0]):
            best = (edge[0], edge[1])

    if best is not None:
        return best[1]

    for mesh in layout.meshes:
        if mesh_id is not None and mesh.id != mesh_id:
            continue
        if not mesh.visible:
            continue
        local = mesh.world_to_local(point)
        if not mesh.contains_local(local):
            continue
        i = min(max(int(local.x // mesh.dx), 0), mesh.nx - 1)
        j = min(max(int(local.y // mesh.dy), 0), mesh.ny - 1)
        return Ref.cell(mesh.id, i, j)
    return None


def _near_mesh(mesh: Mesh, local: Vec2, tolerance: float) -> bool:
    return (-tolerance <= local.x <= mesh.width + tolerance
            and -tolerance <= local.y <= mesh.height + tolerance)


def _closest_edge(mesh: Mesh, local: Vec2, tolerance: float) -> tuple[float, Ref] | None:
    best: tuple[float, Ref] | None = None
    j = int(round(local.y / mesh.dy))
    i = int(local.x // mesh.dx)
    if 0 <= i < mesh.nx and 0 <= j <= mesh.ny:
        distance = abs(local.y - j * mesh.dy)
        if distance <= tolerance:
            best = (distance, Ref("hedge", mesh_id=mesh.id, i=i, j=j))
    i2 = int(round(local.x / mesh.dx))
    j2 = int(local.y // mesh.dy)
    if 0 <= i2 <= mesh.nx and 0 <= j2 < mesh.ny:
        distance = abs(local.x - i2 * mesh.dx)
        if distance <= tolerance and (best is None or distance < best[0]):
            best = (distance, Ref("vedge", mesh_id=mesh.id, i=i2, j=j2))
    return best


def describe(layout: Layout, ref: Ref) -> str:
    """Human-readable id of one element, e.g. ``#129 (8, 6)``."""
    mesh = layout.mesh(ref.mesh_id)
    if mesh is None:
        return "?"
    if ref.kind == "cell":
        return f"#{mesh.cell_serial(ref.i, ref.j)} ({ref.i}, {ref.j})"
    if ref.kind == "node":
        return f"#{mesh.node_serial(ref.i, ref.j)} ({ref.i}, {ref.j})"
    if ref.kind == "hedge":
        return f"#{mesh.edge_serial('H', ref.i, ref.j)} H({ref.i}, {ref.j})"
    if ref.kind == "vedge":
        return f"#{mesh.edge_serial('V', ref.i, ref.j)} V({ref.i}, {ref.j})"
    return f"{ref.kind}:{ref.mesh_id}"


def sorted_refs(refs: list[Ref]) -> list[Ref]:
    """Stable display order: by mesh, then kind, then row, then column."""
    order = {"cell": 0, "hedge": 1, "vedge": 2, "node": 3}
    return sorted(refs, key=lambda r: (r.mesh_id, order.get(r.kind, 9), r.j, r.i))
