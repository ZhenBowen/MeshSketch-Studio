from __future__ import annotations

from meshsketch_studio.services.i18n import Translator
from meshsketch_studio.ui.dialogs.help_dialogs import ExampleLibraryDialog, QuickStartDialog


def test_quick_start_has_four_pages(qtbot) -> None:
    dialog = QuickStartDialog(Translator("zh"))
    qtbot.addWidget(dialog)
    from PySide6.QtWidgets import QTabWidget

    tab_widget = dialog.findChild(QTabWidget)
    assert tab_widget is not None
    assert tab_widget.count() == 4
    assert tab_widget.tabText(0) == "入门"


def test_example_library_lists_project_files(qtbot, tmp_path) -> None:
    (tmp_path / "demo.msketch").write_text("{}", encoding="utf-8")
    (tmp_path / "notes.txt").write_text("ignore", encoding="utf-8")
    dialog = ExampleLibraryDialog(Translator("en"), tmp_path)
    qtbot.addWidget(dialog)
    assert dialog.list.count() == 1
    assert dialog.selected_path() == tmp_path / "demo.msketch"
    assert dialog.description.text().startswith("demo.msketch")
