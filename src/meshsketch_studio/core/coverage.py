"""Which grid cells touch a shape.

The rule is "any contact counts": a cell is selected when the shape's outline
passes through it, along it, or when the cell lies inside the shape.  Both the
shape and the mesh may be rotated, so everything is compared in the mesh's
own local coordinates.

The computation is a scanline: the outline is rasterised cell by cell and the
interior is filled row by row, which is linear in the number of crossed cells
rather than quadratic in the grid size.
"""

from __future__ import annotations

import math

from .document import Layout, Ref
from .entities import Shape
from .mathutil import Vec2
from .mesh import Mesh

CLOSED_TYPES = ("rect", "square", "circle", "ellipse", "triangle", "polygon")


def _local_outline(mesh: Mesh, shape: Shape) -> list[Vec2]:
    return [mesh.world_to_local(point) for point in shape.outline_world()]


def _mark_outline(mesh: Mesh, outline: list[Vec2], cells: set[tuple[int, int]]) -> None:
    """Mark every cell the outline passes through or touches."""
    step = min(mesh.dx, mesh.dy) / 3.0
    count = len(outline)
    for index in range(count):
        a = outline[index]
        b = outline[(index + 1) % count]
        length = (b - a).length
        samples = max(1, int(math.ceil(length / step)))
        for n in range(samples + 1):
            t = n / samples
            x = a.x + (b.x - a.x) * t
            y = a.y + (b.y - a.y) * t
            cell = _cell_at(mesh, x, y)
            if cell is not None:
                cells.add(cell)


def _cell_at(mesh: Mesh, x: float, y: float) -> tuple[int, int] | None:
    if x < 0 or y < 0 or x > mesh.width or y > mesh.height:
        return None
    i = min(int(x // mesh.dx), mesh.nx - 1)
    j = min(int(y // mesh.dy), mesh.ny - 1)
    if i < 0 or j < 0:
        return None
    return (i, j)


def _mark_interior(mesh: Mesh, outline: list[Vec2], cells: set[tuple[int, int]]) -> None:
    """Fill the cells whose middle row crosses the shape's interior."""
    if len(outline) < 3:
        return
    ys = [p.y for p in outline]
    j0 = max(0, int(min(ys) // mesh.dy))
    j1 = min(mesh.ny - 1, int(max(ys) // mesh.dy))
    count = len(outline)
    for j in range(j0, j1 + 1):
        y = (j + 0.5) * mesh.dy
        crossings: list[float] = []
        for index in range(count):
            a = outline[index]
            b = outline[(index + 1) % count]
            if (a.y <= y < b.y) or (b.y <= y < a.y):
                t = (y - a.y) / (b.y - a.y)
                crossings.append(a.x + (b.x - a.x) * t)
        crossings.sort()
        for k in range(0, len(crossings) - 1, 2):
            x0 = crossings[k]
            x1 = crossings[k + 1]
            i0 = max(0, int(math.floor(x0 / mesh.dx)))
            i1 = min(mesh.nx - 1, int(math.ceil(x1 / mesh.dx)) - 1)
            for i in range(i0, i1 + 1):
                cells.add((i, j))


def cells_touching(mesh: Mesh, shape: Shape) -> list[Ref]:
    """Every cell of *mesh* that touches *shape*, in row-major order."""
    if shape.type not in CLOSED_TYPES:
        return []
    outline = _local_outline(mesh, shape)
    if len(outline) < 2:
        return []
    cells: set[tuple[int, int]] = set()
    _mark_outline(mesh, outline, cells)
    _mark_interior(mesh, outline, cells)
    return [Ref.cell(mesh.id, i, j) for (i, j) in sorted(cells, key=lambda c: (c[1], c[0]))]


def shape_signature(layout: Layout, shape: Shape) -> str:
    """A cheap fingerprint of everything that changes the overlap result."""
    parts: list[str] = [
        repr(shape.pos.x), repr(shape.pos.y), repr(shape.rotation),
        repr(shape.type), repr(sorted(shape.params.items(), key=lambda kv: kv[0])),
    ]
    for mesh in layout.meshes:
        parts.extend([
            mesh.id, repr(mesh.origin.x), repr(mesh.origin.y), repr(mesh.rotation),
            str(mesh.nx), str(mesh.ny), repr(mesh.dx), repr(mesh.dy),
        ])
    return "|".join(parts)


def coverage_refs(layout: Layout, shape: Shape) -> list[Ref]:
    """Cells of every mesh that touch *shape*."""
    refs: list[Ref] = []
    for mesh in layout.meshes:
        if mesh.visible:
            refs.extend(cells_touching(mesh, shape))
    return refs
