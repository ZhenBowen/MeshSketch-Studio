# Test report

Date: 2026-12-05
Interpreter: Python 3.11.14 (project interpreter, path kept outside the repository)
Platform: Windows, offscreen Qt platform for automated GUI tests

## Result

```
75 passed
```

Command:

```
<python-3.11> -m pytest -q
```

## Coverage by area

| Area | Tests | Evidence |
| --- | --- | --- |
| Math utilities | 4 | Vec2, rotation, distances, polygon helpers, circle sampling, snapping |
| Structured mesh | 12 | A09 counts 300/336/635, count change 30×10→341/640, square invariant, rect mode A10, plate solving, refinement-safe hit test |
| Geometry entities | 7 | A08 anchor change, rotation about custom centre, circle hit, polygon area/centroid, round-trip, clone IDs |
| Document / IO / undo | 7 | A11 opaque shape vs grid node, selectable/visible flags, undo/redo, capacity, save-load round-trip, invalid JSON, autosave pruning |
| Export | 4 | A33 PNG 101.6×50.8 mm @300 DPI → 1200×600, SVG mm size, CSV tables, DXF entities |
| GUI main window | 10 | dock areas, add/delete/undo, Y-up transform, language switch |
| GUI canvas | 6 | create rect, move + undo, rubber band, grid hover through shape, resize handle, all annotation kinds |
| GUI workspace | 2 | workspace presets hide/show chrome, named selection sets restore selection |
| GUI view mapping / performance | 2 | Y-up world round-trip, 300×300 render under 3 s |
| Transform / expressions | 10 | align/distribute/mirror/scale, AST expression evaluator |
| Checks | 3 | measurement, overlap and out-of-plate checks |
| Dialogs | 4 | settings categories/search, command-palette favourites, export presets |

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
