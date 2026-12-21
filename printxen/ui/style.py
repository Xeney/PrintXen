"""Visual theme for PrintXen."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"

# Core palette
BG = "#0A0F1E"
BG_ELEVATED = "#0E1426"
SIDEBAR = "#0C1222"
CARD = "#121A2E"
CARD_SOFT = "#10172A"
BORDER = "#202B47"
BORDER_SOFT = "#1A233B"
TEXT = "#EEF1FC"
TEXT_SOFT = "#B5C0DC"
MUTED = "#8491B2"
DIM = "#647194"
ACCENT = "#7C5CFF"
ACCENT_2 = "#3BC8FF"
SUCCESS = "#43DEA1"
WARNING = "#FFC15E"
DANGER = "#FF6B86"


def build_stylesheet() -> str:
    assets = ASSETS_DIR.as_posix()
    return f"""
* {{
    font-family: "Segoe UI Variable Text", "Segoe UI", "Inter", sans-serif;
    outline: none;
}}
QMainWindow, QWidget#Root {{
    background-color: {BG};
}}
QWidget {{
    color: {TEXT};
    font-size: 13px;
}}
QLabel {{
    background: transparent;
    color: {TEXT};
}}
QToolTip {{
    background-color: #17213A;
    color: {TEXT};
    border: 1px solid #33426B;
    border-radius: 6px;
    padding: 6px 8px;
    font-size: 12px;
}}

/* ---------- Sidebar ---------- */
QFrame#Sidebar {{
    background-color: {SIDEBAR};
    border-right: 1px solid {BORDER_SOFT};
}}
QLabel#BrandName {{
    color: #F7F8FF;
    font-size: 21px;
    font-weight: 700;
}}
QLabel#BrandTag {{
    color: #7482A6;
    font-size: 9px;
    font-weight: 700;
}}
QPushButton#NavButton {{
    text-align: left;
    padding: 11px 14px;
    border-radius: 12px;
    border: 1px solid transparent;
    background: transparent;
    color: #8E9BBD;
    font-weight: 600;
    font-size: 13px;
}}
QPushButton#NavButton:hover {{
    background-color: #131B31;
    color: #DCE4FB;
}}
QPushButton#NavButton[active="true"] {{
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #1D2750, stop:1 #151D38);
    border: 1px solid #2D3A69;
    color: #F4F6FF;
}}
QLabel#SidebarSection {{
    color: #5F6C8F;
    font-size: 10px;
    font-weight: 700;
}}
QFrame#SidebarStatus {{
    background-color: #10182C;
    border: 1px solid {BORDER_SOFT};
    border-radius: 14px;
}}

/* ---------- Cards ---------- */
QFrame#Card {{
    background-color: {CARD};
    border: 1px solid {BORDER};
    border-radius: 18px;
}}
QFrame#CardSoft {{
    background-color: {CARD_SOFT};
    border: 1px solid {BORDER_SOFT};
    border-radius: 14px;
}}
QFrame#CardAccent {{
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #1B2347, stop:1 #111A31);
    border: 1px solid #2C3A66;
    border-radius: 18px;
}}
QFrame#DeviceRow {{
    background-color: #0F172B;
    border: 1px solid #1F2A45;
    border-radius: 13px;
}}
QFrame#DeviceRow:hover {{
    background-color: #131D36;
    border: 1px solid #33426E;
}}
QFrame#DeviceRow[selected="true"] {{
    background-color: #182246;
    border: 1px solid {ACCENT};
}}
QFrame#Divider {{
    background-color: #1E2842;
    max-height: 1px;
    min-height: 1px;
    border: none;
}}

