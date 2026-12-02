"""Dark theme: palette + global stylesheet."""

from __future__ import annotations

BG = "#0F1116"
SURFACE = "#161A22"
SURFACE_2 = "#1C2130"
SURFACE_3 = "#232939"
BORDER = "#252B3A"
BORDER_STRONG = "#333B4F"
TEXT = "#E9EDF5"
TEXT_DIM = "#8C95A9"
TEXT_FAINT = "#5E6679"
ACCENT = "#5B8CFF"
ACCENT_DIM = "#3E6BE0"
OK = "#3DD68C"
WARN = "#F5B544"
BAD = "#FF6B6B"
CANVAS = "#080A0E"

FONT_UI = '"Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI", sans-serif'
FONT_MONO = '"Cascadia Mono", "Consolas", monospace'

QSS = f"""
* {{
    font-family: {FONT_UI};
    outline: none;
}}
QWidget#Root {{
    background: {BG};
}}
QMainWindow {{
    background: {BG};
}}
QToolTip {{
    background: {SURFACE_3};
    color: {TEXT};
    border: 1px solid {BORDER_STRONG};
    border-radius: 6px;
    padding: 6px 9px;
}}

/* ---------- text ---------- */
QLabel {{
    color: {TEXT};
    background: transparent;
}}
QLabel#Title {{
    font-size: 16px;
    font-weight: 600;
    letter-spacing: 0.5px;
}}
QLabel#Subtitle {{
    color: {TEXT_FAINT};
    font-size: 11px;
}}
QLabel#SectionLabel {{
    color: {TEXT_FAINT};
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 1.2px;
}}
QLabel#Hint {{
    color: {TEXT_FAINT};
    font-size: 11px;
}}
QLabel#Mono {{
    font-family: {FONT_MONO};
    color: {TEXT_DIM};
    font-size: 11px;
}}

/* ---------- panels ---------- */
QFrame#Panel {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 12px;
}}
QFrame#Card {{
    background: {SURFACE_2};
    border: 1px solid {BORDER};
    border-radius: 10px;
}}
QFrame#Divider {{
    background: {BORDER};
    max-height: 1px;
    min-height: 1px;
    border: none;
}}

/* ---------- buttons ---------- */
QPushButton {{
    background: {SURFACE_2};
    color: {TEXT};
    border: 1px solid {BORDER_STRONG};
    border-radius: 8px;
    padding: 7px 14px;
    font-size: 12px;
}}
QPushButton:hover {{
    background: {SURFACE_3};
    border-color: {ACCENT};
}}
QPushButton:pressed {{
    background: {BORDER_STRONG};
}}
QPushButton:disabled {{
    color: {TEXT_FAINT};
    border-color: {BORDER};
    background: {SURFACE};
}}
QPushButton#Primary {{
    background: {ACCENT};
    color: #FFFFFF;
    border: 1px solid {ACCENT};
    font-weight: 600;
    font-size: 13px;
    padding: 11px 18px;
    border-radius: 9px;
}}
QPushButton#Primary:hover {{
    background: #6E9AFF;
    border-color: #6E9AFF;
}}
QPushButton#Primary:pressed {{
    background: {ACCENT_DIM};
}}
QPushButton#Primary:disabled {{
    background: {SURFACE_3};
    color: {TEXT_FAINT};
    border-color: {BORDER_STRONG};
}}
QPushButton#Ghost {{
    background: transparent;
    border: 1px solid transparent;
    color: {TEXT_DIM};
    padding: 6px 10px;
}}
QPushButton#Ghost:hover {{
    background: {SURFACE_2};
    color: {TEXT};
    border-color: {BORDER};
}}
QPushButton#Ghost:disabled {{
    color: {TEXT_FAINT};
    background: transparent;
    border-color: transparent;
}}
QPushButton#Danger {{
    background: transparent;
    border: 1px solid {BORDER_STRONG};
    color: {BAD};
}}
QPushButton#Danger:hover {{
    background: rgba(255, 107, 107, 0.12);
    border-color: {BAD};
}}
QPushButton#ModeOption {{
    text-align: left;
    padding: 9px 12px;
    background: transparent;
    border: 1px solid {BORDER};
    color: {TEXT_DIM};
    border-radius: 8px;
    font-size: 12px;
}}
QPushButton#ModeOption:hover {{
    border-color: {BORDER_STRONG};
    color: {TEXT};
    background: {SURFACE_2};
}}
QPushButton#ModeOption:checked {{
    background: rgba(91, 140, 255, 0.14);
    border: 1px solid {ACCENT};
    color: {ACCENT};
    font-weight: 600;
}}
QPushButton#Pill {{
    border-radius: 9px;
    padding: 2px 10px;
    font-size: 11px;
    font-weight: 600;
    border: 1px solid transparent;
}}
QLabel#Pill {{
    border-radius: 9px;
    padding: 2px 9px;
    font-size: 11px;
    font-weight: 600;
}}

/* ---------- list ---------- */
QListWidget {{
    background: transparent;
    border: none;
    outline: none;
}}
QListWidget::item {{
    border-radius: 8px;
    margin: 2px 4px;
    padding: 0px;
}}
QListWidget::item:hover {{
    background: {SURFACE_2};
}}
QListWidget::item:selected {{
    background: {SURFACE_3};
}}

/* ---------- inputs ---------- */
QLineEdit, QSpinBox, QComboBox {{
    background: {SURFACE_2};
    color: {TEXT};
    border: 1px solid {BORDER_STRONG};
    border-radius: 7px;
    padding: 6px 9px;
    selection-background-color: {ACCENT};
    selection-color: #FFFFFF;
}}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{
    border-color: {ACCENT};
}}
QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled {{
    color: {TEXT_FAINT};
    background: {SURFACE};
}}
QComboBox::drop-down {{
    border: none;
    width: 22px;
}}
QComboBox QAbstractItemView {{
    background: {SURFACE_2};
    border: 1px solid {BORDER_STRONG};
    border-radius: 8px;
    selection-background-color: {ACCENT};
    color: {TEXT};
    padding: 4px;
    outline: none;
}}
QSpinBox::up-button, QSpinBox::down-button {{
    width: 14px;
    background: {SURFACE_3};
    border: none;
}}
QSpinBox::up-button:hover, QSpinBox::down-button:hover {{
    background: {ACCENT_DIM};
}}

/* ---------- checkbox / radio ---------- */
QCheckBox, QRadioButton {{
    color: {TEXT};
    font-size: 12px;
    spacing: 8px;
    padding: 3px 0;
}}
QCheckBox::indicator, QRadioButton::indicator {{
    width: 15px;
    height: 15px;
    border: 1px solid {BORDER_STRONG};
    background: {SURFACE_2};
}}
QCheckBox::indicator {{
    border-radius: 4px;
}}
QRadioButton::indicator {{
    border-radius: 8px;
}}
QCheckBox::indicator:hover, QRadioButton::indicator:hover {{
    border-color: {ACCENT};
}}
QCheckBox::indicator:checked {{
    background: {ACCENT};
    border-color: {ACCENT};
}}
QRadioButton::indicator:checked {{
    background: {ACCENT};
    border: 4px solid {SURFACE};
}}

/* ---------- slider ---------- */
QSlider::groove:horizontal {{
    height: 4px;
    border-radius: 2px;
    background: {SURFACE_3};
}}
QSlider::sub-page:horizontal {{
    height: 4px;
    border-radius: 2px;
    background: {ACCENT};
}}
QSlider::handle:horizontal {{
    width: 14px;
    height: 14px;
    margin: -6px 0;
    border-radius: 7px;
    background: #FFFFFF;
    border: 2px solid {ACCENT};
}}
QSlider::handle:horizontal:hover {{
    background: {ACCENT};
}}
QSlider:disabled::groove:horizontal {{
    background: {SURFACE_2};
}}
QSlider:disabled::sub-page:horizontal {{
    background: {SURFACE_3};
}}
QSlider:disabled::handle:horizontal {{
    background: {BORDER_STRONG};
    border-color: {SURFACE};
}}

/* ---------- progress ---------- */
QProgressBar {{
    background: {SURFACE_3};
    border: none;
    border-radius: 3px;
    height: 6px;
    text-align: center;
    color: transparent;
}}
QProgressBar::chunk {{
    background: {ACCENT};
    border-radius: 3px;
}}

/* ---------- scrollbars ---------- */
QScrollBar:vertical {{
    background: transparent;
    width: 10px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: {BORDER_STRONG};
    border-radius: 3px;
    min-height: 30px;
}}
QScrollBar::handle:vertical:hover {{
    background: {TEXT_FAINT};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: none;
    height: 0px;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 10px;
    margin: 2px;
}}
QScrollBar::handle:horizontal {{
    background: {BORDER_STRONG};
    border-radius: 3px;
    min-width: 30px;
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
    background: none;
    width: 0px;
}}

/* ---------- splitter ---------- */
QSplitter::handle {{
    background: transparent;
}}
QSplitter::handle:horizontal {{
    width: 10px;
}}
"""
