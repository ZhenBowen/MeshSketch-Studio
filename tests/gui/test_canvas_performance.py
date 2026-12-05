from __future__ import annotations

import time

from PySide6.QtCore import QRectF
from PySide6.QtGui import QImage, QPainter

from meshsketch_studio.canvas.renderer import DocumentRenderer
from meshsketch_studio.core.document import Document
from meshsketch_studio.core.mesh import Mesh


def test_three_hundred_square_mesh_renders_quickly(qapp) -> None:
    layout = Document()
    layout.add_mesh(Mesh(nx=300, ny=300, dx=1.0, dy=1.0))
    renderer = DocumentRenderer(layout)
    image = QImage(1200, 1200, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(0xFFFFFFFF)
    painter = QPainter(image)
    started = time.perf_counter()
    renderer.draw(painter, QRectF(*layout.content_bounds()), 1200 / 300, export_mode=True, include_selection=False)
    painter.end()
    elapsed = time.perf_counter() - started
    assert elapsed < 3.0
