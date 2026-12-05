from __future__ import annotations

import math

import pytest

from meshsketch_studio.core.mathutil import (
    Vec2,
    angle_between,
    bbox,
    circle_points,
    point_in_polygon,
    point_segment_distance,
    polygon_area,
    rotate,
    snap_value,
)


def test_vec2_basics() -> None:
    a = Vec2(3, 4)
    assert a.length == pytest.approx(5)
    assert (a + Vec2(1, 1)).as_tuple() == (4, 5)
    assert a.dot(Vec2(4, 3)) == 24
    assert a.cross(Vec2(4, 3)) == -7
    assert a.normalized().length == pytest.approx(1)
    assert Vec2(0, 0).normalized().as_tuple() == (0, 0)


def test_rotate_and_angle() -> None:
    assert rotate(Vec2(1, 0), 90).x == pytest.approx(0, abs=1e-9)
    assert rotate(Vec2(1, 0), 90).y == pytest.approx(1, abs=1e-9)
    assert angle_between(Vec2(0, 0), Vec2(0, 1)) == pytest.approx(90)
    assert angle_between(Vec2(1, 0), Vec2(1, 0)) == pytest.approx(0)


def test_distance_and_polygon_helpers() -> None:
    assert point_segment_distance(Vec2(0, 3), Vec2(-1, 0), Vec2(1, 0)) == pytest.approx(3)
    square = [Vec2(0, 0), Vec2(10, 0), Vec2(10, 10), Vec2(0, 10)]
    assert abs(polygon_area(square)) == pytest.approx(100)
    assert point_in_polygon(Vec2(5, 5), square)
    assert not point_in_polygon(Vec2(15, 5), square)
    assert bbox(square) == (0, 0, 10, 10)


def test_circle_points_and_snap() -> None:
    points = circle_points(Vec2(0, 0), 10, 12)
    assert len(points) == 12
    assert all(p.length == pytest.approx(10, abs=1e-6) for p in points)
    assert snap_value(12.4, 5) == pytest.approx(10)
    assert snap_value(13.1, 5) == pytest.approx(15)
