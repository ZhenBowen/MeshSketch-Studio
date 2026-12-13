# MeshSketch Studio User Guide

MeshSketch Studio is a 2D mesh and geometry editor for scientific figures.
All dimensions are in millimetres, the world origin is at the bottom-left,
X points right and Y points up.

## Launch

Run `launch.py` with Python 3.11 from the project directory, or double-click
`run.bat`. The scripts read the interpreter from `.local\python-path.txt` or the
`MESHSKETCH_PYTHON` environment variable. `setup.bat` performs a read-only
environment check.

## Workspace

- Top-left: **Project** tree with meshes, geometry and annotations. Double-click
  an item to select and zoom to it.
- Bottom-left: **Layers**. Independent flags per layer: visibility, edit-lock,
  selectability, opacity and export inclusion.
- Right: **Properties** for the current selection; edits are undoable.
- Centre: canvas. Wheel zooms at the cursor, right-drag pans, right-click opens
  a context menu.

`Ctrl+K` opens the command palette, `Tab` toggles canvas-only mode and
`Ctrl+Shift+R` restores the default layout. `View → Workspace presets` offers
COMSOL-style, full, mesh-focus, publication, canvas-only and dual-screen layouts.

### What covers what

Every object (mesh, shape, highlight group, annotation) sits in one
bottom-to-top sequence; the default is meshes, then shapes, then highlight
groups, then annotations. Right-click a concrete node in the project tree for
**Raise one level**, **Lower one level**, **Bring to front** and **Send to
back**; only that object moves. Asking for an end it is already at changes
nothing and says so. The order is saved with the project and can be undone and
redone.

Layers decide visibility, lock, selectability, opacity and export; they no
longer decide occlusion.

## Meshes

`Geometry → New mesh…` offers two strategies:

1. **Cell count**: nx, ny and a cell size. In square mode `dx = dy` is a hard
   invariant and editing nx/ny changes the plate size.
2. **Plate size**: width, height and a target cell size; the solver returns
   compatible integer counts.

Rectangular mode allows independent `dx` and `dy`. Nodes, edges and cells share
a canonical topology, so references stay stable across count changes.

## Geometry

Tools: rectangle, square, circle, ellipse, line, arrow, polyline, polygon, arc
and point. Drag to create. Double-click or press Enter to finish a polyline or
polygon. For an arc, click centre, start point and end point.

Drag a selected object to move it. Selecting a shape leaves the shape itself
untouched: only the dashed frame, its eight resize handles and the coordinates
at the four corners are drawn. The round button above the middle of the frame
rotates, with 15° steps while Shift is held, and the angle in the properties
panel follows while it is being dragged. The properties panel accepts exact
position, size and rotation values.

A new shape is an outline: a 1 mm line and no fill.

## Selection

Geometry and grid filters are both active by default:

- `1` geometry only, `2` grid only, `3` all, `G` toggles snapping.
- Drag on empty space for a rubber band; hold Shift to add to the selection.
- Alt-click cycles through overlapping hits.
- An opaque filled shape never blocks picking of grid nodes underneath it.

`Selection → Save selection as set…` stores named selection sets, restorable
from the submenu.

## Colours

Every colour button opens the same colour dialog:

- **Recommended colours**: nine columns (red, orange, yellow, green, cyan,
  blue, purple, grey, black), six steps each from light to dark. They never
  change.
- **Recently used**: the colours you picked, most recent first, up to ten. The
  row changes as you pick, is saved in the settings and is shared by every
  colour field, also after a restart.
- **Current colour** accepts a hex value directly; "More colours…" opens the
  system picker, and what you choose there is remembered too.

Defaults for new objects: highlight groups are `#FF7700`; a mesh is black with
dashed inner lines and a black 1 mm border.

## Names and language

The interface language is chosen in the settings. The default name an object
gets when it is created (Mesh, Circle, Layout 1, Untitled…) is shown in the
current language while the project file keeps a language-neutral name, so it
follows a language switch. A name you typed is never translated.

## Annotations

The `Annotation` menu creates text, arrow, dimension, numbering and magnifier
objects. Text and numbering place on click; the others drag. Edit text, position
and style in the properties panel.

## Snapping

Snapping targets mesh nodes, geometry anchors/vertices and optional grid lines,
with a 15° angle step. The threshold defaults to 8 px and is configurable.
The status bar shows the world position with three decimals.

## Saving and recovery

Projects are UTF-8 JSON files (`.msketch`) with a schema version, validation and
atomic writes. Overwriting creates a `.bak` backup. Autosave runs every five
minutes only when the document is dirty and keeps the latest five copies.
Settings are JSON files in the per-user data directory; **nothing is written to
the Windows registry** and the app never accesses the network.

## Export

`File → Export…` (`Ctrl+E`):

| Format | Notes |
| --- | --- |
| PNG | Optional transparency, pixels derived from DPI |
| JPG / TIFF | White background; TIFF is LZW-compressed with DPI |
| SVG / PDF | True vector output with a millimetre page size |
| CSV | Grid node/cell/edge tables plus geometry and annotations |
| DXF | R2000 ASCII for CAD |

Extent can be the whole drawing, the current view or the selection, with a
margin. Example: 101.6 mm × 50.8 mm at 300 DPI produces 1200 × 600 px.

## Shortcuts

| Shortcut | Action |
| --- | --- |
| Ctrl+N / O / S / Shift+S | New / open / save / save as |
| Ctrl+E | Export |
| Ctrl+Z / Y | Undo / redo |
| Ctrl+X / C / V / D | Cut / copy / paste / duplicate |
| Delete | Delete selection |
| Ctrl+A / Esc | Select all / deselect or cancel tool |
| Arrow keys | Nudge selection by 1 mm |
| F / Ctrl+Shift+F | Fit / zoom to selection |
| 1 / 2 / 3 | Geometry / grid / all filters |
| G | Toggle snapping |
| Tab | Canvas-only mode |
| Ctrl+K | Command palette |
| Ctrl+, | Settings |

## Troubleshooting

- **Nothing starts**: run `launch.py` from a terminal; the log is written to the
  user data directory.
- **Boxes instead of text**: only happens in the offscreen test environment that
  has no fonts; a normal desktop session is unaffected.
- **Grid too faint or dense**: adjust the grid spacing in settings or zoom in;
  lines are drawn at a minimum of one screen pixel.
- **DXF scale looks wrong in CAD**: the file is in millimetres; choose mm on
  import.
