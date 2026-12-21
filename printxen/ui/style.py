"""Visual themes (dark and light) for PrintXen."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"


class Theme(dict):
    """Attribute-accessible color token map."""

    def __getattr__(self, key: str):
        try:
            return self[key]
        except KeyError as exc:
            raise AttributeError(key) from exc


DARK = Theme(
    name="dark",
    bg="#0A0F1E",
    sidebar="#0C1222",
    card="#121A2E",
    card_soft="#10172A",
    border="#202B47",
    border_soft="#1A233B",
    text="#EEF1FC",
    text_soft="#B5C0DC",
    muted="#8491B2",
    dim="#647194",
    accent="#7C5CFF",
    accent_2="#3BC8FF",
    success="#43DEA1",
    warning="#FFC15E",
    danger="#FF6B86",
    brand_name="#F7F8FF",
    brand_tag="#7482A6",
    nav_text="#8E9BBD",
    nav_hover_bg="#131B31",
    nav_hover_text="#DCE4FB",
    nav_active_start="#1D2750",
    nav_active_end="#151D38",
    nav_active_border="#2D3A69",
    nav_active_text="#F4F6FF",
    nav_active_icon="#E9E4FF",
    nav_icon="#8E9BBD",
    sidebar_section="#5F6C8F",
    sidebar_status_bg="#10182C",
    card_accent_start="#1B2347",
    card_accent_end="#111A31",
    card_accent_border="#2C3A66",
    device_bg="#0F172B",
    device_hover_bg="#131D36",
    device_border="#1F2A45",
    device_hover_border="#33426E",
    device_selected_bg="#182246",
    divider="#1E2842",
    page_title="#F6F7FF",
    section_title="#EDF0FB",
    section_caption="#6E7C9F",
    field_label="#D4DBEF",
    value_label="#B9ABFF",
    empty_title="#F1F4FF",
    empty_text="#8F9BBA",
    empty_formats="#627092",
    file_name="#EEF1FC",
    brand_link="#A99BFF",
    info_chip_text="#93A0C2",
    info_chip_bg="#0E1629",
    info_chip_border="#1E2944",
    badge_text="#B8ADFF",
    badge_bg="rgba(124, 92, 255, 0.13)",
    badge_border="rgba(124, 92, 255, 0.28)",
    primary_start="#7C5CFF",
    primary_end="#39C8FF",
    primary_hover_start="#8D72FF",
    primary_hover_end="#57D2FF",
    primary_pressed_start="#6A4BE8",
    primary_pressed_end="#2CB4E6",
    primary_text="#0A0F1E",
    primary_disabled_bg="#1C2640",
    primary_disabled_text="#607092",
    secondary_bg="#1A2440",
    secondary_text="#DDE5FB",
    secondary_border="#2C3A60",
    secondary_hover_bg="#223053",
    secondary_hover_border="#405284",
    secondary_pressed_bg="#16203A",
    secondary_disabled_bg="#131B30",
    secondary_disabled_text="#586588",
    secondary_disabled_border="#1E2944",
    ghost_text="#96A2C2",
    ghost_hover_bg="#18213A",
    ghost_hover_text="#E7ECFF",
    ghost_disabled="#4D5A7C",
    danger_bg="rgba(255, 107, 134, 0.10)",
    danger_border="rgba(255, 107, 134, 0.35)",
    danger_text="#FF93A7",
    danger_hover_bg="rgba(255, 107, 134, 0.19)",
    danger_disabled_text="#7A4B5A",
    danger_disabled_border="#3B2A3B",
    danger_disabled_bg="transparent",
    segment_text="#8794B6",
    segment_hover_text="#DDE4FA",
    segment_checked_bg="#27345F",
    segment_checked_text="#F5F7FF",
    segmented_bg="#0D1528",
    segmented_border="#1D2742",
    input_bg="#0E162A",
    input_border="#263252",
    input_text="#E9EDFC",
    input_hover_border="#364673",
    input_focus_border="#7C5CFF",
    input_disabled_text="#5D6A8C",
    input_disabled_bg="#0C1323",
    input_disabled_border="#1A233A",
    input_selection_bg="#7C5CFF",
    input_selection_text="#FFFFFF",
    popup_bg="#121A2E",
    popup_border="#2B385C",
    popup_selection_bg="#27345F",
    popup_selection_text="#FFFFFF",
    tooltip_bg="#17213A",
    tooltip_border="#33426B",
    tooltip_text="#EEF1FC",
    scrollbar_handle="#2B385B",
    scrollbar_hover="#3D4D7A",
    slider_groove="#222D4B",
    slider_handle_bg="#F4F6FF",
    slider_handle_border="#8C74FF",
    slider_handle_hover_bg="#FFFFFF",
    slider_handle_hover_border="#B5A6FF",
    slider_disabled_bg="#333F61",
    slider_disabled_handle="#5C6888",
    slider_disabled_border="#333F61",
    checkbox_text="#D5DDF2",
    status_bg="#10182C",
    status_border="#202B47",
    status_text="#AEB9D6",
    status_connected_border="rgba(67, 222, 161, 0.38)",
    status_connected_bg="rgba(67, 222, 161, 0.08)",
    status_busy_border="rgba(255, 193, 94, 0.38)",
    status_busy_bg="rgba(255, 193, 94, 0.08)",
    status_error_border="rgba(255, 107, 134, 0.42)",
    status_error_bg="rgba(255, 107, 134, 0.08)",
    toast_bg="#17213B",
    toast_border="#33426C",
    toast_text="#F1F4FF",
    toast_success_bg="#12271F",
    toast_success_border="rgba(67, 222, 161, 0.55)",
    toast_error_bg="#2A1623",
    toast_error_border="rgba(255, 107, 134, 0.6)",
    arrow_image="chevron_down.png",
    # Custom painted widgets
    icon_color="#A99BFF",
    icon_badge_bg="rgba(124, 92, 255, 0.14)",
    icon_badge_border="rgba(124, 92, 255, 0.30)",
    check_bg="rgba(124, 92, 255, 0.18)",
    check_border="#7C5CFF",
    check_icon="#B8ADFF",
    check_unselected_icon="#3F4D70",
    check_unselected_border="#2A3658",
    status_dot_offline="#7D8AAE",
    status_dot_connected="#43DEA1",
    status_dot_busy="#FFC15E",
    status_dot_error="#FF6B86",
    toggle_off="#263251",
    toggle_knob="#F7F9FF",
    toggle_disabled_knob="#AEB8D4",
    dot_texture=(126, 142, 190, 22),
    preview_glow_1=(124, 92, 255, 34),
    preview_glow_2=(59, 200, 255, 12),
    paper_fill="#FAF8F1",
    paper_border=(20, 26, 48, 38),
    paper_shadow=(0, 0, 0),
    paper_shadow_alphas=(30, 45, 55),
    paper_top_shadow=(8, 12, 28, 78),
    loading_overlay=(10, 15, 30, 170),
    loading_text="#D5DDF6",
    preview_badge_icon="#B8ADFF",
)

LIGHT = Theme(
    name="light",
    bg="#F3F5FB",
    sidebar="#FFFFFF",
    card="#FFFFFF",
    card_soft="#F7F8FD",
    border="#E2E7F3",
    border_soft="#EBEEF7",
    text="#232A42",
    text_soft="#4E5A7A",
    muted="#6B7797",
    dim="#98A1B9",
    accent="#6C4BFF",
    accent_2="#1BAFE0",
    success="#16A36F",
    warning="#C98213",
    danger="#DD4463",
    brand_name="#1B2139",
    brand_tag="#8B95B0",
    nav_text="#66718F",
    nav_hover_bg="#F3F1FF",
    nav_hover_text="#2A2F4A",
    nav_active_start="#EEE9FF",
    nav_active_end="#F8F6FF",
    nav_active_border="#D9CEFF",
    nav_active_text="#2A1F66",
    nav_active_icon="#6C4BFF",
    nav_icon="#7C88A5",
    sidebar_section="#9AA3BC",
    sidebar_status_bg="#F7F8FD",
    card_accent_start="#EEE9FF",
    card_accent_end="#F8FAFF",
    card_accent_border="#D8CEFF",
    device_bg="#F8F9FE",
    device_hover_bg="#F2F4FF",
    device_border="#E3E8F4",
    device_hover_border="#C7D0EA",
    device_selected_bg="#F0ECFF",
    divider="#E8ECF5",
    page_title="#1B2138",
    section_title="#252C45",
    section_caption="#8C96B0",
    field_label="#3E4968",
    value_label="#5B3FE0",
    empty_title="#20263E",
    empty_text="#6C7795",
    empty_formats="#929BB5",
    file_name="#222942",
    brand_link="#5B3FE0",
    info_chip_text="#5E6A88",
    info_chip_bg="#F5F7FC",
    info_chip_border="#E2E7F2",
    badge_text="#5B3FE0",
    badge_bg="rgba(108, 75, 255, 0.10)",
    badge_border="rgba(108, 75, 255, 0.24)",
    primary_start="#6C4BFF",
    primary_end="#1FB2E3",
    primary_hover_start="#7E60FF",
    primary_hover_end="#3BC4EE",
    primary_pressed_start="#5A3AE8",
    primary_pressed_end="#149CCB",
    primary_text="#FFFFFF",
    primary_disabled_bg="#E7EAF3",
    primary_disabled_text="#A0A9C0",
    secondary_bg="#FFFFFF",
    secondary_text="#37415F",
    secondary_border="#DCE2EF",
    secondary_hover_bg="#F5F3FF",
    secondary_hover_border="#C9D1E6",
    secondary_pressed_bg="#ECEFF8",
    secondary_disabled_bg="#F5F6FA",
    secondary_disabled_text="#A5AEC4",
    secondary_disabled_border="#E8ECF4",
    ghost_text="#6C7795",
    ghost_hover_bg="#F3F1FF",
    ghost_hover_text="#2C3350",
    ghost_disabled="#B5BCCF",
    danger_bg="rgba(221, 68, 99, 0.08)",
    danger_border="rgba(221, 68, 99, 0.32)",
    danger_text="#C93555",
    danger_hover_bg="rgba(221, 68, 99, 0.15)",
    danger_disabled_text="#D8A7B2",
    danger_disabled_border="#F0DDE2",
    danger_disabled_bg="transparent",
    segment_text="#6F7B99",
    segment_hover_text="#2D3550",
    segment_checked_bg="#ECE7FF",
    segment_checked_text="#3C2AA6",
    segmented_bg="#F3F5FB",
    segmented_border="#E1E6F2",
    input_bg="#F8F9FE",
    input_border="#DCE2EF",
    input_text="#26304D",
    input_hover_border="#BFC9E1",
    input_focus_border="#6C4BFF",
    input_disabled_text="#A9B1C6",
    input_disabled_bg="#F3F5FA",
    input_disabled_border="#E7EBF3",
    input_selection_bg="#6C4BFF",
    input_selection_text="#FFFFFF",
    popup_bg="#FFFFFF",
    popup_border="#D8DEEE",
    popup_selection_bg="#ECE7FF",
    popup_selection_text="#2E1F82",
    tooltip_bg="#FFFFFF",
    tooltip_border="#D8DEEE",
    tooltip_text="#232A42",
    scrollbar_handle="#CFD6E8",
    scrollbar_hover="#B4BFD9",
    slider_groove="#E4E8F2",
    slider_handle_bg="#FFFFFF",
    slider_handle_border="#6C4BFF",
    slider_handle_hover_bg="#FFFFFF",
    slider_handle_hover_border="#8D74FF",
    slider_disabled_bg="#E9ECF4",
    slider_disabled_handle="#C9D0E0",
    slider_disabled_border="#BCC5D9",
    checkbox_text="#4E5A7A",
    status_bg="#F7F8FD",
    status_border="#E1E6F2",
    status_text="#5C6888",
    status_connected_border="rgba(22, 163, 111, 0.35)",
    status_connected_bg="rgba(22, 163, 111, 0.08)",
    status_busy_border="rgba(201, 130, 19, 0.35)",
    status_busy_bg="rgba(201, 130, 19, 0.08)",
    status_error_border="rgba(221, 68, 99, 0.38)",
    status_error_bg="rgba(221, 68, 99, 0.08)",
    toast_bg="#FFFFFF",
    toast_border="#DCE2EF",
    toast_text="#26304D",
    toast_success_bg="#EAF8F2",
    toast_success_border="rgba(22, 163, 111, 0.45)",
    toast_error_bg="#FDECEF",
    toast_error_border="rgba(221, 68, 99, 0.45)",
    arrow_image="chevron_down_light.png",
    icon_color="#6C4BFF",
    icon_badge_bg="rgba(108, 75, 255, 0.10)",
    icon_badge_border="rgba(108, 75, 255, 0.22)",
    check_bg="rgba(108, 75, 255, 0.10)",
    check_border="#6C4BFF",
    check_icon="#6C4BFF",
    check_unselected_icon="#C0C7D8",
    check_unselected_border="#D4DAE8",
    status_dot_offline="#8F99B3",
    status_dot_connected="#16A36F",
    status_dot_busy="#C98213",
    status_dot_error="#DD4463",
    toggle_off="#D5DCEB",
    toggle_knob="#FFFFFF",
    toggle_disabled_knob="#B8C1D6",
    dot_texture=(116, 132, 178, 32),
    preview_glow_1=(108, 75, 255, 26),
    preview_glow_2=(27, 175, 224, 18),
    paper_fill="#FFFEFA",
    paper_border=(120, 126, 152, 46),
    paper_shadow=(60, 65, 95),
    paper_shadow_alphas=(18, 28, 36),
    paper_top_shadow=(120, 122, 150, 36),
    loading_overlay=(255, 255, 255, 208),
    loading_text="#3A4564",
    preview_badge_icon="#5B3FE0",
)

THEMES = {"dark": DARK, "light": LIGHT}
_current_theme_name = "dark"


def normalize_theme(name: str | None) -> str:
    value = str(name or "").strip().lower()
    return value if value in THEMES else "dark"


def current_theme_name() -> str:
    return _current_theme_name


def current_palette() -> Theme:
    return THEMES[_current_theme_name]


def theme_for(name: str | None = None) -> Theme:
    return THEMES[normalize_theme(name if name is not None else _current_theme_name)]


def build_stylesheet(theme_name: str | None = None) -> str:
    t = theme_for(theme_name)
    assets = ASSETS_DIR.as_posix()
    return f"""
