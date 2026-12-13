# Changelog

## [Unreleased]

### Second review pass (2026-12-14)

- Names written by older versions are recognised and shown in the current
  language: shape-owned highlight groups (`高亮组_Rect`) and groups made by
  "highlight the selection" (`高亮 1`).
- The layer box, the annotation attachment, the layout tabs and menu, the
  selection-set menu, the canvas legend, the highlight status text and the
  rename dialog now show names in the current language.
- A section's open/closed state is kept under its translation key, so it
  survives a change of language.
- Confirming the rename dialog without a change no longer renames the group
  to "… 2".
- A shape that gets a highlight group starts open in the tree, and a search
  no longer leaves branches open after it is cleared.
- Shift snaps the final angle to a multiple of 15°, not the amount turned.
- A number the user is typing is not overwritten by a drag on the canvas.
- Once a project is saved, the window title shows the file name as chosen
  (it is no longer run through the default-name translation).
- A highlight colour that is not a colour in a file falls back to `#FF7700`.
- The "只描边" style preset applied the filled preset; it is an outline now.

### Tests

- 240 passing (was 237).

### Found by walking the flows again (2026-12-14)

- **Opening a project showed the wrong layout.** With something already on the
  canvas, `文件 → 打开` (and `文件 → 新建`) attached the old layout to the newly
  opened project and made it the active one, so the canvas did not change to
  the opened file; from a freshly started window it showed the empty project
  instead. Found by a whole-session flow: draw, highlight, rotate, restack,
  recolour, save, reopen in a second window.
- **Escape during a canvas rotation left the shape rotated** with no undo
  step. The shape is put back now and the properties panel re-synced.
- **Leaving a name field without changing it renamed the object.** The field
  shows the default name in the current language, and that translation was
  written back as the name. A text field is only applied when its content
  really changed.

### Tests

- 237 passing (was 233): the whole session end to end, the rotate button on a
  rotated shape and on a point, Escape during a rotation, opening a project
  from a window that already shows another one, and the name field.

### Fixes from the 2026-12-14 review (properties panel)

- **A section no longer closes itself.** Ticking a box inside 填充 (or any
  other section) rebuilt the whole panel, and the section came back collapsed.
  Sections now remember whether the user left them open or closed, and they
  all start open.

### Tests

- 233 passing (was 232): sections start open, stay open when a control inside
  them is used, and stay closed or open as the user leaves them.

### Fixes from the 2026-12-14 review (colours and defaults)

- **New colour dialog** wherever a colour is chosen (properties panel, style
  menu, highlight commands): a fixed palette of nine columns
  (红 橙 黄 绿 青 蓝 紫 灰 黑), six steps each from light to dark, and a separate
  "recently used" row of ten. A colour picked anywhere is remembered in the
  settings file and offered in every other colour field, also after a restart;
  the fixed palette never changes. "更多颜色…" still opens the system picker.
- **Defaults**: new shapes have no fill and a 1 mm line; highlight groups,
  plain and shape-owned, start at `#FF7700`; a new mesh is black with dashed
  inner lines (their width is unchanged) and a black 1 mm border. Objects
  already in saved projects are untouched.

### Tests

- 232 passing (was 225): the palette, recent colours remembered, capped and
  shared between the properties panel and the tree, defaults of new objects.

### Fixes from the 2026-12-14 review (language)

- **Default names are shown in the current language.** A new circle was called
  `Circle`, a mesh `Mesh` and a layout `Layout 1` whatever the language. The
  project file still stores a language-neutral default; the tree, the
  properties panel, the layer table and the window title now show 圆 / 网格 /
  布局 1 in Chinese and Circle / Mesh / Layout 1 in English, and switching the
  language switches them. A name the user typed is never touched, and names
  already stored in Chinese (高亮组 1, 平板 / 背景) are shown in English when
  the language is English (`services/naming.py`).
- **Interface text that had no translation**: the drawing tools' status hints,
  "Shape created", the shortcuts list, the About text, the status bar's object
  counts, the command palette, the mesh dialog's "Strategy", the navigator
  tooltip, annotation kinds in the tree and the properties panel, and the undo
  label that flashes in the status bar (Move → 移动, Mesh style → 网格样式).

### Tests

- 225 passing (was 218): name localisation in both languages, undo labels,
  every key present in both tables, and a flow that switches the language and
  checks the tree, the title, the status bar and the tool hints.

