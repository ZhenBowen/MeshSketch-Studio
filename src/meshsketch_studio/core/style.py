"""Style models and built-in presets.

Colours are stored as ``#RRGGBB`` strings to keep the core model independent
from Qt.  Lengths are millimetres; line widths are therefore true physical
widths and survive vector export.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field, fields
from typing import Any

_HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")

LINE_STYLES = ("solid", "dash", "dot", "dashdot")
MARKERS = ("none", "arrow", "triangle", "circle", "square", "bar")
NODE_SHAPES = ("circle", "square", "cross", "diamond")
FONT_ALIGNMENTS = ("left", "center", "right")


def is_valid_color(value: str) -> bool:
    return bool(_HEX_RE.match(value or ""))


def normalize_color(value: str, fallback: str = "#000000") -> str:
    return value if is_valid_color(value) else fallback


def _from_dict(cls, data: dict[str, Any] | None):
    data = data or {}
    allowed = {f.name for f in fields(cls)}
    return cls(**{k: v for k, v in data.items() if k in allowed})


@dataclass
class ShapeStyle:
    # New shapes are outlines: no fill, and a 1 mm line.
    fill_enabled: bool = False
    fill_color: str = "#DCE6F1"
    fill_opacity: float = 0.65
    stroke_enabled: bool = True
    stroke_color: str = "#1F3864"
    stroke_width: float = 1.0
    stroke_opacity: float = 1.0
    line_style: str = "solid"
    marker_start: str = "none"
    marker_mid: str = "none"
    marker_end: str = "none"
    marker_size: float = 3.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "ShapeStyle":
        style = _from_dict(cls, data)
        style.fill_color = normalize_color(style.fill_color, "#DCE6F1")
        style.stroke_color = normalize_color(style.stroke_color, "#1F3864")
        style.fill_opacity = min(1.0, max(0.0, float(style.fill_opacity)))
        style.stroke_width = max(0.0, float(style.stroke_width))
        # Files written before stroke_opacity existed simply get the default.
        style.stroke_opacity = min(1.0, max(0.0, float(style.stroke_opacity)))
        if style.line_style not in LINE_STYLES:
            style.line_style = "solid"
        return style

    def copy(self) -> "ShapeStyle":
        return ShapeStyle.from_dict(self.to_dict())


@dataclass
class MeshStyle:
    # A new mesh is drawn in black: dashed inner lines, a solid 1 mm border.
    line_color: str = "#000000"
    line_width: float = 0.12
    line_style: str = "dash"
    line_opacity: float = 1.0
    outer_color: str = "#000000"
    outer_width: float = 1.0
    fill_enabled: bool = False
    fill_color: str = "#F4F8FC"
    fill_opacity: float = 0.35
    node_visible: bool = False
    node_color: str = "#C00000"
    node_size: float = 1.0
    node_shape: str = "circle"
    show_node_numbers: bool = False
    show_cell_numbers: bool = False
    show_edge_numbers: bool = False
    number_start: int = 0
    number_font_size: float = 4.2
    cell_color: str = "#F4F8FC"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "MeshStyle":
        style = _from_dict(cls, data)
        for name, fallback in (
            ("line_color", "#000000"),
            ("outer_color", "#000000"),
            ("node_color", "#C00000"),
            ("fill_color", "#F4F8FC"),
            ("cell_color", "#F4F8FC"),
        ):
            setattr(style, name, normalize_color(getattr(style, name), fallback))
        style.line_width = max(0.0, float(style.line_width))
        style.outer_width = max(0.0, float(style.outer_width))
        style.line_opacity = min(1.0, max(0.0, float(style.line_opacity)))
        style.fill_opacity = min(1.0, max(0.0, float(style.fill_opacity)))
        style.number_start = 1 if int(style.number_start) == 1 else 0
        if style.node_shape not in NODE_SHAPES:
            style.node_shape = "circle"
        if style.line_style not in LINE_STYLES:
            style.line_style = "solid"
        return style

    def copy(self) -> "MeshStyle":
        return MeshStyle.from_dict(self.to_dict())


@dataclass
class AnnotationStyle:
    color: str = "#222222"
    font_size: float = 6.0
    font_family: str = ""
    bold: bool = False
    italic: bool = False
    align: str = "left"
    background: bool = False
    background_color: str = "#FFFFFF"
    line_width: float = 0.25
    arrow: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "AnnotationStyle":
        style = _from_dict(cls, data)
        style.color = normalize_color(style.color, "#222222")
        style.background_color = normalize_color(style.background_color, "#FFFFFF")
        return style


# ---------------------------------------------------------------------------
# Presets (Chinese/English labels are resolved through i18n keys)
# ---------------------------------------------------------------------------

SHAPE_PRESETS: dict[str, dict[str, Any]] = {
    "sketch": {
        "fill_enabled": True,
        "fill_color": "#DCE6F1",
        "fill_opacity": 0.65,
        "stroke_color": "#1F3864",
        "stroke_width": 0.35,
    },
    "solid": {
        "fill_enabled": True,
        "fill_color": "#8EA9C1",
        "fill_opacity": 0.9,
        "stroke_color": "#1F3864",
        "stroke_width": 0.4,
    },
    "accent": {
        "fill_enabled": True,
        "fill_color": "#F6D5B8",
        "fill_opacity": 0.8,
        "stroke_color": "#B45309",
        "stroke_width": 0.5,
    },
    "hollow": {
        "fill_enabled": False,
        "stroke_color": "#111111",
        "stroke_width": 0.5,
    },
    "grayscale": {
        "fill_enabled": True,
        "fill_color": "#DDDDDD",
        "fill_opacity": 0.8,
        "stroke_color": "#555555",
        "stroke_width": 0.45,
    },
}

MESH_PRESETS: dict[str, dict[str, Any]] = {
    "standard": {
        "line_color": "#7F97B2",
        "line_width": 0.12,
        "outer_color": "#1F3864",
        "outer_width": 0.45,
        "fill_enabled": False,
    },
    "fine-blue": {
        "line_color": "#9DB7D5",
        "line_width": 0.08,
        "outer_color": "#1F3864",
        "outer_width": 0.5,
        "fill_enabled": True,
        "fill_color": "#EAF2FB",
        "fill_opacity": 0.3,
    },
    "print-mono": {
        "line_color": "#333333",
        "line_width": 0.1,
        "outer_color": "#000000",
        "outer_width": 0.6,
        "fill_enabled": False,
    },
    "dense-orange": {
        "line_color": "#E8A87C",
        "line_width": 0.1,
        "outer_color": "#9A3412",
        "outer_width": 0.5,
        "fill_enabled": True,
        "fill_color": "#FFF3E8",
        "fill_opacity": 0.4,
    },
}


def shape_preset(name: str) -> ShapeStyle:
    data = dict(SHAPE_PRESETS.get(name, SHAPE_PRESETS["sketch"]))
    style = ShapeStyle()
    for key, value in data.items():
        setattr(style, key, value)
    return style


def mesh_preset(name: str) -> MeshStyle:
    data = dict(MESH_PRESETS.get(name, MESH_PRESETS["standard"]))
    style = MeshStyle()
    for key, value in data.items():
        setattr(style, key, value)
    return style


@dataclass
class StyleBrush:
    """A reusable snapshot of a shape/mesh style."""

    kind: str = "shape"  # shape | mesh
    name: str = "brush"
    shape: ShapeStyle = field(default_factory=ShapeStyle)
    mesh: MeshStyle = field(default_factory=MeshStyle)

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "name": self.name,
            "shape": self.shape.to_dict(),
            "mesh": self.mesh.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "StyleBrush":
        return cls(
            kind=data.get("kind", "shape"),
            name=data.get("name", "brush"),
            shape=ShapeStyle.from_dict(data.get("shape")),
            mesh=MeshStyle.from_dict(data.get("mesh")),
        )
