"""Renk, yazı tipi ve stil sayfası. Tek yerden yönetilir; gündüz/gece sistemle uyumludur."""
from __future__ import annotations

from PySide6.QtGui import QColor, QFont

LIGHT = {
    "bg": "#F3F4EE", "side": "#E4E8DC", "surface": "#FBFBF7", "raised": "#FFFFFF",
    "ink": "#1D2A22", "muted": "#5F6D64", "faint": "#93A097", "line": "#D8DDD0", "line_strong": "#BCC5B6",
    "leaf": "#2E6B45", "leaf_hover": "#25583A", "on_leaf": "#F6F8EC",
    "pear": "#BBD13B", "dusk": "#46667F", "warn": "#B5483A",
    "active": "#2E6B45", "idle": "#C6CEBE", "unknown": "#B9BFB2",
    "primary_bg": "#2E6B45", "primary_fg": "#F6F8EC", "primary_hover": "#25583A",
    "input": "#FFFFFF", "hover": "#E9EDE1", "sel": "#DCE6D4",
}
DARK = {
    "bg": "#101B1D", "side": "#0B1416", "surface": "#162529", "raised": "#1B2C31",
    "ink": "#E6EBE2", "muted": "#8FA19B", "faint": "#5C706A", "line": "#233438", "line_strong": "#35494D",
    "leaf": "#82C197", "leaf_hover": "#9DD2AE", "on_leaf": "#10201A",
    "pear": "#E3DE9B", "dusk": "#85AACA", "warn": "#E48B79",
    "active": "#82C197", "idle": "#35494D", "unknown": "#566A68",
    "primary_bg": "#E3DE9B", "primary_fg": "#16262A", "primary_hover": "#EFEAB0",
    "input": "#0F1A1C", "hover": "#1D3036", "sel": "#223A3F",
}

_state = {"name": "light", "t": LIGHT}


def tokens() -> dict[str, str]:
    return _state["t"]


def name() -> str:
    return _state["name"]


def color(key: str) -> QColor:
    return QColor(_state["t"][key])


def set_theme(theme: str) -> None:
    _state["name"] = "dark" if theme == "dark" else "light"
    _state["t"] = DARK if theme == "dark" else LIGHT


def resolve(setting: str) -> str:
    """'system' ise Windows uygulama temasına bakar."""
    if setting in ("light", "dark"):
        return setting
    try:
        from ..activity.winapi import apps_prefer_dark
        pref = apps_prefer_dark()
        if pref is not None:
            return "dark" if pref else "light"
    except Exception:
        pass
    try:
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QGuiApplication
        scheme = QGuiApplication.styleHints().colorScheme()
        return "dark" if scheme == Qt.ColorScheme.Dark else "light"
    except Exception:
        return "light"


FAMILIES = ["Segoe UI Variable Text", "Segoe UI", "Helvetica Neue", "Arial", "sans-serif"]
DISPLAY_FAMILIES = ["Segoe UI Variable Display", "Segoe UI Light", "Segoe UI", "Arial", "sans-serif"]


def font(px: int = 14, weight: QFont.Weight = QFont.Weight.Normal, display: bool = False) -> QFont:
    f = QFont()
    f.setFamilies(DISPLAY_FAMILIES if display else FAMILIES)
    f.setPixelSize(px)
    f.setWeight(weight)
    return f