/* ---------- Typography ---------- */
QLabel#PageTitle {{
    color: #F6F7FF;
    font-size: 26px;
    font-weight: 700;
}}
QLabel#PageSubtitle {{
    color: {MUTED};
    font-size: 13px;
}}
QLabel#SectionTitle {{
    color: #EDF0FB;
    font-size: 14px;
    font-weight: 600;
}}
QLabel#SectionCaption {{
    color: #6E7C9F;
    font-size: 10px;
    font-weight: 700;
}}
QLabel#FieldLabel {{
    color: #D4DBEF;
    font-size: 12px;
    font-weight: 500;
}}
QLabel#ValueLabel {{
    color: #B9ABFF;
    font-size: 12px;
    font-weight: 600;
}}
QLabel#Muted {{
    color: {MUTED};
    font-size: 12px;
}}
QLabel#Tiny {{
    color: {DIM};
    font-size: 11px;
}}
QLabel#EmptyTitle {{
    color: #F1F4FF;
    font-size: 20px;
    font-weight: 700;
}}
QLabel#EmptyText {{
    color: #8F9BBA;
    font-size: 13px;
}}
QLabel#EmptyFormats {{
    color: #627092;
    font-size: 11px;
}}
QLabel#FileName {{
    color: #EEF1FC;
    font-size: 13px;
    font-weight: 600;
}}
QLabel#BrandLink {{
    color: #A99BFF;
    font-weight: 600;
    font-size: 12px;
}}
QLabel#InfoChip {{
    color: #93A0C2;
    background-color: #0E1629;
    border: 1px solid #1E2944;
    border-radius: 9px;
    padding: 4px 9px;
    font-size: 11px;
}}
QLabel#PreviewBadge {{
    color: #B8ADFF;
    background-color: rgba(124, 92, 255, 0.13);
    border: 1px solid rgba(124, 92, 255, 0.28);
    border-radius: 8px;
    padding: 3px 8px;
    font-size: 9px;
    font-weight: 700;
}}

/* ---------- Buttons ---------- */
QPushButton#PrimaryButton {{
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7C5CFF, stop:1 #39C8FF);
    color: #0A0F1E;
    border: none;
    border-radius: 12px;
    padding: 12px 22px;
    font-size: 14px;
    font-weight: 700;
}}
QPushButton#PrimaryButton:hover {{
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #8D72FF, stop:1 #57D2FF);
}}
QPushButton#PrimaryButton:pressed {{
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #6A4BE8, stop:1 #2CB4E6);
}}
QPushButton#PrimaryButton:disabled {{
    background-color: #1C2640;
    color: #607092;
}}
QPushButton#SecondaryButton {{
    background-color: #1A2440;
    color: #DDE5FB;
    border: 1px solid #2C3A60;
    border-radius: 10px;
    padding: 9px 16px;
    font-weight: 600;
    font-size: 12px;
}}
QPushButton#SecondaryButton:hover {{
    background-color: #223053;
    border-color: #405284;
}}
QPushButton#SecondaryButton:pressed {{
    background-color: #16203A;
}}
QPushButton#SecondaryButton:disabled {{
    background-color: #131B30;
    color: #586588;
    border-color: #1E2944;
}}
QPushButton#GhostButton {{
    background: transparent;
    border: none;
    color: #96A2C2;
    border-radius: 8px;
    padding: 6px 8px;
    font-weight: 500;
    font-size: 12px;
}}
QPushButton#GhostButton:hover {{
    background-color: #18213A;
    color: #E7ECFF;
}}
QPushButton#GhostButton:disabled {{
    color: #4D5A7C;
}}
QPushButton#DangerButton {{
    background-color: rgba(255, 107, 134, 0.10);
    border: 1px solid rgba(255, 107, 134, 0.35);
    color: #FF93A7;
    border-radius: 10px;
    padding: 9px 16px;
    font-weight: 600;
    font-size: 12px;
}}
QPushButton#DangerButton:hover {{
    background-color: rgba(255, 107, 134, 0.19);
}}
QPushButton#DangerButton:disabled {{
    color: #7A4B5A;
    border-color: #3B2A3B;
    background-color: transparent;
}}
QPushButton#SegmentButton {{
    background: transparent;
    border: none;
    color: #8794B6;
    padding: 7px 14px;
    border-radius: 9px;
    font-size: 12px;
    font-weight: 600;
}}
QPushButton#SegmentButton:hover {{
    color: #DDE4FA;
}}
QPushButton#SegmentButton:checked {{
    background-color: #27345F;
    color: #F5F7FF;
}}
QFrame#Segmented {{
    background-color: #0D1528;
    border: 1px solid #1D2742;
    border-radius: 12px;
}}

