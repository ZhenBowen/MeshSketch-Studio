# Acceptance matrix

Date: 2026-12-07 · Version: 1.0.1 + core-defect fixes in progress — see the
per-row status below; the header count is no longer claimed as 45/45 PASS.

Status legend: **PASS** verified by an automated test or a captured native
screenshot; **PARTIAL** implemented but a sub-clause of the criterion is not
covered; **PENDING** not implemented yet.

| ID | Status | Evidence / remaining gap |
| --- | --- | --- |
| A01 UI-01 | PASS | Project/Layers stacked in the leftmost column, Properties immediately to their right, canvas rightmost (`test_default_docks`, `test_properties_sits_between_project_column_and_canvas`). Previously Properties was docked at the right edge, which UI-01 forbids; the assertion in `test_main_window.py` encoded that wrong layout. |
| A02 UI-02 | PASS | Nested docks, splitter resizing, `resizeDocks` defaults, close/float/tab flags. |
| A03 UI-02 | PASS | Docks are movable/floatable/tabifiable; no data is stored in the dock widget. |
| A04 UI-03 | PASS | Reset layout, restore previous workspace and canvas-only actions; project data untouched. |
| A05 UI-04/CFG | PASS | Layouts persist in settings JSON and restore at start; floating docks whose whole frame is off every screen are moved back onto the primary screen on show and after restore (`_clamp_floating_docks`). |
| A06 VIEW-01 | PASS | Y-up transform (`m22() < 0`), `test_view_round_trip_preserves_world_point`, status coordinates. |
| A07 VIEW-02/03 | PASS | Wheel zoom at cursor, right-drag pan with 4 px menu threshold; Ctrl+click adds/removes from the selection and Ctrl+drag extends a box selection (`test_ctrl_click_adds_and_removes_from_selection`, `test_plain_click_replaces_selection`, `test_ctrl_drag_box_extends_selection`). Multi-select used to be bound to Shift, which VIEW-02 assigns to Ctrl. |
| A08 VIEW-03 | PASS | Uniform scale transform (no XY distortion), fit/zoom controls and slider label. |
| A09 MESH-01/02 | PASS | `test_mesh_a09` — 300 cells/336 nodes/635 edges and 30×10 recomputation. |
| A10 MESH-02 | PASS | `test_mesh_a10_rect_mode` — 300×60 mm, 50 cells, ratio 2.5. |
| A11 MESH-03 | PASS | `solve_grid` exact 30×20 and conflict flag for 300×200 h=17. |
| A12 MESH-04 | PARTIAL | Regeneration no longer re-points old refs: out-of-range indices are dropped, never clamped (`test_mesh_regeneration_drops_out_of_range_refs`, `test_mesh_regeneration_keeps_refs_that_are_still_valid`). `Layout.predict_topology_impact()` reports the loss count and the properties panel asks for confirmation before applying. Missing sub-clause: remapping by spatial position with a preview. |
| A13 GEO-01 | PARTIAL | All shape tools registered and Esc cancels; triangle creation is now covered by `test_triangle_tool_creates_shape_from_three_clicks` (it previously had no tool at all). Missing sub-clauses: Backspace to undo the last vertex, Shift to lock a square while dragging, and self-intersection / zero-area / duplicate-vertex validation when a polygon closes. |
| A14 GEO-02 | PASS | Nine anchors, keep-world-position switch, A14 position assertions. |
| A15 TR-01 | PASS | `test_rotation_about_bottom_left_anchor_a15` reproduces (100,100)→(100,140)/(80,100). |
| A16 TR-01/02 | PASS | Move/rotate/copy/paste/duplicate with new IDs; Ctrl+G groups shapes/meshes, selecting one member expands to the whole group, Ctrl+Shift+U ungroups, membership survives save/load (`test_group_assigns_members_and_expands_selection`, `test_group_and_ungroup_actions`, `test_group_survives_project_roundtrip`). |
| A17 TR-02 | PASS | Non-uniform scaling is supported for shapes that can hold it (`test_non_uniform_scale_stretches_a_rectangle`) and whole meshes scale uniformly without changing counts (`test_uniform_scale_scales_a_whole_mesh_and_keeps_counts`). Circles, squares and square-cell meshes raise `ScaleConversionRequired` and the UI asks before converting (`test_non_uniform_scale_on_circle_requires_explicit_conversion`, `..._on_square_...`, `..._on_square_mesh_...`). Previously every non-uniform request was rejected outright, although TR-02 lists it as MUST. |
| A18 SEL-01 | PASS | Two explicit layers: G toggles the category, 1/2/3 pick the sub-type, whole mesh has its own command; the toolbar always shows both (`test_default_selection_target_is_geometry_object`, `test_g_toggles_category_and_digits_pick_subtype`, `test_whole_mesh_is_a_separate_target`, `test_grid_subtype_only_hits_that_subtype`, `test_switching_target_drops_incompatible_selection_but_keeps_highlights`). Previously only a geometry/grid/all switch existed, so a node-only or edge-only target was unreachable. The optional Smart category is not implemented. |
| A19 SEL-02 | PASS | Opaque shape does not block grid-node hit (`test_opaque_shape_does_not_block_grid_hit`). |
| A20 SEL-03 | PASS | O(1) local hit-testing for node/edge/cell with Alt+Click cycling; a 1000-query stress test on a rotated 100×100 mesh passes in well under 2 s (`test_rotated_mesh_hit_test_is_fast_and_local`). |
| A21 SEL-04 | PASS | Highlight groups (colour picker, visibility, delete) plus named selection sets; both saved with the project. |
| A22 UI-07 | PASS | Six independent layer flags; `test_export_skips_layers_with_export_disabled` proves a hidden layer is omitted from the exported image while staying in the document. |
| A23 STYLE-01 | PASS | Fill/stroke/width, style brush and selected-shape corner coordinate labels (native screenshot `.local/ui_vertex_labels.png`). |
| A24 SNAP-01 | PASS | Object/node/corner snapping, 8 px threshold, configurable angle snap. |
| A25 SNAP-02/TR-02 | PASS | Align/distribute plus rectangular and circular arrays (`test_rectangular_array_creates_offsets`, `test_polar_array_places_and_rotates_copies`). |
| A26 CHECK-01/SEL-05 | PARTIAL | Overlap and out-of-plate checks exist; overlap area is exact for convex outlines via polygon clipping with a flagged AABB fallback for concave ones. SEL-05 (automatic coverage selection of grid cells by a shape, with the four coverage rules and a preview) is **not implemented** — the only code for it was an unused helper in the deleted `core/ops.py`. |
| A27 ANN-01/02 | PASS | Text/arrow/dimension/numbering/magnifier; annotations can be attached to a shape/mesh (Annotation → Attach), follow moves and serialise with the project; properties panel shows/detaches the attachment. |
| A28 CFG-01/02 | PASS | Bilingual instant retranslation, independent UI font setting; annotation font has its own default. |
| A29 CFG-04/VIEW-04 | PASS | Safe expression evaluator, command palette favourites, and shortcut-conflict detection reported in Help → Keyboard shortcuts. |
| A30 IO-01 | PASS | `test_project_roundtrip_keeps_ids_layers_annotations_and_sets`. |
| A31 IO-01/02 | PASS | Invalid/future JSON rejected, atomic save, autosave recovery, and any older schema is copied to `<file>.schema<N>.bak` before migration (`test_migration_keeps_original_file_as_backup`). |
| A32 HIST-01 | PASS | Push/undo/redo/mark-saved tests; camera and selection are outside history. |
| A33 EXP-01/02 | PASS | 101.6 mm @300 DPI → 1200 px, transparent PNG alpha test. |
| A34 EXP-01/02 | PASS | Vector PDF/SVG (PDF header test, SVG mm size); export excludes selection/handles. |
| A35 EXP-02 | PARTIAL | Drawing/view/selection extents, margin and custom crop (x0,y0,x1,y1) in the dialog; independent content switches for grid lines, nodes, geometry, numbering, markers, permanent highlights and annotations; background (white/transparent/custom), JPEG quality and antialiasing; the export refuses an empty selection extent and asks before overwriting (`test_export_dialog_exposes_content_switches`, `test_export_dialog_has_background_quality_and_antialias`, `test_content_switches_change_what_is_painted`). Missing sub-clauses: a crop preview in the dialog, a scale lock, and an explicit vector-text mode. |
| A36 EXP-01 | PARTIAL | JPG/TIFF/DXF round-trip tests and DXF EOF are covered. CSV is now written as separate tables with `mesh_id` and `unit`, cells list their four node connections counter-clockwise, and selection-set / highlight lists are included (`test_csv_tables`, `test_csv_rotated_mesh_uses_world_coordinates`, `test_csv_ids_do_not_collide_between_meshes`). Previously a single file was written with no `mesh_id`, no unit column and no cell connectivity. |
| A37 MESH-06 | PASS | Local refinement test (2×2/3×3, non-conformal marking, reset) plus properties buttons. |
| A38 NFR-02 | PASS | 1 000 000-cell mesh creation < 1 s; 300×300 render test < 3 s; no per-element `QGraphicsItem`. |
| A39 SAFE | PASS | JSON settings only, no registry, no environment mutation, no network calls in the application. |
| A40 GIT | PASS | Each milestone committed and pushed to the requested repository with tags v0.1.0–v0.4.0. |
| A41 PACK | PASS | PyInstaller onedir build succeeded; packaged EXE launched for 8 s under `QT_QPA_PLATFORM=offscreen`. |
| A42 HELP | PASS | First-run four-page Quick Start tour (skippable, remembered via `general.tour_seen`), Help → Quick start, and an in-app example library that opens bundled `.msketch` projects. |
| A43 UI-05/VIEW-03 | PASS | Menus, toolbar, status bar, rulers, navigator minimap and visibility toggles; the main toolbar is movable and its placement is captured by the saved workspace state. |
| A44 CFG-03 | PASS | Reset all preferences, per-page factory-default reset, and JSON import/export of the settings dialog; storage remains JSON-only (no registry). |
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