* {{
    font-family: "Segoe UI Variable Text", "Segoe UI", "Inter", sans-serif;
    outline: none;
}}
QMainWindow, QWidget#Root {{
    background-color: {t.bg};
}}
QWidget {{
    color: {t.text};
    font-size: 13px;
}}
QLabel {{
    background: transparent;
    color: {t.text};
}}
QToolTip {{
    background-color: {t.tooltip_bg};
    color: {t.tooltip_text};
    border: 1px solid {t.tooltip_border};
    border-radius: 6px;
    padding: 6px 8px;
    font-size: 12px;
}}

/* ---------- Sidebar ---------- */
QFrame#Sidebar {{
    background-color: {t.sidebar};
    border-right: 1px solid {t.border_soft};
}}
QLabel#BrandName {{
    color: {t.brand_name};
    font-size: 21px;
    font-weight: 700;
}}
QLabel#BrandTag {{
    color: {t.brand_tag};
    font-size: 9px;
    font-weight: 700;
}}
QPushButton#NavButton {{
    text-align: left;
    padding: 11px 14px;
    border-radius: 12px;
    border: 1px solid transparent;
    background: transparent;
    color: {t.nav_text};
    font-weight: 600;
    font-size: 13px;
}}
QPushButton#NavButton:hover {{
    background-color: {t.nav_hover_bg};
    color: {t.nav_hover_text};
}}
QPushButton#NavButton[active="true"] {{
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {t.nav_active_start}, stop:1 {t.nav_active_end});
    border: 1px solid {t.nav_active_border};
    color: {t.nav_active_text};
}}
QLabel#SidebarSection {{
    color: {t.sidebar_section};
    font-size: 10px;
    font-weight: 700;
}}
QFrame#SidebarStatus {{
    background-color: {t.sidebar_status_bg};
    border: 1px solid {t.border_soft};
    border-radius: 14px;
}}