### Fixes from the 2026-12-14 review (selection and rotation)

- **A selected shape is no longer tinted.** Selecting used to paint a
  translucent layer over the shape and its outline. The shape is now left
  exactly as it is; the dashed frame, its handles and the corner coordinates
  show that it is selected. Grid elements keep their blue mark, and hovering
  still tints.
- **The rotate handle on the canvas could not be grabbed.** It was drawn 8 px
  above the shape, while the click test looked 12 % of the height plus 6 mm
  above it. Drawing and hit testing now share one geometry
  (`canvas/handles.py`), and the handle is a round button with a rotate icon.
  Several selected shapes get one frame and one button.
- **The angle in the properties panel follows a rotation on the canvas while
  the mouse is still down** (and so do position and size while moving or
  resizing); it used to change only after release.
- Rotation is free by default and snaps to 15° while Shift is held; it used
  to snap to 15° whenever snapping was on.

### Tests

- 218 passing (was 214): no tint on a selected shape, frame and grid mark
  still drawn, rotate button starts a rotation, angle field follows during
  the drag, one undo step on release, Shift snaps, one frame for a
  multi-selection.

### Fixes from the 2026-12-14 review (project tree)

- **A new mesh appeared level with its category.** Meshes and manual highlight
  groups were added to the layout node instead of to 网格 / 高亮组. Every object
  now hangs under its own category.
- **Indentation** is 24 px instead of 18 px.
- **Guide lines** now run under every parent's arrow, down the whole subtree
  it opens. Before, a line was drawn only when the parent had a following
  sibling, and never under the layout node.
- **Nothing collapses on its own**: all categories start open, and a node
  closes only when its arrow is clicked.

### Tests

- 214 passing (was 213): every object is one level below its category, and
  the indentation and guide lines are measured.

### Review pass on the fixes above (2026-12-13)

- **The popup is reproduced and gone.** On the real Windows platform, letting
  go of a dragged shape with the old rebuild code leaves a visible 279 × 836
  window where the properties panel is, plus a second one — what the screenshot
  showed. With the fix there is none (`.local/check_flash_native2.py` runs
  both and prints what it finds).
- The dual-screen workspace preset floated the properties panel; the dock
  reorder had swallowed its "float" branch. Fixed and covered by a test.
- The export preview showed a background the file would not have: only PNG is
  really transparent, and the vector formats never paint a background. The
  preview follows the same rule now, and says "nothing is selected" instead of
  showing the whole drawing when the selection extent is empty.
- The proposed export name follows the format for the whole project name
  (`fig.v2.msketch` exports as `fig.v2.png`), and `.jpeg` / `.tiff` count as
  known extensions when the user types a name.
- Highlights of a mesh stay visible when the mesh's layer is hidden; the
  stacking change had made them disappear.
- A stacking command on a node of another layout does nothing and says
  nothing; it used to claim the object was "already at the front".
- The status-bar zoom buttons showed no sign: the theme's side padding left no
  room inside a 26 px button.
- Disabled inputs looked exactly like enabled ones (the export dialog's JPEG
  quality, background colour and custom extent with a raster format, or the
  custom extent with "whole drawing"). They are dimmed now.

### Tests

- 213 passing (was 208): workspace presets, export name and preview
  background, highlights under a hidden grid layer, stacking command on
  another layout, and a saved workspace longer than the usual settings limit
  (the base64 state grows with the number of docks, tabs and floating
  windows, so it is no longer capped at 1000 characters).

### Launch, workspace and docs (2026-12-13)

- **`run.bat` no longer leaves a terminal open.** It starts the windowless
  interpreter (`pythonw.exe`, falling back to `python.exe`) and hands over with
  `start`, so the console closes at once. Because nothing would print a
  traceback in that mode, a start-up failure now shows a native message box
  and an unhandled error shows a dialog and goes to the log file.
- **`test.bat` ran a file that does not exist** (`tests/run_tests.py`); it now
  runs `python -m pytest` and passes its arguments through.
- **"Restore workspace" never worked.** `save_workspace()` wrote to a settings
  key that `Settings.set()` does not accept, so the dock arrangement was
  silently thrown away. It is stored now, and the `general.restore_workspace`
  preference turns it off.
