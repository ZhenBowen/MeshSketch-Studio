# Progress

Status legend: **[x]** implemented and covered by tests, **[~]** implemented but
not yet fully verified or partial, **[ ]** pending.

Milestone v0.1.0 covers phases 0–2 (environment, architecture, canvas, mesh);
v0.2.0 added annotations/presets, v0.3.0 added transform operations,
expressions and triangular split display, and v0.4.0 added the searchable
preferences centre, command favourites, mesh style editing and export presets;
v0.5.0 adds refinement controls, packaging verification and the A01–A45
acceptance matrix; v0.6.0 added arrays/custom crop; v0.7.0 added reference
clamping and vertex labels; v0.8.0 added object groups and annotation
attachment; v0.9.0 adds permanent highlight groups, canvas rulers, a navigator
minimap, shortcut-conflict reporting and per-page settings revert.

## Phase 0 — Environment and skeleton [x]

- Python 3.11 interpreter recorded in `.local/python-path.txt` (git-ignored).
- Local Git repository on `main`, remote `origin` configured.
- Launch scripts, environment checker, dependency manifests, `.gitignore`.
- Real nested dock window builds and runs on Windows.

## Phase 1 — Workspace shell [x]

- UI-01: project/layers docked left (stacked vertically), properties immediately
  to their right, graphics canvas at the centre.
- UI-02: docks are movable, floatable, closable and tabbable.
- UI-03: workspace layout is saved/restored; canvas-only mode and reset-layout
  action exist. Full “reset all preferences” panel is **[ ]**.
- UI-05: File/Edit/Geometry/Selection/Transform/Annotation/View/Settings/Help
  menus are present.
- UI-06/07: project tree, layers with six independent flags.
- UI-08: dynamic properties panel for mesh/shape/annotation.
- UI-04 workspace presets: **[x]** COMSOL/full/mesh/research/canvas/dual, plus layout save/restore.

## Phase 2 — Canvas and structured mesh [x]

- VIEW-01: world mm, X right, Y up, bottom-left origin, status coordinates.
- VIEW-02: right-drag pan, right-click menu after 4 px, wheel zoom at cursor.
- VIEW-03: fit, zoom in/out, 100 %, zoom to selection.
- MESH-01: explicit topology `nx*ny`, `(nx+1)(ny+1)`, shared canonical edges.
- MESH-02: square hard invariant, rect mode independent dx/dy.
- MESH-03: count and plate strategies in the mesh dialog.
- MESH-04: origin/rotation/count/cell-size edits, `topology_revision`.
- MESH-05: mesh styles (fill, line, outer border, nodes, numbering).
- MESH-06: local refinement (2×/3×) rendered and marked.
- MESH-07: triangular split display **[x]** with alternating diagonals and toggle.
- NFR: no per-element QGraphicsItems; 1000 × 1000 model creation is cheap.

## Phase 3 — Geometry [x]

- Rect/square/circle/ellipse/triangle/polygon/point/line/polyline/arc shapes.
- Drag creation, multi-click polyline/polygon, three-click arc, precise fields
  through properties, anchor and rotation math.
- GEO-02 nine-point anchors with keep-world-position behaviour.
- Transform: **[x]** move, rotate around arbitrary centre, scale via resize handles
  (select-tool handle press switches tool), duplicate/copy/cut/paste with fresh IDs.
- Align/distribute/mirror/uniform scale: **[x]** via the Transform menu.

## Phase 4 — Selection and highlight [x]

- Filters for geometry/grid (G cycles modes, 1/2/3), default geometry+object.
- Opaque shape never blocks grid hit testing (A11 test).
- Hover/selected/permanent highlight are separate renderer states with colours.
- Rubber band with Shift add, Alt cycle, 6 px tolerance.
- Named selection sets: **[x]** save/restore/delete from the Selection menu.
- Permanent highlight groups: **[x]** colour, add/toggle/delete, saved with the
  project, drawn independently from the selection overlay.
- Object groups: **[x]** Ctrl+G / Ctrl+Shift+U, group selection expands on click.

## Phase 5 — Style, snap, layers, annotation [~]

- Per-object styles (fill, stroke colour/width, dash, markers) and mesh styles.
- Snap to nodes/anchors/vertices, grid snap, 15° angle snap, alignment guides in
  the snap engine; visual guide drawing is basic.
- Layers support six independent flags.
- Annotations: **[x]** all five kinds are created from the canvas (text/numbering
  click; arrow/dimension/magnifier drag) and edited in the properties panel.
- Measurement/overlap checks: **[x]** bounds measurement, overlapping shapes and
  outside-plate checks (Geometry → Check geometry).

## Phase 6 — Settings, i18n, project IO [x]

- JSON settings, zh/en live switch, searchable command palette.
- `.msketch` save/load, schema version, validation, atomic save, `.bak` backup.
- Autosave manager with configurable interval and backup pruning.
- Fourteen-category searchable settings dialog with per-page revert of unsaved
  edits and JSON-only storage.
- Safe arithmetic expressions in numeric fields: **[x]** (`20*5`, `100/3`).

## Phase 7 — Export [x]

- PNG/JPG/TIFF with physical size/DPI and optional transparency.
- SVG/PDF vector export with millimetre page size.
- CSV tables for meshes/edges/cells and shapes/annotations.
- DXF R2000 ASCII export.
- Export dialog with format, path, DPI, extent and margin.

## Phase 8 — Extras [x]

- Rulers, navigator minimap, toolbar/ruler toggles, shortcut-conflict
  reporting, movable/persisted toolbar, quick-start tour and example library
  are done.

## Phase 9 — Packaging and release [x]

- 107 tests, PyInstaller onedir build verified and smoke-launched, versions
  tagged through v1.0.1; `v1.0.0` marks the consolidated release and `v1.0.1`
  closes the final acceptance gaps.
- A01–A45 status is recorded in `docs/ACCEPTANCE.md`; all 45 rows are PASS,
  each backed by an automated test or a native screenshot.