/* ---------- Cards ---------- */
QFrame#Card {{
    background-color: {t.card};
    border: 1px solid {t.border};
    border-radius: 18px;
}}
QFrame#CardSoft {{
    background-color: {t.card_soft};
    border: 1px solid {t.border_soft};
    border-radius: 14px;
}}
QFrame#CardAccent {{
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {t.card_accent_start}, stop:1 {t.card_accent_end});
    border: 1px solid {t.card_accent_border};
    border-radius: 18px;
}}
QFrame#DeviceRow {{
    background-color: {t.device_bg};
    border: 1px solid {t.device_border};
    border-radius: 13px;
}}
QFrame#DeviceRow:hover {{
    background-color: {t.device_hover_bg};
    border: 1px solid {t.device_hover_border};
}}
QFrame#DeviceRow[selected="true"] {{
    background-color: {t.device_selected_bg};
    border: 1px solid {t.accent};
}}
QFrame#Divider {{
    background-color: {t.divider};
    max-height: 1px;
    min-height: 1px;
    border: none;
}}

/* ---------- Typography ---------- */
QLabel#PageTitle {{
    color: {t.page_title};
    font-size: 26px;
    font-weight: 700;
}}
QLabel#PageSubtitle {{
    color: {t.muted};
    font-size: 13px;
}}
QLabel#SectionTitle {{
    color: {t.section_title};
    font-size: 14px;
    font-weight: 600;
}}
QLabel#SectionCaption {{
    color: {t.section_caption};
    font-size: 10px;
    font-weight: 700;
}}
QLabel#FieldLabel {{
    color: {t.field_label};
    font-size: 12px;
    font-weight: 500;
}}
QLabel#ValueLabel {{
    color: {t.value_label};
    font-size: 12px;
    font-weight: 600;
}}
QLabel#Muted {{
    color: {t.muted};
    font-size: 12px;
}}
QLabel#Tiny {{
    color: {t.dim};
    font-size: 11px;
}}
QLabel#Hint {{
    color: {t.muted};
    font-size: 11px;
}}
QLabel#EmptyTitle {{
    color: {t.empty_title};
    font-size: 20px;
    font-weight: 700;
}}
QLabel#EmptyText {{
    color: {t.empty_text};
    font-size: 13px;
}}
QLabel#EmptyFormats {{
    color: {t.empty_formats};
    font-size: 11px;
}}
QLabel#FileName {{
    color: {t.file_name};
    font-size: 13px;
    font-weight: 600;
}}
QLabel#BrandLink {{
    color: {t.brand_link};
    font-weight: 600;
    font-size: 12px;
}}
QLabel#InfoChip {{
    color: {t.info_chip_text};
    background-color: {t.info_chip_bg};
    border: 1px solid {t.info_chip_border};
    border-radius: 9px;
    padding: 4px 9px;
    font-size: 11px;
}}
QLabel#PreviewBadge {{
    color: {t.badge_text};
    background-color: {t.badge_bg};
    border: 1px solid {t.badge_border};
    border-radius: 8px;
    padding: 3px 8px;
    font-size: 9px;
    font-weight: 700;
}}

