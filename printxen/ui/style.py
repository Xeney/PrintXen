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
    bg='#070B09',
    sidebar='#080D0A',
    card='#101712',
    card_soft='#0C130F',
    border='#1C2C22',
    border_soft='#15231B',
    text='#F1F7F3',
    text_soft='#BFD2C7',
    muted='#7F9B8B',
    dim='#557161',
    accent='#16D46C',
    accent_2='#7CF2A9',
    success='#28E08D',
    warning='#F2C14E',
    danger='#FF6B7A',
    brand_name='#F6FBF8',
    brand_tag='#66A886',
    nav_text='#7F9B8B',
    nav_hover_bg='#0F1E16',
    nav_hover_text='#D8EBE0',
    nav_active_start='#143524',
    nav_active_end='#0D1B14',
    nav_active_border='#1E5A3A',
    nav_active_text='#EAFBF1',
    nav_active_icon='#5CF2A0',
    nav_icon='#6E8C7B',
    sidebar_section='#4F6B5B',
    sidebar_status_bg='#0C150F',
    card_accent_start='#0F2A1C',
    card_accent_end='#0A140E',
    card_accent_border='#1D4630',
    device_bg='#0B140F',
    device_hover_bg='#0F1D15',
    device_border='#182A20',
    device_hover_border='#254A36',
    device_selected_bg='#11281C',
    divider='#16241C',
    page_title='#F4FAF6',
    section_title='#E5F2EA',
    section_caption='#6D8D7C',
    field_label='#C9DED2',
    value_label='#6BF2A5',
    empty_title='#F0FAF4',
    empty_text='#86A594',
    empty_formats='#5F7F6E',
    file_name='#EFF8F2',
    brand_link='#6BF2A5',
    info_chip_text='#8EB9A2',
    info_chip_bg='#0A1610',
    info_chip_border='#1B3326',
    badge_text='#6BF2A5',
    badge_bg='rgba(22, 212, 108, 0.12)',
    badge_border='rgba(22, 212, 108, 0.30)',
    primary_start='#16D46C',
    primary_end='#43E88E',
    primary_hover_start='#2BE07D',
    primary_hover_end='#5BF0A0',
    primary_pressed_start='#0FC05E',
    primary_pressed_end='#2CD57A',
    primary_text='#03140B',
    primary_disabled_bg='#132219',
    primary_disabled_text='#4E6A5B',
    secondary_bg='#111C16',
    secondary_text='#D5E9DE',
    secondary_border='#22392C',
    secondary_hover_bg='#17281F',
    secondary_hover_border='#2C4E3B',
    secondary_pressed_bg='#0E1712',
    secondary_disabled_bg='#0B130F',
    secondary_disabled_text='#4E6658',
    secondary_disabled_border='#16251D',
    ghost_text='#8AA897',
    ghost_hover_bg='#112219',
    ghost_hover_text='#E8F8EE',
    ghost_disabled='#486053',
    danger_bg='rgba(255, 107, 122, 0.10)',
    danger_border='rgba(255, 107, 122, 0.32)',
    danger_text='#FF8D99',
    danger_hover_bg='rgba(255, 107, 122, 0.18)',
    danger_disabled_text='#774C55',
    danger_disabled_border='#3A2930',
    danger_disabled_bg='transparent',
    segment_text='#7F9B8B',
    segment_hover_text='#E0F3E8',
    segment_checked_bg='#153223',
    segment_checked_text='#76F2AA',
    segmented_bg='#0A120E',
    segmented_border='#192A20',
    input_bg='#0B1510',
    input_border='#1E3227',
    input_text='#E7F5EC',
    input_hover_border='#2E4E3C',
    input_focus_border='#16D46C',
    input_disabled_text='#516C5E',
    input_disabled_bg='#09120D',
    input_disabled_border='#14231B',
    input_selection_bg='#16D46C',
    input_selection_text='#03140B',
    popup_bg='#101913',
    popup_border='#264434',
    popup_selection_bg='#153223',
    popup_selection_text='#8FF5BA',
    tooltip_bg='#0F1A14',
    tooltip_border='#284735',
    tooltip_text='#E7F5EC',
    scrollbar_handle='#1F3529',
    scrollbar_hover='#2F5340',
    slider_groove='#17281F',
    slider_handle_bg='#F0FBF4',
    slider_handle_border='#16D46C',
    slider_handle_hover_bg='#FFFFFF',
    slider_handle_hover_border='#5BF0A0',
    slider_disabled_bg='#18271F',
    slider_disabled_handle='#4E675A',
    slider_disabled_border='#24382D',
    checkbox_text='#C9DED2',
    status_bg='#0B1510',
    status_border='#1B2E23',
    status_text='#9BB9A9',
    status_connected_border='rgba(40, 224, 141, 0.40)',
    status_connected_bg='rgba(40, 224, 141, 0.10)',
    status_busy_border='rgba(242, 193, 78, 0.35)',
    status_busy_bg='rgba(242, 193, 78, 0.09)',
    status_error_border='rgba(255, 107, 122, 0.42)',
    status_error_bg='rgba(255, 107, 122, 0.10)',
    toast_bg='#101B15',
    toast_border='#2A4837',
    toast_text='#EAF8EF',
    toast_success_bg='#0C2418',
    toast_success_border='rgba(40, 224, 141, 0.5)',
    toast_error_bg='#26171A',
    toast_error_border='rgba(255, 107, 122, 0.5)',
    arrow_image='chevron_down.png',
    icon_color='#6BF2A5',
    icon_badge_bg='rgba(22, 212, 108, 0.12)',
    icon_badge_border='rgba(22, 212, 108, 0.28)',
    check_bg='rgba(22, 212, 108, 0.15)',
    check_border='#16D46C',
    check_icon='#6BF2A5',
    check_unselected_icon='#3E5A4B',
    check_unselected_border='#263D2F',
    status_dot_offline='#7D9A89',
    status_dot_connected='#28E08D',
    status_dot_busy='#F2C14E',
    status_dot_error='#FF6B7A',
    toggle_off='#1C3025',
    toggle_knob='#F2FBF6',
    toggle_disabled_knob='#809A8B',
    dot_texture=(96, 170, 132, 22),
    preview_glow_1=(22, 212, 108, 36),
    preview_glow_2=(124, 242, 169, 14),
    paper_fill='#FAF9F3',
    paper_border=(16, 28, 20, 46),
    paper_shadow=(0, 0, 0),
    paper_shadow_alphas=(30, 45, 55),
    paper_top_shadow=(4, 10, 6, 82),
    loading_overlay=(5, 12, 8, 188),
    loading_text='#D7ECE0',
    preview_badge_icon='#6BF2A5',
    action_card_bg='#F2F8F4',
    action_card_border='#DCE8E1',
    action_card_text='#122019',
    action_card_secondary='#54695F',
    root_center='#0D2117',
    root_edge='#070B09',
)