- README: new screenshot of the current interface, stacking order in the
  feature list and in the task table.

### Tests

- 208 passing (was 207): the dock arrangement survives a restart, and the
  `restore_workspace` preference overrides it.

### Fixes from the 2026-12-13 review (what covers what)

- **Layer order never changed what covered what.** The renderer painted in a
  fixed order (meshes, then shapes, then highlights, then annotations), so a
  highlight always covered the shape under it and "bring to front" only worked
  between shapes. Every object (mesh, shape, highlight group, annotation) is
  now in one stacking sequence that the renderer and the export paint from
  bottom to top. A rectangle can be put above a highlight or a mesh.
- **Right-click a node in the project tree** for 向上移一层 / 向下移一层 /
  置于顶层 / 置于底层. Only that object moves. Asking for an end it is already
  at changes nothing and says so (该对象已置于顶层 / 该对象已置于底层).
- **The order is stored in the project file** and is undone and redone like
  any other edit. A newly added object goes directly above the highest object
  of its own kind, so adding something never disturbs the order of what is
  already there.
- Layers no longer decide occlusion. They still decide visibility, edit lock,
  selectability, opacity and export. Hit testing is unchanged: a shape still
  never blocks picking the grid under it.

### Tests

- 207 passing (was 195). New: nine unit tests for the stacking order and three
  user flows (a shape raised above a highlight is painted above it and stays
  that way through undo, redo and a save; an object already at an end is
  reported and no undo step is added; every concrete tree node offers the four
  commands).

### Fixes from the 2026-12-13 review (left column)

- **The layers dock spanned two columns.** It was split off the project dock
  before the properties dock, which left it under the whole left area. The
  order of the two splits is now reversed: Project | Properties first, then
  Project / Layers, so Layers sits under Project alone and Properties runs the
  full height. The left column is 260 px wide so layer names are not cut off.
- **The layer table's first column was headed "图层"** under a dock already
  titled "图层"; it is now "名称". The last column no longer stretches, which
  had forced a horizontal scrollbar into the table.
- **The project tree collapsed every time it was rebuilt** (a click on the
  canvas, a commit, an undo). Expansion was being set on items that were not
  in the tree yet, where it is silently ignored, so nothing was ever open.
  The tree now records what was open and puts it back after a rebuild, and a
  node that is new gets its default.
- **The tree drew no guide lines.** A thin vertical line now runs down each
  nesting level, and the indentation is larger.

### Tests

- 195 passing (was 192). New: a flow that keeps the tree's open nodes across
  canvas clicks and commits, the dock geometry, and the guide lines.

### Fixes from the 2026-12-13 review (export, flash, snapping)

- **Export landed in the user profile root.** The default file is now
  `Desktop\meshsketch_export.<ext>`; the path field shows it instead of
  starting blank.
- **The exported picture was not the picture on the canvas.** Permanent
  highlights were switched off by default; they are now on, in the dialog,
  in `ExportOptions` and in the settings. The dialog also shows a live
  preview of exactly what the file will contain, and the file extension
  follows the chosen format (a PDF is no longer written under a `.png` name).
- **"Current view", "selection" and "custom" extents were computed
  inconsistently** between the paint pass and the image size, and the margin
  was ignored while culling. Both now use one rectangle.
- **A window flashed for a frame on every refresh.** Rebuilding the properties
  panel detached its old content with `setParent(None)`, which turns a visible
  widget into a top-level window. It is now hidden and deleted in place. A
  commit also raised `documentChanged` twice (once from the history listener,
  once from `commit_edit`), so every edit refreshed the whole window twice;
  it is raised once.
- **Dragging a shape could snap to the shape itself.** The objects being moved
  are now left out of the snap candidates. The mouse is still what gets
  snapped, as before.

### Tests

- 192 passing (was 185). New flows: export contains the highlights and the
  preview matches it; a drag refreshes once and opens no window; a drag
  follows the mouse instead of snapping to the moving shape.

### README and screenshots

- New `README.md` with a hero banner, a badge row, a real screenshot of the
  running application and a task-oriented "how do I…" table.
- `docs/hero.png` and `docs/screenshot.png` are generated by
  `.local/make_hero.py` and `.local/make_screenshot.py`, so they can be
  regenerated when the interface changes.

### Fixed while producing the screenshot

