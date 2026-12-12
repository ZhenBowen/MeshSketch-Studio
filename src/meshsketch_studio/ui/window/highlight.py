"""Main-window highlight behaviour."""

from __future__ import annotations

# SEL-01: the selection target has two explicit layers. 1/2/3 address the
# first three sub-types of the active category; the whole-mesh target has
# its own command because it is not part of the point/edge/face triple.
FILTER_SUBTYPES: dict[str, tuple[str, ...]] = {
    "geometry": ("point", "edge", "object"),
    "grid": ("node", "edge", "cell"),
}

from ...core.document import HighlightGroup
from ...core.document import Ref
from ...core.document import SelectionSet
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QColorDialog
from PySide6.QtWidgets import QInputDialog


class HighlightMixin:
    def _apply_selection_filter(self, category: str, subtype: str) -> None:
        """Set the selection target to one category and one sub-type (SEL-01)."""
        if category not in FILTER_SUBTYPES:
            return
        if subtype not in FILTER_SUBTYPES[category] and subtype != "mesh":
            return
        self._filter_category = category
        self._filter_subtype = subtype
        self._filter_last[category] = subtype
        filters = {
            "geo": {"object": False, "edge": False, "point": False},
            "grid": {"node": False, "edge": False, "cell": False, "mesh": False},
        }
        group = "geo" if category == "geometry" else "grid"
        filters[group][subtype] = True
        self.view.settings["selection_filters"] = filters
        self._drop_incompatible_selection()
        self._sync_filter_widgets()
        self.view.viewport().update()
    def _toggle_filter_category(self) -> None:
        """G switches between the geometry and grid categories (VIEW-04)."""
        category = "grid" if self._filter_category == "geometry" else "geometry"
        self._apply_selection_filter(category, self._filter_last[category])
    def _set_filter_subtype_index(self, index: int) -> None:
        """1/2/3 select the point / edge / face target of the current category."""
        subtypes = FILTER_SUBTYPES[self._filter_category]
        if 0 <= index < len(subtypes):
            self._apply_selection_filter(self._filter_category, subtypes[index])
    def _set_filter_whole_mesh(self) -> None:
        self._apply_selection_filter("grid", "mesh")
    def _filter_allows(self, ref: Ref) -> bool:
        filters = self.view.settings.get("selection_filters", {})
        geo = filters.get("geo", {})
        grid = filters.get("grid", {})
        if ref.kind == "shape":
            return bool(geo.get("object") or geo.get("edge") or geo.get("point"))
        if ref.kind == "annotation":
            return bool(geo.get("object"))
        if ref.kind == "node":
            return bool(grid.get("node"))
        if ref.kind in ("hedge", "vedge"):
            return bool(grid.get("edge"))
        if ref.kind == "cell":
            return bool(grid.get("cell"))
        if ref.kind == "mesh":
            return bool(grid.get("mesh"))
        return True
    def _drop_incompatible_selection(self) -> None:
        """Switching the target clears the incompatible temporary selection.

        Permanent highlights and named selection sets live in the document and
        are never touched here (SEL-01).
        """
        kept = {ref for ref in self.view.selection if self._filter_allows(ref)}
        if kept != set(self.view.selection):
            self.view.set_selection(kept)
    def _retranslate_filter_widgets(self) -> None:
        combo_category = getattr(self, "_filter_category_combo", None)
        if combo_category is not None:
            for index in range(combo_category.count()):
                data = combo_category.itemData(index)
                combo_category.setItemText(index, self.tr(f"filter.category.{data}"))
        combo_subtype = getattr(self, "_filter_subtype_combo", None)
        if combo_subtype is not None:
            for index in range(combo_subtype.count()):
                data = combo_subtype.itemData(index)
                combo_subtype.setItemText(index, self.tr(f"filter.subtype.{data}"))
    def _sync_filter_widgets(self) -> None:
        combo_category = getattr(self, "_filter_category_combo", None)
        combo_subtype = getattr(self, "_filter_subtype_combo", None)
        if combo_category is not None:
            index = combo_category.findData(self._filter_category)
            if index >= 0 and combo_category.currentIndex() != index:
                combo_category.blockSignals(True)
                combo_category.setCurrentIndex(index)
                combo_category.blockSignals(False)
        if combo_subtype is not None:
            subtypes = FILTER_SUBTYPES[self._filter_category]
            wanted = list(subtypes) + (["mesh"] if self._filter_category == "grid" else [])
            current = [combo_subtype.itemData(i) for i in range(combo_subtype.count())]
            if current != wanted:
                combo_subtype.blockSignals(True)
                combo_subtype.clear()
                for name in wanted:
                    combo_subtype.addItem(self.tr(f"filter.subtype.{name}"), name)
                combo_subtype.blockSignals(False)
            index = combo_subtype.findData(self._filter_subtype)
            if index >= 0 and combo_subtype.currentIndex() != index:
                combo_subtype.blockSignals(True)
                combo_subtype.setCurrentIndex(index)
                combo_subtype.blockSignals(False)
    def _save_selection_set(self) -> None:
        refs = sorted(self.view.selection, key=lambda r: (r.kind, r.mesh_id, r.shape_id,
                                                          r.annotation_id, r.i, r.j))
        if not refs:
            self.view.statusMessage.emit(self.tr("No selection"))
            return
        name, ok = QInputDialog.getText(self, self.tr("action.selection_set_save"),
                                        self.tr("Selection set name"))
        if not ok or not name.strip():
            return
        layout = self.view.document
        self.view.begin_edit()
        layout.selection_sets = [s for s in layout.selection_sets if s.name != name.strip()]
        layout.selection_sets.append(SelectionSet(name=name.strip(), refs=refs))
        self.view.commit_edit(self.tr("Save selection set"))
        self._rebuild_selection_sets_menu()
    def _apply_selection_set(self, selection_set: SelectionSet) -> None:
        self.view.set_selection(selection_set.refs)
        self.view.zoom_to_selection()
    def _delete_selection_set(self, selection_set: SelectionSet) -> None:
        layout = self.view.document
        self.view.begin_edit()
        layout.selection_sets = [s for s in layout.selection_sets if s.id != selection_set.id]
        self.view.commit_edit(self.tr("Delete selection set"))
        self._rebuild_selection_sets_menu()
    def _rebuild_selection_sets_menu(self) -> None:
        menu = self._selection_sets_menu
        menu.clear()
        layout = self.view.document
        if layout is None:
            return
        for selection_set in layout.selection_sets:
            action = menu.addAction(selection_set.name)
            action.triggered.connect(
                lambda _c=False, s=selection_set: self._apply_selection_set(s))
        menu.addSeparator()
        delete = menu.addAction(self.tr("action.selection_set_delete"))
        delete.triggered.connect(
            lambda: self._delete_selection_set(layout.selection_sets[-1])
            if layout.selection_sets else None)
    def _highlight_selection(self) -> None:
        layout = self.view.document
        if layout is None:
            return
        refs = sorted(
            self.view.selection,
            key=lambda r: (r.kind, r.mesh_id, r.shape_id, r.annotation_id, r.i, r.j),
        )
        if not refs:
            self.statusBar().showMessage(self.tr("status.nothing_selected"), 3000)
            return
        color = QColorDialog.getColor(
            QColor(self.settings.get("selection.highlight_color", "#FFC000")),
            self,
            self.tr("action.highlight_add"),
        )
        if not color.isValid():
            return
        self.settings.set("selection.highlight_color", color.name())
        self.view.begin_edit()
        group = HighlightGroup(
            name=layout.unique_name(f"{self.tr('highlight.name')} {len(layout.highlights) + 1}"),
            color=color.name(),
            refs=list(refs),
        )
        layout.highlights.append(group)
        self.view.commit_edit("Highlight selection")
        self._rebuild_highlight_menu()
        self.statusBar().showMessage(
            self.tr("status.highlight_added", count=len(refs)), 3000
        )
    def _clear_highlights(self) -> None:
        layout = self.view.document
        if layout is None or not layout.highlights:
            return
        self.view.begin_edit()
        layout.highlights.clear()
        self.view.commit_edit("Clear highlights")
        self._rebuild_highlight_menu()
        self.statusBar().showMessage(self.tr("status.highlight_cleared"), 3000)
    def _toggle_highlights(self) -> None:
        layout = self.view.document
        if layout is None or not layout.highlights:
            return
        visible = not any(group.visible for group in layout.highlights)
        for group in layout.highlights:
            group.visible = visible
        self.view.viewport().update()
        self._rebuild_highlight_menu()
    def _rebuild_highlight_menu(self) -> None:
        menu = self._highlight_menu
        menu.clear()
        layout = self.view.document
        menu.addAction(self._actions["action.highlight_add"])
        visible = bool(layout and any(g.visible for g in layout.highlights))
        toggle = menu.addAction(self.tr("action.highlight_hide" if visible else "action.highlight_show"))
        toggle.triggered.connect(self._toggle_highlights)
        menu.addAction(self._actions["action.highlight_clear"])
        if layout and layout.highlights:
            menu.addSeparator()
            for group in layout.highlights:
                label = f"{group.name} ({len(group.refs)})"
                if not group.visible:
                    label = f"○ {label}"
                entry = menu.addAction(label)
                entry.triggered.connect(
                    lambda _c=False, g=group: self._highlight_group_visibility(g))
                remove = menu.addAction(f"  {self.tr('action.highlight_delete')}: {group.name}")
                remove.triggered.connect(
                    lambda _c=False, g=group: self._delete_highlight_group(g))
    def _highlight_group_visibility(self, group: HighlightGroup) -> None:
        group.visible = not group.visible
        self.view.viewport().update()
        self._rebuild_highlight_menu()
    def _delete_highlight_group(self, group: HighlightGroup) -> None:
        layout = self.view.document
        if layout is None:
            return
        self.view.begin_edit()
        layout.highlights = [g for g in layout.highlights if g.id != group.id]
        self.view.commit_edit("Delete highlight")
        self._rebuild_highlight_menu()
    def _group(self, group_id: str) -> HighlightGroup | None:
        layout = self.view.document
        if layout is None or not group_id:
            return None
        return next((g for g in layout.highlights if g.id == group_id), None)
    def _on_highlight_group_selected(self, group_id: str) -> None:
        """Selecting a group node puts the canvas into highlight picking."""
        group = self._group(group_id) if group_id else None
        self._active_highlight_group = group.id if group is not None else ""
        self.project_panel.set_active_highlight_group(self._active_highlight_group)
        tool = self.view.tools.tools.get("highlight")
        if group_id:
            if tool is not None:
                tool.group_id = group_id
            self.view.tools.set_tool("highlight")
            self.view.clear_selection()
        elif self.view.tools.active_name == "highlight":
            self.view.tools.set_tool("select")
        self.properties_panel.refresh(self.view.document, set(self.view.selection),
                                      self._active_highlight_group)
    def _new_highlight_group(self, shape_id: str = "") -> None:
        layout = self.view.document
        if layout is None:
            return
        manual = [g for g in layout.highlights if g.kind != "shape"]
        name = layout.unique_name(f"{self.tr('panel.highlight_group')} {len(manual) + 1}")
        group = HighlightGroup(name=name, kind="shape" if shape_id else "manual",
                               shape_id=shape_id)
        if shape_id:
            shape = layout.shape(shape_id)
            if shape is not None:
                group.name = layout.unique_name(f"{self.tr('panel.highlight_group')}：{shape.name}")
                group.color = shape.style.stroke_color
        self.view.begin_edit()
        layout.highlights.append(group)
        self.view.commit_edit("New highlight group")
        self._refresh_all()
        self._on_highlight_group_selected(group.id)
    def _on_highlight_action(self, action: str, group_id: str) -> None:
        group = self._group(group_id)
        if group is None:
            return
        layout = self.view.document
        if action == "toggle":
            self.view.begin_edit()
            group.visible = not group.visible
            self.view.commit_edit("Toggle highlight group")
        elif action == "colour":
            colour = QColorDialog.getColor(QColor(group.color), self,
                                           self.tr("action.highlight_colour"))
            if not colour.isValid():
                return
            self.view.begin_edit()
            group.color = colour.name()
            self.view.commit_edit("Highlight colour")
        elif action == "rename":
            name, ok = QInputDialog.getText(self, self.tr("action.highlight_rename"),
                                            self.tr("property.highlight_name"), text=group.name)
            if not ok or not name.strip():
                return
            self.view.begin_edit()
            group.name = layout.unique_name(name.strip())
            self.view.commit_edit("Rename highlight group")
        elif action == "clear":
            self.view.begin_edit()
            group.refs = []
            self.view.commit_edit("Clear highlight group")
        elif action == "delete":
            self.view.begin_edit()
            layout.highlights = [g for g in layout.highlights if g.id != group_id]
            self.view.commit_edit("Delete highlight group")
            if self._active_highlight_group == group_id:
                self._on_highlight_group_selected("")
        self._refresh_all()
    def _on_category_action(self, action: str, value: str) -> None:
        if action == "new_highlight":
            self._new_highlight_group()
        elif action == "disable_all_highlights":
            layout = self.view.document
            if layout is None or not layout.highlights:
                return
            self.view.begin_edit()
            for group in layout.highlights:
                group.visible = False
            self.view.commit_edit("Disable all highlights")
            self._refresh_all()
        elif action == "new_selection_set":
            self._save_selection_set()
        elif action == "new_shape":
            self.view.tools.set_tool(value)
        elif action == "new_annotation":
            self.view.tools.set_annotation_tool(value)
        elif action == "new_layout":
            self._new_layout()
        elif action == "export":
            self._export()
    def _on_shape_action(self, action: str, shape_id: str) -> None:
        if action == "new_highlight":
            self._new_highlight_group(shape_id)
            return
        layout = self.view.document
        shape = layout.shape(shape_id) if layout is not None else None
        if shape is None:
            return
        self.view.begin_edit()
        if action == "to_top":
            layout.shapes.remove(shape)
            layout.shapes.append(shape)
        elif action == "to_bottom":
            layout.shapes.remove(shape)
            layout.shapes.insert(0, shape)
        self.view.commit_edit("Reorder")
        self._refresh_all()
    def _on_selection_set_action(self, action: str, set_id: str) -> None:
        layout = self.view.document
        if layout is None:
            return
        target = next((s for s in layout.selection_sets if s.id == set_id), None)
        if target is None:
            return
        if action == "reselect":
            self._apply_selection_set(target)
        elif action == "delete":
            self.view.begin_edit()
            layout.selection_sets = [s for s in layout.selection_sets if s.id != set_id]
            self.view.commit_edit("Delete selection set")
            self._refresh_all()
