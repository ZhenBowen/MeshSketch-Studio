"""Minimal but valid DXF (AC1018) writer for meshes, shapes and annotations.

Only LINE / CIRCLE / ARC / ELLIPSE / POINT / TEXT entities are emitted, which
covers every primitive the application can draw.  The file is intentionally
small: a grid is written as full-length grid lines rather than one entity per
cell.
"""

from __future__ import annotations

import math
from pathlib import Path

from ..core.document import Annotation, Layout
from ..core.entities import ShapeType
from ..core.mathutil import Vec2


def _aci_color(hex_color: str) -> int:
    try:
        value = hex_color.lstrip("#")
        r, g, b = int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)
    except (ValueError, IndexError):
        return 7
    palette = {
        1: (255, 0, 0), 2: (255, 255, 0), 3: (0, 255, 0), 4: (0, 255, 255),
        5: (0, 0, 255), 6: (255, 0, 255), 7: (255, 255, 255), 8: (128, 128, 128),
        9: (192, 192, 192), 30: (255, 127, 0), 250: (51, 51, 51), 251: (91, 91, 91),
        252: (132, 132, 132), 253: (173, 173, 173), 254: (214, 214, 214), 255: (255, 255, 255),
    }
    best, distance = 7, float("inf")
    for index, (pr, pg, pb) in palette.items():
        d = (r - pr) ** 2 + (g - pg) ** 2 + (b - pb) ** 2
        if d < distance:
            best, distance = index, d
    return best


class DxfWriter:
    def __init__(self) -> None:
        self._lines: list[str] = []
        self._handle = 0x100

    def _next_handle(self) -> str:
        self._handle += 1
        return f"{self._handle:X}"

    def emit(self, code: int, value) -> None:
        self._lines.append(str(code))
        self._lines.append(str(value))

    def entity(self, kind: str, layer: str, **values) -> None:
        self.emit(0, kind)
        self.emit(5, self._next_handle())
        self.emit(8, layer)
        for code, value in values.items():
            self.emit(int(code), value)

    def line(self, layer: str, a: Vec2, b: Vec2) -> None:
        self.entity("LINE", layer, **{"10": f"{a.x:.6f}", "20": f"{a.y:.6f}", "30": 0,
                                      "11": f"{b.x:.6f}", "21": f"{b.y:.6f}", "31": 0})

    def text(self, layer: str, position: Vec2, text: str, height: float, color: str) -> None:
        if not text:
            return
        self.entity(
            "TEXT",
            layer,
            **{
                "10": f"{position.x:.6f}",
                "20": f"{position.y:.6f}",
                "30": 0,
                "40": f"{max(0.1, height):.6f}",
                "1": text.replace("\\n", " ")[:250],
                "50": 0,
                "7": "STANDARD",
                "62": _aci_color(color),
            },
        )

    def circle(self, layer: str, center: Vec2, radius: float, color: str) -> None:
        self.entity(
            "CIRCLE",
            layer,
            **{
                "10": f"{center.x:.6f}",
                "20": f"{center.y:.6f}",
                "30": 0,
                "40": f"{radius:.6f}",
                "62": _aci_color(color),
            },
        )

    def arc(self, layer: str, center: Vec2, radius: float, start: float, end: float, color: str) -> None:
        self.entity(
            "ARC",
            layer,
            **{
                "10": f"{center.x:.6f}",
                "20": f"{center.y:.6f}",
                "30": 0,
                "40": f"{radius:.6f}",
                "50": f"{start % 360:.6f}",
                "51": f"{end % 360:.6f}",
                "62": _aci_color(color),
            },
        )

    def ellipse(self, layer: str, center: Vec2, rx: float, ry: float, color: str) -> None:
        self.entity(
            "ELLIPSE",
            layer,
            **{
                "10": f"{center.x:.6f}",
                "20": f"{center.y:.6f}",
                "30": 0,
                "11": f"{rx:.6f}",
                "21": 0,
                "31": 0,
                "40": f"{rx:.6f}",
                "41": f"{ry / max(rx, 1e-9):.6f}",
                "42": 2 * math.pi,
                "62": _aci_color(color),
            },
        )

    def point(self, layer: str, position: Vec2, color: str) -> None:
        self.entity(
            "POINT",
            layer,
            **{
                "10": f"{position.x:.6f}",
                "20": f"{position.y:.6f}",
                "30": 0,
                "62": _aci_color(color),
            },
        )

    def begin(self, layers: list[tuple[str, str]], title: str = "") -> None:
        self._lines.clear()
        self.emit(0, "SECTION")
        self.emit(2, "HEADER")
        self.emit(9, "$ACADVER")
        self.emit(1, "AC1018")
        self.emit(9, "$INSUNITS")
        self.emit(70, 4)
        self.emit(9, "$MEASUREMENT")
        self.emit(70, 1)
        self.emit(9, "$TITLE")
        self.emit(1, (title or "MeshSketch Studio")[:250])
        self.emit(0, "ENDSEC")
        self.emit(0, "SECTION")
        self.emit(2, "TABLES")
        self.emit(0, "TABLE")
        self.emit(2, "LAYER")
        self.emit(70, len(layers) + 1)
        self.emit(0, "LAYER")
        self.emit(2, "0")
        self.emit(70, 0)
        self.emit(62, 7)
        self.emit(6, "CONTINUOUS")
        for name, color in layers:
            self.emit(0, "LAYER")
            self.emit(2, name[:255])
            self.emit(70, 0)
            self.emit(62, _aci_color(color))
            self.emit(6, "CONTINUOUS")
        self.emit(0, "ENDTAB")
        self.emit(0, "ENDSEC")
        self.emit(0, "SECTION")
        self.emit(2, "ENTITIES")

    def finish(self) -> str:
        self.emit(0, "ENDSEC")
        self.emit(0, "EOF")
        return "\n".join(self._lines) + "\n"