- The canvas was created without a translator, so every tool status message
  showed its raw key instead of the translated text.
- The layout tab bar shared a row with the main toolbar; it now has its own.
- Tree category labels showed their count as a bare number ("网格 1"), which
  read like a name; they now show "网格 (1)".
- The select tool's status hint was a hard-coded English sentence.

### Flow walk-through fixes

Walking the real user flows end to end (new figure, highlight-group
lifecycle, shape-owned group, undo/redo and layouts, shrinking a grid,
deleting a mesh, export, two layouts) turned up three defects:

- A shape drawn on the canvas with the rectangle tool landed on the
  background layer instead of the component layer, because the tool pinned
  the lowest layer and overrode the document's rule. Annotations had the
  same problem. Both now let the document route the object.
- Rebuilding the project tree lost the selection of the active highlight
  group, so the tree and the properties panel disagreed about what was being
  edited. The node now stays selected across rebuilds.
- Switching layouts kept the previous layout's highlight group active.

`tests/gui/test_scenarios.py` drives these flows the way a person would, so a
break in the wiring between tree, panel and canvas shows up there.

### Tests

- 185 passing (was 177).

### Batch 5 — structural refactor

- `ui/main_window.py` went from 2210 lines to 300. The behaviour is split into
  five mixins under `ui/window/`: `actions` (actions, menus, toolbar, layout
  tabs, status bar, retranslation), `document` (project lifecycle, settings,
  autosave), `edit` (undo, clipboard, transforms, styles, export), `highlight`
  (selection target, highlight groups, selection sets) and `workspace` (docks,
  presets, canvas-only mode).
- The highlight rules already live in `core/highlight.py` and `core/coverage.py`
  as pure functions, and the picking behaviour in
  `canvas/tools/highlight.py`, so the model, the canvas and the window each
  own one concern.
- The properties panel, the layers panel and the project tree use one set of
  row builders and one rebuild guard, instead of three ad-hoc layouts.
- Unused imports left behind by the split were removed.

### Tests

- 177 passing, unchanged — the refactor is behaviour-preserving.

### Batch 4 — layout aligned with the reference design

- A tab bar between the toolbar and the docks, one tab per layout; tabs can be
  switched and closed.
- The toolbar is reduced to the drawing tools and the two-layer selection
  target. Highlighting, "disable all", "add to selection set" and export moved
  to the project tree and the menus; snapping moved to a clickable status-bar
  label.
- The layers dock is now a table with one row per layer and four independent
  switches (显示 / 锁定 / 可选 / 导出). New layouts start with the six default
  layers UI-07 asks for, and meshes, shapes and annotations land on the layer
  meant for them.
- The canvas gained a scale bar and a colour legend for the visible highlight
  groups; the status bar gained a zoom slider, −/+ buttons and "适应".
- Fixed a crash that occurred as soon as grid numbering or a text annotation
  was switched on: the renderer built a device-less `QFontMetricsF`, which
  crashes when no font database is available. It now uses the painter's own
  metrics.

### Tests

- 177 passing (was 169).

### Batch 3 — shape-owned highlight groups

- Right-clicking a shape node offers "新建高亮组", which hangs a group under
  that shape and fills it with every grid cell the shape touches.
- The rule is "any contact counts": a cell is selected when the shape's
  outline passes through it, runs along it, or when the cell lies inside the
  shape. Boundary contact therefore pulls in the neighbouring cell, which is
  what the rule says.
- Works for rectangles, squares, circles, ellipses, triangles and polygons,
  and for rotated shapes and rotated meshes alike; everything is compared in
  the mesh's own local coordinates.
- The group follows the shape live. It is recomputed only when the shape or a
  mesh actually changed, so manual additions and removals survive while the
  shape is still and are dropped as soon as it moves.
- The group is stored in the project file and is covered by the export
  "永久高亮" switch. Deleting the shape deletes its group; hiding the shape
  hides the group.
- `core/coverage.py` holds the scanline computation as pure functions.

### Tests

- 169 passing (was 156).

### Batch 2 — highlight groups rebuilt around the tree

- Highlight groups are created from the project tree (right-click 高亮组 →
  新建高亮组). Selecting a group puts the canvas into picking mode: every
  click toggles the element under the cursor in that group, and clicking the
  node again leaves the mode while the highlights stay.
