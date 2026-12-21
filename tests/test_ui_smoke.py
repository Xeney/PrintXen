import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image, ImageDraw
from PySide6.QtWidgets import QApplication
from timiniprint.devices import PrinterCatalog

from printxen import app as app_module
from printxen.config import AppConfig
from printxen.ui import style as ui_style
from printxen.ui.style import apply_theme


def _sample_photo(path):
    image = Image.new("RGB", (420, 560), "white")
    draw = ImageDraw.Draw(image)
    for y in range(560):
        draw.line([(0, y), (420, y)], fill=(50 + y // 4, 80, 220 - y // 5))
    draw.ellipse((130, 150, 290, 310), fill=(255, 215, 70))
    image.save(path)


def test_main_window_loads_file_and_switches_language(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    apply_theme(app)
    monkeypatch.setattr(app_module, "save_config", lambda *args, **kwargs: None)
    config = AppConfig(language="ru", model_key="gt01")
    window = app_module.MainWindow(config, PrinterCatalog.load())
    try:
        assert window.page_title.text() == "Печать"
        photo = tmp_path / "photo.png"
        _sample_photo(photo)
        assert window.print_page.load_file(str(photo))
        deadline = time.time() + 8.0
        while time.time() < deadline and not window.print_page._preview_ok:
            app.processEvents()
            time.sleep(0.02)
        assert window.print_page._preview_ok, window.print_page.surface._state
        assert window.print_page._preview_result is not None
        assert window.print_page._preview_result.page_count == 1
        assert window.print_page.gamma_row.hint_label.text()
        assert window.print_page.mode_hint.text()
        assert not window.print_page.preview_note.isHidden()

        window.print_page.gamma_row.slider.setValue(20)
        app.processEvents()
        assert window.print_page.config.gamma == 20
        deadline = time.time() + 8.0
        while time.time() < deadline and window.print_page._preview_dirty:
            app.processEvents()
            time.sleep(0.02)
        assert not window.print_page._preview_dirty
        window.print_page._reset_adjustments()
        app.processEvents()
        window.set_language("en")
        app.processEvents()
        assert window.page_title.text() == "Print Studio"
        assert window.print_page.printer_title.text() == "Printer"
        assert window.print_page.print_button.text() == "Print"
        window.set_language("ru")
        app.processEvents()
        assert window.page_title.text() == "Печать"
        assert window.print_page.print_button.text() == "Напечатать"

        window.set_theme("light")
        app.processEvents()
        assert window.config.theme == "light"
        assert window.theme_button.text() == "Тёмная тема"
        assert ui_style.LIGHT.bg in app.styleSheet()
        window.toggle_theme()
        app.processEvents()
        assert window.config.theme == "dark"
        assert window.theme_button.text() == "Светлая тема"
        assert ui_style.DARK.bg in app.styleSheet()
    finally:
        window.close()
        app.processEvents()
