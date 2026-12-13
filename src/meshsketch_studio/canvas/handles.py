"""Geometry of the selection frame: the eight resize handles and the rotate button.

Drawing and hit testing must agree on where these are, so both go through the
functions in this module.  (They used to disagree: the frame was drawn 8 px
above the shape while the click test looked 12 % of the height plus 6 mm above
it, so the rotate handle could not be grabbed.)
"""

from __future__ import annotations

from ..core.mathutil import Vec2

HANDLE_NAMES = ("tl", "tc", "tr", "ml", "mr", "bl", "bc", "br")

# Screen-space size of the rotate button, so it stays the same at every zoom.
ROTATE_BUTTON_OFFSET_PX = 26.0    # centre above the top edge of the frame
ROTATE_BUTTON_RADIUS_PX = 11.0


def selection_box(shapes) -> tuple[float, float, float, float] | None:
    """The frame around the selected shapes: ``(x0, y0, x1, y1)`` in world mm."""
    boxes = [shape.bounding_box() for shape in shapes]
    if not boxes:
        return None
    return (
        min(box[0] for box in boxes),
        min(box[1] for box in boxes),
        max(box[2] for box in boxes),
        max(box[3] for box in boxes),
    )


def handle_points(box: tuple[float, float, float, float]) -> dict[str, Vec2]:
    """The eight resize handles: corners and edge midpoints of the frame."""
    x0, y0, x1, y1 = box
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    return {
        "tl": Vec2(x0, y1),
        "tc": Vec2(cx, y1),
        "tr": Vec2(x1, y1),
        "ml": Vec2(x0, cy),
        "mr": Vec2(x1, cy),
        "bl": Vec2(x0, y0),
        "bc": Vec2(cx, y0),
        "br": Vec2(x1, y0),
    }


def rotate_button_center(box: tuple[float, float, float, float],
                         pixels_per_mm: float) -> Vec2:
    """Centre of the rotate button: above the middle of the top edge."""
    x0, _y0, x1, y1 = box
    return Vec2((x0 + x1) / 2, y1 + ROTATE_BUTTON_OFFSET_PX / max(pixels_per_mm, 1e-9))


def rotate_button_radius(pixels_per_mm: float) -> float:
    return ROTATE_BUTTON_RADIUS_PX / max(pixels_per_mm, 1e-9)
