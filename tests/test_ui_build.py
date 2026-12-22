import types

import flet as ft
import pytest
from timiniprint.devices import PrinterCatalog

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

    @staticmethod
    def _fmt_signed(value):
        return f"+{value}" if value > 0 else str(value)

    @staticmethod
    def _fmt_unsigned(value):
        return str(value)

    def __getattr__(self, name):
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        return lambda *args, **kwargs: None


@pytest.mark.parametrize("mobile", [False, True])
@pytest.mark.parametrize("theme", ["dark", "light"])
@pytest.mark.parametrize("lang", ["ru", "en"])
def test_panels_build_in_every_layout_and_theme(mobile, theme, lang):
    app = _StubApp(mobile=mobile, theme=theme, lang=lang)
    built = [
        panels.build_print_settings_panel(app),
        panels.build_adjust_panel(app),
        panels.build_adjust_panel(app, in_sheet=True),
        panels.build_devices_panel(app),
        panels.build_about_panel(app, compact=mobile),
        panels.build_action_card(app, compact=mobile),
    ]
    if not mobile:
        built.append(panels.build_sidebar(app))
    assert all(isinstance(control, ft.Control) for control in built)
    for key in ("model_dd", "paper_dd", "mode_dd", "density", "feed", "rotate", "trim_side", "trim_tb",
                "pdf_box", "text_box", "pdf_pages_edit", "pdf_gap", "text_columns", "text_wrap",
                "brightness", "contrast", "gamma", "black_point", "white_point", "sharpness",
                "invert", "autocontrast", "scan_btn", "connect_btn", "rows_col", "empty_box",
                "connected_card", "perm_banner", "print_btn", "action_status"):
        assert key in app.c, key
    assert isinstance(app.c["density"], SliderRow)
    assert isinstance(app.c["rotate"], ToggleRow)
    assert isinstance(app.c["scan_btn"], ActionButton)
    assert isinstance(app.c["printer_pill"], StatusPill)


def test_devices_panel_marks_connected_card_hidden():
    app = _StubApp()
    panels.build_devices_panel(app)
    assert app.c["connected_card"].visible is False
    assert app.c["perm_banner"].visible is False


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
