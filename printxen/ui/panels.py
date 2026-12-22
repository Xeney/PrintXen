"""Panel builders for the Flet interface.

Every builder reads the current language/palette from the application
controller and stores controls that change at runtime in ``app.c`` so the
controller can update them in place.  Language and theme switches simply
rebuild the interface from state.
"""
from __future__ import annotations

import flet as ft

from .. import __version__
from .components import (
    W500,
    W600,
    W700,
    ActionButton,
    Segmented,
    SliderRow,
    StatusPill,
    ToggleRow,
    card,
    hint,
    icon_badge,
    section_header,
    section_title,
)


# ---------------------------------------------------------------------------
# Small shared builders
# ---------------------------------------------------------------------------
def _field_label(app, text: str) -> ft.Text:
    return ft.Text(text, size=12, weight=W500, color=app.palette.field_label)


def _dropdown(app, *, on_select, enable_search: bool = False, height: int | None = None) -> ft.Dropdown:
    p = app.palette
    return ft.Dropdown(
        options=[],
        on_select=on_select,
        enable_filter=enable_search,
        enable_search=enable_search,
        bgcolor=p.input_bg,
        border_color=p.input_border,
        focused_border_color=p.accent,
        border_radius=10,
        text_size=12,
        dense=True,
        content_padding=ft.Padding.symmetric(horizontal=12, vertical=4),
        menu_height=340,
        height=height,
    )


# ---------------------------------------------------------------------------
# Sidebar (desktop, wide)
# ---------------------------------------------------------------------------
def build_sidebar(app) -> ft.Container:
    p = app.palette
    logo = ft.Image(src="icon_rounded.png", width=44, height=44, fit=ft.BoxFit.COVER, border_radius=12)
    brand = ft.Row(
        controls=[
            logo,
            ft.Column(
                controls=[
                    ft.Text("PrintXen", size=21, weight=W700, color=p.brand_name),
                    ft.Text(app._t("app.tagline"), size=9, weight=W700, color=p.brand_tag),
                ],
                spacing=1,
                tight=True,
            ),
        ],
        spacing=12,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )
    sidebar_pill = StatusPill(p)
    app.c["sidebar_status"] = sidebar_pill
    app.c["sidebar_device"] = ft.Text("", size=11, color=p.muted, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS)

    theme_btn = ActionButton(
        p, app._t("theme.switch_to_light") if app.theme_name == "dark" else app._t("theme.switch_to_dark"),
        icon=ft.Icons.LIGHT_MODE_OUTLINED if app.theme_name == "dark" else ft.Icons.DARK_MODE_OUTLINED,
        kind="secondary", on_click=app.toggle_theme, height=40, font_size=12,
    )
    lang_seg = Segmented(
        p, [app._t("lang.ru"), app._t("lang.en")],
        on_change=lambda i: app.set_language("en" if i == 1 else "ru"),
        current=1 if app.lang == "en" else 0, expand=True,
    )
    lang_card = ft.Container(
        content=ft.Column(
            controls=[
                ft.Text(app._t("lang.label"), size=10, weight=W700, color=p.sidebar_section),
                lang_seg.control,
            ],
            spacing=7,
            tight=True,
        ),
        bgcolor=p.sidebar_status_bg,
        border=ft.Border.all(1, p.border_soft),
        border_radius=16,
        padding=12,
    )
    return ft.Container(
        content=ft.Column(
            controls=[
                brand,
                ft.Container(height=22),
                ft.Text(app._t("sidebar.status"), size=10, weight=W700, color=p.sidebar_section),
                ft.Container(height=8),
                sidebar_pill.control,
                app.c["sidebar_device"],
                ft.Container(expand=True),
                theme_btn.control,
                ft.Container(height=10),
                lang_card,
                ft.Container(height=12),
                ft.Text(
                    app._t("sidebar.version", version=__version__), size=11, color=p.dim,
                    text_align=ft.TextAlign.CENTER,
                ),
            ],
            spacing=8,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            expand=True,
        ),
        width=232,
        bgcolor=p.sidebar,
        border=ft.Border.only(right=ft.BorderSide(1, p.border_soft)),
        padding=ft.Padding.only(left=18, top=22, right=18, bottom=18),
    )


