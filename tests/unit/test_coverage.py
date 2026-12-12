"""Cells touched by a shape ("any contact counts")."""

from __future__ import annotations

import pytest

from meshsketch_studio.core.coverage import cells_touching, coverage_refs
from meshsketch_studio.core.document import Document, Ref
from meshsketch_studio.core.entities import Shape
from meshsketch_studio.core.mathutil import Vec2
from meshsketch_studio.core.mesh import Mesh


def _mesh(nx=10, ny=10, dx=10.0):
    doc = Document()
    mesh = Mesh(nx=nx, ny=ny, dx=dx, dy=dx)
    doc.add_mesh(mesh)
    return doc, mesh


def _keys(refs):
    return sorted((r.i, r.j) for r in refs)


def test_rectangle_touching_a_grid_line_also_selects_the_neighbour() -> None:
    """The rectangle spans exactly cells (0..2, 0), but its outline runs along
    the grid lines x=30 and y=10, so "any contact" pulls in column 3 and row 1."""
    doc, mesh = _mesh()
    shape = Shape.from_world_rect(Vec2(0, 0), Vec2(30, 10), "rect")
    doc.add_shape(shape)
    keys = set(_keys(cells_touching(mesh, shape)))
    assert {(0, 0), (1, 0), (2, 0)} <= keys
    assert (3, 0) in keys        # right edge runs along x = 30
    assert (0, 1) in keys        # top edge runs along y = 10
    assert (4, 0) not in keys    # beyond the outline
    assert (0, 2) not in keys


def test_rectangle_strictly_inside_one_cell_touches_only_that_cell() -> None:
    doc, mesh = _mesh()
    shape = Shape.from_world_rect(Vec2(2, 2), Vec2(8, 8), "rect")
    doc.add_shape(shape)
    assert _keys(cells_touching(mesh, shape)) == [(0, 0)]


def test_touching_only_at_a_corner_counts() -> None:
    doc, mesh = _mesh()
    # Touches cell (1,1) only at the corner point (10, 10).
    shape = Shape.from_world_rect(Vec2(10, 10), Vec2(20, 20), "rect")
    doc.add_shape(shape)
    keys = _keys(cells_touching(mesh, shape))
    assert (1, 1) in keys
    # And the four cells around the corner are not touched by the interior.
    assert (0, 0) not in keys


def test_shape_larger_than_the_mesh_covers_every_cell() -> None:
    doc, mesh = _mesh(nx=4, ny=3)
    shape = Shape.from_world_rect(Vec2(-50, -50), Vec2(200, 200), "rect")
    doc.add_shape(shape)
    assert len(cells_touching(mesh, shape)) == 12


def test_shape_outside_the_mesh_touches_nothing() -> None:
    doc, mesh = _mesh()
    shape = Shape.from_world_rect(Vec2(200, 200), Vec2(300, 300), "rect")
    doc.add_shape(shape)
    assert cells_touching(mesh, shape) == []


def test_rotated_rectangle_uses_its_real_shape() -> None:
    doc, mesh = _mesh()
    shape = Shape.from_world_rect(Vec2(20, 20), Vec2(60, 30), "rect")
    shape.rotation = 45.0
    doc.add_shape(shape)
    axis_aligned = _keys(cells_touching(mesh, shape))
    shape.rotation = 0.0
    unrotated = _keys(cells_touching(mesh, shape))
    assert axis_aligned != unrotated


def test_rotated_mesh_is_handled_in_local_coordinates() -> None:
    """A small square centred on the middle of local cell (1, 0) must select
    exactly that cell, even though the mesh is rotated 90 degrees."""
    doc = Document()
    mesh = Mesh(nx=10, ny=10, dx=10.0, dy=10.0)
    mesh.rotation = 90.0
    doc.add_mesh(mesh)
    centre = mesh.local_to_world(Vec2(15.0, 5.0))
    shape = Shape.from_world_rect(centre - Vec2(2, 2), centre + Vec2(2, 2), "rect")
    doc.add_shape(shape)
    assert _keys(cells_touching(mesh, shape)) == [(1, 0)]


def test_circle_is_supported() -> None:
    doc, mesh = _mesh()
    shape = Shape.from_center_radius(Vec2(50, 50), 25.0)
    doc.add_shape(shape)
    keys = _keys(cells_touching(mesh, shape))
    assert keys
    assert (4, 4) in keys        # centre cell
    assert (0, 0) not in keys    # far corner


def test_open_shapes_are_not_covered() -> None:
    doc, mesh = _mesh()
    shape = Shape.from_world_points([Vec2(0, 0), Vec2(100, 100)], "line")
    doc.add_shape(shape)
    assert cells_touching(mesh, shape) == []


def test_coverage_refs_spans_every_visible_mesh() -> None:
    doc = Document()
    first = Mesh(nx=4, ny=4, dx=10.0, dy=10.0)
    second = Mesh(nx=4, ny=4, dx=10.0, dy=10.0)
    second.origin = Vec2(20, 0)
    doc.add_mesh(first)
    doc.add_mesh(second)
    shape = Shape.from_world_rect(Vec2(0, 0), Vec2(40, 10), "rect")
    doc.add_shape(shape)
    refs = coverage_refs(doc, shape)
    assert {r.mesh_id for r in refs} == {first.id, second.id}
