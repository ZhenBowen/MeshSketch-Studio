"""Structured grid mesh model.

Topology counts follow the specification strictly::

    width  = nx * dx          cells  = nx * ny
    height = ny * dy          nodes  = (nx + 1) * (ny + 1)
    horizontal edges = nx * (ny + 1)
    vertical edges   = (nx + 1) * ny

Square-cell mode enforces ``dx == dy`` as a hard invariant.  Mesh geometry is
expressed in local coordinates with the lower-left plate corner at (0, 0) and
mapped to world space through ``origin`` + rotation.
"""

from __future__ import annotations

import copy
import math
from dataclasses import dataclass, field
from typing import Iterator

from .ids import new_id
from .mathutil import EPS, Vec2, rotate
from .style import MeshStyle


@dataclass
class GridSolution:
    nx: int
    ny: int
    dx: float
    dy: float
    plate_w: float
    plate_h: float
    conflict: bool = False
    message: str = ""


def solve_grid(
    plate_w: float,
    plate_h: float,
    target: float,
    mode: str = "square",
) -> GridSolution:
    """Solve a grid for a fixed plate size and a target cell size."""
    plate_w = max(target, float(plate_w))
    plate_h = max(target, float(plate_h))
    target = max(1e-6, float(target))
    nx = max(1, int(round(plate_w / target)))
    ny = max(1, int(round(plate_h / target)))
    dx = plate_w / nx
    dy = plate_h / ny
    conflict = False
    message = ""
    if mode == "square":
        if abs(dx - dy) > max(1e-6, target * 1e-4):
            conflict = True
            message = (
                f"Square cells cannot be kept: dx={dx:.4f}, dy={dy:.4f}. "
                "Adjust the plate or the target cell size."
            )
            # Fit the X direction and report the resulting plate height.
            dy = dx
            plate_h = ny * dy
    return GridSolution(nx, ny, dx, dy, plate_w, plate_h, conflict, message)


