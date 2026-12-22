import types

import flet as ft
import pytest
from timiniprint.devices import PrinterCatalog

from printxen import app as app_module
from printxen.config import AppConfig
from printxen.i18n import tr
from printxen.ui import panels, style
from printxen.ui.components import ActionButton, Segmented, SliderRow, StatusPill, ToggleRow
from printxen.ui.preview import PreviewPanel


class _StubApp:
    """Minimal stand-in for PrintXenApp used to build panels without a page."""

    def __init__(self, *, mobile=False, theme="dark", lang="ru"):
        self.c = {}
        self.palette = style.theme_for(theme)
        self.theme_name = theme
        self.lang = lang
        self.config = AppConfig()
        self.catalog = PrinterCatalog.load()
        self.is_mobile = mobile

    def _t(self, key, **kwargs):
        return tr(self.lang, key, **kwargs)

    def __getattr__(self, name):
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        return lambda *args, **kwargs: None


def _fake_page(*, platform=ft.PagePlatform.ANDROID, width=390, height=844):
    return types.SimpleNamespace(
        width=width,
        height=height,
        platform=platform,
        controls=[],
        web=False,
        update=lambda *args, **kwargs: None,
        show_dialog=lambda *args, **kwargs: None,
        pop_dialog=lambda *args, **kwargs: None,
        run_task=lambda *args, **kwargs: None,
    )


@pytest.mark.parametrize("mobile", [False, True])
@pytest.mark.parametrize("theme", ["dark", "light"])
@pytest.mark.parametrize("lang", ["ru", "en"])
def test_panels_build_in_every_layout_and_theme(mobile, theme, lang):
    app = _StubApp(mobile=mobile, theme=theme, lang=lang)
    built = [
        panels.build_print_settings_panel(app),
        panels.build_devices_panel(app),
        panels.build_about_panel(app, compact=mobile),
        panels.build_action_card(app, compact=mobile),
    ]
    if not mobile:
        built.append(panels.build_sidebar(app))
    assert all(isinstance(control, ft.Control) for control in built)
    for key in ("model_dd", "paper_dd", "mode_dd", "density", "feed", "rotate", "trim_side", "trim_tb",
                "pdf_box", "text_box", "pdf_pages_edit", "pdf_gap", "text_columns", "text_wrap",
                "scan_btn", "connect_btn", "rows_col", "empty_box",
                "connected_card", "perm_banner", "print_btn", "action_status"):
        assert key in app.c, key
    assert isinstance(app.c["density"], SliderRow)
    assert isinstance(app.c["rotate"], ToggleRow)
    assert isinstance(app.c["scan_btn"], ActionButton)
    assert isinstance(app.c["printer_pill"], StatusPill)
    assert not hasattr(panels, "build_adjust_panel")


def test_devices_panel_marks_connected_card_hidden():
    app = _StubApp()
    panels.build_devices_panel(app)
    assert app.c["connected_card"].visible is False
    assert app.c["perm_banner"].visible is False


def test_mobile_navigation_has_three_tabs_and_clamps_indices():
    catalog = PrinterCatalog.load()
    app = app_module.PrintXenApp(_fake_page(), AppConfig(), catalog)
    try:
        app.is_mobile = True
        app._viewport = (390.0, 844.0)
        app._build_mobile()
        nav = app.c["mobile_nav"]
        assert isinstance(nav, ft.NavigationBar)
        assert [d.label for d in nav.destinations] == [
            app._t("tab.print"),
            app._t("tab.printer"),
            app._t("tab.about"),
        ]
        assert nav.selected_index == 0
        assert sorted(app._mobile_bodies) == [0, 1, 2]
        assert app._mobile_body_host.content is app._mobile_bodies[0]
        assert app.c["mobile_action_host"].visible is True
        assert not hasattr(app, "_adjust_sheet")
        assert not hasattr(app, "_open_adjust_sheet")

        for index in (1, 2, 0):
            event = types.SimpleNamespace(control=types.SimpleNamespace(selected_index=index))
            app._on_mobile_nav(event)
            assert app._mobile_tab == index
            assert nav.selected_index == index
            assert app._mobile_body_host.content is app._mobile_bodies[index]
            assert app.c["mobile_action_host"].visible is (index == 0)

        # Out-of-range indices fall back to the first tab instead of crashing.
        for index in (3, 99, -1):
            app._mobile_tab = 2
            event = types.SimpleNamespace(control=types.SimpleNamespace(selected_index=index))
            app._on_mobile_nav(event)
            assert app._mobile_tab == 0
            assert nav.selected_index == 0
            assert app._mobile_body_host.content is app._mobile_bodies[0]
            assert app.c["mobile_action_host"].visible is True

        # The "open printer" shortcut selects the printer tab (index 1).
        app._open_printer_tab()
        assert app._mobile_tab == 1
        assert nav.selected_index == 1
        assert app._mobile_body_host.content is app._mobile_bodies[1]
        assert app.c["mobile_action_host"].visible is False
    finally:
        app.service.shutdown()