/* ---------- Buttons ---------- */
QPushButton#PrimaryButton {{
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {t.primary_start}, stop:1 {t.primary_end});
    color: {t.primary_text};
    border: none;
    border-radius: 12px;
    padding: 12px 22px;
    font-size: 14px;
    font-weight: 700;
}}
QPushButton#PrimaryButton:hover {{
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {t.primary_hover_start}, stop:1 {t.primary_hover_end});
}}
QPushButton#PrimaryButton:pressed {{
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {t.primary_pressed_start}, stop:1 {t.primary_pressed_end});
}}
QPushButton#PrimaryButton:disabled {{
    background-color: {t.primary_disabled_bg};
    color: {t.primary_disabled_text};
}}
QPushButton#SecondaryButton {{
    background-color: {t.secondary_bg};
    color: {t.secondary_text};
    border: 1px solid {t.secondary_border};
    border-radius: 10px;
    padding: 9px 16px;
    font-weight: 600;
    font-size: 12px;
}}
QPushButton#SecondaryButton:hover {{
    background-color: {t.secondary_hover_bg};
    border-color: {t.secondary_hover_border};
}}
QPushButton#SecondaryButton:pressed {{
    background-color: {t.secondary_pressed_bg};
}}
QPushButton#SecondaryButton:disabled {{
    background-color: {t.secondary_disabled_bg};
    color: {t.secondary_disabled_text};
    border-color: {t.secondary_disabled_border};
}}
QPushButton#GhostButton {{
    background: transparent;
    border: none;
    color: {t.ghost_text};
    border-radius: 8px;
    padding: 6px 8px;
    font-weight: 500;
    font-size: 12px;
}}
QPushButton#GhostButton:hover {{
    background-color: {t.ghost_hover_bg};
    color: {t.ghost_hover_text};
}}
QPushButton#GhostButton:disabled {{
    color: {t.ghost_disabled};
}}
QPushButton#DangerButton {{
    background-color: {t.danger_bg};
    border: 1px solid {t.danger_border};
    color: {t.danger_text};
    border-radius: 10px;
    padding: 9px 16px;
    font-weight: 600;
    font-size: 12px;
}}
QPushButton#DangerButton:hover {{
    background-color: {t.danger_hover_bg};
}}
QPushButton#DangerButton:disabled {{
    color: {t.danger_disabled_text};
    border-color: {t.danger_disabled_border};
    background-color: {t.danger_disabled_bg};
}}
QPushButton#SegmentButton {{
    background: transparent;
    border: none;
    color: {t.segment_text};
    padding: 7px 14px;
    border-radius: 9px;
    font-size: 12px;
    font-weight: 600;
}}
QPushButton#SegmentButton:hover {{
    color: {t.segment_hover_text};
}}
QPushButton#SegmentButton:checked {{
    background-color: {t.segment_checked_bg};
    color: {t.segment_checked_text};
}}
QFrame#Segmented {{
    background-color: {t.segmented_bg};
    border: 1px solid {t.segmented_border};
    border-radius: 12px;
}}