- The element is resolved from the cursor position — inside a cell highlights
  the cell, near an edge the edge, near a node the node — so the toolbar
  selection target is no longer involved.
- A highlighted cell implies its four edges and four nodes. Those are derived
  rather than stored, so they cannot be toggled separately and they disappear
  with the cell.
- New rendering: a highlighted cell gets a filled interior, its edges stay
  ordinary grid lines and each corner gets an enlarged dot; a single edge
  becomes a thick coloured line; a single node becomes an enlarged dot.
  Overlapping groups stack.
- The group panel shows the colour, how many elements are selected and a list
  of their numbers (`#129 (8, 6)`), and the tree offers enable/disable, colour,
  rename, clear and delete. "全部禁用" hides every group and is undoable.
- `core/highlight.py` holds the rules as pure functions, and
  `canvas/tools/highlight.py` the picking tool.
- Fixed a use-after-free that crashed the application: the properties panel,
  the layers panel and the project tree were rebuilt from inside their own
  widgets' signal handlers, deleting the widget that was still emitting.

### Tests

- 156 passing (was 141).

### Batch 1 — finite grid, node-driven mesh, complete style controls

- The canvas no longer paints an infinite background reference grid. The only
  grid on the canvas is the mesh object the user created, sized exactly
  nx × ny. `DocumentRenderer.draw_grid()` and the `canvas.show_grid` /
  `canvas.show_axes` / `canvas.grid_color` / `canvas.grid_step` settings were
  removed with it.
- "建网格" now creates a mesh node directly with the default counts instead of
  opening a dialog; the properties panel edits it live. The fixed-plate
  strategy is still reachable from the mesh node ("按总尺寸重新生成…").
- The properties panel is rebuilt with collapsible sections and exposes every
  style field the model already had but the UI never surfaced: grid line
  style/opacity, outline, fill toggle, node colour/size/shape, edge numbers,
  number start and font size, and for shapes the border toggle/style and the
  fill toggle/colour/opacity.
- `ShapeStyle` gained `stroke_opacity`; files written before it existed load
  with the default.
- Selecting a grid node, edge or cell now shows its index, coordinates and
  length/area instead of a placeholder label.
- Shapes expose a reference-point selector that keeps the shape in place.

### Tests

- 141 passing (was 136).

### Fixed (batch 4 — export)

- **EXP-01**: CSV was a single file with no `mesh_id`, no unit column and,
  most importantly, no cell connectivity. It is now written as separate
  tables — `nodes.csv`, `edges.csv`, `cells.csv` (four node connections in
  counter-clockwise order), `shapes.csv`, `selection_sets.csv`,
  `highlights.csv` and `annotations.csv` — with `mesh_id` so ids from
  different meshes cannot collide, and full round-trip precision instead of
  six-decimal rounding.
- **EXP-02**: the export dialog had no content switches at all. Grid lines,
  nodes, geometry, numbering, markers, permanent highlights and annotations
  can now be toggled independently and are honoured by the renderer. The
  dialog also gained background (white/transparent/custom), JPEG quality and
  antialiasing, refuses an empty selection extent and asks before
  overwriting an existing file. Its hard-coded English is now translated.
- `SelectionSet` gained the `description` field required by ARC-02.

### Tests

- 136 passing (was 131).

### Fixed (batch 3 — transforms, layouts, menus)

- **TR-02**: non-uniform scaling was rejected for every object, although the
  requirement lists it as MUST. Rectangles, ellipses, polygons, polylines,
  lines, triangles and points now scale anisotropically. Circles, squares and
  square-cell meshes raise `ScaleConversionRequired` and the UI asks before
  converting them. Whole meshes can now be scaled uniformly without changing
  their counts, so element references stay valid.
- Deleted `core/ops.py`. Nothing imported it and its `scale`/`rotate`/
  `translate`/`align`/`distribute` contradicted `core/transform_ops.py`
  (NFR-03 forbids two conflicting implementations of one feature).
- **ARC-01 / HIST-01**: switching layouts cleared the undo history. Each
  layout now owns its stack, and the view is stored in `Layout.camera` and
  restored when the layout is activated again.
- **UI-05**: added the missing Mesh, Style, Export and Tools top-level menus
  (Style was buried in Edit, Export in File, Mesh had a single action inside
  Geometry), plus File > Recent projects and Close project. `RecentFiles` was
  dead code and is now wired.