LIGHT = Theme(
    name="light",
    bg='#F1F7F2',
    sidebar='#FFFFFF',
    card='#FFFFFF',
    card_soft='#F6FBF7',
    border='#DBE8DE',
    border_soft='#E7F0E9',
    text='#15251C',
    text_soft='#486154',
    muted='#6B8376',
    dim='#97ACA0',
    accent='#0DA657',
    accent_2='#4FD98A',
    success='#0C9955',
    warning='#C78A12',
    danger='#D9485C',
    brand_name='#0F2018',
    brand_tag='#6E9482',
    nav_text='#627D6F',
    nav_hover_bg='#EFF9F2',
    nav_hover_text='#183425',
    nav_active_start='#E3F7EA',
    nav_active_end='#F5FDF8',
    nav_active_border='#B7E5C9',
    nav_active_text='#0D5532',
    nav_active_icon='#0C9D54',
    nav_icon='#759283',
    sidebar_section='#89A396',
    sidebar_status_bg='#F5FAF6',
    card_accent_start='#E6F8ED',
    card_accent_end='#F8FDF9',
    card_accent_border='#BFE7CE',
    device_bg='#F7FBF8',
    device_hover_bg='#EEF8F1',
    device_border='#DDEAE1',
    device_hover_border='#BFD9C9',
    device_selected_bg='#E8F7EE',
    divider='#E3EEE6',
    page_title='#112019',
    section_title='#1B2F23',
    section_caption='#83A090',
    field_label='#365244',
    value_label='#0B8E4B',
    empty_title='#14241B',
    empty_text='#5F796B',
    empty_formats='#8FA99B',
    file_name='#17281F',
    brand_link='#0B8E4B',
    info_chip_text='#4C6F5D',
    info_chip_bg='#F3FAF5',
    info_chip_border='#D7E8DC',
    badge_text='#087A40',
    badge_bg='rgba(13, 166, 87, 0.10)',
    badge_border='rgba(13, 166, 87, 0.24)',
    primary_start='#12BD66',
    primary_end='#40DC88',
    primary_hover_start='#22CF76',
    primary_hover_end='#59E89B',
    primary_pressed_start='#0DA858',
    primary_pressed_end='#2EC977',
    primary_text='#03140B',
    primary_disabled_bg='#E2ECE6',
    primary_disabled_text='#9AAF9F',
    secondary_bg='#FFFFFF',
    secondary_text='#2D4A3B',
    secondary_border='#D5E5DA',
    secondary_hover_bg='#F0FAF4',
    secondary_hover_border='#B9D8C7',
    secondary_pressed_bg='#E6F2EB',
    secondary_disabled_bg='#F4F9F6',
    secondary_disabled_text='#A1B4A8',
    secondary_disabled_border='#E4EEE7',
    ghost_text='#577566',
    ghost_hover_bg='#ECF8F1',
    ghost_hover_text='#173425',
    ghost_disabled='#A8B9AE',
    danger_bg='rgba(217, 72, 92, 0.08)',
    danger_border='rgba(217, 72, 92, 0.30)',
    danger_text='#C33A4D',
    danger_hover_bg='rgba(217, 72, 92, 0.15)',
    danger_disabled_text='#DBAAB2',
    danger_disabled_border='#F0DCE0',
    danger_disabled_bg='transparent',
    segment_text='#678174',
    segment_hover_text='#234132',
    segment_checked_bg='#E1F5E9',
    segment_checked_text='#0A7C43',
    segmented_bg='#F2F8F4',
    segmented_border='#DBE9DF',
    input_bg='#F8FBF9',
    input_border='#D4E4DA',
    input_text='#1B3225',
    input_hover_border='#B8D3C2',
    input_focus_border='#0DA657',
    input_disabled_text='#A1B4A8',
    input_disabled_bg='#F2F8F4',
    input_disabled_border='#E2EEE6',
    input_selection_bg='#0DA657',
    input_selection_text='#FFFFFF',
    popup_bg='#FFFFFF',
    popup_border='#CFE2D5',
    popup_selection_bg='#E1F5E9',
    popup_selection_text='#0B6A3A',
    tooltip_bg='#FFFFFF',
    tooltip_border='#CFE2D5',
    tooltip_text='#15251C',
    scrollbar_handle='#C4DACB',
    scrollbar_hover='#A6C4B3',
    slider_groove='#DCEBE1',
    slider_handle_bg='#FFFFFF',
    slider_handle_border='#0DA657',
    slider_handle_hover_bg='#FFFFFF',
    slider_handle_hover_border='#33C77A',
    slider_disabled_bg='#E5EFE9',
    slider_disabled_handle='#C2D5C9',
    slider_disabled_border='#AFC4B7',
    checkbox_text='#486154',
    status_bg='#F6FBF7',
    status_border='#D9E8DE',
    status_text='#4E6E5D',
    status_connected_border='rgba(12, 153, 85, 0.35)',
    status_connected_bg='rgba(12, 153, 85, 0.09)',
    status_busy_border='rgba(199, 138, 18, 0.35)',
    status_busy_bg='rgba(199, 138, 18, 0.085)',
    status_error_border='rgba(217, 72, 92, 0.35)',
    status_error_bg='rgba(217, 72, 92, 0.085)',
    toast_bg='#FFFFFF',
    toast_border='#D2E4D8',
    toast_text='#183024',
    toast_success_bg='#E9F8EF',
    toast_success_border='rgba(12, 153, 85, 0.45)',
    toast_error_bg='#FDECEE',
    toast_error_border='rgba(217, 72, 92, 0.45)',
    arrow_image='chevron_down_light.png',
    icon_color='#0B9E54',
    icon_badge_bg='rgba(13, 166, 87, 0.10)',
    icon_badge_border='rgba(13, 166, 87, 0.22)',
    check_bg='rgba(13, 166, 87, 0.10)',
    check_border='#0DA657',
    check_icon='#0B9652',
    check_unselected_icon='#B9CDBF',
    check_unselected_border='#CFE1D4',
    status_dot_offline='#8FA99B',
    status_dot_connected='#0C9955',
    status_dot_busy='#C78A12',
    status_dot_error='#D9485C',
    toggle_off='#D2E3D8',
    toggle_knob='#FFFFFF',
    toggle_disabled_knob='#B4C8BB',
    dot_texture=(106, 164, 132, 32),
    preview_glow_1=(18, 189, 102, 26),
    preview_glow_2=(79, 217, 138, 16),
    paper_fill='#FFFEFA',
    paper_border=(100, 128, 110, 46),
    paper_shadow=(45, 70, 55),
    paper_shadow_alphas=(18, 28, 36),
    paper_top_shadow=(90, 110, 96, 36),
    loading_overlay=(252, 255, 253, 210),
    loading_text='#2E4839',
    preview_badge_icon='#087A40',
    action_card_bg='#FFFFFF',
    action_card_border='#D5E5DA',
    action_card_text='#122019',
    action_card_secondary='#587165',
    root_center='#E3F6EB',
    root_edge='#F1F7F2',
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
QMainWindow {{
    background-color: {t.bg};
}}
QWidget#Root {{
    background-color: {t.bg};
    background: qradialgradient(cx:0.86, cy:0.02, radius:0.95, fx:0.86, fy:0.02, stop:0 {t.root_center}, stop:0.5 {t.root_edge}, stop:1 {t.root_edge});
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
    border-radius: 16px;
}}

/* ---------- Cards ---------- */
QFrame#Card {{
    background-color: {t.card};
    border: 1px solid {t.border};
    border-radius: 22px;
}}
QFrame#CardSoft {{
    background-color: {t.card_soft};
    border: 1px solid {t.border_soft};
    border-radius: 16px;
}}
QFrame#CardAccent {{
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {t.card_accent_start}, stop:1 {t.card_accent_end});
    border: 1px solid {t.card_accent_border};
    border-radius: 22px;
}}
QFrame#CardLight {{
    background-color: {t.action_card_bg};
    border: 1px solid {t.action_card_border};
    border-radius: 20px;
}}
QFrame#CardLight QLabel#ActionStatus {{
    color: {t.action_card_text};
    font-size: 13px;
    font-weight: 600;
}}
QFrame#CardLight QLabel#ActionSecondary {{
    color: {t.action_card_secondary};
    font-size: 11px;
}}
QFrame#DeviceRow {{
    background-color: {t.device_bg};
    border: 1px solid {t.device_border};
    border-radius: 15px;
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
