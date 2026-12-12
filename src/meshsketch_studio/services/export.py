"""Export pipeline: raster, vector (SVG/PDF), CSV and DXF."""

from __future__ import annotations

import csv
import io
import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QMarginsF, QRectF, QSize, QSizeF
from PySide6.QtGui import QColor, QImage, QPageLayout, QPageSize, QPainter, QPdfWriter

from ..core.document import Layout
from ..core.mathutil import Vec2
from ..core.units import MM_PER_INCH
from .dxf import write_dxf

SUPPORTED_FORMATS = ("png", "jpg", "tiff", "svg", "pdf", "csv", "dxf")
VECTOR_FORMATS = ("svg", "pdf")
RASTER_FORMATS = ("png", "jpg", "tiff")


class ExportError(RuntimeError):
    pass


@dataclass
class ExportOptions:
    fmt: str = "png"
    path: Path = Path("export.png")
    dpi: int = 300
    transparent: bool = False
    background: str = "#FFFFFF"
    bounds_mode: str = "drawing"  # drawing | view | custom | selection
    custom_bounds: tuple[float, float, float, float] | None = None
    margin_mm: float = 0.0
    physical_width_mm: float | None = None
    include_annotations: bool = True
    # Highlights are part of the drawing: an export that silently dropped them
    # would not match what the canvas shows.
    include_highlights: bool = True
    scale: float = 1.0
    # EXP-02 content switches; they only affect what is drawn.
    include_meshes: bool = True
    include_nodes: bool = True
    include_shapes: bool = True
    include_numbering: bool = True
    include_markers: bool = True
    antialias: bool = True
    jpeg_quality: int = 95


@dataclass
class ExportResult:
    path: Path
    width_mm: float = 0.0
    height_mm: float = 0.0
    width_px: int = 0
    height_px: int = 0
    warnings: list[str] = field(default_factory=list)


def compute_export_rect(
    layout: Layout,
    mode: str = "drawing",
    viewport: tuple[float, float, float, float] | None = None,
    custom: tuple[float, float, float, float] | None = None,
    selection: tuple[float, float, float, float] | None = None,
    margin_mm: float = 0.0,
) -> QRectF:
    if mode == "view" and viewport is not None:
        box = viewport
    elif mode == "custom" and custom is not None:
        box = custom
    elif mode == "selection" and selection is not None:
        box = selection
    else:
        box = layout.bounding_box(export_only=True)
    x0, y0, x1, y1 = box
    margin = max(0.0, float(margin_mm))
    x0 -= margin
    y0 -= margin
    x1 += margin
    y1 += margin
    if x1 - x0 < 0.1:
        x1 = x0 + 0.1
    if y1 - y0 < 0.1:
        y1 = y0 + 0.1
    return QRectF(x0, y0, x1 - x0, y1 - y0)


def _check_size(width_px: int, height_px: int) -> None:
    if width_px < 1 or height_px < 1:
        raise ExportError("Export size is empty")
    if width_px > 30000 or height_px > 30000 or width_px * height_px > 180_000_000:
        raise ExportError(
            f"Export image would be {width_px} x {height_px} px, which is too large. "
            "Lower the DPI or export a smaller area."
        )


def _physical_size(rect: QRectF, options: ExportOptions) -> tuple[float, float]:
    if options.physical_width_mm and options.physical_width_mm > 1:
        width = options.physical_width_mm
        height = width * rect.height() / max(rect.width(), 1e-9)
        return width, height
    return rect.width(), rect.height()


def _image_for_paint(rect: QRectF, options: ExportOptions, paint: Callable[[QPainter], None]):
    width_mm, height_mm = _physical_size(rect, options)
    width_px = max(1, round(width_mm / MM_PER_INCH * options.dpi))
    height_px = max(1, round(height_mm / MM_PER_INCH * options.dpi))
    _check_size(width_px, height_px)
    image = QImage(width_px, height_px, QImage.Format.Format_ARGB32_Premultiplied)
    if options.transparent and options.fmt == "png":
        image.fill(QColor(0, 0, 0, 0))
    else:
        image.fill(QColor(options.background))
    painter = QPainter(image)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        painter.scale(width_px / max(rect.width(), 1e-9), height_px / max(rect.height(), 1e-9))
        painter.translate(-rect.x(), -rect.y())
        paint(painter)
    finally:
        painter.end()
    return image, width_px, height_px, width_mm, height_mm


