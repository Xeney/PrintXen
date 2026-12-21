"""PrintXen desktop application entry point and main window."""
from __future__ import annotations

import ctypes
import os
import sys
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QFont, QIcon, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)
from timiniprint.devices import PrinterCatalog, PrinterDevice

from . import __version__
from .config import AppConfig, load_config, normalize_theme, save_config
from .i18n import normalize_language, tr
from .services.preview import SUPPORTED_EXTENSIONS
from .services.printer import PrinterService
from .ui.about_page import AboutPage
from .ui.devices_page import DevicesPage
from .ui.print_page import PrintPage
from .ui.style import ASSETS_DIR, apply_theme, current_palette, current_theme_name
from .ui.widgets import SegmentedControl, StatusPill, Toast, repolish, svg_icon


class MainWindow(QMainWindow):
    def __init__(self, config: AppConfig, catalog: PrinterCatalog) -> None:
        super().__init__()
        self.config = config.normalized()
        self.catalog = catalog
        app_instance = QApplication.instance()
        if app_instance is not None:
            apply_theme(app_instance, self.config.theme)
        self.service = PrinterService(catalog, parent=self)
        self._lang = self.config.language
        self._drag_active = False

        self.setWindowTitle("PrintXen")
        self.setMinimumSize(1180, 760)
        self.resize(1420, 900)
        icon_path = ASSETS_DIR / "app.ico"
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(450)
        self._save_timer.timeout.connect(self._save_config_now)

        self._build_ui()
        self._connect_signals()
        self.retranslate(self._lang)
        self._set_page(0)
        self._update_header_status()

        self.setAcceptDrops(True)

    # ==================================================================
    # UI construction
    # ==================================================================
    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # ---------------- Sidebar ----------------
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(236)
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(20, 24, 20, 20)
        sidebar_layout.setSpacing(0)

        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(2, 0, 0, 0)
        brand_row.setSpacing(12)
        logo = QLabel()
        logo.setFixedSize(46, 46)
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo_pixmap = QPixmap(str(ASSETS_DIR / "icon_rounded.png"))
        if not logo_pixmap.isNull():
            logo.setPixmap(
                logo_pixmap.scaled(
                    46,
                    46,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
        brand_row.addWidget(logo, 0, Qt.AlignmentFlag.AlignTop)
        brand_text = QVBoxLayout()
        brand_text.setContentsMargins(0, 0, 0, 0)
        brand_text.setSpacing(1)
        self.brand_name = QLabel("PrintXen")
        self.brand_name.setObjectName("BrandName")
        brand_text.addWidget(self.brand_name)
        self.brand_tag = QLabel("")
        self.brand_tag.setObjectName("BrandTag")
        tag_font = QFont(self.brand_tag.font())
        tag_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.1)
        self.brand_tag.setFont(tag_font)
        brand_text.addWidget(self.brand_tag)
        brand_row.addLayout(brand_text, 1)
        sidebar_layout.addLayout(brand_row)
        sidebar_layout.addSpacing(30)

        self.nav_section = QLabel("")
        self.nav_section.setObjectName("SidebarSection")
        sidebar_layout.addWidget(self.nav_section)
        sidebar_layout.addSpacing(10)

        self.nav_buttons: list[QPushButton] = []
        self._nav_specs = [
            ("print", "nav.print"),
            ("printer", "nav.devices"),
            ("info", "nav.about"),
        ]
        for index, (_icon_name, _key) in enumerate(self._nav_specs):
            button = QPushButton("")
            button.setObjectName("NavButton")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setFixedHeight(44)
            button.setIconSize(QSize(18, 18))
            button.clicked.connect(lambda checked=False, idx=index: self._set_page(idx))
            sidebar_layout.addWidget(button)
            sidebar_layout.addSpacing(6)
            self.nav_buttons.append(button)
        sidebar_layout.addStretch(1)

        lang_card = QFrame()
        lang_card.setObjectName("SidebarStatus")
        lang_layout = QVBoxLayout(lang_card)
        lang_layout.setContentsMargins(12, 10, 12, 10)
        lang_layout.setSpacing(7)
        self.lang_label = QLabel("")
        self.lang_label.setObjectName("SidebarSection")
        lang_layout.addWidget(self.lang_label)
        self.lang_segment = SegmentedControl()
        self.lang_segment.set_items(["RU", "EN"], 0)
        self.lang_segment.changed.connect(self._on_language_segment)
        lang_layout.addWidget(self.lang_segment)
        sidebar_layout.addWidget(lang_card)
        sidebar_layout.addSpacing(12)
        self.version_label = QLabel("")
        self.version_label.setObjectName("Tiny")
        self.version_label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        sidebar_layout.addWidget(self.version_label)
        root_layout.addWidget(sidebar)

        # ---------------- Main area ----------------
        main = QWidget()
        main_layout = QVBoxLayout(main)
        main_layout.setContentsMargins(28, 22, 28, 22)
        main_layout.setSpacing(18)
        root_layout.addWidget(main, 1)

        top_bar = QHBoxLayout()
        top_bar.setContentsMargins(0, 0, 0, 0)
        top_bar.setSpacing(16)
        title_layout = QVBoxLayout()
        title_layout.setContentsMargins(0, 0, 0, 0)
        title_layout.setSpacing(3)
        self.page_title = QLabel("")
        self.page_title.setObjectName("PageTitle")
        title_layout.addWidget(self.page_title)
        self.page_subtitle = QLabel("")
        self.page_subtitle.setObjectName("PageSubtitle")
        title_layout.addWidget(self.page_subtitle)
        top_bar.addLayout(title_layout, 1)
        self.theme_button = QPushButton("")
        self.theme_button.setObjectName("SecondaryButton")
        self.theme_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.theme_button.setMinimumHeight(34)
        self.theme_button.setIconSize(QSize(16, 16))
        self.theme_button.clicked.connect(self.toggle_theme)
        top_bar.addWidget(self.theme_button, 0, Qt.AlignmentFlag.AlignTop)
        self.header_status = StatusPill()
        top_bar.addWidget(self.header_status, 0, Qt.AlignmentFlag.AlignTop)
        main_layout.addLayout(top_bar)

        self.stack = QStackedWidget()
        self.print_page = PrintPage(self.service, self.config, self.catalog)
        self.devices_page = DevicesPage(self.service, self.config, self.catalog)
        self.about_page = AboutPage(self._lang)
        self.stack.addWidget(self.print_page)
        self.stack.addWidget(self.devices_page)
        self.stack.addWidget(self.about_page)
        main_layout.addWidget(self.stack, 1)

        self.toast = Toast(self)
        self._current_page = 0
        self._page_content = [
            ("header.print.title", "header.print.subtitle"),
            ("header.devices.title", "header.devices.subtitle"),
            ("header.about.title", "header.about.subtitle"),
        ]

        shortcut_open = QShortcut(QKeySequence("Ctrl+O"), self)
        shortcut_open.activated.connect(self._open_file_shortcut)
        shortcut_print = QShortcut(QKeySequence("Ctrl+Return"), self)
        shortcut_print.activated.connect(self._print_shortcut)
        shortcut_print_enter = QShortcut(QKeySequence("Ctrl+Enter"), self)
        shortcut_print_enter.activated.connect(self._print_shortcut)

    def _connect_signals(self) -> None:
        self.print_page.open_devices_requested.connect(lambda: self._set_page(1))
        self.print_page.model_changed.connect(self._on_print_model_changed)
        self.print_page.config_changed.connect(self._schedule_save)
        self.print_page.notification.connect(self._show_toast)

        self.devices_page.model_changed.connect(self._on_devices_model_changed)
        self.devices_page.config_changed.connect(self._schedule_save)
        self.devices_page.notification.connect(self._show_toast)

        service = self.service
        service.connecting.connect(self._on_service_connecting)
        service.connected.connect(self._on_service_connected)
        service.connect_failed.connect(lambda _detail: self._update_header_status())
        service.disconnecting.connect(self._update_header_status)
        service.disconnected.connect(self._update_header_status)
        service.disconnect_failed.connect(lambda _detail: self._update_header_status())
        service.print_started.connect(self._update_header_status)
        service.print_finished.connect(self._update_header_status)
        service.print_failed.connect(lambda _detail: self._update_header_status())
        service.motion_started.connect(lambda _action: self._update_header_status())
        service.motion_finished.connect(lambda _action: self._update_header_status())
        service.motion_failed.connect(lambda _action, _detail: self._update_header_status())

    # ==================================================================
    # Navigation / translation
    # ==================================================================
    def _set_page(self, index: int) -> None:
        if not (0 <= index < len(self._nav_specs)):
            return
        self._current_page = index
        self.stack.setCurrentIndex(index)
        for i, button in enumerate(self.nav_buttons):
            button.setProperty("active", "true" if i == index else "false")
            repolish(button)
        self._refresh_nav_labels()
        self._update_header_texts()

    def _on_language_segment(self, index: int) -> None:
        self.set_language("en" if index == 1 else "ru")

    def set_language(self, language: str) -> None:
        language = normalize_language(language)
        if language == self._lang:
            return
        self._lang = language
        self.config.language = language
        self._schedule_save(immediate=True)
        self.retranslate(language)

    def retranslate(self, language: str) -> None:
        t = lambda key, **kw: tr(language, key, **kw)
        self.brand_tag.setText(t("app.tagline"))
        self.nav_section.setText(t("nav.section"))
        self.lang_label.setText(t("lang.label"))
        self.version_label.setText(t("sidebar.version", version=__version__))
        self.lang_segment.set_current(1 if language == "en" else 0, emit=False)
        self._refresh_nav_labels()
        self._refresh_theme_button()
        self.print_page.retranslate(language)
        self.devices_page.retranslate(language)
        self.about_page.retranslate(language)
        self._update_header_texts()
        self._update_header_status()

    def toggle_theme(self) -> None:
        target = "light" if self.config.theme == "dark" else "dark"
        self.set_theme(target)

    def set_theme(self, theme: str) -> None:
        theme = normalize_theme(theme)
        if theme != self.config.theme or theme != current_theme_name():
            self.config.theme = theme
            app_instance = QApplication.instance()
            if app_instance is not None:
                apply_theme(app_instance, theme)
            self._refresh_nav_labels()
            self._refresh_theme_button()
            self._apply_windows_dark_titlebar()
            self._schedule_save(immediate=True)

    def _refresh_theme_button(self) -> None:
        t = lambda key, **kw: tr(self._lang, key, **kw)
        palette = current_palette()
        if self.config.theme == "dark":
            self.theme_button.setText(t("theme.light"))
            self.theme_button.setToolTip(t("theme.switch_to_light"))
            self.theme_button.setIcon(svg_icon("sun", palette.secondary_text, 16))
        else:
            self.theme_button.setText(t("theme.dark"))
            self.theme_button.setToolTip(t("theme.switch_to_dark"))
            self.theme_button.setIcon(svg_icon("moon", palette.secondary_text, 16))

    def _refresh_nav_labels(self) -> None:
        t = lambda key, **kw: tr(self._lang, key, **kw)
        palette = current_palette()
        for index, (button, (icon_name, key)) in enumerate(zip(self.nav_buttons, self._nav_specs)):
            active = index == self._current_page
            button.setText(t(key))
            color = palette.nav_active_icon if active else palette.nav_icon
            button.setIcon(svg_icon(icon_name, color, 18))

    def _update_header_texts(self) -> None:
        title_key, subtitle_key = self._page_content[self._current_page]
        self.page_title.setText(tr(self._lang, title_key))
        self.page_subtitle.setText(tr(self._lang, subtitle_key))

    def _update_header_status(self) -> None:
        t = lambda key, **kw: tr(self._lang, key, **kw)
        if self.service.connected_device is not None:
            if self.print_page._printing:
                self.header_status.set_state(t("print.status.printing"), "busy")
            elif self.print_page._motion_busy:
                self.header_status.set_state(t("print.status.motion"), "busy")
            else:
                self.header_status.set_state(t("connection.connected"), "connected")
        elif self.devices_page._connecting_name is not None:
            self.header_status.set_state(t("connection.connecting"), "busy")
        elif self.devices_page._disconnecting:
            self.header_status.set_state(t("connection.disconnecting"), "busy")
        else:
            self.header_status.set_state(t("connection.disconnected"), "offline")

    def _on_service_connecting(self, _name: str) -> None:
        self._update_header_status()

    def _on_service_connected(self, _device: PrinterDevice) -> None:
        self._update_header_status()

    # ==================================================================
    # Model synchronisation / persistence
    # ==================================================================
    def _on_print_model_changed(self, key: str) -> None:
        self.devices_page.set_model_key(key)
        self._schedule_save()

    def _on_devices_model_changed(self, key: str) -> None:
        self.print_page.set_model_key(key)
        self._schedule_save()

    def _schedule_save(self, immediate: bool = False) -> None:
        if immediate:
            self._save_config_now()
            return
        self._save_timer.start()

    def _save_config_now(self) -> None:
        self._save_timer.stop()
        save_config(self.config)

    # ==================================================================
    # Notifications / shortcuts
    # ==================================================================
    def _show_toast(self, text: str, kind: str = "info") -> None:
        self.toast.show_message(text, kind)

    def _open_file_shortcut(self) -> None:
        if self._current_page != 0:
            self._set_page(0)
        self.print_page.choose_file()

    def _print_shortcut(self) -> None:
        if self._current_page != 0:
            self._set_page(0)
        self.print_page._print_now()

    # ==================================================================
    # Drag & drop / window events
    # ==================================================================
    def dragEnterEvent(self, event) -> None:
        if self._accept_drag(event):
            event.acceptProposedAction()
            if not self._drag_active:
                self._drag_active = True
                self.print_page.surface.set_drag_active(True)
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:
        if self._accept_drag(event):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event) -> None:
        self._reset_drag()
        super().dragLeaveEvent(event)

    def dropEvent(self, event) -> None:
        path = self._first_supported_path(event)
        self._reset_drag()
        if path is not None:
            event.acceptProposedAction()
            self._set_page(0)
            self.print_page.load_file(path)
        else:
            event.ignore()

    def _accept_drag(self, event) -> bool:
        return self._first_supported_path(event) is not None

    @staticmethod
    def _first_supported_path(event) -> str | None:
        mime = event.mimeData()
        if not mime.hasUrls():
            return None
        for url in mime.urls():
            if not url.isLocalFile():
                continue
            path = Path(url.toLocalFile())
            if path.suffix.lower() in SUPPORTED_EXTENSIONS and path.is_file():
                return str(path)
        return None

    def _reset_drag(self) -> None:
        if self._drag_active:
            self._drag_active = False
            self.print_page.surface.set_drag_active(False)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.toast.reposition()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._apply_windows_dark_titlebar()

    def _apply_windows_dark_titlebar(self) -> None:
        if sys.platform != "win32":
            return
        try:
            hwnd = int(self.winId())
            value = ctypes.c_int(1 if current_theme_name() == "dark" else 0)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, 20, ctypes.byref(value), ctypes.sizeof(value)
            )
        except Exception:
            pass

    def closeEvent(self, event) -> None:
        self._save_config_now()
        self._reset_drag()
        self.print_page.shutdown()
        self.service.shutdown()
        super().closeEvent(event)


def main(argv: list[str] | None = None) -> int:
    app = QApplication(sys.argv if argv is None else argv)
    app.setApplicationName("PrintXen")
    app.setOrganizationName("PrintXen")
    config = load_config()
    apply_theme(app, config.theme)
    icon_path = ASSETS_DIR / "app.ico"
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))
    try:
        catalog = PrinterCatalog.load()
    except Exception as exc:  # pragma: no cover - catastrophic installation issue
        print(f"PrintXen: cannot load printer catalog: {exc}", file=sys.stderr)
        return 1
    window = MainWindow(config, catalog)
    window.show()
    if os.environ.get("PRINTXEN_SMOKE_TEST"):
        QTimer.singleShot(600, window.close)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
