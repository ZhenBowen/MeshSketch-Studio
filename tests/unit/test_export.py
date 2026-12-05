from __future__ import annotations

from pathlib import Path

import pytest

from PySide6.QtCore import QRectF
from PySide6.QtGui import QImage, QPainter

from meshsketch_studio.canvas.renderer import DocumentRenderer
from meshsketch_studio.core.document import Document, Layout
from meshsketch_studio.core.entities import Shape
from meshsketch_studio.core.mathutil import Vec2
from meshsketch_studio.services.export import (
    ExportOptions,
    compute_export_rect,
    export_document,
)


def _layout(width: float = 101.6, height: float = 50.8) -> Document:
    layout = Document()
    layout.add_shape(Shape.from_world_rect(Vec2(0, 0), Vec2(width, height), "rect"))
    return layout


def _paint_factory(layout: Document, scale: float):
    renderer = DocumentRenderer(layout)

    def paint(painter: QPainter) -> None:
        rect = compute_export_rect(layout, "drawing")
        renderer.draw(painter, rect, scale, export_mode=True, include_selection=False)

    return paint


def test_png_size_from_mm_at_dpi_a33(tmp_path: Path, qapp) -> None:
    layout = _layout()
    target = tmp_path / "out.png"
    options = ExportOptions(fmt="png", path=str(target), dpi=300, margin_mm=0.0)
    result = export_document(layout, options, _paint_factory(layout, 300 / 25.4))
    assert result.width_px == 1200
    image = QImage(str(target))
    assert (image.width(), image.height()) == (1200, 600)
    from PIL import Image

    with Image.open(target) as pil_image:
        assert pil_image.info["dpi"][0] == pytest.approx(300, abs=0.01)


def test_svg_is_vector_with_mm_size(tmp_path: Path, qapp) -> None:
    layout = _layout()
    target = tmp_path / "out.svg"
    options = ExportOptions(fmt="svg", path=str(target), dpi=300, margin_mm=0.0)
    export_document(layout, options, _paint_factory(layout, 96 / 25.4))
    text = target.read_text(encoding="utf-8")
    assert "<svg" in text
    assert "mm" in text.split("<svg", 1)[1][:400]
    assert "101.6" in text or "101.600" in text


def test_csv_tables(tmp_path: Path) -> None:
    layout = _layout()
    target = tmp_path / "out.csv"
    export_document(layout, ExportOptions(fmt="csv", path=str(target)), _paint_factory(layout, 1))
    text = target.read_text(encoding="utf-8-sig")
    assert "shape,type,name" in text
    assert "Rect" in text


def test_dxf_entities(tmp_path: Path) -> None:
    layout = _layout()
    target = tmp_path / "out.dxf"
    export_document(layout, ExportOptions(fmt="dxf", path=str(target)), _paint_factory(layout, 1))
    text = target.read_text(encoding="utf-8")
    assert text.startswith("0\nSECTION")
    assert "LWPOLYLINE" in text or "LINE" in text


def test_pdf_is_vector_document(tmp_path: Path, qapp) -> None:
    layout = _layout()
    target = tmp_path / "out.pdf"
    export_document(layout, ExportOptions(fmt="pdf", path=str(target), dpi=300),
                    _paint_factory(layout, 300 / 25.4))
    data = target.read_bytes()
    assert data.startswith(b"%PDF")
    assert len(data) > 1500


def test_transparent_png_keeps_alpha(tmp_path: Path, qapp) -> None:
    layout = _layout()
    target = tmp_path / "transparent.png"
    options = ExportOptions(fmt="png", path=str(target), dpi=150, transparent=True, margin_mm=10.0)
    export_document(layout, options, _paint_factory(layout, 150 / 25.4))
    image = QImage(str(target))
    assert image.hasAlphaChannel()
    assert image.pixelColor(1, 1).alpha() == 0


def test_raster_formats_load(tmp_path: Path, qapp) -> None:
    for fmt in ("jpg", "tiff"):
        layout = _layout()
        target = tmp_path / f"out.{fmt}"
        options = ExportOptions(fmt=fmt, path=str(target), dpi=96)
        result = export_document(layout, options, _paint_factory(layout, 96 / 25.4))
        image = QImage(str(target))
        assert not image.isNull()
        assert (image.width(), image.height()) == (result.width_px, result.height_px)


def test_dxf_has_eof(tmp_path: Path) -> None:
    layout = _layout()
    target = tmp_path / "out.dxf"
    export_document(layout, ExportOptions(fmt="dxf", path=str(target)), _paint_factory(layout, 1))
    assert target.read_text(encoding="utf-8").rstrip().endswith("EOF")


def test_custom_export_bounds(tmp_path: Path) -> None:
    layout = _layout()
    rect = compute_export_rect(
        layout, "custom", custom=(10.0, 20.0, 110.0, 70.0), margin_mm=0.0
    )
    assert (rect.x(), rect.y(), rect.width(), rect.height()) == (10.0, 20.0, 100.0, 50.0)
    result = export_document(
        layout,
        ExportOptions(fmt="png", path=tmp_path / "crop.png", dpi=150, bounds_mode="custom",
                      custom_bounds=(10.0, 20.0, 110.0, 70.0)),
        _paint_factory(layout, 150 / 25.4),
    )
    assert (result.width_px, result.height_px) == (591, 295)


def test_export_skips_layers_with_export_disabled(tmp_path) -> None:
    layout = Layout(name="L")
    layer = layout.layers[0]
    layer.export_enabled = False
    shape = Shape.from_world_rect(Vec2(10, 10), Vec2(80, 60), "rect")
    layout.add_shape(shape)
    path = tmp_path / "hidden.png"
    result = export_document(
        layout,
        ExportOptions(fmt="png", path=str(path), dpi=100),
        lambda painter: DocumentRenderer(layout).draw(
            painter,
            QRectF(0, 0, 100, 80),
            scale=100 / 25.4,
            export_mode=True,
            include_selection=False,
            draw_handles=False,
        ),
    )
    image = QImage(str(path))
    assert not image.isNull()
    pixel = image.pixelColor(image.width() // 2, image.height() // 2)
    assert (pixel.red(), pixel.green(), pixel.blue()) != (220, 230, 241)
    assert result.width_px > 0
