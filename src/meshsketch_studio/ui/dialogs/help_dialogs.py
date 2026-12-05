"""Guided help: quick-start tabs and a bundled example library."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)


class QuickStartDialog(QDialog):
    """Four short pages shown from Help and on the first run (skippable)."""

    PAGES = ("help.start.page1", "help.start.page2", "help.start.page3", "help.start.page4")

    def __init__(self, tr, parent=None) -> None:
        super().__init__(parent)
        self.tr = tr
        self.setWindowTitle(tr("action.quick_start"))
        self.setModal(True)
        self.resize(620, 420)
        layout = QVBoxLayout(self)
        tabs = QTabWidget(self)
        for index, key in enumerate(self.PAGES, start=1):
            page = QWidget(self)
            page_layout = QVBoxLayout(page)
            label = QLabel(tr(key), page)
            label.setWordWrap(True)
            label.setTextFormat(Qt.TextFormat.RichText)
            label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
            page_layout.addWidget(label)
            page_layout.addStretch(1)
            tabs.addTab(page, tr(f"help.start.tab{index}"))
        layout.addWidget(tabs, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, self)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class ExampleLibraryDialog(QDialog):
    """Lists the example projects shipped under ``examples/``."""

    def __init__(self, tr, examples_dir: Path, parent=None) -> None:
        super().__init__(parent)
        self.tr = tr
        self._examples_dir = Path(examples_dir)
        self.setWindowTitle(tr("action.example_library"))
        self.setModal(True)
        self.resize(520, 360)
        layout = QVBoxLayout(self)
        self.list = QListWidget(self)
        self.description = QLabel(tr("help.examples.hint"), self)
        self.description.setWordWrap(True)
        self.description.setProperty("hint", True)
        layout.addWidget(self.list, 1)
        layout.addWidget(self.description)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Open | QDialogButtonBox.StandardButton.Cancel, self
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.list.currentItemChanged.connect(self._update_description)
        self._files: list[Path] = []
        for path in sorted(self._examples_dir.glob("*.msketch")):
            item = QListWidgetItem(path.stem.replace("_", " ").title(), self.list)
            item.setData(Qt.ItemDataRole.UserRole, str(path))
            self._files.append(path)
        if self.list.count():
            self.list.setCurrentRow(0)

    def _update_description(self, current, _previous) -> None:
        if current is None:
            self.description.setText(self.tr("help.examples.hint"))
            return
        path = Path(current.data(Qt.ItemDataRole.UserRole))
        try:
            size = max(1, path.stat().st_size // 1024)
        except OSError:
            size = 0
        self.description.setText(f"{path.name} · {size} KB")

    def selected_path(self) -> Path | None:
        item = self.list.currentItem()
        if item is None:
            return None
        return Path(item.data(Qt.ItemDataRole.UserRole))
