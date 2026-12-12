"""Highlight-group rules: cell boundaries, toggling and hover resolution."""

from __future__ import annotations

import pytest

from meshsketch_studio.core.document import Document, HighlightGroup, Ref
from meshsketch_studio.core.highlight import (
    describe,
    effective_refs,
    owns,
    resolve_target,
    sorted_refs,
    toggle,
)
from meshsketch_studio.core.mathutil import Vec2
from meshsketch_studio.core.mesh import Mesh


@pytest.fixture()
def layout() -> Document:
    doc = Document()
    doc.add_mesh(Mesh(nx=4, ny=3, dx=10.0, dy=10.0))
    return doc


def _group(layout, refs=()):
    group = HighlightGroup(name="g", refs=list(refs))
    layout.highlights.append(group)
    return group


def test_cell_serial_counts_row_by_row_from_lower_left(layout) -> None:
    mesh = layout.meshes[0]
    assert mesh.cell_serial(0, 0) == 1
    assert mesh.cell_serial(3, 0) == 4
    assert mesh.cell_serial(0, 1) == 5
    assert mesh.cell_serial(2, 1) == 7


def test_highlighting_a_cell_implies_its_edges_and_nodes(layout) -> None:
    mesh = layout.meshes[0]
    group = _group(layout, [Ref.cell(mesh.id, 1, 1)])
    effective = set(effective_refs(layout, group))
    assert Ref.cell(mesh.id, 1, 1) in effective
    for ref in (Ref.node(mesh.id, 1, 1), Ref.node(mesh.id, 2, 2),
                Ref("hedge", mesh_id=mesh.id, i=1, j=1),
                Ref("vedge", mesh_id=mesh.id, i=2, j=1)):
        assert ref in effective


def test_implied_edge_cannot_be_toggled_on_its_own(layout) -> None:
    mesh = layout.meshes[0]
    edge = Ref("hedge", mesh_id=mesh.id, i=1, j=1)
    group = _group(layout, [Ref.cell(mesh.id, 1, 1)])
    assert owns(layout, group, edge) is True
    assert toggle(layout, group, edge) == "locked"
    assert group.refs == [Ref.cell(mesh.id, 1, 1)]


def test_removing_the_cell_removes_its_edges_and_nodes(layout) -> None:
    mesh = layout.meshes[0]
    group = _group(layout, [Ref.cell(mesh.id, 1, 1)])
    assert toggle(layout, group, Ref.cell(mesh.id, 1, 1)) == "removed"
    assert effective_refs(layout, group) == []


def test_toggle_adds_and_removes_a_free_edge(layout) -> None:
    mesh = layout.meshes[0]
    edge = Ref("vedge", mesh_id=mesh.id, i=0, j=0)
    group = _group(layout)
    assert toggle(layout, group, edge) == "added"
    assert toggle(layout, group, edge) == "removed"
    assert group.refs == []


def test_resolve_target_prefers_node_then_edge_then_cell(layout) -> None:
    mesh = layout.meshes[0]
    assert resolve_target(layout, Vec2(10.0, 10.0), 1.0).kind == "node"
    assert resolve_target(layout, Vec2(15.0, 10.0), 1.0).kind == "hedge"
    assert resolve_target(layout, Vec2(15.0, 15.0), 1.0).kind == "cell"


def test_resolve_target_works_on_a_rotated_mesh() -> None:
    doc = Document()
    mesh = Mesh(nx=2, ny=2, dx=10.0, dy=10.0)
    mesh.rotation = 90.0
    doc.add_mesh(mesh)
    # Local (10, 10) is node (1, 1); rotate it into world coordinates.
    world = mesh.local_to_world(Vec2(10.0, 10.0))
    found = resolve_target(doc, world, 0.5)
    assert found is not None and found.kind == "node"
    assert (found.i, found.j) == (1, 1)


def test_describe_shows_serial_and_indices(layout) -> None:
    mesh = layout.meshes[0]
    assert describe(layout, Ref.cell(mesh.id, 2, 1)) == "#7 (2, 1)"
    assert describe(layout, Ref.node(mesh.id, 0, 0)) == "#1 (0, 0)"


def test_sorted_refs_is_stable(layout) -> None:
    mesh = layout.meshes[0]
    refs = [Ref.cell(mesh.id, 2, 1), Ref.cell(mesh.id, 0, 0), Ref.cell(mesh.id, 1, 0)]
    assert [(r.i, r.j) for r in sorted_refs(refs)] == [(0, 0), (1, 0), (2, 1)]