/* ---------- Inputs ---------- */
QComboBox, QLineEdit {{
    background-color: #0E162A;
    border: 1px solid #263252;
    border-radius: 10px;
    padding: 8px 12px;
    color: #E9EDFC;
    font-size: 12px;
    selection-background-color: #7C5CFF;
    selection-color: #FFFFFF;
}}
QComboBox:hover, QLineEdit:hover {{
    border-color: #364673;
}}
QComboBox:focus, QLineEdit:focus {{
    border-color: #7C5CFF;
}}
QComboBox:disabled, QLineEdit:disabled {{
    color: #5D6A8C;
    background-color: #0C1323;
    border-color: #1A233A;
}}
QComboBox::drop-down {{
    border: none;
    width: 28px;
    padding-right: 4px;
}}
QComboBox::down-arrow {{
    image: url({assets}/chevron_down.png);
    width: 12px;
    height: 12px;
}}
QComboBox QAbstractItemView {{
    background-color: #121A2E;
    border: 1px solid #2B385C;
    border-radius: 8px;
    padding: 4px;
    color: #E9EDFC;
    selection-background-color: #27345F;
    selection-color: #FFFFFF;
    outline: 0;
}}
QLineEdit {{
    padding: 9px 12px;
}}
QScrollArea {{
    border: none;
    background: transparent;
}}
QScrollArea > QWidget > QWidget {{
    background: transparent;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 2px 0;
}}
QScrollBar::handle:vertical {{
    background: #2B385B;
    min-height: 30px;
    border-radius: 4px;
}}
QScrollBar::handle:vertical:hover {{
    background: #3D4D7A;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
}}
QSlider::groove:horizontal {{
    height: 6px;
    background-color: #222D4B;
    border-radius: 3px;
}}
QSlider::sub-page:horizontal {{
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7C5CFF, stop:1 #3BC8FF);
    border-radius: 3px;
}}
QSlider::handle:horizontal {{
    width: 16px;
    height: 16px;
    margin: -5px 0;
    border-radius: 8px;
    background-color: #F4F6FF;
    border: 2px solid #8C74FF;
}}
QSlider::handle:horizontal:hover {{
    background-color: #FFFFFF;
    border-color: #B5A6FF;
}}
QSlider::handle:horizontal:disabled {{
    background-color: #5C6888;
    border-color: #333F61;
}}
QSlider::sub-page:horizontal:disabled {{
    background-color: #333F61;
}}
QCheckBox {{
    color: #D5DDF2;
    spacing: 8px;
    font-size: 12px;
}}

/* ---------- Status pills / toasts ---------- */
QFrame#StatusPill {{
    background-color: #10182C;
    border: 1px solid #202B47;
    border-radius: 16px;
}}
QFrame#StatusPill[state="connected"] {{
    border-color: rgba(67, 222, 161, 0.38);
    background-color: rgba(67, 222, 161, 0.08);
}}
QFrame#StatusPill[state="busy"] {{
    border-color: rgba(255, 193, 94, 0.38);
    background-color: rgba(255, 193, 94, 0.08);
}}
QFrame#StatusPill[state="error"] {{
    border-color: rgba(255, 107, 134, 0.42);
    background-color: rgba(255, 107, 134, 0.08);
}}
QLabel#StatusText {{
    font-size: 11px;
    font-weight: 600;
    color: #AEB9D6;
}}
QFrame#Toast {{
    background-color: #17213B;
    border: 1px solid #33426C;
    border-radius: 12px;
}}
QFrame#Toast[kind="success"] {{
    border-color: rgba(67, 222, 161, 0.55);
    background-color: #12271F;
}}
QFrame#Toast[kind="error"] {{
    border-color: rgba(255, 107, 134, 0.6);
    background-color: #2A1623;
}}
QFrame#Toast QLabel {{
    color: #F1F4FF;
    font-size: 12px;
    font-weight: 600;
}}
"""


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    font = QFont()
    font.setFamilies(["Segoe UI Variable Text", "Segoe UI", "Inter"])
    font.setPointSize(10)
    app.setFont(font)
    palette = QPalette()
    palette.setColor(QPalette.Window, QColor(BG))
    palette.setColor(QPalette.WindowText, QColor(TEXT))
    palette.setColor(QPalette.Base, QColor(CARD_SOFT))
    palette.setColor(QPalette.AlternateBase, QColor(CARD))
    palette.setColor(QPalette.Text, QColor(TEXT))
    palette.setColor(QPalette.Button, QColor(CARD))
    palette.setColor(QPalette.ButtonText, QColor(TEXT))
    palette.setColor(QPalette.Highlight, QColor(ACCENT))
    palette.setColor(QPalette.HighlightedText, QColor("#FFFFFF"))
    palette.setColor(QPalette.ToolTipBase, QColor("#17213A"))
    palette.setColor(QPalette.ToolTipText, QColor(TEXT))
    app.setPalette(palette)
    app.setStyleSheet(build_stylesheet())