def _save_raster(image: QImage, path: Path, fmt: str, dpi: int,
                 jpeg_quality: int = 95) -> list[str]:
    warnings: list[str] = []
    if fmt == "png":
        ok = image.save(str(path), "PNG")
        if ok:
            # Qt does not embed a pHYs chunk; Pillow adds the DPI metadata so
            # the physical size survives a round-trip through other tools.
            try:
                from PIL import Image

                with Image.open(path) as pil_image:
                    pil_image.load()
                    pil_image.save(path, "PNG", dpi=(dpi, dpi))
            except Exception:
                warnings.append("Could not embed DPI metadata in PNG")
    else:
        # Pillow gives us reliable JPEG/TIFF writers and embeds the DPI.
        try:
            from PIL import Image

            buffer = io.BytesIO()
            qt_image = image
            if fmt == "jpg":
                background = QImage(image.size(), QImage.Format.Format_RGB32)
                background.fill(QColor("#FFFFFF"))
                painter = QPainter(background)
                painter.drawImage(0, 0, image)
                painter.end()
                qt_image = background
            qt_image.save(buffer, "PNG")
            buffer.seek(0)
            pil_image = Image.open(buffer)
            if fmt == "jpg":
                pil_image = pil_image.convert("RGB")
                pil_image.save(path, "JPEG", quality=max(1, min(100, int(jpeg_quality))),
                               dpi=(dpi, dpi), optimize=True)
            else:
                pil_image.save(path, "TIFF", dpi=(dpi, dpi), compression="tiff_lzw")
            ok = True
        except Exception as exc:
            warnings.append(f"Pillow could not save {fmt}: {exc}")
            ok = image.save(str(path), fmt.upper())
    if not ok:
        raise ExportError(f"Could not write {fmt} file: {path}")
    return warnings


def _export_svg(rect: QRectF, options: ExportOptions, paint: Callable[[QPainter], None]) -> ExportResult:
    from PySide6.QtSvg import QSvgGenerator

    width_mm, height_mm = _physical_size(rect, options)
    width_px = max(1, round(width_mm / MM_PER_INCH * options.dpi))
    height_px = max(1, round(height_mm / MM_PER_INCH * options.dpi))
    _check_size(width_px, height_px)
    generator = QSvgGenerator()
    generator.setFileName(str(options.path))
    generator.setSize(QSize(width_px, height_px))
    generator.setViewBox(QRectF(0, 0, rect.width(), rect.height()))
    generator.setTitle("MeshSketch Studio drawing")
    generator.setDescription("Vector export from MeshSketch Studio")
    generator.setResolution(options.dpi)
    painter = QPainter(generator)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.translate(-rect.x(), -rect.y())
        paint(painter)
    finally:
        painter.end()
    # Make the SVG physically sized in millimetres.
    try:
        svg_path = Path(str(options.path))
        text = svg_path.read_text(encoding="utf-8", errors="replace")
        text = re.sub(
            r'(<svg[^>]*?)\swidth="[^"]*"\s+height="[^"]*"',
            rf'\1 width="{width_mm:.3f}mm" height="{height_mm:.3f}mm"',
            text,
            count=1,
        )
        svg_path.write_text(text, encoding="utf-8")
    except OSError:
        pass
    return ExportResult(options.path, width_mm, height_mm, width_px, height_px)


def _export_pdf(rect: QRectF, options: ExportOptions, paint: Callable[[QPainter], None]) -> ExportResult:
    width_mm, height_mm = _physical_size(rect, options)
    writer = QPdfWriter(str(options.path))
    writer.setResolution(options.dpi)
    writer.setPageSize(QPageSize(QSizeF(width_mm, height_mm), QPageSize.Unit.Millimeter))
    writer.setPageMargins(QMarginsF(0, 0, 0, 0))
    writer.setTitle("MeshSketch Studio")
    writer.setCreator("MeshSketch Studio")
    painter = QPainter(writer)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        scale = options.dpi / MM_PER_INCH
        painter.scale(scale, scale)
        painter.translate(-rect.x(), -rect.y())
        paint(painter)
    finally:
        painter.end()
    return ExportResult(
        options.path,
        width_mm,
        height_mm,
        round(width_mm / MM_PER_INCH * options.dpi),
        round(height_mm / MM_PER_INCH * options.dpi),
    )


