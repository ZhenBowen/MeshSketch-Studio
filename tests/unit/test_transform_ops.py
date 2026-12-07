"""Alignment, distribution, mirror and scale helpers."""

import pytest

from meshsketch_studio.core.document import Layout, Ref
from meshsketch_studio.core.entities import Shape
from meshsketch_studio.core.mathutil import Vec2
from meshsketch_studio.core.mesh import Mesh
from meshsketch_studio.core.transform_ops import (
    ScaleConversionRequired,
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


def test_rectangular_array_creates_offsets():
    from meshsketch_studio.core.transform_ops import array_objects

    layout = Layout()
    shape = Shape.from_world_rect(Vec2(0, 0), Vec2(10, 10))
    layout.add_shape(shape)
    created = array_objects(layout, [Ref.shape(shape.id)], rows=2, cols=3, dx=50, dy=30)
    assert created == 5
    assert len(layout.shapes) == 6
    base = shape.pos
    positions = sorted((round(s.pos.x - base.x, 3), round(s.pos.y - base.y, 3)) for s in layout.shapes)
    assert positions == [(0, 0), (0, 30), (50, 0), (50, 30), (100, 0), (100, 30)]


def test_polar_array_places_and_rotates_copies():
    from meshsketch_studio.core.transform_ops import polar_array_objects

    layout = Layout()
    shape = Shape.from_world_rect(Vec2(0, 0), Vec2(10, 10))
    layout.add_shape(shape)
    center = shape.pos
    created = polar_array_objects(
        layout, [Ref.shape(shape.id)], count=4, center=center, radius=50, total_angle=360
    )
    assert created == 3
    points = sorted(
        (round(s.pos.x - center.x, 3), round(s.pos.y - center.y, 3)) for s in layout.shapes
    )
    assert points == [(-50.0, 0.0), (0.0, -50.0), (0.0, 0.0), (0.0, 50.0)]
    rotations = sorted(round(s.rotation % 360, 3) for s in layout.shapes)
    assert rotations == [0.0, 90.0, 180.0, 270.0]


def test_non_uniform_scale_stretches_a_rectangle() -> None:
    """TR-02 MUST: non-uniform scaling is supported for shapes that can hold it."""
    layout = Layout(name="L")
    shape = Shape.from_world_rect(Vec2(0, 0), Vec2(100, 50), "rect")
    layout.add_shape(shape)
    assert scale_objects(layout, [Ref.shape(shape.id)], 1.0, sx=2.0, sy=1.0) == 1
    assert shape.type == "rect"
    assert float(shape.params["w"]) == pytest.approx(200.0)
    assert float(shape.params["h"]) == pytest.approx(50.0)


def test_non_uniform_scale_on_circle_requires_explicit_conversion() -> None:
    layout = Layout(name="L")
    circle = Shape.from_center_radius(Vec2(0, 0), 10.0)
    layout.add_shape(circle)
    with pytest.raises(ScaleConversionRequired) as info:
        scale_objects(layout, [Ref.shape(circle.id)], 1.0, sx=2.0, sy=1.0)
    assert info.value.kind == "circle"
    assert circle.type == "circle"

    scale_objects(layout, [Ref.shape(circle.id)], 1.0, sx=2.0, sy=1.0, allow_conversion=True)
    assert circle.type == "ellipse"
    assert float(circle.params["rx"]) == pytest.approx(20.0)
    assert float(circle.params["ry"]) == pytest.approx(10.0)


def test_non_uniform_scale_on_square_requires_explicit_conversion() -> None:
    layout = Layout(name="L")
    square = Shape.from_world_rect(Vec2(0, 0), Vec2(20, 20), "square")
    layout.add_shape(square)
    with pytest.raises(ScaleConversionRequired) as info:
        scale_objects(layout, [Ref.shape(square.id)], 1.0, sx=3.0, sy=1.0)
    assert info.value.kind == "square"
    assert square.type == "square"

    scale_objects(layout, [Ref.shape(square.id)], 1.0, sx=3.0, sy=1.0, allow_conversion=True)
    assert square.type == "rect"


def test_uniform_scale_scales_a_whole_mesh_and_keeps_counts() -> None:
    layout = Layout(name="L")
    mesh = Mesh(nx=4, ny=3, dx=10.0, dy=10.0)
    mesh.origin = Vec2(0.0, 0.0)
    layout.add_mesh(mesh)
    assert scale_objects(layout, [Ref.mesh(mesh.id)], 2.0) == 1
    assert (mesh.nx, mesh.ny) == (4, 3)
    assert mesh.dx == pytest.approx(20.0)
    assert mesh.dy == pytest.approx(20.0)
    assert mesh.width == pytest.approx(80.0)


def test_non_uniform_scale_on_square_mesh_requires_explicit_conversion() -> None:
    layout = Layout(name="L")
    mesh = Mesh(nx=4, ny=3, dx=10.0, dy=10.0)
    layout.add_mesh(mesh)
    with pytest.raises(ScaleConversionRequired) as info:
        scale_objects(layout, [Ref.mesh(mesh.id)], 1.0, sx=2.0, sy=1.0)
    assert info.value.kind == "mesh"
    assert mesh.mode == "square"
    assert mesh.dx == pytest.approx(10.0)