# ---------------------------------------------------------------------------
# Printer summary card (inside the Print tab)
# ---------------------------------------------------------------------------
def build_printer_summary_card(app) -> ft.Container:
    p = app.palette
    pill = StatusPill(p)
    app.c["printer_pill"] = pill

    model_label = ft.Text(app._t("printer.model.preview"), size=12, weight=W500, color=p.field_label)
    app.c["printer_model_label"] = model_label
    model_dd = _dropdown(app, on_select=app._on_model_selected, enable_search=True)
    app.c["model_dd"] = model_dd
    open_btn = ActionButton(
        p, app._t("printer.open_devices"), kind="ghost", on_click=app._open_printer_tab, height=32, font_size=12,
        padding_h=8,
    )
    disconnected = ft.Column(
        controls=[
            model_label,
            model_dd,
            ft.Row(
                controls=[
                    ft.Text(app._t("printer.model.hint"), size=11, color=p.muted, expand=True),
                    open_btn.control,
                ],
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        ],
        spacing=8,
        tight=True,
    )
    app.c["printer_disc"] = disconnected

    connected_name = ft.Text("", size=13, weight=W600, color=p.file_name)
    connected_meta = ft.Text("", size=12, color=p.muted)
    app.c["connected_name"] = connected_name
    app.c["connected_meta"] = connected_meta
    mobile = app.is_mobile
    feed_btn = ActionButton(p, app._t("print.feed"), icon=ft.Icons.ARROW_DOWNWARD_ROUNDED, kind="secondary",
                            on_click=app._on_feed, height=38, font_size=12, padding_h=12, expand=mobile)
    retract_btn = ActionButton(p, app._t("print.retract"), icon=ft.Icons.ARROW_UPWARD_ROUNDED, kind="secondary",
                               on_click=app._on_retract, height=38, font_size=12, padding_h=12, expand=mobile)
    disconnect_btn = ActionButton(p, app._t("printer.disconnect"), kind="danger", on_click=app._on_disconnect,
                                  height=38, font_size=12, padding_h=12, expand=mobile)
    app.c["feed_btn"] = feed_btn
    app.c["retract_btn"] = retract_btn
    app.c["disconnect_btn"] = disconnect_btn
    connected = ft.Column(
        controls=[
            connected_name,
            connected_meta,
            ft.Row(
                controls=[feed_btn.control, retract_btn.control],
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            ft.Row(
                controls=[disconnect_btn.control],
                spacing=0,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        ],
        spacing=7,
        tight=True,
        visible=False,
    )
    app.c["printer_conn"] = connected
    body = ft.Column(controls=[disconnected, connected], spacing=10, tight=True)
    return card(
        p,
        ft.Column(
            controls=[
                section_header(p, ft.Icons.PRINT_OUTLINED, app._t("printer.section"), trailing=pill.control),
                body,
            ],
            spacing=12,
            tight=True,
        ),
    )


# ---------------------------------------------------------------------------
# Print settings tab
# ---------------------------------------------------------------------------
def build_print_settings_panel(app) -> ft.Column:
    p = app.palette

    paper_label = _field_label(app, app._t("settings.paper"))
    paper_dd = _dropdown(app, on_select=app._on_paper_selected)
    app.c["paper_dd"] = paper_dd

    mode_label = _field_label(app, app._t("settings.mode"))
    mode_dd = _dropdown(app, on_select=app._on_mode_selected)
    mode_hint = hint(p, "")
    app.c["mode_dd"] = mode_dd
    app.c["mode_hint"] = mode_hint

    density = SliderRow(p, app._t("settings.density"), 1, 5, app.config.blackening, on_change=app._on_density_changed)
    feed = SliderRow(p, app._t("settings.feed"), 0, 40, app.config.feed_padding, on_change=app._on_feed_changed)
    app.c["density"] = density
    app.c["feed"] = feed

    rotate = ToggleRow(p, app._t("settings.rotate"), app.config.rotate_90,
                       hint_text=app._t("settings.rotate.hint"), on_change=app._on_print_toggle)
    trim_side = ToggleRow(p, app._t("settings.trim.side"), app.config.trim_side_margins,
                          on_change=app._on_print_toggle)
    trim_tb = ToggleRow(p, app._t("settings.trim.top_bottom"), app.config.trim_top_bottom_margins,
                        on_change=app._on_print_toggle)
    app.c["rotate"] = rotate
    app.c["trim_side"] = trim_side
    app.c["trim_tb"] = trim_tb

    reset_btn = ActionButton(p, app._t("settings.reset"), kind="ghost", on_click=app._reset_print_settings,
                             height=32, font_size=12, padding_h=8)

    # PDF options
    pdf_pages_edit = ft.TextField(
        value=app.config.pdf_pages,
        hint_text=app._t("settings.pdf.pages.placeholder"),
        bgcolor=p.input_bg,
        border_color=p.input_border,
        focused_border_color=p.accent,
        color=p.input_text,
        hint_style=ft.TextStyle(color=p.dim, size=12),
        text_size=12,
        border_radius=10,
        dense=True,
        content_padding=ft.Padding.symmetric(horizontal=12, vertical=10),
        on_change=app._on_pdf_pages_changed,
    )
    app.c["pdf_pages_edit"] = pdf_pages_edit
    pdf_gap = SliderRow(p, app._t("settings.pdf.gap"), 0, 30, app.config.pdf_gap_mm,
                        on_change=app._on_print_slider_changed)
    app.c["pdf_gap"] = pdf_gap
    pdf_box = ft.Column(
        controls=[
            _field_label(app, app._t("settings.pdf.pages")),
            pdf_pages_edit,
            hint(p, app._t("settings.pdf.pages.hint")),
            pdf_gap.control,
        ],
        spacing=8,
        tight=True,
        visible=False,
    )
    app.c["pdf_box"] = pdf_box

    # Text options
    text_columns = SliderRow(p, app._t("settings.text.columns"), 0, 80, app.config.text_columns,
                             on_change=app._on_print_slider_changed)
    text_wrap = ToggleRow(p, app._t("settings.text.wrap"), app.config.text_wrap,
                          hint_text=app._t("settings.text.wrap.hint"), on_change=app._on_print_toggle)
    app.c["text_columns"] = text_columns
    app.c["text_wrap"] = text_wrap
    text_box = ft.Column(controls=[text_columns.control, text_wrap.control], spacing=8, tight=True, visible=False)
    app.c["text_box"] = text_box

    settings_card = card(
        p,
        ft.Column(
            controls=[
                section_header(p, ft.Icons.TUNE, app._t("settings.section"), trailing=reset_btn.control),
                paper_label,
                paper_dd,
                hint(p, app._t("settings.paper.hint")),
                ft.Container(height=2),
                mode_label,
                mode_dd,
                mode_hint,
                ft.Container(height=2),
                density.control,
                feed.control,
                ft.Container(height=2),
                rotate.control,
                trim_side.control,
                trim_tb.control,
                hint(p, app._t("settings.trim.hint")),
                pdf_box,
                text_box,
                hint(p, app._t("settings.hint")),
            ],
            spacing=8,
            tight=True,
        ),
    )
    return ft.Column(controls=[build_printer_summary_card(app), settings_card], spacing=14)


# ---------------------------------------------------------------------------
# Photo adjustments tab / mobile bottom sheet
# ---------------------------------------------------------------------------
def build_adjust_panel(app, *, in_sheet: bool = False) -> ft.Column:
    p = app.palette
    fmt_signed = app._fmt_signed
    fmt_unsigned = app._fmt_unsigned

    brightness = SliderRow(p, app._t("adjust.brightness"), -50, 50, app.config.brightness,
                           formatter=fmt_signed, hint_text=app._t("adjust.brightness.hint"),
                           on_change=app._on_adjust_changed, compact=True)
    contrast = SliderRow(p, app._t("adjust.contrast"), -50, 50, app.config.contrast,
                         formatter=fmt_signed, hint_text=app._t("adjust.contrast.hint"),
                         on_change=app._on_adjust_changed, compact=True)
    gamma = SliderRow(p, app._t("adjust.gamma"), -50, 50, app.config.gamma,
                      formatter=fmt_signed, hint_text=app._t("adjust.gamma.hint"),
                      on_change=app._on_adjust_changed, compact=True)
    black = SliderRow(p, app._t("adjust.black_point"), 0, 60, app.config.black_point,
                      formatter=fmt_unsigned, hint_text=app._t("adjust.black_point.hint"),
                      on_change=app._on_adjust_changed, compact=True)
    white = SliderRow(p, app._t("adjust.white_point"), 0, 60, app.config.white_point,
                      formatter=fmt_unsigned, hint_text=app._t("adjust.white_point.hint"),
                      on_change=app._on_adjust_changed, compact=True)
    sharpness = SliderRow(p, app._t("adjust.sharpness"), 0, 100, app.config.sharpness,
                          formatter=fmt_unsigned, hint_text=app._t("adjust.sharpness.hint"),
                          on_change=app._on_adjust_changed, compact=True)
    invert = ToggleRow(p, app._t("adjust.invert"), app.config.invert, hint_text=app._t("adjust.invert.hint"),
                       on_change=app._on_adjust_changed)
    autocontrast = ToggleRow(p, app._t("adjust.autocontrast"), app.config.autocontrast,
                             hint_text=app._t("adjust.autocontrast.hint"), on_change=app._on_adjust_changed)
    app.c.update(
        brightness=brightness, contrast=contrast, gamma=gamma, black_point=black,
        white_point=white, sharpness=sharpness, invert=invert, autocontrast=autocontrast,
    )
    adjust_box = ft.Column(
        controls=[
            brightness.control,
            contrast.control,
            gamma.control,
            black.control,
            white.control,
            sharpness.control,
            ft.Container(height=2),
            invert.control,
            autocontrast.control,
        ],
        spacing=10,
        tight=True,
    )
    app.c["adjust_box"] = adjust_box
    adjust_note = hint(p, app._t("adjust.images_only"), visible=False)
    app.c["adjust_note"] = adjust_note

    reset_btn = ActionButton(p, app._t("adjust.reset"), kind="ghost", on_click=app._reset_adjustments,
                             height=32, font_size=12, padding_h=8)
    app.c["adjust_reset_btn"] = reset_btn

    header = section_header(p, ft.Icons.WB_SUNNY_OUTLINED, app._t("adjust.section"), trailing=reset_btn.control)
    controls = [header]
    if in_sheet:
        controls.append(hint(p, app._t("mobile.adjust.hint")))
    controls.extend([adjust_box, adjust_note])

    body = card(p, ft.Column(controls=controls, spacing=12, tight=True))
    if in_sheet:
        done_btn = ActionButton(p, app._t("mobile.sheet.done"), icon=ft.Icons.CHECK_ROUNDED,
                                on_click=app._close_adjust_sheet, height=42, expand=True)
        return ft.Column(
            controls=[body, done_btn.control],
            spacing=12,
            tight=True,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        )
    return ft.Column(controls=[body], spacing=14)


# ---------------------------------------------------------------------------
# Action card (sticky print bar)
# ---------------------------------------------------------------------------
def build_action_card(app, *, compact: bool = False) -> ft.Container:
    p = app.palette
    caption = ft.Text(app._t("print.action.caption"), size=11, weight=W700, color=p.action_card_secondary)
    status = ft.Text("", size=13, weight=W600, color=p.action_card_text)
    app.c["action_status"] = status
    app.c["action_caption"] = caption
    print_btn = ActionButton(p, app._t("print.button"), icon=ft.Icons.PRINT_ROUNDED, on_click=app._on_print_clicked,
                             height=48, width=None if compact else 180, expand=compact, font_size=14)
    app.c["print_btn"] = print_btn
    row = ft.Row(
        controls=[
            ft.Column(controls=[caption, status], spacing=2, tight=True, expand=True),
            print_btn.control,
        ],
        spacing=12,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )
    if compact:
        row = ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        ft.Column(controls=[caption, status], spacing=2, tight=True, expand=True),
                    ],
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                print_btn.control,
            ],
            spacing=10,
            tight=True,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        )
    return ft.Container(
        content=row,
        bgcolor=p.action_card_bg,
        border=ft.Border.all(1, p.action_card_border),
        border_radius=20,
        padding=ft.Padding.symmetric(horizontal=18, vertical=14 if not compact else 12),
    )