def stylesheet() -> str:
    t = _state["t"]
    fam = ", ".join(f'"{x}"' for x in FAMILIES[:-1])
    disp = ", ".join(f'"{x}"' for x in DISPLAY_FAMILIES[:-1])
    return f"""
* {{ font-family: {fam}; font-size: 14px; color: {t['ink']}; }}
QWidget {{ background: transparent; }}
QToolTip {{ background: {t['raised']}; color: {t['ink']}; border: 1px solid {t['line_strong']}; padding: 5px 8px; }}
QLabel {{ background: transparent; }}
QLabel[role="display"] {{ font-family: {disp}; font-size: 54px; font-weight: 300; }}
QLabel[role="figure"] {{ font-family: {disp}; font-size: 30px; font-weight: 300; }}
QLabel[role="h1"] {{ font-size: 22px; font-weight: 600; }}
QLabel[role="h2"] {{ font-size: 15px; font-weight: 600; }}
QLabel[role="muted"] {{ color: {t['muted']}; }}
QLabel[role="small"] {{ color: {t['muted']}; font-size: 12px; }}
QLabel[role="warn"] {{ color: {t['warn']}; }}
QLabel[role="dusk"] {{ color: {t['dusk']}; }}
QPushButton {{ border: 1px solid {t['line_strong']}; border-radius: 8px; padding: 8px 16px; background: transparent; }}
QPushButton:hover {{ background: {t['hover']}; }}
QPushButton:disabled {{ color: {t['faint']}; border-color: {t['line']}; }}
QPushButton[variant="primary"] {{ background: {t['primary_bg']}; color: {t['primary_fg']}; border: 1px solid {t['primary_bg']}; font-weight: 600; }}
QPushButton[variant="primary"]:hover {{ background: {t['primary_hover']}; border-color: {t['primary_hover']}; }}
QPushButton[variant="primary"]:disabled {{ background: {t['line']}; border-color: {t['line']}; color: {t['faint']}; }}
QPushButton[variant="ghost"] {{ border: 1px solid transparent; color: {t['muted']}; }}
QPushButton[variant="ghost"]:hover {{ background: {t['hover']}; color: {t['ink']}; }}
QPushButton[variant="danger"] {{ color: {t['warn']}; border-color: {t['warn']}; }}
QPushButton[variant="chip"] {{ border-radius: 14px; padding: 5px 14px; }}
QPushButton[variant="chip"]:checked {{ background: {t['sel']}; border-color: {t['leaf']}; color: {t['ink']}; font-weight: 600; }}
QPushButton[variant="seg"] {{ border: 1px solid {t['line_strong']}; border-radius: 0; padding: 6px 14px; margin-left: -1px; }}
QPushButton[variant="seg"]:checked {{ background: {t['sel']}; font-weight: 600; }}
QLineEdit, QPlainTextEdit, QSpinBox, QTimeEdit, QComboBox {{ background: {t['input']}; border: 1px solid {t['line_strong']}; border-radius: 8px; padding: 6px 10px; selection-background-color: {t['leaf']}; selection-color: {t['on_leaf']}; }}
QLineEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QTimeEdit:focus, QComboBox:focus {{ border: 1px solid {t['leaf']}; }}
QSpinBox::up-button, QSpinBox::down-button, QTimeEdit::up-button, QTimeEdit::down-button {{ width: 16px; border: none; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{ background: {t['raised']}; border: 1px solid {t['line_strong']}; selection-background-color: {t['sel']}; selection-color: {t['ink']}; outline: 0; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid {t['line_strong']}; border-radius: 4px; background: {t['input']}; }}
QCheckBox::indicator:checked {{ background: {t['leaf']}; border-color: {t['leaf']}; }}
QRadioButton {{ spacing: 8px; }}
QRadioButton::indicator {{ width: 16px; height: 16px; border: 1px solid {t['line_strong']}; border-radius: 9px; background: {t['input']}; }}
QRadioButton::indicator:checked {{ background: {t['leaf']}; border: 4px solid {t['input']}; outline: 1px solid {t['leaf']}; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {t['line_strong']}; border-radius: 3px; min-height: 30px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar:horizontal {{ height: 0; }}
QMenu {{ background: {t['raised']}; border: 1px solid {t['line_strong']}; padding: 6px; }}
QMenu::item {{ padding: 7px 22px 7px 14px; border-radius: 6px; }}
QMenu::item:selected {{ background: {t['sel']}; }}
QMenu::separator {{ height: 1px; background: {t['line']}; margin: 5px 8px; }}
QListWidget {{ background: transparent; border: none; outline: 0; }}
QListWidget::item {{ padding: 8px 4px; border-bottom: 1px solid {t['line']}; }}
QListWidget::item:selected {{ background: {t['sel']}; color: {t['ink']}; }}
"""
