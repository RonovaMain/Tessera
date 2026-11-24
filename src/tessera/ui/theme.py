from __future__ import annotations

from string import Template

LIGHT = dict(bg="#F5F5FA", card="#FFFFFF", text="#1E1F2E", muted="#6B6D80", border="#E1E2EE", accent="#6C5CE7",
             accent_hover="#5B4BD6", accent_text="#FFFFFF", hover="#EFEEFB", field="#FFFFFF", danger="#D6455D")
DARK = dict(bg="#13131B", card="#1C1D29", text="#ECECF4", muted="#9A9CB2", border="#2C2D3D", accent="#8B7CFF",
            accent_hover="#9D90FF", accent_text="#12121A", hover="#252636", field="#161722", danger="#FF6B81")

_QSS = Template("""
QWidget { background: $bg; color: $text; font-size: 13px; }
QLabel, QCheckBox, QRadioButton { background: transparent; }
QFrame#card { background: $card; border: 1px solid $border; border-radius: 14px; }
QFrame#card QLabel, QFrame#card QCheckBox, QFrame#card QRadioButton { background: transparent; }
QLabel#h1 { font-size: 24px; font-weight: 700; }
QLabel#h2 { font-size: 14px; font-weight: 600; }
QLabel#muted { color: $muted; }
QLabel#danger { color: $danger; font-weight: 600; }
QLabel#stat { font-size: 24px; font-weight: 700; color: $accent; }
QLineEdit, QComboBox, QSpinBox { background: $field; border: 1px solid $border; border-radius: 9px;
    padding: 7px 10px; selection-background-color: $accent; selection-color: $accent_text; }
QLineEdit:focus, QComboBox:focus, QSpinBox:focus { border: 1px solid $accent; }
QComboBox::drop-down { border: none; width: 22px; }
QComboBox QAbstractItemView { background: $card; border: 1px solid $border; selection-background-color: $accent;
    selection-color: $accent_text; outline: none; }
QPushButton { background: $card; border: 1px solid $border; border-radius: 10px; padding: 8px 16px; }
QPushButton:hover { background: $hover; }
QPushButton:disabled { color: $muted; }
QPushButton#primary { background: $accent; color: $accent_text; border: none; font-weight: 600; padding: 10px 24px; }
QPushButton#primary:hover { background: $accent_hover; }
QPushButton#primary:disabled { background: $border; color: $muted; }
QPushButton#tab { border: none; border-radius: 0; background: transparent; color: $muted; padding: 8px 14px;
    border-bottom: 2px solid transparent; font-weight: 600; }
QPushButton#tab:hover { color: $text; }
QPushButton#tab:checked { color: $text; border-bottom: 2px solid $accent; }
QCheckBox, QRadioButton { spacing: 8px; }
QProgressBar { background: $border; border: none; border-radius: 6px; min-height: 12px; max-height: 12px; }
QProgressBar::chunk { background: $accent; border-radius: 6px; }
QTableView, QTreeWidget { background: $card; border: 1px solid $border; border-radius: 10px;
    alternate-background-color: $hover; selection-background-color: $accent; selection-color: $accent_text; outline: none; }
QHeaderView::section { background: $card; color: $muted; border: none; border-bottom: 1px solid $border; padding: 6px 8px; }
QTabWidget::pane { border: none; }
QTabBar::tab { padding: 8px 16px; background: transparent; color: $muted; border-bottom: 2px solid transparent; }
QTabBar::tab:selected { color: $text; border-bottom: 2px solid $accent; }
QScrollArea { border: none; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 0; }
QScrollBar::handle:vertical { background: $border; border-radius: 5px; min-height: 30px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 0; }
QScrollBar::handle:horizontal { background: $border; border-radius: 5px; min-width: 30px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
QMenu { background: $card; border: 1px solid $border; padding: 6px; }
QMenu::item { padding: 7px 24px; border-radius: 6px; }
QMenu::item:selected { background: $accent; color: $accent_text; }
QToolButton { background: transparent; border: none; padding: 4px 10px; border-radius: 8px; font-size: 20px; }
QToolButton:hover { background: $hover; }
QToolButton::menu-indicator { image: none; }
QToolTip { background: $card; color: $text; border: 1px solid $border; padding: 4px; }
""")


def build_qss(dark: bool) -> str:
    return _QSS.substitute(DARK if dark else LIGHT)
