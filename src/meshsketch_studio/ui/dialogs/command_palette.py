"""Searchable command palette (Ctrl+K) with favourites."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
)


class CommandPalette(QDialog):
    favoritesChanged = Signal(list)

    def __init__(
        self,
        actions: list[QAction],
        parent=None,
        favorites: list[str] | None = None,
        tr=None,
    ) -> None:
        super().__init__(parent)
        self.tr = tr or (lambda text, **kwargs: text)
        self.setWindowTitle(self.tr("palette.title"))
        self.setModal(True)
        self.resize(500, 380)
        self._favorites = {key for key in (favorites or []) if key}
        self._actions = [a for a in actions if a.isEnabled() and not a.isSeparator()]
        self._actions.sort(key=lambda action: action.text().lower())

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        self.search = QLineEdit(self)
        self.search.setPlaceholderText(self.tr("palette.placeholder"))
        layout.addWidget(self.search)

        row = QHBoxLayout()
        self.list = QListWidget(self)
        row.addWidget(self.list, 1)
        self.favorite_button = QPushButton("★", self)
        self.favorite_button.setToolTip(self.tr("palette.favourite_tip"))
        self.favorite_button.clicked.connect(self._toggle_favorite)
        row.addWidget(self.favorite_button, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(row, 1)

        self.hint = QLabel(self.tr("palette.hint"), self)
        self.hint.setProperty("hint", True)
        layout.addWidget(self.hint)

        self._populate()
        self.search.textChanged.connect(self._filter)
        self.search.returnPressed.connect(self._activate_current)
        self.list.itemActivated.connect(lambda _item: self._activate_current())
        if self.list.count():
            self.list.setCurrentRow(0)
        self.search.setFocus()

    # ------------------------------------------------------------------ helpers
    def _populate(self) -> None:
        self.list.clear()
        ordered = sorted(
            self._actions,
            key=lambda action: (
                action.objectName() not in self._favorites,
                action.text().lower(),
            ),
        )
        for action in ordered:
            marker = "★ " if action.objectName() in self._favorites else "   "
            item = QListWidgetItem(marker + action.text())
            item.setData(Qt.ItemDataRole.UserRole, action)
            self.list.addItem(item)

    def _filter(self, text: str) -> None:
        needle = text.strip().lower()
        for index in range(self.list.count()):
            item = self.list.item(index)
            item.setHidden(bool(needle) and needle not in item.text().lower())

    def _current_action(self) -> QAction | None:
        item = self.list.currentItem()
        if item is None:
            return None
        action = item.data(Qt.ItemDataRole.UserRole)
        return action if isinstance(action, QAction) else None

    def _toggle_favorite(self) -> None:
        action = self._current_action()
        if action is None:
            return
        key = action.objectName()
        if not key:
            return
        if key in self._favorites:
            self._favorites.discard(key)
        else:
            self._favorites.add(key)
        self._populate()
        for index in range(self.list.count()):
            item = self.list.item(index)
            candidate = item.data(Qt.ItemDataRole.UserRole)
            if candidate is action:
                self.list.setCurrentRow(index)
                break
        self.favoritesChanged.emit(sorted(self._favorites))

    def _activate_current(self) -> None:
        action = self._current_action()
        if action is None:
            return
        self.accept()
        action.trigger()