# ---------------------------------------------------------------------------
# Printer / devices tab
# ---------------------------------------------------------------------------
def build_devices_panel(app) -> ft.Column:
    p = app.palette

    scan_btn = ActionButton(p, app._t("devices.scan.button"), icon=ft.Icons.BLUETOOTH_SEARCHING,
                            on_click=app._on_scan_clicked, height=42, font_size=13)
    app.c["scan_btn"] = scan_btn

    scan_status = ft.Text("", size=12, color=p.muted)
    failure_label = ft.Text("", size=11, color=p.dim, visible=False)
    app.c["scan_status"] = scan_status
    app.c["failure_label"] = failure_label

    rows_col = ft.Column(controls=[], spacing=8, tight=True)
    app.c["rows_col"] = rows_col

    empty_box = ft.Container(
        content=ft.Column(
            controls=[
                icon_badge(p, ft.Icons.BLUETOOTH_SEARCHING, 64, 28),
                ft.Text(app._t("devices.scan.empty"), size=18, weight=W700, color=p.empty_title,
                        text_align=ft.TextAlign.CENTER),
                ft.Text(app._t("devices.scan.empty_hint"), size=12, color=p.empty_text,
                        text_align=ft.TextAlign.CENTER),
            ],
            spacing=8,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            tight=True,
        ),
        padding=ft.Padding.symmetric(horizontal=16, vertical=22),
        alignment=ft.Alignment.CENTER,
    )
    app.c["empty_box"] = empty_box

    selection_label = ft.Text("", size=12, color=p.muted, expand=True)
    connect_btn = ActionButton(p, app._t("devices.connect"), icon=ft.Icons.BLUETOOTH, on_click=app._connect_selected,
                               height=42, width=170, font_size=13)
    app.c["selection_label"] = selection_label
    app.c["connect_btn"] = connect_btn
    scan_footer = ft.Row(
        controls=[selection_label, connect_btn.control],
        spacing=12,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        visible=False,
    )
    app.c["scan_footer"] = scan_footer

    # Android permission banner
    perm_allow = ActionButton(p, app._t("devices.permission.button"), icon=ft.Icons.CHECK_ROUNDED,
                              on_click=app._on_permission_allow, height=38, font_size=12)
    perm_settings = ActionButton(p, app._t("devices.permission.settings"), kind="ghost",
                                 on_click=app._on_permission_settings, height=38, font_size=12)
    app.c["perm_allow"] = perm_allow
    app.c["perm_settings"] = perm_settings
    app.c["perm_text"] = ft.Text("", size=12, color=p.muted, expand=True)
    app.c["perm_title"] = ft.Text(app._t("devices.permission.title"), size=13, weight=W600,
                                  color=p.section_title, expand=True)
    perm_allow.control.expand = app.is_mobile
    perm_settings.control.expand = app.is_mobile
    perm_buttons = ft.Row(
        controls=[perm_allow.control, perm_settings.control],
        spacing=8,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )
    perm_banner = ft.Container(
        content=ft.Column(
            controls=[
                ft.Row(
                    controls=[icon_badge(p, ft.Icons.SECURITY_ROUNDED, 36, 18),
                              app.c["perm_title"]],
                    spacing=10,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                app.c["perm_text"],
                perm_buttons,
            ],
            spacing=8,
            tight=True,
        ),
        bgcolor=p.card_soft,
        border=ft.Border.all(1, p.border_soft),
        border_radius=14,
        padding=12,
        visible=False,
    )
    app.c["perm_banner"] = perm_banner

    scan_icon = icon_badge(p, ft.Icons.BLUETOOTH_SEARCHING, 38, 20)
    scan_texts = ft.Column(
        controls=[
            ft.Text(app._t("devices.scan.title"), size=14, weight=W600, color=p.section_title),
            ft.Text(app._t("devices.scan.subtitle"), size=12, color=p.muted),
        ],
        spacing=2,
        tight=True,
    )
    if app.is_mobile:
        scan_header = ft.Column(
            controls=[
                ft.Row(controls=[scan_icon, scan_texts], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                scan_btn.control,
            ],
            spacing=10,
            tight=True,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        )
    else:
        scan_header = ft.Row(
            controls=[
                scan_icon,
                ft.Container(content=scan_texts, expand=True),
                scan_btn.control,
            ],
            spacing=10,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

    scan_card = card(
        p,
        ft.Column(
            controls=[
                scan_header,
                scan_status,
                failure_label,
                perm_banner,
                rows_col,
                empty_box,
                scan_footer,
            ],
            spacing=10,
            tight=True,
        ),
    )

    # Connected card
    connected_pill = StatusPill(p)
    connected_name = ft.Text("", size=13, weight=W600, color=p.file_name)
    connected_info = ft.Text("", size=12, color=p.muted)
    motion_caption = _field_label(app, app._t("devices.connected.motion"))
    feed_btn = ActionButton(p, app._t("print.feed"), icon=ft.Icons.ARROW_DOWNWARD_ROUNDED, kind="secondary",
                            on_click=app._on_feed, height=38, font_size=12, padding_h=12, expand=app.is_mobile)
    retract_btn = ActionButton(p, app._t("print.retract"), icon=ft.Icons.ARROW_UPWARD_ROUNDED, kind="secondary",
                               on_click=app._on_retract, height=38, font_size=12, padding_h=12, expand=app.is_mobile)
    disconnect_btn = ActionButton(p, app._t("devices.disconnect"), kind="danger", on_click=app._on_disconnect,
                                  height=40, font_size=12, expand=app.is_mobile)
    app.c.update(connected_pill=connected_pill, dev_connected_name=connected_name, connected_info=connected_info,
                 motion_caption=motion_caption, feed_btn2=feed_btn, retract_btn2=retract_btn,
                 disconnect_btn2=disconnect_btn)
    connected_card = card(
        p,
        ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        ft.Text(app._t("devices.connected.title"), size=14, weight=W600, color=p.section_title,
                                expand=True),
                        connected_pill.control,
                    ],
                    spacing=8,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                ft.Text(app._t("devices.connected.subtitle"), size=12, color=p.muted),
                connected_name,
                connected_info,
                motion_caption,
                ft.Row(controls=[feed_btn.control, retract_btn.control], spacing=8,
                       vertical_alignment=ft.CrossAxisAlignment.CENTER),
                ft.Row(controls=[disconnect_btn.control], spacing=0, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ],
            spacing=8,
            tight=True,
        ),
    )
    connected_card.visible = False
    app.c["connected_card"] = connected_card

    # Manual model card
    model_search = ft.TextField(
        hint_text=app._t("devices.manual.search"),
        bgcolor=p.input_bg,
        border_color=p.input_border,
        focused_border_color=p.accent,
        color=p.input_text,
        hint_style=ft.TextStyle(color=p.dim, size=12),
        text_size=12,
        border_radius=10,
        dense=True,
        content_padding=ft.Padding.symmetric(horizontal=12, vertical=10),
        on_change=app._on_model_search,
    )
    model_dd = _dropdown(app, on_select=app._on_devices_model_selected, enable_search=True)
    model_current = ft.Text("", size=11, color=p.dim)
    app.c["model_search"] = model_search
    app.c["devices_model_dd"] = model_dd
    app.c["model_current"] = model_current
    model_card = card(
        p,
        ft.Column(
            controls=[
                section_header(p, ft.Icons.PRINT_OUTLINED, app._t("devices.manual.title")),
                ft.Text(app._t("devices.manual.subtitle"), size=12, color=p.muted),
                model_search,
                model_dd,
                model_current,
            ],
            spacing=10,
            tight=True,
        ),
    )

    # Tips card
    tips = card(
        p,
        ft.Column(
            controls=[
                section_header(p, ft.Icons.AUTO_AWESOME_OUTLINED, app._t("devices.tips.title")),
                *[ft.Text(app._t(f"devices.tips.{i}"), size=12, color=p.muted) for i in range(1, 5)],
            ],
            spacing=8,
            tight=True,
        ),
        soft=True,
    )

    return ft.Column(
        controls=[scan_card, connected_card, model_card, tips],
        spacing=14,
    )


# ---------------------------------------------------------------------------
# About tab
# ---------------------------------------------------------------------------
def build_about_panel(app, *, compact: bool = False) -> ft.Column:
    p = app.palette
    hero_text = ft.Column(
        controls=[
            ft.Text("PrintXen", size=24, weight=W700, color=p.page_title),
            ft.Text(app._t("about.hero.subtitle"), size=13, weight=W600, color=p.accent_2),
            ft.Text(app._t("about.hero.desc"), size=12, color=p.muted),
        ],
        spacing=6,
        tight=True,
        expand=True,
    )
    logo = ft.Image(src="icon_rounded.png", width=92, height=92, fit=ft.BoxFit.COVER, border_radius=24)
    if compact:
        hero_content = ft.Column(
            controls=[ft.Row(controls=[logo], alignment=ft.MainAxisAlignment.CENTER), hero_text],
            spacing=12,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        )
    else:
        hero_content = ft.Row(controls=[logo, hero_text], spacing=18, vertical_alignment=ft.CrossAxisAlignment.START)
    hero = card(p, hero_content)

    features = [
        (ft.Icons.VISIBILITY_OUTLINED, "about.feature.preview.title", "about.feature.preview.text"),
        (ft.Icons.LANGUAGE, "about.feature.lang.title", "about.feature.lang.text"),
        (ft.Icons.TUNE, "about.feature.settings.title", "about.feature.settings.text"),
        (ft.Icons.PRINT_OUTLINED, "about.feature.models.title", "about.feature.models.text"),
        (ft.Icons.SHIELD_OUTLINED, "about.feature.offline.title", "about.feature.offline.text"),
    ]
    feature_rows = []
    for icon, title_key, text_key in features:
        feature_rows.append(
            ft.Row(
                controls=[
                    icon_badge(p, icon, 36, 18),
                    ft.Column(
                        controls=[
                            ft.Text(app._t(title_key), size=13, weight=W600, color=p.section_title),
                            ft.Text(app._t(text_key), size=12, color=p.muted),
                        ],
                        spacing=2,
                        tight=True,
                        expand=True,
                    ),
                ],
                spacing=12,
                vertical_alignment=ft.CrossAxisAlignment.START,
            )
        )
    features_card = card(
        p,
        ft.Column(
            controls=[section_title(p, app._t("about.features.title")), *feature_rows],
            spacing=12,
            tight=True,
        ),
    )
    credits_card = card(
        p,
        ft.Column(
            controls=[
                section_title(p, app._t("about.credits.title")),
                ft.Text(app._t("about.credits.text"), size=12, color=p.muted),
                ft.Text(app._t("about.version", version=__version__), size=11, color=p.dim),
                ft.Text(app._t("about.made"), size=11, color=p.dim),
            ],
            spacing=8,
            tight=True,
        ),
        soft=True,
    )
    return ft.Column(controls=[hero, features_card, credits_card], spacing=14)
