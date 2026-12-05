"""Alignment, distribution, mirror and scale helpers."""

import pytest

from meshsketch_studio.core.document import Layout, Ref
from meshsketch_studio.core.entities import Shape
from meshsketch_studio.core.mathutil import Vec2
from meshsketch_studio.core.mesh import Mesh
from meshsketch_studio.core.transform_ops import (
    align_objects,
    distribute_objects,
    mirror_objects,
    scale_objects,
)


def _rect(layout, x0, y0, x1, y1):
    shape = Shape.from_world_rect(Vec2(x0, y0), Vec2(x1, y1))
    layout.add_shape(shape)
    return shape


def _refs(*shapes):
    return [Ref.shape(s.id) for s in shapes]


def test_align_left_and_top():
    layout = Layout()
    a = _rect(layout, 0, 0, 10, 10)
    b = _rect(layout, 50, 20, 70, 40)
    c = _rect(layout, 120, -30, 150, -10)
    assert align_objects(layout, _refs(a, b, c), "left") >= 1
    assert a.bounding_box()[0] == pytest.approx(0)
    assert b.bounding_box()[0] == pytest.approx(0)
    assert c.bounding_box()[0] == pytest.approx(0)
    assert align_objects(layout, _refs(a, b, c), "top") >= 1
    assert len({round(s.bounding_box()[3], 6) for s in (a, b, c)}) == 1


def test_distribute_equal_gaps():
    layout = Layout()
    a = _rect(layout, 0, 0, 10, 10)
    b = _rect(layout, 30, 0, 40, 10)
    c = _rect(layout, 120, 0, 130, 10)
    assert distribute_objects(layout, _refs(a, b, c), "horizontal") >= 1
    boxes = sorted((a.bounding_box(), b.bounding_box(), c.bounding_box()))
    assert boxes[0][0] == pytest.approx(0)
    assert boxes[1][0] == pytest.approx(60)
    assert boxes[2][0] == pytest.approx(120)
    gaps = [boxes[1][0] - boxes[0][2], boxes[2][0] - boxes[1][2]]
    assert gaps[0] == pytest.approx(gaps[1])


def test_mirror_swaps_positions_about_selection_centre():
    layout = Layout()
    a = _rect(layout, 10, 10, 30, 20)
    b = _rect(layout, 50, 10, 70, 20)
    assert mirror_objects(layout, _refs(a, b), "x") == 2
    assert a.bounding_box() == pytest.approx((50, 10, 70, 20))
    assert b.bounding_box() == pytest.approx((10, 10, 30, 20))


def test_mirror_rotated_triangle_vertices():
    layout = Layout()
    shape = Shape.from_world_points(
        [Vec2(0, 0), Vec2(20, 0), Vec2(5, 15)], "polygon"
    )
    shape.pos = Vec2(40, 30)
    shape.rotation = 30.0
    layout.add_shape(shape)
    before = shape.outline_world()
    box = shape.bounding_box()
    centre_x = (box[0] + box[2]) / 2.0
    mirror_objects(layout, [Ref.shape(shape.id)], "x")
    after = shape.outline_world()
    old_sorted = sorted((2 * centre_x - p.x, p.y) for p in before)
    new_sorted = sorted((p.x, p.y) for p in after)
    for (ox, oy), (nx, ny) in zip(old_sorted, new_sorted):
        assert nx == pytest.approx(ox, abs=1e-6)
        assert ny == pytest.approx(oy, abs=1e-6)


def test_scale_about_centre():
    layout = Layout()
    a = _rect(layout, 0, 0, 10, 10)
    b = _rect(layout, 20, 10, 30, 20)
    centre = Vec2(15, 10)
    assert scale_objects(layout, _refs(a, b), 2.0, centre) == 2
    assert a.bounding_box() == pytest.approx((-15, -10, 5, 10))
    assert b.bounding_box() == pytest.approx((25, 10, 45, 30))


def test_align_moves_whole_mesh_and_leaves_elements_alone():
    layout = Layout()
    mesh = Mesh(nx=2, ny=2, dx=10, dy=10)
    mesh.origin = Vec2(100, 100)
    layout.add_mesh(mesh)
    shape = _rect(layout, 0, 0, 10, 10)
    refs = [Ref.mesh(mesh.id), Ref.node(mesh.id, 0, 0), Ref.shape(shape.id)]
    assert align_objects(layout, refs, "left") == 1
    assert mesh.bounding_box_world()[0] == pytest.approx(0)
    assert mesh.topology_revision == 0