def _layer_name(layout: Layout, layer_id: str) -> str:
    layer = layout.layer(layer_id)
    return (layer.name if layer else "0")[:255] or "0"


def _shape_entities(writer: DxfWriter, layout: Layout) -> None:
    for shape in layout.shapes:
        layer = layout.object_layer(shape)
        if not shape.visible or not layer.export_enabled:
            continue
        name = _layer_name(layout, shape.layer_id)
        color = shape.style.stroke_color
        t = shape.type
        if t in (ShapeType.RECT.value, ShapeType.SQUARE.value):
            pts = shape.outline_world()
            for i in range(4):
                writer.line(name, pts[i], pts[(i + 1) % 4])
        elif t == ShapeType.CIRCLE.value:
            writer.circle(name, shape.pos, float(shape.params["r"]), color)
        elif t == ShapeType.ELLIPSE.value:
            writer.ellipse(name, shape.pos, float(shape.params["rx"]), float(shape.params["ry"]), color)
        elif t == ShapeType.ARC.value:
            writer.arc(
                name, shape.pos, float(shape.params["r"]),
                float(shape.params["start"]) + shape.rotation,
                float(shape.params["end"]) + shape.rotation, color,
            )
        elif t == ShapeType.POINT.value:
            writer.point(name, shape.pos, color)
        else:
            pts = shape.outline_world()
            for i in range(len(pts) - 1):
                writer.line(name, pts[i], pts[i + 1])
            if shape.is_closed() and len(pts) > 2:
                writer.line(name, pts[-1], pts[0])
        if shape.name:
            writer.text(name, shape.pos, shape.name, 2.5, color)


def _mesh_entities(writer: DxfWriter, layout: Layout) -> None:
    for mesh in layout.meshes:
        layer = layout.object_layer(mesh)
        if not mesh.visible or not layer.export_enabled:
            continue
        name = _layer_name(layout, mesh.layer_id)
        color = mesh.style.line_color
        for j in range(mesh.ny + 1):
            writer.line(name, mesh.node_world(0, j), mesh.node_world(mesh.nx, j))
        for i in range(mesh.nx + 1):
            writer.line(name, mesh.node_world(i, 0), mesh.node_world(i, mesh.ny))
        for i, j, si, sj in mesh.refined_subcells():
            pts = mesh.subcell_world(i, j, si, sj)
            for k in range(4):
                writer.line(name, pts[k], pts[(k + 1) % 4])


def _annotation_entities(writer: DxfWriter, layout: Layout) -> None:
    for annotation in layout.annotations:
        layer = layout.object_layer(annotation)
        if not annotation.visible or not layer.export_enabled:
            continue
        name = _layer_name(layout, annotation.layer_id)
        color = annotation.style.color
        writer.text(name, annotation.pos, annotation.text, annotation.style.font_size, color)
        if annotation.kind in ("arrow", "dimension"):
            writer.line(name, annotation.pos, annotation.end)
        if annotation.kind == "numbering":
            writer.circle(name, annotation.pos, float(annotation.params.get("radius", 5.0)), color)


def write_dxf(layout: Layout, path: str | Path) -> Path:
    writer = DxfWriter()
    layers = []
    for layer in layout.layers:
        color = "#FFFFFF"
        for shape in layout.shapes:
            if shape.layer_id == layer.id:
                color = shape.style.stroke_color
                break
        layers.append((layer.name[:255] or "0", color))
    writer.begin(layers, title=layout.name)
    _mesh_entities(writer, layout)
    _shape_entities(writer, layout)
    _annotation_entities(writer, layout)
    Path(path).write_text(writer.finish(), encoding="utf-8", newline="\n")
    return Path(path)