@dataclass
class Mesh:
    id: str = field(default_factory=lambda: new_id("me_"))
    name: str = "Mesh"
    nx: int = 10
    ny: int = 8
    dx: float = 20.0
    dy: float = 20.0
    mode: str = "square"  # square | rect
    origin: Vec2 = field(default_factory=Vec2)
    rotation: float = 0.0
    style: MeshStyle = field(default_factory=MeshStyle)
    layer_id: str = ""
    visible: bool = True
    locked: bool = False
    refinement: dict[str, int] = field(default_factory=dict)
    topology_revision: int = 0
    group_id: str | None = None
    show_triangulation: bool = False

    def __post_init__(self) -> None:
        if not self.id:
            self.id = new_id("me_")
        self.nx = max(1, int(self.nx))
        self.ny = max(1, int(self.ny))
        self.dx = max(EPS, float(self.dx))
        self.dy = max(EPS, float(self.dy))
        if self.mode not in ("square", "rect"):
            self.mode = "square"
        if self.mode == "square":
            self.dy = self.dx
        self.origin = Vec2(float(self.origin.x), float(self.origin.y))
        self.rotation = float(self.rotation) % 360.0
        self.refinement = {
            str(k): max(1, int(v))
            for k, v in (self.refinement or {}).items()
            if int(v) > 1
        }

    # -- topology -----------------------------------------------------
    @property
    def width(self) -> float:
        return self.nx * self.dx

    @property
    def height(self) -> float:
        return self.ny * self.dy

    @property
    def cell_count(self) -> int:
        return self.nx * self.ny

    @property
    def node_count(self) -> int:
        return (self.nx + 1) * (self.ny + 1)

    @property
    def hedge_count(self) -> int:
        return self.nx * (self.ny + 1)

    @property
    def vedge_count(self) -> int:
        return (self.ny * (self.nx + 1))

    @property
    def edge_count(self) -> int:
        return self.hedge_count + self.vedge_count

    def counts(self) -> dict[str, int]:
        return {
            "nx": self.nx,
            "ny": self.ny,
            "cells": self.cell_count,
            "nodes": self.node_count,
            "hedges": self.hedge_count,
            "vedges": self.vedge_count,
            "edges": self.edge_count,
        }

    @property
    def has_refinement(self) -> bool:
        return bool(self.refinement)

    @property
    def effective_cell_count(self) -> int:
        if not self.refinement:
            return self.cell_count
        total = 0
        for j in range(self.ny):
            for i in range(self.nx):
                f = self.refinement.get(f"{i},{j}", 1)
                total += f * f
        return total

    # -- coordinate mapping ------------------------------------------
    def local_to_world(self, point: Vec2) -> Vec2:
        return self.origin + rotate(point, self.rotation)

    def world_to_local(self, point: Vec2) -> Vec2:
        return rotate(point - self.origin, -self.rotation)

    def node_local(self, i: int, j: int) -> Vec2:
        return Vec2(i * self.dx, j * self.dy)

    def node_world(self, i: int, j: int) -> Vec2:
        return self.local_to_world(self.node_local(i, j))

    def cell_local(self, i: int, j: int) -> list[Vec2]:
        x0, y0 = i * self.dx, j * self.dy
        return [
            Vec2(x0, y0),
            Vec2(x0 + self.dx, y0),
            Vec2(x0 + self.dx, y0 + self.dy),
            Vec2(x0, y0 + self.dy),
        ]

    def cell_serial(self, i: int, j: int) -> int:
        """1-based running number of a cell, counted row by row from the
        lower-left corner.  Independent of the display ``number_start``."""
        return j * self.nx + i + 1

    def node_serial(self, i: int, j: int) -> int:
        return j * (self.nx + 1) + i + 1

    def edge_serial(self, kind: str, i: int, j: int) -> int:
        if kind == "H":
            return j * self.nx + i + 1
        return self.hedge_count + j * (self.nx + 1) + i + 1

    def cell_world(self, i: int, j: int) -> list[Vec2]:
        return [self.local_to_world(p) for p in self.cell_local(i, j)]

    def cell_center_world(self, i: int, j: int) -> Vec2:
        return self.local_to_world(
            Vec2((i + 0.5) * self.dx, (j + 0.5) * self.dy)
        )

    def hedge_world(self, i: int, j: int) -> tuple[Vec2, Vec2]:
        return (self.node_world(i, j), self.node_world(i + 1, j))

    def vedge_world(self, i: int, j: int) -> tuple[Vec2, Vec2]:
        return (self.node_world(i, j), self.node_world(i, j + 1))

    def edge_world(self, kind: str, i: int, j: int) -> tuple[Vec2, Vec2]:
        if kind == "H":
            return self.hedge_world(i, j)
        return self.vedge_world(i, j)

    def node_edges(self, i: int, j: int) -> list[tuple[str, int, int]]:
        edges: list[tuple[str, int, int]] = []
        if i > 0:
            edges.append(("H", i - 1, j))
        if i < self.nx:
            edges.append(("H", i, j))
        if j > 0:
            edges.append(("V", i, j - 1))
        if j < self.ny:
            edges.append(("V", i, j))
        return edges

    def node_cells(self, i: int, j: int) -> list[tuple[int, int]]:
        cells = []
        for ci in (i - 1, i):
            for cj in (j - 1, j):
                if 0 <= ci < self.nx and 0 <= cj < self.ny:
                    cells.append((ci, cj))
        return cells

    def cell_edges(self, i: int, j: int) -> list[tuple[str, int, int]]:
        return [
            ("H", i, j),
            ("H", i, j + 1),
            ("V", i, j),
            ("V", i + 1, j),
        ]

    def edge_nodes(self, kind: str, i: int, j: int) -> tuple[tuple[int, int], tuple[int, int]]:
        if kind == "H":
            return (i, j), (i + 1, j)
        return (i, j), (i, j + 1)

    def edge_length(self, kind: str) -> float:
        return self.dx if kind == "H" else self.dy

    # -- labels -------------------------------------------------------
    def _num(self, value: int) -> int:
        return value + self.style.number_start

    def node_label(self, i: int, j: int) -> str:
        return f"N{self._num(i)},{self._num(j)}"

    def cell_label(self, i: int, j: int) -> str:
        return f"C{self._num(i)},{self._num(j)}"

    def hedge_label(self, i: int, j: int) -> str:
        return f"H{self._num(i)},{self._num(j)}"

    def vedge_label(self, i: int, j: int) -> str:
        return f"V{self._num(i)},{self._num(j)}"

    # -- mutation -----------------------------------------------------
    def touch(self) -> None:
        self.topology_revision += 1

    def set_mode(self, mode: str, keep: str = "dx") -> None:
        if mode not in ("square", "rect"):
            raise ValueError("mode must be 'square' or 'rect'")
        if mode == "square":
            if keep == "dy":
                self.dx = self.dy
            else:
                self.dy = self.dx
        self.mode = mode
        self.touch()

    def set_cell_size(self, size: float) -> None:
        size = max(EPS, float(size))
        self.dx = size
        if self.mode == "square":
            self.dy = size
        else:
            self.dy = size
        self.touch()

    def set_dx(self, value: float) -> None:
        self.dx = max(EPS, float(value))
        if self.mode == "square":
            self.dy = self.dx
        self.touch()

    def set_dy(self, value: float) -> None:
        value = max(EPS, float(value))
        if self.mode == "square":
            self.dx = value
            self.dy = value
        else:
            self.dy = value
        self.touch()

    def set_counts(self, nx: int, ny: int) -> None:
        self.nx = max(1, int(nx))
        self.ny = max(1, int(ny))
        self.refinement = {
            k: v
            for k, v in self.refinement.items()
            if self._refinement_key_valid(k)
        }
        self.touch()

    def set_origin(self, origin: Vec2, preserve: str = "origin") -> None:
        if preserve == "center":
            old_center = self.local_to_world(Vec2(self.width / 2, self.height / 2))
            self.origin = Vec2(float(origin.x), float(origin.y))
            new_center = self.local_to_world(Vec2(self.width / 2, self.height / 2))
            self.origin = self.origin + (old_center - new_center)
        else:
            self.origin = Vec2(float(origin.x), float(origin.y))
        self.touch()

    def set_rotation(self, degrees: float, center: Vec2 | None = None) -> None:
        if center is None:
            self.rotation = float(degrees) % 360.0
        else:
            delta = float(degrees) - self.rotation
            self.origin = center + rotate(self.origin - center, delta)
            self.rotation = float(degrees) % 360.0
        self.touch()

    def move(self, dx: float, dy: float) -> None:
        self.origin = Vec2(self.origin.x + dx, self.origin.y + dy)
        self.touch()

    def transform(self, nx: int, ny: int, dx: float, dy: float, preserve: str = "origin") -> None:
        """Regenerate with new topology, preserving origin or geometric centre."""
        if self.mode == "square":
            dy = dx
        old_center = self.local_to_world(Vec2(self.width / 2, self.height / 2))
        self.nx = max(1, int(nx))
        self.ny = max(1, int(ny))
        self.dx = max(EPS, float(dx))
        self.dy = max(EPS, float(dy if self.mode == "rect" else self.dx))
        if preserve == "center":
            new_center = self.local_to_world(Vec2(self.width / 2, self.height / 2))
            self.origin = self.origin + (old_center - new_center)
        self.refinement = {}
        self.touch()

    # -- refinement ---------------------------------------------------
    @staticmethod
    def cell_key(i: int, j: int) -> str:
        return f"{i},{j}"

    def refinement_factor(self, i: int, j: int) -> int:
        return int(self.refinement.get(self.cell_key(i, j), 1))

    def refine(self, cells: iter[int] | None = None, factor: int = 2) -> None:
        factor = max(1, min(8, int(factor)))
        if cells is None:
            targets = [self.cell_key(i, j) for j in range(self.ny) for i in range(self.nx)]
        else:
            targets = [self.cell_key(i, j) for i, j in cells]
        for key in targets:
            if factor <= 1:
                self.refinement.pop(key, None)
            else:
                self.refinement[key] = factor
        self.touch()

    def reset_refinement(self) -> None:
        self.refinement.clear()
        self.touch()

    def _refinement_key_valid(self, key: str) -> bool:
        try:
            i, j = key.split(",")
            return 0 <= int(i) < self.nx and 0 <= int(j) < self.ny
        except (ValueError, AttributeError):
            return False

    def refined_subcells(self) -> Iterator[tuple[int, int, int, int]]:
        """Yield (parent_i, parent_j, sub_i, sub_j) for refined cells."""
        for j in range(self.ny):
            for i in range(self.nx):
                f = self.refinement_factor(i, j)
                if f <= 1:
                    continue
                for sj in range(f):
                    for si in range(f):
                        yield i, j, si, sj

    def subcell_world(self, i: int, j: int, si: int, sj: int) -> list[Vec2]:
        f = self.refinement_factor(i, j)
        x0 = (i + si / f) * self.dx
        y0 = (j + sj / f) * self.dy
        w, h = self.dx / f, self.dy / f
        return [
            self.local_to_world(Vec2(x0, y0)),
            self.local_to_world(Vec2(x0 + w, y0)),
            self.local_to_world(Vec2(x0 + w, y0 + h)),
            self.local_to_world(Vec2(x0, y0 + h)),
        ]

    def parent_cell_of_sub(self, i: int, j: int) -> tuple[int, int]:
        return i, j

    def effective_topology(self) -> dict[str, int]:
        """Exact unique node/edge counts including refinements."""
        if not self.refinement:
            return {
                "nodes": self.node_count,
                "hedges": self.hedge_count,
                "vedges": self.vedge_count,
                "edges": self.edge_count,
                "cells": self.cell_count,
            }
        nodes: dict[tuple[int, int], None] = {}
        hedges: dict[tuple[int, int], None] = {}
        vedges: dict[tuple[int, int], None] = {}

        def add_seg(a: tuple[float, float], b: tuple[float, float]) -> None:
            if abs(a[1] - b[1]) < 1e-9:
                key = (round(min(a[0], b[0]) * 1e6), round(a[1] * 1e6))
                hedges[key] = None
            else:
                key = (round(a[0] * 1e6), round(min(a[1], b[1]) * 1e6))
                vedges[key] = None

        for i in range(self.nx):
            for j in range(self.ny):
                f = self.refinement_factor(i, j)
                for sj in range(f):
                    for si in range(f):
                        x0 = (i + si / f) * self.dx
                        y0 = (j + sj / f) * self.dy
                        x1, y1 = x0 + self.dx / f, y0 + self.dy / f
                        corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
                        for c in corners:
                            nodes[(round(c[0] * 1e6), round(c[1] * 1e6))] = None
                        for k in range(4):
                            add_seg(corners[k], corners[(k + 1) % 4])
        return {
            "nodes": len(nodes),
            "hedges": len(hedges),
            "vedges": len(vedges),
            "edges": len(hedges) + len(vedges),
            "cells": self.effective_cell_count,
        }

    # -- serialisation ------------------------------------------------
    def clone(self) -> "Mesh":
        data = self.to_dict()
        data["id"] = new_id("me_")
        return Mesh.from_dict(data)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "nx": self.nx,
            "ny": self.ny,
            "dx": self.dx,
            "dy": self.dy,
            "mode": self.mode,
            "origin": [self.origin.x, self.origin.y],
            "rotation": self.rotation,
            "style": self.style.to_dict(),
            "layer_id": self.layer_id,
            "visible": self.visible,
            "locked": self.locked,
            "refinement": copy.deepcopy(self.refinement),
            "topology_revision": self.topology_revision,
            "group_id": self.group_id,
            "show_triangulation": self.show_triangulation,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Mesh":
        origin = data.get("origin", [0.0, 0.0])
        return cls(
            id=str(data.get("id") or new_id("me_")),
            name=str(data.get("name", "Mesh")),
            nx=int(data.get("nx", 10)),
            ny=int(data.get("ny", 8)),
            dx=float(data.get("dx", 20.0)),
            dy=float(data.get("dy", 20.0)),
            mode=str(data.get("mode", "square")),
            origin=Vec2(float(origin[0]), float(origin[1])),
            rotation=float(data.get("rotation", 0.0)),
            style=MeshStyle.from_dict(data.get("style")),
            layer_id=str(data.get("layer_id", "")),
            visible=bool(data.get("visible", True)),
            locked=bool(data.get("locked", False)),
            refinement=copy.deepcopy(data.get("refinement") or {}),
            topology_revision=int(data.get("topology_revision", 0)),
            group_id=data.get("group_id"),
            show_triangulation=bool(data.get("show_triangulation", False)),
        )

    def triangles(self) -> list[tuple[Vec2, Vec2, Vec2]]:
        """Return two alternating triangles per cell, in world coordinates."""
        result: list[tuple[Vec2, Vec2, Vec2]] = []
        for j in range(self.ny):
            for i in range(self.nx):
                p00 = self.node_world(i, j)
                p10 = self.node_world(i + 1, j)
                p01 = self.node_world(i, j + 1)
                p11 = self.node_world(i + 1, j + 1)
                if (i + j) % 2:
                    result.append((p00, p10, p11))
                    result.append((p00, p11, p01))
                else:
                    result.append((p00, p10, p01))
                    result.append((p10, p11, p01))
        return result

    # -- hit testing --------------------------------------------------
    def hit_test_local(
        self, local: Vec2, tolerance: float, node_filter: bool, edge_filter: bool, cell_filter: bool
    ) -> tuple[str, int, int, float] | None:
        """Return (kind, i, j, distance) for the closest matching element."""
        best: tuple[str, int, int, float] | None = None
        tol = max(0.0, tolerance)
        if node_filter:
            i = int(round(local.x / self.dx))
            j = int(round(local.y / self.dy))
            if 0 <= i <= self.nx and 0 <= j <= self.ny:
                d = (local - Vec2(i * self.dx, j * self.dy)).length
                if d <= tol:
                    best = ("node", i, j, d)
        if edge_filter:
            i = int(math.floor(local.x / self.dx))
            j = int(round(local.y / self.dy))
            if 0 <= i < self.nx and 0 <= j <= self.ny:
                y = local.y - j * self.dy
                d = abs(y)
                if d <= tol and 0 <= local.x <= self.width:
                    if best is None or d < best[3]:
                        best = ("hedge", i, j, d)
            i2 = int(round(local.x / self.dx))
            j2 = int(math.floor(local.y / self.dy))
            if 0 <= i2 <= self.nx and 0 <= j2 < self.ny:
                x = local.x - i2 * self.dx
                d = abs(x)
                if d <= tol and 0 <= local.y <= self.height:
                    if best is None or d < best[3]:
                        best = ("vedge", i2, j2, d)
        if cell_filter:
            i = int(math.floor(local.x / self.dx))
            j = int(math.floor(local.y / self.dy))
            if 0 <= i < self.nx and 0 <= j < self.ny:
                return ("cell", i, j, 0.0)
        return best

    def contains_local(self, point: Vec2) -> bool:
        return 0 <= point.x <= self.width and 0 <= point.y <= self.height

    def corners_world(self) -> list[Vec2]:
        return [
            self.local_to_world(Vec2(0, 0)),
            self.local_to_world(Vec2(self.width, 0)),
            self.local_to_world(Vec2(self.width, self.height)),
            self.local_to_world(Vec2(0, self.height)),
        ]

    def bounding_box_world(self) -> tuple[float, float, float, float]:
        from .mathutil import bbox as _bbox

        return _bbox(self.corners_world())