def test_desktop_tabs_have_three_sections_and_ignore_out_of_range():
    catalog = PrinterCatalog.load()
    app = app_module.PrintXenApp(
        _fake_page(platform=ft.PagePlatform.WINDOWS, width=1280, height=860),
        AppConfig(),
        catalog,
    )
    try:
        app.is_mobile = False
        app._no_sidebar = True
        app._viewport = (1280.0, 860.0)
        app._build_ui()
        tabs = app.c["tabs"]
        assert tabs._labels == [app._t("tab.print"), app._t("tab.printer"), app._t("tab.about")]
        assert len(app_module._TAB_CONTENT_KEYS) == 3
        for index in (1, 2, 0):
            app._on_desktop_tab(index)
            assert app._desktop_tab == index
            assert tabs.current() == index
            assert app.c["header_title"].value == app._t(app_module._TAB_CONTENT_KEYS[index][0])
        app._on_desktop_tab(2)
        app._on_desktop_tab(3)
        app._on_desktop_tab(-1)
        assert app._desktop_tab == 2
        assert tabs.current() == 2
    finally:
        app.service.shutdown()


def test_preview_panel_scaling_is_integer_for_thermal_dots():
    panel = PreviewPanel(None, style.DARK, "ru")
    panel._viewport = (900.0, 900.0)
    panel.mode = "thermal"
    assert panel._display_size(200, 200) == (400, 400)
    assert panel._display_size(384, 384) == (384, 384)
    panel.mode = "original"
    width, height = panel._display_size(200, 200)
    assert width == height and width > 400  # smooth scaling is not restricted to integers


def test_preview_panel_state_transitions():
    panel = PreviewPanel(None, style.DARK, "ru")
    panel.show_loading("loading")
    assert panel.state == "loading"
    panel.set_result(b"\x89PNG", 384, 384, b"\x89PNG", 512, 512)
    assert panel.state == "preview"
    panel.set_file("photo.png", "2,1 МБ")
    assert panel.footer.visible is True
    assert panel.file_name.value == "photo.png"
    panel.set_info("384 × 384 px", True)
    assert panel.info_chip.visible is True
    panel.show_error("title", "detail")
    assert panel.state == "error"
    panel.show_empty()
    assert panel.state == "empty"
    panel.set_pages(True, "1 / 3", False, True)
    assert panel.page_label.value == "1 / 3" and panel.prev_button.enabled is False
    assert panel.next_button.enabled is True


def test_segmented_control_selection_and_labels():
    calls = []
    segmented = Segmented(style.DARK, ["A", "B", "C"], on_change=calls.append, current=0)
    segmented._click(2)
    assert segmented.current() == 2 and calls == [2]
    segmented.set_label(1, "Bee")
    assert segmented._labels[1] == "Bee"
    segmented.set_current(1)
    assert segmented.current() == 1 and calls == [2]


def test_slider_row_clamps_formats_and_reports_values():
    seen = []
    row = SliderRow(style.DARK, "T", -50, 50, 0, formatter=lambda v: f"+{v}" if v > 0 else str(v),
                    hint_text="hint", on_change=seen.append)
    row._handle_change(types.SimpleNamespace(control=types.SimpleNamespace(value=75.4)))
    assert row.value() == 50 and seen == [50]
    assert row._value_text.value == "+50"
    row._handle_change(types.SimpleNamespace(control=types.SimpleNamespace(value=-99)))
    assert row.value() == -50 and seen[-1] == -50
    row.set_value(7)
    assert row.value() == 7 and row.slider.value == 7 and seen[-1] == -50
    row.set_texts("New", None, "other hint")
    assert row._title.value == "New" and row._hint.value == "other hint"


def test_toggle_row_and_action_button_states():
    toggles = []
    toggle = ToggleRow(style.DARK, "On", False, on_change=toggles.append)
    toggle.switch.value = True
    toggle._handle_change()
    assert toggles == [True] and toggle.value() is True

    clicks = []
    button = ActionButton(style.DARK, "Go", on_click=lambda: clicks.append(1))
    button._handle_click(None)
    assert clicks == [1] and button.enabled is True
    button.set_enabled(False)
    button._handle_click(None)
    assert clicks == [1] and button.enabled is False
    assert button.control.on_click is None and button.control.gradient is None
    button.set_text("Wait")
    assert button.text == "Wait"
