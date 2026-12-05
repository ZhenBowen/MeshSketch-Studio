from __future__ import annotations

import pytest

from meshsketch_studio.core.entities import Shape
from meshsketch_studio.core.mathutil import Vec2


def test_rect_anchor_points() -> None:
    rect = Shape.from_world_rect(Vec2(150, 70), Vec2(250, 130))
    assert rect.bounding_box() == pytest.approx((150, 70, 250, 130))
    assert rect.pos == Vec2(200, 100)
    assert rect.anchor == "center"
    keys = ["top_left", "top", "top_right", "left", "center", "right",
            "bottom_left", "bottom", "bottom_right"]
    for key in keys:
        point = rect.local_anchor(key)
        world = rect.pos if key == "center" else point
        assert isinstance(world, Vec2)
    rect.set_anchor("bottom_left", keep_position=True)
    assert rect.bounding_box() == pytest.approx((150, 70, 250, 130))
    assert rect.pos == Vec2(150, 70)
    rect.set_anchor("center", keep_position=True)
    assert rect.pos == Vec2(200, 100)


def test_rotate_about_center_keeps_center() -> None:
    rect = Shape.from_world_rect(Vec2(0, 0), Vec2(100, 60))
    rect.rotate_by(90)
    x0, y0, x1, y1 = rect.bounding_box()
    assert (x0 + x1) / 2 == pytest.approx(50)
    assert (y0 + y1) / 2 == pytest.approx(30)
    assert rect.rotation == pytest.approx(90)


def test_rotate_about_custom_center() -> None:
    rect = Shape.from_world_rect(Vec2(0, 0), Vec2(10, 10))
    rect.rotate_by(90, Vec2(0, 0))
    assert rect.pos.x == pytest.approx(-5, abs=1e-6)
    assert rect.pos.y == pytest.approx(5, abs=1e-6)


def test_circle_hit_and_bbox() -> None:
    circle = Shape.from_center_radius(Vec2(50, 50), 20)
    assert circle.bounding_box() == pytest.approx((30, 30, 70, 70))
    assert circle.contains_world(Vec2(50, 50))
    assert not circle.contains_world(Vec2(80, 80))
    assert circle.distance_to_outline_world(Vec2(50, 70)) == pytest.approx(0)


def test_polygon_area_and_centroid() -> None:
    poly = Shape.from_world_points(
        [Vec2(0, 0), Vec2(10, 0), Vec2(10, 10), Vec2(0, 10)], "polygon"
    )
    assert poly.area_mm2() == pytest.approx(100)
    assert poly.centroid_world().as_tuple() == pytest.approx((5, 5))


def test_serialization_roundtrip() -> None:
    rect = Shape.from_world_rect(Vec2(0, 0), Vec2(20, 10), "rect")
    data = rect.to_dict()
    copy = Shape.from_dict(data)
    assert copy.to_dict() == data
    assert copy.bounding_box() == pytest.approx(rect.bounding_box())


def test_clone_new_id() -> None:
    rect = Shape.from_world_rect(Vec2(0, 0), Vec2(20, 10))
    clone = rect.clone()
    assert clone.id != rect.id
    assert clone.bounding_box() == pytest.approx(rect.bounding_box())


def test_rotation_about_bottom_left_anchor_a15():
    shape = Shape.from_world_rect(Vec2(100, 100), Vec2(140, 120), "rect")
    shape.set_anchor("bottom_left", keep_position=True)
    assert shape.pos.as_tuple() == (100, 100)
    shape.rotate_by(90)
    assert shape.pos.as_tuple() == (100, 100)
    x0, y0, x1, y1 = shape.bounding_box()
    assert abs(x0 - 80) < 1e-6 and abs(y0 - 100) < 1e-6
    assert abs(x1 - 100) < 1e-6 and abs(y1 - 140) < 1e-6
