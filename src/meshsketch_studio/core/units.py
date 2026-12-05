"""Length units.

The document stores all lengths in millimetres.  Units are only converted at
the UI / export boundary.
"""

from __future__ import annotations

from enum import Enum

MM_PER_INCH = 25.4


class Unit(str, Enum):
    MM = "mm"
    CM = "cm"
    M = "m"
    INCH = "in"

    @property
    def suffix(self) -> str:
        return {"mm": "mm", "cm": "cm", "m": "m", "in": "in"}[self.value]

    @property
    def mm_factor(self) -> float:
        return {"mm": 1.0, "cm": 10.0, "m": 1000.0, "in": MM_PER_INCH}[self.value]


def to_mm(value: float, unit: Unit) -> float:
    return float(value) * unit.mm_factor


def from_mm(value_mm: float, unit: Unit) -> float:
    return float(value_mm) / unit.mm_factor


def format_length(value_mm: float, unit: Unit, precision: int = 2) -> str:
    return f"{from_mm(value_mm, unit):.{precision}f} {unit.suffix}"


def mm_to_px(value_mm: float, dpi: float) -> int:
    return int(round(value_mm / MM_PER_INCH * dpi))


def px_to_mm(value_px: float, dpi: float) -> float:
    return float(value_px) * MM_PER_INCH / dpi
