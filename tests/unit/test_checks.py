from __future__ import annotations

import pytest

from meshsketch_studio.core.checks import measure_refs, out_of_plate, overlapping_shapes
from meshsketch_studio.core.document import Layout, Ref
from meshsketch_studio.core.entities import Shape
from meshsketch_studio.core.mathutil import Vec2
from meshsketch_studio.core.mesh import Mesh


def _layout_with_plate():
    layout = Layout()
    layout.add_mesh(Mesh(nx=10, ny=8, dx=10, dy=10))
    return layout


def test_measure_union_of_selected_shapes():
    layout = _layout_with_plate()
    first = Shape.from_world_rect(Vec2(10, 10), Vec2(30, 20))
    second = Shape.from_world_rect(Vec2(40, 30), Vec2(70, 50))
    layout.add_shape(first)
    layout.add_shape(second)
    measurement = measure_refs(layout, {Ref.shape(first.id), Ref.shape(second.id)})
    assert measurement is not None
    assert measurement.width == 60
    assert measurement.height == 40
    assert measurement.centre.as_tuple() == (40.0, 30.0)


def test_overlapping_shapes_are_reported():
    layout = _layout_with_plate()
    first = Shape.from_world_rect(Vec2(10, 10), Vec2(40, 40))
    second = Shape.from_world_rect(Vec2(30, 30), Vec2(60, 60))
    layout.add_shape(first)
    layout.add_shape(second)
    issues = overlapping_shapes(layout)
    assert len(issues) == 1
    assert issues[0].kind == "overlap"
    assert {ref.shape_id for ref in issues[0].refs} == {first.id, second.id}


def test_out_of_plate_detects_shape_outside():
    layout = _layout_with_plate()
    inside = Shape.from_world_rect(Vec2(10, 10), Vec2(50, 50))
    outside = Shape.from_world_rect(Vec2(90, 10), Vec2(120, 50))
    layout.add_shape(inside)
    layout.add_shape(outside)
    issues = out_of_plate(layout)
    assert [issue.message for issue in issues] == [f"{outside.name} is outside the plate"]


def test_overlap_area_is_exact_for_axis_aligned_rectangles() -> None:
    layout = Layout(name="L")
    left = Shape.from_world_rect(Vec2(0, 0), Vec2(100, 100), "rect")
    right = Shape.from_world_rect(Vec2(50, 50), Vec2(150, 150), "rect")
    layout.add_shape(left)
    layout.add_shape(right)
    issues = overlapping_shapes(layout)
    assert len(issues) == 1
    assert issues[0].area == pytest.approx(2500.0)
    assert issues[0].approximate is False


def test_overlap_area_is_exact_for_rotated_rectangles() -> None:
    layout = Layout(name="L")
    left = Shape.from_world_rect(Vec2(0, 0), Vec2(100, 100), "rect")
    right = Shape.from_world_rect(Vec2(50, 50), Vec2(150, 150), "rect")
    right.rotate_by(45, Vec2(100, 100))
    layout.add_shape(left)
    layout.add_shape(right)
    issues = overlapping_shapes(layout)
    assert issues
    assert issues[0].area > 0
    assert issues[0].approximate is False
