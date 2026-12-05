"""Pure-Python 2D math helpers used by the model and the canvas.

The application world coordinate system is millimetres with X to the right and
Y upwards. Angles are in degrees and counter-clockwise positive.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

EPS = 1e-9


@dataclass(frozen=True, slots=True)
class Vec2:
    x: float = 0.0
    y: float = 0.0

    def __add__(self, other: "Vec2") -> "Vec2":
        return Vec2(self.x + other.x, self.y + other.y)

    def __sub__(self, other: "Vec2") -> "Vec2":
        return Vec2(self.x - other.x, self.y - other.y)

    def __mul__(self, factor: float) -> "Vec2":
        return Vec2(self.x * factor, self.y * factor)

    __rmul__ = __mul__

    def __truediv__(self, factor: float) -> "Vec2":
        if abs(factor) < EPS:
            raise ZeroDivisionError("division by zero")
        return Vec2(self.x / factor, self.y / factor)

    def __neg__(self) -> "Vec2":
        return Vec2(-self.x, -self.y)

    def dot(self, other: "Vec2") -> float:
        return self.x * other.x + self.y * other.y

    def cross(self, other: "Vec2") -> float:
        return self.x * other.y - self.y * other.x

    @property
    def length(self) -> float:
        return math.hypot(self.x, self.y)

    def normalized(self) -> "Vec2":
        n = self.length
        if n < EPS:
            return Vec2(0.0, 0.0)
        return Vec2(self.x / n, self.y / n)

    def rotated(self, degrees: float) -> "Vec2":
        return rotate(self, degrees)

    def perpendicular(self) -> "Vec2":
        return Vec2(-self.y, self.x)

    def as_tuple(self) -> tuple[float, float]:
        return (self.x, self.y)

    def is_finite(self) -> bool:
        return math.isfinite(self.x) and math.isfinite(self.y)


def vec(x: float, y: float) -> Vec2:
    return Vec2(float(x), float(y))


def rotate(point: Vec2, degrees: float) -> Vec2:
    rad = math.radians(degrees)
    c, s = math.cos(rad), math.sin(rad)
    return Vec2(point.x * c - point.y * s, point.x * s + point.y * c)


def normalize_angle(degrees: float) -> float:
    """Normalise an angle into [0, 360)."""
    value = math.fmod(float(degrees), 360.0)
    if value < 0:
        value += 360.0
    return value


def angle_between(start: Vec2, end: Vec2) -> float:
    return normalize_angle(math.degrees(math.atan2(end.y - start.y, end.x - start.x)))


def distance(a: Vec2, b: Vec2) -> float:
    return math.hypot(a.x - b.x, a.y - b.y)


def lerp(a: Vec2, b: Vec2, t: float) -> Vec2:
    return Vec2(a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t)


def point_segment_distance(p: Vec2, a: Vec2, b: Vec2) -> float:
    ab = b - a
    denom = ab.dot(ab)
    if denom < EPS:
        return distance(p, a)
    t = max(0.0, min(1.0, (p - a).dot(ab) / denom))
    return distance(p, a + ab * t)


def closest_point_on_segment(p: Vec2, a: Vec2, b: Vec2) -> Vec2:
    ab = b - a
    denom = ab.dot(ab)
    if denom < EPS:
        return a
    t = max(0.0, min(1.0, (p - a).dot(ab) / denom))
    return a + ab * t


def segments_intersect(a: Vec2, b: Vec2, c: Vec2, d: Vec2) -> bool:
    def orient(p: Vec2, q: Vec2, r: Vec2) -> float:
        return (q - p).cross(r - p)

    o1 = orient(a, b, c)
    o2 = orient(a, b, d)
    o3 = orient(c, d, a)
    o4 = orient(c, d, b)
    if (o1 > EPS and o2 < -EPS or o1 < -EPS and o2 > EPS) and (
        o3 > EPS and o4 < -EPS or o3 < -EPS and o4 > EPS
    ):
        return True
    # Collinear touching cases.
    if abs(o1) <= EPS and point_segment_distance(c, a, b) <= EPS:
        return True
    if abs(o2) <= EPS and point_segment_distance(d, a, b) <= EPS:
        return True
    if abs(o3) <= EPS and point_segment_distance(a, c, d) <= EPS:
        return True
    if abs(o4) <= EPS and point_segment_distance(b, c, d) <= EPS:
        return True
    return False


def polygon_area(points: list[Vec2] | tuple[Vec2, ...]) -> float:
    """Signed area. Positive for counter-clockwise point order."""
    if len(points) < 3:
        return 0.0
    total = 0.0
    for i in range(len(points)):
        p, q = points[i], points[(i + 1) % len(points)]
        total += p.cross(q)
    return total / 2.0


def polygon_centroid(points: list[Vec2] | tuple[Vec2, ...]) -> Vec2:
    """Area centroid; falls back to vertex average for degenerate polygons."""
    if not points:
        return Vec2()
    area = polygon_area(points)
    if abs(area) < EPS:
        return Vec2(
            sum(p.x for p in points) / len(points),
            sum(p.y for p in points) / len(points),
        )
    cx = cy = 0.0
    n = len(points)
    for i in range(n):
        p, q = points[i], points[(i + 1) % n]
        factor = p.cross(q)
        cx += (p.x + q.x) * factor
        cy += (p.y + q.y) * factor
    return Vec2(cx / (6.0 * area), cy / (6.0 * area))


def point_in_polygon(p: Vec2, points: list[Vec2] | tuple[Vec2, ...]) -> bool:
    """Even-odd ray casting; boundary points are treated as inside."""
    n = len(points)
    if n < 3:
        return False
    inside = False
    for i in range(n):
        a, b = points[i], points[(i + 1) % n]
        if point_segment_distance(p, a, b) <= 1e-7:
            return True
        if (a.y > p.y) != (b.y > p.y):
            x_cross = a.x + (p.y - a.y) * (b.x - a.x) / (b.y - a.y)
            if p.x < x_cross:
                inside = not inside
    return inside


def polyline_length(points: list[Vec2] | tuple[Vec2, ...], closed: bool = False) -> float:
    if len(points) < 2:
        return 0.0
    total = sum(distance(points[i], points[i + 1]) for i in range(len(points) - 1))
    if closed:
        total += distance(points[-1], points[0])
    return total


def bbox(points: list[Vec2] | tuple[Vec2, ...]) -> tuple[float, float, float, float]:
    """Return (min_x, min_y, max_x, max_y)."""
    if not points:
        return (0.0, 0.0, 0.0, 0.0)
    xs = [p.x for p in points]
    ys = [p.y for p in points]
    return (min(xs), min(ys), max(xs), max(ys))


def bbox_contains(box: tuple[float, float, float, float], p: Vec2) -> bool:
    return box[0] - EPS <= p.x <= box[2] + EPS and box[1] - EPS <= p.y <= box[3] + EPS


def bbox_intersects(
    a: tuple[float, float, float, float], b: tuple[float, float, float, float]
) -> bool:
    return not (a[2] < b[0] or a[0] > b[2] or a[3] < b[1] or a[1] > b[3])


def circle_points(center: Vec2, radius: float, count: int = 128) -> list[Vec2]:
    return [
        Vec2(
            center.x + radius * math.cos(2 * math.pi * i / count),
            center.y + radius * math.sin(2 * math.pi * i / count),
        )
        for i in range(max(8, count))
    ]


def ellipse_points(center: Vec2, rx: float, ry: float, count: int = 128) -> list[Vec2]:
    return [
        Vec2(
            center.x + rx * math.cos(2 * math.pi * i / count),
            center.y + ry * math.sin(2 * math.pi * i / count),
        )
        for i in range(max(12, count))
    ]


def arc_points(
    center: Vec2, radius: float, start_deg: float, end_deg: float, count: int = 64
) -> list[Vec2]:
    start = math.radians(start_deg)
    end = math.radians(end_deg)
    if end <= start:
        end += 2 * math.pi
    span = end - start
    return [
        Vec2(
            center.x + radius * math.cos(start + span * i / count),
            center.y + radius * math.sin(start + span * i / count),
        )
        for i in range(count + 1)
    ]


def snap_value(value: float, step: float) -> float:
    if step <= EPS:
        return value
    return round(value / step) * step


def nearly_equal(a: float, b: float, rel: float = 1e-9, abs_tol: float = 1e-9) -> bool:
    return abs(a - b) <= max(abs_tol, rel * max(abs(a), abs(b)))