/* ---------- Inputs ---------- */
QComboBox, QLineEdit {{
    background-color: {t.input_bg};
    border: 1px solid {t.input_border};
    border-radius: 10px;
    padding: 8px 12px;
    color: {t.input_text};
    font-size: 12px;
    selection-background-color: {t.input_selection_bg};
    selection-color: {t.input_selection_text};
}}
QComboBox:hover, QLineEdit:hover {{
    border-color: {t.input_hover_border};
}}
QComboBox:focus, QLineEdit:focus {{
    border-color: {t.input_focus_border};
}}
QComboBox:disabled, QLineEdit:disabled {{
    color: {t.input_disabled_text};
    background-color: {t.input_disabled_bg};
    border-color: {t.input_disabled_border};
}}
QComboBox::drop-down {{
    border: none;
    width: 28px;
    padding-right: 4px;
}}
QComboBox::down-arrow {{
    image: url({assets}/{t.arrow_image});
    width: 12px;
    height: 12px;
}}
QComboBox QAbstractItemView {{
    background-color: {t.popup_bg};
    border: 1px solid {t.popup_border};
    border-radius: 8px;
    padding: 4px;
    color: {t.input_text};
    selection-background-color: {t.popup_selection_bg};
    selection-color: {t.popup_selection_text};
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
    background: {t.scrollbar_handle};
    min-height: 30px;
    border-radius: 4px;
}}
QScrollBar::handle:vertical:hover {{
    background: {t.scrollbar_hover};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
}}
QSlider::groove:horizontal {{
    height: 6px;
    background-color: {t.slider_groove};
    border-radius: 3px;
}}
QSlider::sub-page:horizontal {{
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {t.primary_start}, stop:1 {t.primary_end});
    border-radius: 3px;
}}
QSlider::handle:horizontal {{
    width: 16px;
    height: 16px;
    margin: -5px 0;
    border-radius: 8px;
    background-color: {t.slider_handle_bg};
    border: 2px solid {t.slider_handle_border};
}}
QSlider::handle:horizontal:hover {{
    background-color: {t.slider_handle_hover_bg};
    border-color: {t.slider_handle_hover_border};
}}
QSlider::handle:horizontal:disabled {{
    background-color: {t.slider_disabled_handle};
    border-color: {t.slider_disabled_border};
}}
QSlider::sub-page:horizontal:disabled {{
    background-color: {t.slider_disabled_bg};
}}
QCheckBox {{
    color: {t.checkbox_text};
    spacing: 8px;
    font-size: 12px;
}}

