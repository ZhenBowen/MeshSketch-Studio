# Test report

Date: 2026-12-13
Interpreter: Python 3.11.14 (project interpreter, path kept outside the repository)
Platform: Windows, offscreen Qt platform for automated GUI tests

## Result

```
237 passed
```

Command:

```
<python-3.11> -m pytest -q
```

## Coverage by area

| Area | Tests | Evidence |
| --- | --- | --- |
| Stacking order | 9 | default order, one step, front/back, no-op at the ends, names and positions, new objects, stale entries, round-trip, clone, project file |
| Coverage | 10 | cells touched by a shape, boundary contact, rotation, open shapes |
| User flows | 32 | end-to-end: build a figure, highlight-group lifecycle, shape-owned group, undo/redo and layouts, shrinking a grid, deleting a mesh, export, two layouts, export shows the highlights, one refresh per commit with no stray window, drag does not snap to itself, tree keeps its open nodes, shape raised above a highlight, end of the stacking order reported, stacking commands in every node menu, preview background matches the file, preview of an empty selection, highlights under a hidden grid layer, stacking command on another layout, objects under their category, no tint on a selected shape, rotate button with the angle following, Shift snapping, one frame for several shapes, names follow the language, defaults of new objects, recent colours shared, sections stay as left, a whole session, rotate edge cases, opening a project |
| Highlight rules | 9 | new module: cell boundaries, toggling, hover resolution, numbering |
| Math utilities | 4 | Vec2, rotation, distances, polygon helpers, circle sampling, snapping |
| Structured mesh | 13 | A09 counts 300/336/635, count change 30×10→341/640, square invariant, rect mode A10, plate solving, refinement-safe hit test, triangles |
| Geometry entities | 8 | A08 anchor change, A15 rotation, circle hit, polygon area/centroid, round-trip, clone IDs |
| Document / IO / undo | 13 | A11 opaque shape vs grid node, selectable/visible flags, undo/redo, capacity, save-load round-trip, invalid JSON, autosave pruning, annotations/sets, save after undo, out-of-range refs dropped, valid refs kept, topology-impact prediction |
| Groups | 4 | group/untangle, selection expansion, dangling membership cleanup, project round-trip |
| Export | 13 | A33 PNG size/DPI, transparency, SVG mm size, PDF header, JPG/TIFF, DXF entities, CSV split tables with connectivity, rotated-mesh world coordinates, mesh id separation, content switches |
| GUI main window | 54 | dock areas and UI-01 order, layers dock under project only, tree guide lines, workspace restored after a restart, add/delete/undo, Y-up transform, language switch, align/scale, array, group/ungroup, highlights, presets, autosave restore, movable toolbar, save after undo, mesh regeneration path, two-layer selection target, per-layout history and camera, UI-05 menu bar, recent projects |
| GUI canvas | 10 | create rect, move + undo, rubber band, grid hover through shape, resize handle, all annotation kinds, Ctrl multi-select, Ctrl box extend, triangle tool |
| GUI dialogs | 20 | settings categories/search/defaults/import, command-palette favourites, export presets, quick-start and example library, export default path, highlights on by default, extension follows format, live preview, colour palette, recent colours |
| View mapping / performance | 2 | Y-up world round-trip, 300×300 render under 3 s |
| Transform / expressions | 17 | align/distribute/mirror/scale, rectangular/polar arrays, AST expression evaluator |
| Annotation attachment | 4 | attach/detach, follow on move, offset editing, missing target release, project round-trip |
| Checks | 5 | measurement, exact convex overlap area, out-of-plate checks |
| Names and labels | 6 | default names in both languages, user names untouched, undo labels, both tables complete |
| Shortcuts | 4 | conflict detection across action groups, long string settings |

## Manual checks

- Native Windows screenshot of the full window: left project/layers column,
  properties to its right, canvas rightmost; Chinese UI font rendering.
- Native screenshot with Y-up transform: object at positive Y appears above the
  world origin; text upright.
- Save/load/export smoke: `.msketch` round-trip, PNG export at 150 DPI (2362×1772).

## Known warnings

- PySide6 prints a NumPy 1.x/2.x binary compatibility warning on this machine.
  It is pre-existing, unrelated to this project, and does not affect tests.
- The Qt offscreen plugin lacks a font directory; GUI screenshots therefore use
  the native Windows platform for visual review.
- `QPainter::end: Painter ended with N saved states` can appear during some
  paints; it is cosmetic and under investigation.
