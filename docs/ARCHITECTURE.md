# Architecture

## Overview

MeshSketch Studio is a single-window Qt application. The document model is pure
Python with no Qt dependencies; the canvas and UI observe it through snapshot
undo and explicit refresh calls.

```
main window (PySide6)
├── CanvasView (QGraphicsView)
│   ├── DocumentItem (single QGraphicsItem)
│   ├── DocumentRenderer (painter based, shared with export)
│   └── ToolManager → Select / CreateShape / Resize / Rotate
├── ProjectPanel    (left, stacked with LayersPanel)
├── LayersPanel     (left)
├── PropertiesPanel (right)
└── dialogs         (mesh, export, settings, command palette)
        │
        ▼
core: Project → Layout → Mesh / Shape / Annotation / Layer
services: settings, i18n, persistence, export, DXF, paths
```

## Design rules

- **World coordinates**: millimetres, X right, Y up, origin bottom-left. The
  viewport applies `QTransform(scale, 0, 0, -scale, 0, 0)` so scene Y increases
  upward. Export painters use an ordinary unflipped painter and world millimetres.
- **Single canvas item**: the whole drawing is painted by one `QGraphicsItem`
  using `DocumentRenderer`. This keeps 1000 × 1000 meshes interactive because no
  per-element Qt items exist; hit testing is mathematical against the model.
- **Parameterised mesh**: a `Mesh` stores `nx, ny, dx, dy, origin, rotation`,
  counts and styles, not dense arrays. Node/edge/cell queries are computed on
  demand and are O(1) for hit testing.
- **Snapshot undo**: `UndoStack` stores before/after JSON-compatible dicts of the
  active layout. Operations are cheap because the model is compact.
- **Layers are independent**: visibility, edit lock, selectability, opacity and
  export participation are separate flags. The canvas honours each flag
  independently (opaque shapes never hide grid hits).
- **Stacking order is global**: every mesh, shape, highlight group and
  annotation sits in one bottom-to-top sequence (`Layout.stack`) that the
  renderer and the export paint in. Layers do not decide occlusion, so a
  shape can be put above a highlight although they are on different layers.

## Coordinate changes for shapes

Each `Shape` keeps a world anchor `pos`, a local point list around the anchor, a
rotation and an `anchor` key. Changing the anchor with `keep_position=True`
recomputes local points and `pos` so the world outline does not move. Assigning a
world anchor updates `pos` only; local points are unchanged.

`set_anchor(key, keep_position=True)` uses `local_anchor(key)` before and after the
change; the difference is subtracted from local points and added to `pos`.

## Export pipeline

`export_document(layout, options, paint, viewport)` builds an export rectangle in
world millimetres, delegates painting to the caller (normally
`view.renderer.draw(..., export_mode=True)`), and saves:

- PNG/JPG/TIFF through `QImage` + Pillow (DPI metadata),
- SVG through `QSvgGenerator` with millimetre width/height,
- PDF through `QPdfWriter` at the requested DPI,
- CSV and DXF as text formats.

Physical size is authoritative: `px = round(mm / 25.4 * dpi)`, e.g. 101.6 mm at
300 DPI is exactly 1200 px.

## Persistence

`.msketch` files are UTF-8 JSON with `schema_version`, app metadata, timestamp and
the full project. Loads validate the payload, reject non-finite numbers, enforce
size limits and run `Project.validate()`. Saves are atomic (temporary file +
replace) and may keep a `.bak`. Autosave snapshots live outside the repository and
are pruned to the configured number of backups.
