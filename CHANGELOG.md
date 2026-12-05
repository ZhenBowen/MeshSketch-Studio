# Changelog

## [0.1.0] - 2026-12-05

### Added

- Qt main window with stacked project/layers docks, properties dock and canvas.
- World millimetre canvas with Y-up coordinates, pan, zoom, fit and status bar.
- Structured grid mesh with square invariant, rect mode, plate solving, styles,
  refinement and numbering.
- Shape types: rectangle, square, circle, ellipse, line, arrow, polyline, polygon,
  arc and point, with nine-point anchors, rotation and transforms.
- Selection: filters, hit testing, hover/selection colours, rubber band, copies.
- Snapshot undo/redo for document edits.
- Layer model with six independent flags and layer panel.
- `.msketch` JSON persistence, atomic save, validation, autosave manager.
- JSON settings, zh/en translation, light theme, command palette.
- Export: PNG/JPG/TIFF, SVG, PDF, CSV, DXF.
- 39 automated tests across model, IO, export and GUI.

### Notes

- PyInstaller packaging and the remaining phase 3–9 items are tracked in
  `docs/PROGRESS.md`.
