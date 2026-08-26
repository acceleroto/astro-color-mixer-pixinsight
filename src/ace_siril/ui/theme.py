"""Visual constants and the independent ACE for Siril Qt theme."""

from __future__ import annotations

ACE_GOLD = "#d2ad3f"
ACE_GOLD_BRIGHT = "#f0cf63"
ACE_GOLD_MUTED = "#9f8430"
ACE_CHARCOAL = "#303030"
ACE_PANEL = "#3a3a3a"
ACE_PANEL_DARK = "#272727"
ACE_INPUT = "#1f252a"
ACE_TEXT = "#e1e1e1"
ACE_MUTED = "#a9a9a9"
ACE_BLUE = "#537d9e"
ACE_RED = "#aa5b51"

SIRIL_ACE_STYLE = f"""
QMainWindow, QWidget {{
    background-color: {ACE_CHARCOAL};
    color: {ACE_TEXT};
    font-size: 11px;
}}
QMainWindow {{
    border: 1px solid #171717;
}}
QLabel {{
    color: {ACE_TEXT};
}}
QLabel[role="muted"] {{
    color: {ACE_MUTED};
}}
QLabel[role="gold"] {{
    color: {ACE_GOLD_BRIGHT};
    font-weight: 600;
}}
QLabel[role="section-title"] {{
    color: {ACE_GOLD_BRIGHT};
    font-weight: 700;
    font-size: 12px;
}}
QFrame[role="panel"] {{
    background-color: {ACE_PANEL};
    border: 1px solid #4b4b4b;
    border-radius: 2px;
}}
QFrame[role="preview"] {{
    background-color: {ACE_PANEL_DARK};
    border: 1px solid #505050;
}}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
    background-color: {ACE_INPUT};
    color: #f0f0f0;
    border: 1px solid #5b6267;
    border-radius: 2px;
    padding: 2px 5px;
    selection-background-color: {ACE_BLUE};
}}
QComboBox::drop-down {{
    width: 18px;
    border: 0;
}}
QComboBox QAbstractItemView {{
    background-color: {ACE_INPUT};
    color: #f0f0f0;
    selection-background-color: {ACE_BLUE};
    selection-color: #ffffff;
}}
QPushButton, QToolButton {{
    background-color: #454545;
    color: #eeeeee;
    border: 1px solid #636363;
    border-radius: 2px;
    padding: 4px 8px;
}}
QPushButton:hover, QToolButton:hover {{
    background-color: #505050;
    border-color: {ACE_GOLD_MUTED};
}}
QPushButton:pressed, QToolButton:pressed, QToolButton:checked {{
    background-color: #5d502c;
    border-color: {ACE_GOLD};
}}
QPushButton:disabled, QToolButton:disabled {{
    color: #858585;
    background-color: #373737;
    border-color: #494949;
}}
QToolButton[role="reset"] {{
    color: #d2d2d2;
    background-color: transparent;
    border: 1px solid transparent;
    padding: 0;
    font-size: 14px;
    font-weight: 600;
}}
QToolButton[role="reset"]:hover {{
    color: {ACE_GOLD_BRIGHT};
    background-color: #3d3a30;
    border-color: {ACE_GOLD_MUTED};
}}
QToolButton[role="reset"]:pressed {{
    color: {ACE_GOLD_BRIGHT};
    background-color: #5d502c;
    border-color: {ACE_GOLD};
}}
QToolButton[role="reset"]:disabled {{
    color: #858585;
    background-color: transparent;
    border-color: transparent;
}}
QRadioButton::indicator:checked, QCheckBox::indicator:checked {{
    background-color: {ACE_GOLD};
    border: 1px solid {ACE_GOLD_BRIGHT};
}}
QRadioButton::indicator, QCheckBox::indicator {{
    width: 10px;
    height: 10px;
    border: 1px solid #777777;
    background-color: #252525;
}}
QCheckBox:disabled {{
    color: #858585;
}}
QCheckBox::indicator:disabled {{
    background-color: #303030;
    border-color: #555555;
}}
QCheckBox::indicator:checked:disabled {{
    background-color: #4b4b4b;
    border-color: #666666;
}}
QSpinBox::up-button, QDoubleSpinBox::up-button,
QSpinBox::down-button, QDoubleSpinBox::down-button {{
    subcontrol-origin: border;
    width: 14px;
    height: 9px;
    background-color: #384047;
    border-left: 1px solid #5b6267;
}}
QSpinBox::up-button, QDoubleSpinBox::up-button {{
    subcontrol-position: top right;
    border-bottom: 1px solid #5b6267;
}}
QSpinBox::down-button, QDoubleSpinBox::down-button {{
    subcontrol-position: bottom right;
}}
QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover,
QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {{
    background-color: #4a4634;
    border-left-color: {ACE_GOLD_MUTED};
}}
QSlider::groove:horizontal {{
    height: 4px;
    background: #1b1d1f;
    border: 1px solid #565b5f;
    border-radius: 2px;
}}
QSlider::sub-page:horizontal {{
    background: {ACE_GOLD_MUTED};
    border-radius: 2px;
}}
QSlider::add-page:horizontal {{
    background: #222629;
    border-radius: 2px;
}}
QSlider::handle:horizontal {{
    width: 13px;
    margin: -5px 0;
    background: #d9d9d9;
    border: 1px solid #777777;
    border-radius: 6px;
}}
QSlider::handle:horizontal:hover {{
    background: #ffffff;
    border-color: {ACE_GOLD_BRIGHT};
}}
QSlider::tick-mark:horizontal {{
    width: 1px;
    height: 5px;
    background: #a7a7a7;
}}
QTabBar::tab {{
    background: #3e3e3e;
    color: #c4c4c4;
    border: 1px solid #555555;
    border-bottom: 0;
    padding: 5px 8px;
    margin-right: 1px;
}}
QTabBar::tab:selected {{
    background: #5a4d2b;
    color: #f6d66c;
    border-color: {ACE_GOLD};
}}
QTabBar::tab:hover {{
    color: #ffffff;
}}
QListWidget {{
    background-color: #292929;
    color: #d8d8d8;
    border: 1px solid #505050;
    outline: 0;
}}
QListWidget::item {{
    padding: 4px 5px;
    border-bottom: 1px solid #3e3e3e;
}}
QListWidget::item:selected {{
    background-color: #5d502c;
    color: #f6d66c;
}}
QProgressBar {{
    background-color: #232323;
    border: 1px solid #505050;
    border-radius: 2px;
}}
QProgressBar::chunk {{
    background-color: {ACE_GOLD};
    border-radius: 1px;
}}
QStatusBar, QMenuBar, QMenu {{
    background-color: #272727;
    color: #d8d8d8;
}}
QScrollBar#aceOverlayScrollBar:vertical {{
    background: transparent;
    width: 10px;
    margin: 1px 0;
}}
QScrollBar#aceOverlayScrollBar::handle:vertical {{
    background: #666666;
    border: 1px solid #858585;
    border-radius: 4px;
    min-height: 24px;
    margin: 1px;
}}
QScrollBar#aceOverlayScrollBar::handle:vertical:hover {{
    background: #929292;
    border-color: #c0c0c0;
}}
QScrollBar#aceOverlayScrollBar::add-line:vertical,
QScrollBar#aceOverlayScrollBar::sub-line:vertical,
QScrollBar#aceOverlayScrollBar::add-page:vertical,
QScrollBar#aceOverlayScrollBar::sub-page:vertical {{
    background: transparent;
    height: 0;
    border: 0;
}}
QMenuBar::item:selected, QMenu::item:selected {{
    background-color: #5d502c;
    color: #f6d66c;
}}
QSplitter::handle {{
    background-color: #1f1f1f;
}}
QScrollArea {{
    border: 0;
    background-color: transparent;
}}
"""

__all__ = [
    "ACE_BLUE",
    "ACE_CHARCOAL",
    "ACE_GOLD",
    "ACE_GOLD_BRIGHT",
    "ACE_GOLD_MUTED",
    "ACE_INPUT",
    "ACE_MUTED",
    "ACE_PANEL",
    "ACE_PANEL_DARK",
    "ACE_RED",
    "ACE_TEXT",
    "SIRIL_ACE_STYLE",
]
