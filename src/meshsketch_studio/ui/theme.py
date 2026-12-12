"""Application look and feel (light theme, compact research-tool styling)."""

from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication


LIGHT_COLORS = {
    "window": "#F7F9FC",
    "panel": "#FFFFFF",
    "panel_alt": "#F2F5F9",
    "border": "#D6DEE8",
    "text": "#1F2937",
    "muted": "#6B7280",
    "accent": "#2F80ED",
    "accent_soft": "#E8F0FE",
    "hover": "#F2994A",
    "canvas": "#F5F7FA",
}


STYLESHEET = """
QMainWindow, QDialog { background: #F7F9FC; }
QWidget { color: #1F2937; font-size: 12px; }
QMenuBar { background: #FFFFFF; border-bottom: 1px solid #D6DEE8; padding: 2px; }
QMenuBar::item { padding: 5px 9px; background: transparent; border-radius: 3px; }
QMenuBar::item:selected { background: #E8F0FE; }
QMenu { background: #FFFFFF; border: 1px solid #D6DEE8; padding: 4px; }
QMenu::item { padding: 5px 24px 5px 22px; border-radius: 3px; }
QMenu::item:selected { background: #E8F0FE; color: #1F2937; }
QMenu::separator { height: 1px; background: #E5EAF1; margin: 4px 8px; }
QToolBar { background: #FFFFFF; border-bottom: 1px solid #D6DEE8; spacing: 3px; padding: 2px; }
QToolBar QToolButton { padding: 4px 7px; border-radius: 4px; }
QToolBar QToolButton:hover { background: #E8F0FE; }
QStatusBar { background: #FFFFFF; border-top: 1px solid #D6DEE8; }
QStatusBar QLabel { padding: 1px 6px; color: #374151; }
QDockWidget { titlebar-close-icon: none; titlebar-normal-icon: none; }
QDockWidget::title { background: #F2F5F9; padding: 6px 8px; border-bottom: 1px solid #D6DEE8; font-weight: 600; }
QDockWidget > QWidget { background: #FFFFFF; }
QTreeWidget, QListWidget, QTableWidget, QPlainTextEdit, QTextEdit {
    background: #FFFFFF; border: 1px solid #D6DEE8; border-radius: 3px;
    selection-background-color: #E8F0FE; selection-color: #1F2937;
}
QTreeWidget::item, QListWidget::item { padding: 3px; }
QTreeWidget::item:selected, QListWidget::item:selected { background: #E8F0FE; color: #1F2937; }
QHeaderView::section { background: #F2F5F9; padding: 4px; border: none; border-right: 1px solid #E5EAF1; }
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {
    background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 3px; padding: 3px 5px;
    min-height: 20px;
}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus { border: 1px solid #2F80ED; }
QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QComboBox:disabled {
    background: #F2F5F9; color: #9AA5B1; border-color: #E5EAF1;
}
QCheckBox:disabled, QRadioButton:disabled, QLabel:disabled { color: #9AA5B1; }
QPushButton {
    background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 4px; padding: 5px 12px;
}
QPushButton:hover { background: #F2F5F9; }
QPushButton[compact="true"] { padding: 2px 0px; font-size: 15px; }
QPushButton:default { background: #2F80ED; color: #FFFFFF; border: 1px solid #2F80ED; }
QPushButton:default:hover { background: #1D6EDC; }
QToolButton { border: none; border-radius: 3px; padding: 3px; }
QToolButton:hover { background: #E8F0FE; }
QToolButton:checked { background: #E8F0FE; }
QScrollBar:vertical { background: #F7F9FC; width: 11px; margin: 0; }
QScrollBar::handle:vertical { background: #C3CFDD; min-height: 24px; border-radius: 5px; margin: 1px; }
QScrollBar:horizontal { background: #F7F9FC; height: 11px; margin: 0; }
QScrollBar::handle:horizontal { background: #C3CFDD; min-width: 24px; border-radius: 5px; margin: 1px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QSplitter::handle { background: #E5EAF1; }
QSplitter::handle:horizontal { width: 1px; }
QSplitter::handle:vertical { height: 1px; }
QGroupBox { border: 1px solid #D6DEE8; border-radius: 4px; margin-top: 14px; padding-top: 6px; }
QGroupBox::title { subcontrol-origin: margin; left: 8px; padding: 0 3px; color: #374151; }
QLabel[hint="true"] { color: #6B7280; }
QLabel[preview="true"] { background: #FFFFFF; border: 1px solid #D6DEE8; border-radius: 3px; color: #6B7280; }
QTabWidget::pane { border: 1px solid #D6DEE8; background: #FFFFFF; }
QTabBar::tab { background: #F2F5F9; padding: 5px 12px; border: 1px solid #D6DEE8; border-bottom: none; }
QTabBar::tab:selected { background: #FFFFFF; }
QCheckBox, QRadioButton { spacing: 6px; }
QSpinBox::up-button, QDoubleSpinBox::up-button { width: 16px; }
"""


def apply_theme(app: QApplication, font_family: str = "Microsoft YaHei UI", font_size: int = 9) -> None:
    app.setStyle("Fusion")
    font = QFont(font_family, font_size)
    font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    app.setFont(font)

    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(LIGHT_COLORS["window"]))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(LIGHT_COLORS["text"]))
    palette.setColor(QPalette.ColorRole.Base, QColor("#FFFFFF"))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(LIGHT_COLORS["panel_alt"]))
    palette.setColor(QPalette.ColorRole.Text, QColor(LIGHT_COLORS["text"]))
    palette.setColor(QPalette.ColorRole.Button, QColor("#FFFFFF"))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(LIGHT_COLORS["text"]))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(LIGHT_COLORS["accent"]))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#FFFFFF"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor("#FFFFFF"))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor(LIGHT_COLORS["text"]))
    app.setPalette(palette)
    app.setStyleSheet(STYLESHEET)