/* ---------- Status pills / toasts ---------- */
QFrame#StatusPill {{
    background-color: {t.status_bg};
    border: 1px solid {t.status_border};
    border-radius: 16px;
}}
QFrame#StatusPill[state="connected"] {{
    border-color: {t.status_connected_border};
    background-color: {t.status_connected_bg};
}}
QFrame#StatusPill[state="busy"] {{
    border-color: {t.status_busy_border};
    background-color: {t.status_busy_bg};
}}
QFrame#StatusPill[state="error"] {{
    border-color: {t.status_error_border};
    background-color: {t.status_error_bg};
}}
QLabel#StatusText {{
    font-size: 11px;
    font-weight: 600;
    color: {t.status_text};
}}
QFrame#Toast {{
    background-color: {t.toast_bg};
    border: 1px solid {t.toast_border};
    border-radius: 12px;
}}
QFrame#Toast[kind="success"] {{
    border-color: {t.toast_success_border};
    background-color: {t.toast_success_bg};
}}
QFrame#Toast[kind="error"] {{
    border-color: {t.toast_error_border};
    background-color: {t.toast_error_bg};
}}
QFrame#Toast QLabel {{
    color: {t.toast_text};
    font-size: 12px;
    font-weight: 600;
}}
"""


def refresh_theme_widgets(app: QApplication) -> None:
    for widget in app.allWidgets():
        hook = getattr(widget, "on_theme_changed", None)
        if callable(hook):
            try:
                hook()
            except Exception:
                pass
        try:
            widget.update()
        except TypeError:
            # Internal Qt views can override update(index).
            pass


def apply_theme(app: QApplication, theme_name: str | None = None) -> None:
    global _current_theme_name
    _current_theme_name = normalize_theme(theme_name if theme_name is not None else _current_theme_name)
    t = THEMES[_current_theme_name]
    app.setStyle("Fusion")
    font = QFont()
    font.setFamilies(["Segoe UI Variable Text", "Segoe UI", "Inter"])
    font.setPointSize(10)
    app.setFont(font)
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(t.bg))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(t.text))
    palette.setColor(QPalette.ColorRole.Base, QColor(t.card))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(t.card_soft))
    palette.setColor(QPalette.ColorRole.Text, QColor(t.text))
    palette.setColor(QPalette.ColorRole.Button, QColor(t.card))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(t.text))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(t.accent))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#FFFFFF"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(t.tooltip_bg))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor(t.tooltip_text))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(t.dim))
    app.setPalette(palette)
    app.setStyleSheet(build_stylesheet(_current_theme_name))
    refresh_theme_widgets(app)