### Tests

- 131 passing (was 122).

### Fixed (batch 2 — layout and selection)

- **UI-01**: Properties was docked at the right edge of the window. UI-01
  requires Project/Layers leftmost, Properties immediately to their right and
  the canvas to the right of both. `test_default_docks` asserted the wrong
  layout and has been corrected.
- **SEL-01**: the selection target had only a geometry/grid/all switch, so a
  node-only, edge-only or cell-only target was unreachable and 1/2/3 were
  bound to the category instead of the sub-type. There are now two explicit
  layers (category × sub-type), the default is Geometry + Object, G toggles the
  category, 1/2/3 pick the sub-type, whole mesh has its own command, and both
  are shown in the toolbar. Switching the target drops the incompatible
  temporary selection and leaves permanent highlights and selection sets alone.
- **VIEW-02**: multi-select was bound to Shift. Ctrl+click now adds/removes and
  Ctrl+drag extends a box selection; Shift keeps its angle-snap meaning.
- **GEO-01**: triangles could not be drawn at all. The three-click tool is
  registered and in the Geometry menu.
- Four more translation keys were missing (`label.text` and three attachment
  labels); the zh and en tables are now symmetric.

### Tests

- 122 passing (was 112).

### Fixed (batch 1 — data integrity)

- Mesh regeneration no longer re-points stored references at a different
  element. `Layout.normalize_ref()` used to clamp an out-of-range index to the
  nearest valid one, so a highlight on cell (25,12) of a 30×20 grid silently
  became cell (19,11) after the grid shrank — exactly what MESH-04 forbids.
  Out-of-range references are now dropped.
- The properties panel warns with the number of affected highlight and
  selection-set references before a grid-count change is applied
  (`Layout.predict_topology_impact()`), and reports how many were removed.
- `CanvasView` registered its undo listener by assigning `undo_stack.on_change`,
  which `UndoStack` never reads; the callback never fired. It now uses
  `add_listener()`. The refresh helpers made reachable by this are guarded
  against a missing document during start-up.
- Eight user-visible strings were missing from the translation tables and
  rendered as raw keys (for example the unsaved-changes dialog title showed
  `message.unsaved`).

### Tests

- 112 passing (was 107). Added save-after-undo round trip, reference-drop and
  reference-keep policies, topology-impact prediction and the properties-panel
  regeneration path. `test_mesh_regeneration_clamps_stored_refs` was replaced
  because it asserted the clamping behaviour that MESH-04 forbids.

## [1.0.1] - 2026-12-05

Final acceptance pass. Closes the remaining PARTIAL rows honestly.

### Added

- First-run four-page Quick Start tour (skippable, remembered) and an in-app
  example library that opens bundled `.msketch` projects.
- Settings JSON import/export and true factory-default per-page reset.
- Pre-migration backup: an older schema file is copied to `.schema<N>.bak`
  before loading.
- Exact convex polygon overlap area for the geometry checker (AABB fallback is
  flagged for concave outlines).
- Movable main toolbar persisted with the workspace state, and floating docks
  are pulled back on screen when a restored workspace places them off-screen.

### Changed

- Non-uniform scaling is now rejected explicitly (`ValueError`) instead of being
  silently ignored; the UI surfaces it as a warning.
- Rotated-mesh hit testing covered by a 1000-query stress test.

### Tests

- 107 passing. Acceptance matrix A01–A45 is now 45 PASS / 0 PARTIAL.

## [1.0.0] - 2026-12-05

First complete release. Consolidates the workspace shell, structured square/rect
meshes, geometry with nine anchors, selection and permanent highlights, style
brush, snap/align tools, named selection sets, object groups, annotations with
attachment, five export families (PNG/JPG/TIFF, SVG, PDF, CSV, DXF), searchable
settings, zh/en switching, autosave/recovery, rulers, navigator, and command
palette. PyInstaller onedir package verified.

### Tests

- 95 automated tests passing; A01–A45 acceptance matrix in `docs/ACCEPTANCE.md`
  with remaining PARTIAL items documented honestly.

## [0.9.0] - 2026-12-05

### Added

- Permanent highlight groups (Selection → Highlight): pick a colour, highlight
  nodes, edges, cells, shapes or meshes, toggle visibility, and delete groups.
  Highlights are saved with the project and drawn independently from selection.
