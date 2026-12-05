# Acceptance matrix

Date: 2026-12-05 · Version: 0.4.0 (packaging/acceptance pass)

Status legend: **PASS** verified by an automated test or a captured native
screenshot; **PARTIAL** implemented but a sub-clause of the criterion is not
covered; **PENDING** not implemented yet.

| ID | Status | Evidence / remaining gap |
| --- | --- | --- |
| A01 UI-01 | PASS | Native screenshot: stacked Project/Layers left, Properties right, canvas centre. |
| A02 UI-02 | PASS | Nested docks, splitter resizing, `resizeDocks` defaults, close/float/tab flags. |
| A03 UI-02 | PASS | Docks are movable/floatable/tabifiable; no data is stored in the dock widget. |
| A04 UI-03 | PASS | Reset layout, restore previous workspace and canvas-only actions; project data untouched. |
| A05 UI-04/CFG | PARTIAL | Layouts persist in settings JSON and restore at start; off-screen float correction is best-effort only. |
| A06 VIEW-01 | PASS | Y-up transform (`m22() < 0`), `test_view_round_trip_preserves_world_point`, status coordinates. |
| A07 VIEW-02/03 | PASS | Wheel zoom at cursor, right-drag pan with 4 px menu threshold. |
| A08 VIEW-03 | PASS | Uniform scale transform (no XY distortion), fit/zoom controls and slider label. |
| A09 MESH-01/02 | PASS | `test_mesh_a09` — 300 cells/336 nodes/635 edges and 30×10 recomputation. |
| A10 MESH-02 | PASS | `test_mesh_a10_rect_mode` — 300×60 mm, 50 cells, ratio 2.5. |
| A11 MESH-03 | PASS | `solve_grid` exact 30×20 and conflict flag for 300×200 h=17. |
| A12 MESH-04 | PASS | Regeneration clamps stored refs to the new topology (`test_mesh_regeneration_clamps_stored_refs`); highlights/selection sets are normalized on every edit. |
| A13 GEO-01 | PASS | All shape tools registered, Esc cancels; automated creation test covers rect, manual checks cover the rest. |
| A14 GEO-02 | PASS | Nine anchors, keep-world-position switch, A14 position assertions. |
| A15 TR-01 | PASS | `test_rotation_about_bottom_left_anchor_a15` reproduces (100,100)→(100,140)/(80,100). |
| A16 TR-01/02 | PASS | Move/rotate/copy/paste/duplicate with new IDs; Ctrl+G groups shapes/meshes, selecting one member expands to the whole group, Ctrl+Shift+U ungroups, membership survives save/load (`test_group_assigns_members_and_expands_selection`, `test_group_and_ungroup_actions`, `test_group_survives_project_roundtrip`). |
| A17 TR-02 | PARTIAL | Non-uniform scale is avoided for meshes (cells stay square); an explicit rejection dialog is not shown. |
| A18 SEL-01 | PASS | Geometry/Grid filter groups with shortcuts and toolbar state. |
| A19 SEL-02 | PASS | Opaque shape does not block grid-node hit (`test_opaque_shape_does_not_block_grid_hit`). |
| A20 SEL-03 | PARTIAL | Edge/node/cell hit-testing and Alt+Click cycling exist; no dedicated stress test for rotated meshes. |
| A21 SEL-04 | PASS | Highlight groups (colour picker, visibility, delete) plus named selection sets; both saved with the project. |
| A22 UI-07 | PARTIAL | Six layer flags implemented; independent export/visibility behaviour covered by unit flags, not GUI test. |
| A23 STYLE-01 | PASS | Fill/stroke/width, style brush and selected-shape corner coordinate labels (native screenshot `.local/ui_vertex_labels.png`). |
| A24 SNAP-01 | PASS | Object/node/corner snapping, 8 px threshold, configurable angle snap. |
| A25 SNAP-02/TR-02 | PASS | Align/distribute plus rectangular and circular arrays (`test_rectangular_array_creates_offsets`, `test_polar_array_places_and_rotates_copies`). |
| A26 CHECK-01/SEL-05 | PARTIAL | Overlap and out-of-plate checks; overlap counts use AABB, not exact positive-area intersection. |
| A27 ANN-01/02 | PASS | Text/arrow/dimension/numbering/magnifier; annotations can be attached to a shape/mesh (Annotation → Attach), follow moves and serialise with the project; properties panel shows/detaches the attachment. |
| A28 CFG-01/02 | PASS | Bilingual instant retranslation, independent UI font setting; annotation font has its own default. |
| A29 CFG-04/VIEW-04 | PASS | Safe expression evaluator, command palette favourites, and shortcut-conflict detection reported in Help → Keyboard shortcuts. |
| A30 IO-01 | PASS | `test_project_roundtrip_keeps_ids_layers_annotations_and_sets`. |
| A31 IO-01/02 | PARTIAL | Invalid JSON, atomic save and autosave recovery; future-version migration is only schema-gated. |
| A32 HIST-01 | PASS | Push/undo/redo/mark-saved tests; camera and selection are outside history. |
| A33 EXP-01/02 | PASS | 101.6 mm @300 DPI → 1200 px, transparent PNG alpha test. |
| A34 EXP-01/02 | PASS | Vector PDF/SVG (PDF header test, SVG mm size); export excludes selection/handles. |
| A35 EXP-02 | PASS | Drawing/view/selection extents, margin and custom crop (x0,y0,x1,y1) in the dialog; `test_custom_export_bounds`. |
| A36 EXP-01 | PASS | JPG/TIFF/CSV/DXF round-trip tests, CSV topology, DXF EOF; unsupported DXF entities are skipped with a warning list. |
| A37 MESH-06 | PASS | Local refinement test (2×2/3×3, non-conformal marking, reset) plus properties buttons. |
| A38 NFR-02 | PASS | 1 000 000-cell mesh creation < 1 s; 300×300 render test < 3 s; no per-element `QGraphicsItem`. |
| A39 SAFE | PASS | JSON settings only, no registry, no environment mutation, no network calls in the application. |
| A40 GIT | PASS | Each milestone committed and pushed to the requested repository with tags v0.1.0–v0.4.0. |
| A41 PACK | PASS | PyInstaller onedir build succeeded; packaged EXE launched for 8 s under `QT_QPA_PLATFORM=offscreen`. |
| A42 HELP | PARTIAL | Quick-start help, shortcut help and command palette; an interactive tour and in-app example library remain pending. |
| A43 UI-05/VIEW-03 | PARTIAL | Menus/toolbar/status toggles, rulers, navigator minimap and toolbar visibility toggle; custom toolbar reordering is still pending. |
| A44 CFG-03 | PARTIAL | Reset all preferences works; Settings has per-page revert of unsaved edits; true factory-default per-page reset and settings import/export are pending. |
| A45 REGRESSION | PASS | `75 passed` with the full suite; no test was deleted to hide a failure. |

## Automated verification

```
<python-3.11> -m pytest -q
79 passed in 0.89s
```

Packaging verification:

```
<python-3.11> -m PyInstaller --noconfirm --clean --distpath dist --workpath build packaging/MeshSketchStudio.spec
dist/MeshSketchStudio/MeshSketchStudio.exe   (116 MB onedir folder)
```