def _csv_writer(path: Path):
    handle = path.open("w", encoding="utf-8-sig", newline="")
    return handle, csv.writer(handle)


def _num(value: float) -> str:
    """Full round-trip precision so display rounding never loses data."""
    return repr(float(value))


def export_csv(layout: Layout, path: Path, include_annotations: bool = True) -> ExportResult:
    """Write the CSV export as separate tables (EXP-01).

    ``path`` names the target file; a folder with the same stem is created next
    to it holding ``nodes.csv``, ``edges.csv``, ``cells.csv``, ``shapes.csv``,
    ``selection_sets.csv`` and ``highlights.csv``.  Every table carries
    ``mesh_id`` so ids from different meshes cannot collide, and cells list
    their four node connections in counter-clockwise order (MESH-01).
    """
    path = Path(path)
    folder = path.parent / path.stem
    folder.mkdir(parents=True, exist_ok=True)
    warnings: list[str] = []

    meshes = [m for m in layout.meshes
              if m.visible and layout.object_layer(m).export_enabled]
    if not meshes:
        warnings.append("No visible mesh with export enabled; mesh tables are empty.")

    handle, writer = _csv_writer(folder / "nodes.csv")
    try:
        writer.writerow(["mesh_id", "mesh_name", "node_id", "i", "j", "x", "y", "unit"])
        for mesh in meshes:
            for j in range(mesh.ny + 1):
                for i in range(mesh.nx + 1):
                    point = mesh.node_world(i, j)
                    writer.writerow([mesh.id, mesh.name, mesh.node_label(i, j), i, j,
                                     _num(point.x), _num(point.y), "mm"])
    finally:
        handle.close()

    handle, writer = _csv_writer(folder / "edges.csv")
    try:
        writer.writerow(["mesh_id", "edge_id", "kind", "i", "j",
                         "start", "end", "x0", "y0", "x1", "y1", "length", "unit"])
        for mesh in meshes:
            for j in range(mesh.ny + 1):
                for i in range(mesh.nx):
                    a, b = mesh.hedge_world(i, j)
                    writer.writerow([
                        mesh.id, mesh.hedge_label(i, j), "H", i, j,
                        mesh.node_label(i, j), mesh.node_label(i + 1, j),
                        _num(a.x), _num(a.y), _num(b.x), _num(b.y), _num(mesh.dx), "mm",
                    ])
            for j in range(mesh.ny):
                for i in range(mesh.nx + 1):
                    a, b = mesh.vedge_world(i, j)
                    writer.writerow([
                        mesh.id, mesh.vedge_label(i, j), "V", i, j,
                        mesh.node_label(i, j), mesh.node_label(i, j + 1),
                        _num(a.x), _num(a.y), _num(b.x), _num(b.y), _num(mesh.dy), "mm",
                    ])
    finally:
        handle.close()

    handle, writer = _csv_writer(folder / "cells.csv")
    try:
        writer.writerow(["mesh_id", "cell_id", "i", "j",
                         "node_0", "node_1", "node_2", "node_3",
                         "centre_x", "centre_y", "area", "unit"])
        for mesh in meshes:
            for j in range(mesh.ny):
                for i in range(mesh.nx):
                    centre = mesh.cell_center_world(i, j)
                    writer.writerow([
                        mesh.id, mesh.cell_label(i, j), i, j,
                        mesh.node_label(i, j),          # lower left
                        mesh.node_label(i + 1, j),      # lower right
                        mesh.node_label(i + 1, j + 1),  # upper right
                        mesh.node_label(i, j + 1),      # upper left
                        _num(centre.x), _num(centre.y), _num(mesh.dx * mesh.dy), "mm",
                    ])
    finally:
        handle.close()

    handle, writer = _csv_writer(folder / "shapes.csv")
    try:
        writer.writerow(["shape_id", "type", "name", "params", "x", "y",
                         "rotation_deg", "area", "perimeter", "layer", "unit"])
        for shape in layout.shapes:
            if not shape.visible or not layout.object_layer(shape).export_enabled:
                continue
            writer.writerow([
                shape.id, shape.type, shape.name,
                json.dumps(shape.params, ensure_ascii=False, sort_keys=True),
                _num(shape.pos.x), _num(shape.pos.y), _num(shape.rotation),
                _num(shape.area_mm2()), _num(shape.perimeter_mm()),
                layout.object_layer(shape).name, "mm",
            ])
    finally:
        handle.close()

    handle, writer = _csv_writer(folder / "selection_sets.csv")
    try:
        writer.writerow(["set_id", "name", "description", "ref_count", "refs"])
        for selection_set in layout.selection_sets:
            writer.writerow([
                selection_set.id, selection_set.name, selection_set.description,
                len(selection_set.refs),
                " ".join(_ref_token(ref) for ref in selection_set.refs),
            ])
    finally:
        handle.close()

    handle, writer = _csv_writer(folder / "highlights.csv")
    try:
        writer.writerow(["group_id", "name", "visible", "ref_count", "refs"])
        for group in layout.highlights:
            writer.writerow([
                group.id, group.name, group.visible, len(group.refs),
                " ".join(_ref_token(ref) for ref in group.refs),
            ])
    finally:
        handle.close()

    if include_annotations:
        handle, writer = _csv_writer(folder / "annotations.csv")
        try:
            writer.writerow(["annotation_id", "kind", "text", "x", "y", "unit"])
            for annotation in layout.annotations:
                if annotation.visible:
                    writer.writerow([annotation.id, annotation.kind, annotation.text,
                                     _num(annotation.pos.x), _num(annotation.pos.y), "mm"])
        finally:
            handle.close()

    return ExportResult(folder, warnings=warnings)