- Annotations can be attached to a shape or mesh (Annotation menu, or the
  Properties panel). Attached annotations follow the object when it moves and
  keep their offset; detaching leaves them where they are.
- Screen-space millimetre rulers on the canvas (toggle in View), a navigator
  minimap with a clickable viewport rectangle, and quick toolbar/ruler toggles.
- Shortcut-conflict detection reported in Help → Keyboard shortcuts.
- Per-page reset in Settings reverts the current page to its previously saved
  values before applying.

### Tests

- 95 tests passing.

## [0.8.0] - 2026-12-05

### Added

- Object groups (`Ctrl+G` / `Ctrl+Shift+U`): group shapes and meshes, click any
  member to select the whole group and transform it as one unit. Membership is
  stored per object, survives save/load, and empty groups are removed when their
  last member is deleted.

### Tests

- Test suite grown to 85 tests; acceptance A16 moves to PASS.

## [0.7.0] - 2026-12-05

### Added

- Selected shapes show their four bounding-corner coordinates on the canvas.
- Mesh element references are clamped to the current topology after a mesh
  regeneration; highlights and named selection sets are normalized too.

### Changed

- Test suite grown to 80 tests; acceptance matrix A12/A23 move to PASS.

## [0.6.0] - 2026-12-05

### Added

- Rectangular and circular array tools (Ctrl+Shift+A) with live options dialog.
- Custom crop bounds (x0/y0/x1/y1) in the export dialog; selection extent now
  uses the real selection bounds.
- Quick-start help page.

### Changed

- Test suite grown to 79 tests; acceptance matrix A25/A35 move to PASS.

## [0.5.0] - 2026-12-05

### Added

- Local-refinement controls in the mesh properties panel (2×2, 3×3, reset).
- PDF vector validation, transparent-PNG alpha check, JPG/TIFF loading checks
  and DXF EOF validation.
- 300 × 300 render performance guard and world/view coordinate round-trip test.
- `docs/ACCEPTANCE.md`: honest A01–A45 matrix with evidence and remaining gaps.
- PyInstaller onedir build verified (packaged EXE starts on Windows).

### Changed

- Test suite grown from 67 to 75 tests.
- Fixed PyInstaller spec root resolution (spec directory handling).

## [0.4.0] - 2026-12-05

### Added

- Searchable preferences centre with fourteen categories (general, appearance,
  canvas, mesh, geometry, selection, snapping, layers, annotations, files,
  autosave, export, shortcuts, advanced), live label filtering and JSON-only
  storage (no Windows registry).
- Command palette favourites with persistence and favourite-first ordering.
- Mesh style editing in the properties panel: line/fill colours, line width,
  fill opacity, node visibility plus node/cell numbering.
- Export presets (journal, report, poster, screen, print) and complete
  PNG/JPG/TIFF/SVG/PDF/CSV/DXF pipeline with transparent PNG.
- Local refinement tests, 1 000 × 1 000 mesh performance guard, geometry checks,
  measurement overlay, style brush and autosave recovery workflow.

### Changed

- Test suite grown from 56 to 67 tests.
- Settings dialog split into a horizontal category list and page stack.

## [0.3.0] - 2026-12-05

### Added

- Transform menu operations: align (six modes), equal-gap distribute, mirror,
  uniform scale and nudge, all producing a single undo step.
- Safe arithmetic expressions in every numeric field (`20*5`, `100/3`) using an
  AST whitelist; no `eval`/`exec`.
- Triangular cell split display (MESH-07) with alternating diagonals, a
  properties toggle and per-mesh serialization.
- Benchmarks: 1 000 × 1 000 mesh renders instantly through the culled painter.

### Changed

- Test suite grown from 43 to 56 tests.

## [0.2.0] - 2026-12-05

### Added

- Annotation tools for text, arrow, dimension, numbering and magnifier objects,
  with live previews and properties editing.
- Resize/rotate handles reachable directly from the select tool.
- Workspace presets (COMSOL, full, mesh focus, publication, canvas-only, dual
  screen) and named selection sets with save/restore/delete.
- Bilingual user guides, sanitized requirements copy and PyInstaller spec.

### Changed

- Version bumped to 0.2.0; pytest summary no longer suppressed.
- Annotation tools are registered under unique names so each kind is selectable.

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
