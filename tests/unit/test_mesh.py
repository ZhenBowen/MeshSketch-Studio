from __future__ import annotations

import pytest

from meshsketch_studio.core.mathutil import Vec2
from meshsketch_studio.core.mesh import Mesh, solve_grid


def test_counts_a09_square_20x15() -> None:
    mesh = Mesh(nx=20, ny=15, dx=20.0, dy=20.0)
    assert (mesh.cell_count, mesh.node_count, mesh.edge_count) == (300, 336, 635)
    assert mesh.width == pytest.approx(400)
    assert mesh.height == pytest.approx(300)
    assert mesh.topology_revision == 0


def test_counts_after_count_change() -> None:
    mesh = Mesh(nx=20, ny=15, dx=20.0, dy=20.0)
    mesh.set_counts(30, 10)
    assert (mesh.cell_count, mesh.node_count, mesh.edge_count) == (300, 341, 640)
    assert mesh.width == pytest.approx(600)
    assert mesh.height == pytest.approx(200)


def test_square_mode_dy_tracks_dx() -> None:
    mesh = Mesh(nx=5, ny=5, dx=10.0, dy=10.0)
    mesh.set_dx(25.0)
    assert mesh.dy == pytest.approx(25.0)
    mesh.set_dy(30.0)
    assert mesh.dx == pytest.approx(30.0)


def test_rect_mode_independent_axes_a10() -> None:
    mesh = Mesh(nx=10, ny=5, dx=30.0, dy=12.0, mode="rect")
    assert mesh.width == pytest.approx(300)
    assert mesh.height == pytest.approx(60)
    assert mesh.cell_count == 50
    assert mesh.dx / mesh.dy == pytest.approx(2.5)


def test_solve_grid_plate() -> None:
    sol = solve_grid(600, 400, 20, mode="square")
    assert (sol.nx, sol.ny) == (30, 20)
    assert sol.dx == pytest.approx(20)
    assert sol.dy == pytest.approx(20)
    assert not sol.conflict


def test_solve_grid_conflict_marks_not_silent() -> None:
    sol = solve_grid(300, 200, 18, mode="square")
    assert sol.conflict
    assert sol.message


def test_shared_edges_and_node_positions() -> None:
    mesh = Mesh(nx=2, ny=2, dx=10.0, dy=10.0)
    assert mesh.node_world(0, 0).as_tuple() == (0.0, 0.0)
    assert mesh.node_world(2, 2).as_tuple() == (20.0, 20.0)
    assert mesh.edge_world("H", 0, 0)[0].as_tuple() == (0.0, 0.0)
    # Every interior node is shared by four cells but exists once.
    assert mesh.node_count == 9
    assert len(mesh.cell_world(1, 1)) == 4


def test_hit_test_node_prefers_node() -> None:
    mesh = Mesh(nx=3, ny=3, dx=10.0, dy=10.0)
    hit = mesh.hit_test_local(Vec2(10.5, 10.5), 2.0, True, False, False)
    assert hit is not None
    assert hit[0] == "node"
    assert (hit[1], hit[2]) == (1, 1)


def test_serialization_roundtrip() -> None:
    mesh = Mesh(nx=4, ny=3, dx=8.0, dy=8.0, name="Plate")
    data = mesh.to_dict()
    copy = Mesh.from_dict(data)
    assert copy.to_dict() == data
    assert copy.name == "Plate"


def test_triangulation_splits_each_cell_into_two():
    mesh = Mesh(nx=2, ny=2, dx=10, dy=10)
    triangles = mesh.triangles()
    assert len(triangles) == 8
    xs = [p.x for tri in triangles for p in tri]
    ys = [p.y for tri in triangles for p in tri]
    assert min(xs) == 0 and max(xs) == 20
    assert min(ys) == 0 and max(ys) == 20
    first = {tuple(p.as_tuple()) for p in triangles[0]}
    assert (10.0, 0.0) in first
    assert (0.0, 10.0) in first
    mesh.show_triangulation = True
    restored = Mesh.from_dict(mesh.to_dict())
    assert restored.show_triangulation is True


def test_local_refinement_marks_nonconformal_cells():
    mesh = Mesh(nx=3, ny=2, dx=10, dy=10)
    base = mesh.effective_cell_count
    mesh.refine([(1, 0)], factor=2)
    assert mesh.effective_cell_count == base + 3
    subcells = list(mesh.refined_subcells())
    assert len(subcells) == 4
    assert mesh.refinement_factor(1, 0) == 2
    assert mesh.refinement_factor(0, 0) == 1
    mesh.reset_refinement()
    assert mesh.effective_cell_count == base


def test_large_mesh_counts_are_fast():
    import time

    started = time.perf_counter()
    mesh = Mesh(nx=1000, ny=1000, dx=1.0, dy=1.0)
    elapsed = time.perf_counter() - started
    assert mesh.cell_count == 1_000_000
    assert mesh.node_count == 1_002_001
    assert mesh.edge_count == 2_002_000
    assert elapsed < 1.0


def test_rotated_mesh_hit_test_is_fast_and_local() -> None:
    import time

    mesh = Mesh(nx=100, ny=100, dx=10, dy=10)
    mesh.set_rotation(30)
    start = time.perf_counter()
    hits = 0
    for index in range(1000):
        x = (index % 100) * 10 + 5
        y = (index // 100) * 10 + 5
        hit = mesh.hit_test_local(Vec2(x, y), 3.0, True, True, True)
        if hit is not None:
            hits += 1
    elapsed = time.perf_counter() - start
    assert hits == 1000
    assert elapsed < 2.0, f"rotated hit testing took {elapsed:.3f}s"
