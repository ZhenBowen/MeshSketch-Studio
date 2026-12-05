# MeshSketch Studio

Interactive 2D mesh and geometry editor for scientific illustrations. Draw explicit
geometry, generate structured grids, annotate, and export publication-ready PNG,
SVG, PDF, JPG, TIFF, CSV and DXF.

交互式二维网格与几何绘图工具，用于科研示意图。支持显式几何编辑、结构化网格、
标注与高质量导出（PNG / SVG / PDF / JPG / TIFF / CSV / DXF）。

## Status

Milestone **v0.1.0** — phases 0–2 implemented and verified (workspace shell, canvas,
structured mesh). Geometry creation, selection, styling, settings, persistence and
export are implemented; later phases remain in progress.

## Requirements

- Windows 10/11
- Python 3.11 (64-bit)
- PySide6 6.6.x, Pillow 10+

## Run from source

```bat
run.bat
```

or

```bat
set PYTHONPATH=src
python -m meshsketch_studio
```

`run.bat` reads the interpreter path from `.local\python-path.txt` when present, or
from the `MESHSKETCH_PYTHON` environment variable, and falls back to `python`.

## Tests

```bat
test.bat
```

The suite covers the mesh topology rules, geometry math, undo, document IO,
export sizes and GUI interactions.

## Layout

```
src/meshsketch_studio/
  core/        document, mesh, entities, styles, selection, undo, snapping
  canvas/      QGraphicsView canvas, renderer, interaction tools
  ui/          main window, docks, dialogs, theme
  services/    settings, i18n, persistence, export, DXF
tests/         unit and GUI tests
docs/          architecture, decisions, progress, test report
examples/      sample drawings
```

## Data & privacy

Projects are UTF-8 JSON files (`.msketch`). User settings live in the per-user
application data directory; logs and autosaves are kept outside the repository.
No telemetry, no network calls, no registry writes.

## License

Proprietary — license to be chosen by the project owner.
