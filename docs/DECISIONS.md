# Decisions

- **Pure Python core, no NumPy in the application.** The document is parameter
  based, so dense arrays are unnecessary. This avoids pinning a scientific stack
  and keeps startup fast. NumPy is only an indirect dependency of third-party
  packages on this machine.
- **Snapshot undo instead of command objects.** Every edit pushes the before/after
  layout dict. A 1000 × 1000 mesh still serialises to a small dict because only
  parameters (not cells) are stored. One mechanism covers transforms, topology
  changes, layer edits and annotation edits.
- **Custom geometry and DXF writer instead of Shapely/ezdxf.** These packages are
  not installed in the target interpreter; the geometry needed (polygons, circles,
  arcs, distances) is small and well tested here. Export uses a minimal ASCII DXF
  R2000 writer.
- **One QGraphicsItem + mathematical hit testing.** Per-element items would make
  large meshes sluggish and complicate Z-order. The spec only requires visual
  markers; picking is done in the model (O(1) cell/node lookup, 6 px tolerance).
- **Y-up viewport.** The spec fixes the world origin bottom-left with Y up. The
  view transform flips Y; renderer text is counter-flipped for screen painting
  only, while export keeps text upright in world space.
- **Opaque shapes never block grid picking.** Hit testing is mathematical and
  filter driven, so a filled shape over a node does not hide that node when the
  grid filter is active. This matches the acceptance criterion A11.
- **Whole-mesh clicks versus rubber band.** A press that only hits a whole mesh or
  a cell starts a rubber band; releasing without dragging selects the mesh. A
  press on a shape/node/edge performs a normal pick/move. This keeps box selection
  usable inside a large mesh.
- **Settings are JSON files, never the Windows registry.** QSettings is not used,
  so the app is portable and leaves no registry footprint.
- **Local development data stays under `.local/`.** Interpreter path, logs and
  temporary artefacts are git-ignored. Shipped user data uses the per-user
  application data directory.

- **One global stacking order instead of layer order.** The renderer used to
  paint by kind (meshes, shapes, highlights, annotations), so the layer panel's
  order had no visible effect and a highlight always covered the shape under it.
  The user needs a rectangle to be able to sit above a highlight, which layers
  cannot express because the two are on different layers. The order is one list
  of `"<kind>:<id>"` keys in the layout, saved with the project, edited from the
  tree's context menu. Layers keep visibility, lock, selectability, opacity and
  export. Picking is untouched: a shape still never blocks grid hits.

## Milestone policy

Each phase ends with: compile check, unit/GUI tests, documentation update, commit
and push. Version milestones follow `v0.1.0` … `v1.0.0` as required by the
development prompt.