def _ref_token(ref) -> str:
    """Stable textual form of an element reference for the CSV lists."""
    if ref.kind == "shape":
        return f"shape:{ref.shape_id}"
    if ref.kind == "annotation":
        return f"annotation:{ref.annotation_id}"
    if ref.kind == "mesh":
        return f"mesh:{ref.mesh_id}"
    return f"{ref.kind}:{ref.mesh_id}:{ref.i},{ref.j}"


def export_document(
    layout: Layout,
    options: ExportOptions,
    paint: Callable[[QPainter], None],
    viewport: tuple[float, float, float, float] | None = None,
    selection_bounds: tuple[float, float, float, float] | None = None,
) -> ExportResult:
    fmt = options.fmt.lower()
    if fmt not in SUPPORTED_FORMATS:
        raise ExportError(f"Unsupported export format: {fmt}")
    path = Path(options.path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "dxf":
        write_dxf(layout, path)
        return ExportResult(path)
    if fmt == "csv":
        return export_csv(layout, path, options.include_annotations)

    rect = compute_export_rect(
        layout,
        options.bounds_mode,
        viewport=viewport,
        custom=options.custom_bounds,
        selection=selection_bounds,
        margin_mm=options.margin_mm,
    )
    if fmt == "svg":
        return _export_svg(rect, options, paint)
    if fmt == "pdf":
        return _export_pdf(rect, options, paint)
    if options.transparent and fmt != "png":
        options.transparent = False
    image, width_px, height_px, width_mm, height_mm = _image_for_paint(rect, options, paint)
    warnings = _save_raster(image, path, fmt, options.dpi, options.jpeg_quality)
    return ExportResult(path, width_mm, height_mm, width_px, height_px, warnings)


def export_preset_options(preset: str) -> dict:
    presets = {
        "journal": {"dpi": 300, "transparent": True, "margin_mm": 0.0},
        "report": {"dpi": 300, "transparent": False, "margin_mm": 5.0},
        "poster": {"dpi": 300, "transparent": False, "margin_mm": 10.0},
        "screen": {"dpi": 96, "transparent": False, "margin_mm": 0.0},
        "print": {"dpi": 600, "transparent": False, "margin_mm": 0.0},
    }
    return dict(presets.get(preset, presets["journal"]))
