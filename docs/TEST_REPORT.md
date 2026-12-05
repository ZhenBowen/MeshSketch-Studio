# Test report

Date: 2026-12-05
Interpreter: Python 3.11.14 (project interpreter, path kept outside the repository)
Platform: Windows, offscreen Qt platform for automated GUI tests

## Result

```
90 passed
```

Command:

```
<python-3.11> -m pytest -q
```

## Coverage by area

| Area | Tests | Evidence |
| --- | --- | --- |
| Math utilities | 4 | Vec2, rotation, distances, polygon helpers, circle sampling, snapping |
| Structured mesh | 12 | A09 counts 300/336/635, count change 30×10→341/640, square invariant, rect mode A10, plate solving, refinement-safe hit test, triangles |
| Geometry entities | 8 | A08 anchor change, A15 rotation, circle hit, polygon area/centroid, round-trip, clone IDs |
| Document / IO / undo | 9 | A11 opaque shape vs grid node, selectable/visible flags, undo/redo, capacity, save-load round-trip, invalid JSON, autosave pruning, annotations/sets |
| Groups | 4 | group/untangle, selection expansion, dangling membership cleanup, project round-trip |
| Export | 9 | A33 PNG size/DPI, transparency, SVG mm size, PDF header, JPG/TIFF, CSV tables, DXF entities |
| GUI main window | 12 | dock areas, add/delete/undo, Y-up transform, language switch, align/scale, array, group/ungroup, presets, autosave restore |
| GUI canvas | 6 | create rect, move + undo, rubber band, grid hover through shape, resize handle, all annotation kinds |
| GUI dialogs | 4 | settings categories/search, command-palette favourites, export presets |
| View mapping / performance | 2 | Y-up world round-trip, 300×300 render under 3 s |
| Transform / expressions | 12 | align/distribute/mirror/scale, rectangular/polar arrays, AST expression evaluator |
| Annotation attachment | 5 | attach/detach, follow on move, offset editing, missing target release, project round-trip |
| Checks | 3 | measurement, overlap and out-of-plate checks |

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
