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


def _rows(path: Path) -> list[list[str]]:
    import csv

    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.reader(handle))


def test_csv_tables(tmp_path: Path) -> None:
    """EXP-01: CSV is written as separate tables with mesh_id and connectivity."""
    from meshsketch_studio.core.document import HighlightGroup, Ref, SelectionSet
    from meshsketch_studio.core.mesh import Mesh

    layout = _layout()
    mesh = Mesh(nx=2, ny=2, dx=10.0, dy=10.0)
    layout.add_mesh(mesh)
    layout.selection_sets.append(
        SelectionSet(id="ss", name="Cells", refs=[Ref.cell(mesh.id, 0, 0)])
    )
    layout.highlights.append(
        HighlightGroup(id="hg", name="Marked", refs=[Ref.cell(mesh.id, 1, 1)])
    )

    target = tmp_path / "out.csv"
    result = export_document(layout, ExportOptions(fmt="csv", path=str(target)),
                             _paint_factory(layout, 1))
    folder = result.path
    assert folder.is_dir()

    nodes = _rows(folder / "nodes.csv")
    assert nodes[0] == ["mesh_id", "mesh_name", "node_id", "i", "j", "x", "y", "unit"]
    assert len(nodes) == 1 + (mesh.nx + 1) * (mesh.ny + 1)
    assert nodes[1][0] == mesh.id

    cells = _rows(folder / "cells.csv")
    assert cells[0][:8] == ["mesh_id", "cell_id", "i", "j",
                            "node_0", "node_1", "node_2", "node_3"]
    assert len(cells) == 1 + mesh.nx * mesh.ny
    # Cell (0,0) connects its four corners counter-clockwise (MESH-01).
    assert cells[1][4:8] == ["N0,0", "N1,0", "N1,1", "N0,1"]

    edges = _rows(folder / "edges.csv")
    assert edges[0][:7] == ["mesh_id", "edge_id", "kind", "i", "j", "start", "end"]
    assert len(edges) == 1 + mesh.hedge_count + mesh.vedge_count

    shapes = (folder / "shapes.csv").read_text(encoding="utf-8-sig")
    assert "shape_id,type,name,params" in shapes
    assert "Rect" in shapes

    assert "Cells" in (folder / "selection_sets.csv").read_text(encoding="utf-8-sig")
    assert "Marked" in (folder / "highlights.csv").read_text(encoding="utf-8-sig")


def test_csv_rotated_mesh_uses_world_coordinates(tmp_path: Path) -> None:
    """A36: a 90 degree rotated grid must export correct world coordinates."""
    from meshsketch_studio.core.mesh import Mesh

    layout = Document()
    mesh = Mesh(nx=1, ny=1, dx=10.0, dy=10.0)
    mesh.origin = Vec2(0.0, 0.0)
    mesh.rotation = 90.0
    layout.add_mesh(mesh)

    result = export_document(layout, ExportOptions(fmt="csv", path=str(tmp_path / "rot.csv")),
                             _paint_factory(layout, 1))
    nodes = {row[2]: (float(row[5]), float(row[6]))
             for row in _rows(result.path / "nodes.csv")[1:]}
    # cos(90 deg) is not exactly zero in binary floating point, so compare
    # numerically; the export keeps full precision rather than rounding.
    assert nodes["N0,0"] == pytest.approx((0.0, 0.0), abs=1e-9)
    assert nodes["N1,0"] == pytest.approx((0.0, 10.0), abs=1e-9)
    assert nodes["N0,1"] == pytest.approx((-10.0, 0.0), abs=1e-9)


def test_csv_ids_do_not_collide_between_meshes(tmp_path: Path) -> None:
    from meshsketch_studio.core.mesh import Mesh

    layout = Document()
    first = Mesh(nx=1, ny=1, dx=10.0, dy=10.0)
    second = Mesh(nx=1, ny=1, dx=20.0, dy=20.0)
    layout.add_mesh(first)
    layout.add_mesh(second)

    result = export_document(layout, ExportOptions(fmt="csv", path=str(tmp_path / "two.csv")),
                             _paint_factory(layout, 1))
    mesh_ids = {row[0] for row in _rows(result.path / "nodes.csv")[1:]}
    assert mesh_ids == {first.id, second.id}


def test_dxf_entities(tmp_path: Path) -> None:
    layout = _layout()
    target = tmp_path / "out.dxf"
    export_document(layout, ExportOptions(fmt="dxf", path=str(target)), _paint_factory(layout, 1))
    text = target.read_text(encoding="utf-8")
    assert text.startswith("0\nSECTION")
    assert "LWPOLYLINE" in text or "LINE" in text


def test_pdf_is_vector_document(tmp_path: Path, qapp) -> None:
    layout = _layout()
    for shape in layout.shapes:            # filled, so the page has real content
        shape.style.fill_enabled = True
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


def test_content_switches_change_what_is_painted(tmp_path: Path) -> None:
    """EXP-02: turning content off must change the exported pixels."""
    from meshsketch_studio.core.mesh import Mesh

    layout = Document()
    layout.add_mesh(Mesh(nx=4, ny=4, dx=10.0, dy=10.0))
    # Keep the shape away from the mesh so neither hides the other.
    layout.add_shape(Shape.from_world_rect(Vec2(60, 60), Vec2(100, 100), "rect"))

    def render(**kwargs) -> int:
        renderer = DocumentRenderer(layout)
        image = QImage(400, 400, QImage.Format.Format_ARGB32)
        image.fill(0xFFFFFFFF)
        painter = QPainter(image)
        renderer.draw(painter, QRectF(-10, -10, 120, 120), 3.0, export_mode=True, **kwargs)
        painter.end()
        # Count non-white pixels as a cheap "something was drawn" measure.
        return sum(1 for y in range(0, 400, 2) for x in range(0, 400, 2)
                   if image.pixelColor(x, y).name() != "#ffffff")

    everything = render(include_meshes=True, include_shapes=True)
    no_meshes = render(include_meshes=False, include_shapes=True)
    no_shapes = render(include_meshes=True, include_shapes=False)
    nothing = render(include_meshes=False, include_shapes=False)

    assert everything > no_meshes > nothing
    assert everything > no_shapes > nothing
    assert nothing == 0
