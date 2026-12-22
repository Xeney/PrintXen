"""PrintXen — Flet application entry point and UI controller.

The interface adapts to the window width:

* Desktop (``width >= 800``): a fixed live-preview column on the left and a
  tabbed panel on the right («Печать», «Коррекция», «Принтер», «О программе»).
* Mobile / narrow (``width < 800``): a compact screen with a bottom
  ``NavigationBar``; photo adjustments slide up in a ``BottomSheet``.

All printer I/O runs through :class:`printxen.services.printer.PrinterService`
on a background asyncio loop; events are marshalled back to Flet's loop with
``call_soon_threadsafe``.  Preview rendering is debounced by 150 ms and runs
in the default thread pool so dragging sliders never freezes the interface.
"""
from __future__ import annotations

import asyncio
import os
import tempfile
from dataclasses import replace
from io import BytesIO
from pathlib import Path

import flet as ft
from PIL import Image
from timiniprint.devices import PrinterCatalog, PrinterDevice, ResolvedBluetoothTarget
from timiniprint.printing.options import PrintOptions, describe_print_options
from timiniprint.printing.settings import ImageMode
from timiniprint.protocol.runtime import RuntimePrintCapabilities

from .config import AppConfig, load_config, normalize_theme, save_config, set_config_dir
from .i18n import normalize_language, tr
from .services.preview import (
    ImageAdjustments,
    PreviewRequest,
    PreviewResult,
    file_kind,
    pdf_support_available,
    print_settings_from_config,
    render_preview,
)
from .services.printer import PrinterService, ScanOutcome, error_text, is_mobile_platform
from .services.status import PrinterIssue, V5XStatus
from .ui import panels, style
from .ui.components import (
    W600,
    W700,
    ActionButton,
    Segmented,
    StatusPill,
    chip,
    show_toast,
)
from .ui.preview import PreviewPanel

try:  # optional Flet extension, bundled on Android
    from flet_permission_handler import Permission, PermissionHandler, PermissionStatus
except Exception:  # pragma: no cover - desktop dev installs may omit it
    Permission = PermissionHandler = PermissionStatus = None  # type: ignore[assignment]

try:  # optional Flet extension: native file drag-and-drop (desktop_drop)
    from flet_dropzone import Dropzone
except Exception:  # pragma: no cover - drag-and-drop is unavailable without it
    Dropzone = None  # type: ignore[assignment]

MOBILE_BREAKPOINT = 800
SIDEBAR_BREAKPOINT = 1100
PREVIEW_DEBOUNCE_SECONDS = 0.15
FILE_EXTENSIONS = ["png", "jpg", "jpeg", "webp", "bmp", "gif", "pdf", "txt"]


def dropzone_supported() -> bool:
    """Whether native file drag-and-drop (flet-dropzone) can be used.

    The stock Flet desktop client used by ``flet run`` does not contain
    third-party extension controls, so the drop zone would render as an
    unknown control.  Apps produced by ``flet build`` include the extension
    from the installed ``flet-dropzone`` package.  ``PRINTXEN_DROPZONE=1/0``
    forces the feature on or off.
    """
    if Dropzone is None:
        return False
    override = os.environ.get("PRINTXEN_DROPZONE", "").strip().lower()
    if override in ("1", "true", "yes", "on"):
        return True
    if override in ("0", "false", "no", "off"):
        return False
    # Bundles produced by `flet build` run under serious_python, which provides
    # the app storage folders and compiles installed Flet extensions in.  The
    # development desktop client (`flet run`, `python -m printxen`) sets none of
    # these variables and does not know third-party controls.
    return bool(os.environ.get("FLET_APP_STORAGE_DATA") or os.environ.get("FLET_APP_STORAGE_CACHE"))

_TAB_CONTENT_KEYS = (
    ("header.print.title", "header.print.subtitle"),
    ("header.adjust.title", "header.adjust.subtitle"),
    ("header.devices.title", "header.devices.subtitle"),
    ("header.about.title", "header.about.subtitle"),
)


class PrintXenApp:
    """Owns application state, the printer service and the Flet controls."""

    def __init__(
        self,
        page: ft.Page,
        config: AppConfig,
        catalog: PrinterCatalog,
        *,
        file_picker: ft.FilePicker | None = None,
        permission_handler=None,
        ble_bridge=None,
    ) -> None:
        self.page = page
        self.config = config.normalized()
        self.catalog = catalog
        self.lang = self.config.language
        self.theme_name = self.config.theme
        self.palette = style.theme_for(self.theme_name)
        self.service = PrinterService(catalog)

        self._loop: asyncio.AbstractEventLoop | None = None
        self._closed = False
        self._services_ready = False
        self._file_picker: ft.FilePicker | None = file_picker
        self._permission_handler = permission_handler
        self._permission_state = "unknown"
        self._ble_bridge = ble_bridge
        self._ble_status: dict | None = None

        # ---- layout state ---------------------------------------------------
        self.is_mobile = False
        self._no_sidebar = False
        self._viewport = (1280.0, 860.0)
        self._desktop_tab = 0
        self._mobile_tab = 0
        self._mobile_bodies: dict[int, ft.Control] = {}
        self._mobile_body_host: ft.Container | None = None
        self._adjust_sheet: ft.BottomSheet | None = None
        self._adjust_sheet_open = False
        self._drag_active = False
        self._dropzone = None
        self._dropzone_enabled = dropzone_supported()

        # ---- document / preview state ----------------------------------------
        self.current_path: str | None = None
        self._current_kind: str | None = None
        self._page_index = 0
        self._page_count = 1
        self._preview_mode = "thermal"
        self._preview_result: PreviewResult | None = None
        self._source_size = (0, 0)
        self._preview_ok = False
        self._preview_dirty = False
        self._preview_generation = 0
        self._preview_loading = False
        self._preview_timer: asyncio.Task | None = None
        self._save_task: asyncio.Task | None = None

        # ---- printer state ---------------------------------------------------
        self._connected_device: PrinterDevice | None = None
        self._runtime_caps: RuntimePrintCapabilities | None = None
        self._connecting_name: str | None = None
        self._printing = False
        self._motion_busy = False
        self._options: PrintOptions | None = None
        self._available_modes: list[ImageMode] = []
        self._status: V5XStatus | None = None
        self._print_error_message: str | None = None

        # ---- devices page state ----------------------------------------------
        self._outcome: ScanOutcome | None = None
        self._selected: tuple[str, int] | None = None
        self._scan_busy = False
        self._scan_error: str | None = None
        self._disconnecting = False
        self._model_search = ""
        self._model_items: list[tuple[str, str]] = []
        self._build_model_items()

        # ---- controls that change at runtime ---------------------------------
        self.c: dict[str, object] = {}
        self._preview_panel: PreviewPanel | None = None

    # ======================================================================
    # Lifecycle
    # ======================================================================
    async def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._debug(
            "FLET env: " + ", ".join(sorted(k for k in os.environ if k.startswith("FLET")))
            + f"; dropzone={self._dropzone_enabled}"
        )
        page = self.page
        page.title = "PrintXen"
        page.padding = 0
        page.spacing = 0
        self._apply_page_theme()

        self._viewport = (
            float(page.width or 1280),
            float(page.height or 860),
        )
        self.is_mobile = self._viewport[0] < MOBILE_BREAKPOINT
        self._no_sidebar = (not self.is_mobile) and self._viewport[0] < SIDEBAR_BREAKPOINT
        if not self.is_mobile and not page.web:
            try:
                page.window.width = 1380
                page.window.height = 880
                page.window.min_width = 420
                page.window.min_height = 560
            except Exception:
                pass

        if page.platform == ft.PagePlatform.ANDROID:
            os.environ.setdefault("PRINTXEN_PLATFORM", "android")

        if self._ble_bridge is not None:
            self._ble_bridge.bind_loop(self._loop)
            try:
                from .services.mobile_ble import register_mobile_ble_backend, set_mobile_bridge

                set_mobile_bridge(self._ble_bridge)
                register_mobile_ble_backend(self._ble_bridge)
            except Exception as exc:
                self._debug(f"mobile BLE bridge registration failed: {exc}")

        self._subscribe_service()
        page.on_resized = self._on_resized
        page.on_close = self._on_close
        page.on_disconnect = self._on_disconnect
        debug_log = os.environ.get("PRINTXEN_DEBUG_LOG")
        if debug_log:
            def _log_client_error(event) -> None:
                try:
                    with open(debug_log, "a", encoding="utf-8") as handle:
                        handle.write(str(getattr(event, "data", event)) + "\n")
                except Exception:
                    pass

            page.on_error = _log_client_error

        self._refresh_device_context(render=False)
        self._build_ui()

        if page.platform == ft.PagePlatform.ANDROID:
            page.run_task(self._ensure_android_permissions)

        if os.environ.get("PRINTXEN_SMOKE_TEST"):
            page.run_task(self._smoke_exit)

    async def _smoke_exit(self) -> None:
        # CI / build-script hook: verify start-up and shut down cleanly.
        await asyncio.sleep(2.0)
        self._shutdown_sync()
        try:
            self.page.window.close()
        except Exception:
            pass
        await asyncio.sleep(1.0)
        os._exit(0)

    def _apply_page_theme(self) -> None:
        page = self.page
        page.theme_mode = style.theme_mode(self.theme_name)
        page.theme = style.flet_theme("light")
        page.dark_theme = style.flet_theme("dark")
        page.bgcolor = self.palette.bg

    def _on_disconnect(self, _event=None) -> None:
        if self._closed:
            return
        try:
            self.page.run_task(self._close)
        except Exception:
            self._shutdown_sync()

    def _on_close(self, _event=None) -> None:
        self._shutdown_sync()

    async def _close(self) -> None:
        self._shutdown_sync()

    def _shutdown_sync(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self._save_config_now()
        except Exception:
            pass
        for task in (self._preview_timer, self._save_task):
            if task is not None and not task.done():
                task.cancel()
        try:
            self.service.shutdown()
        except Exception:
            pass

    # ======================================================================
    # Theme / language
    # ======================================================================
    def _t(self, key: str, **kwargs) -> str:
        return tr(self.lang, key, **kwargs)

    def toggle_theme(self) -> None:
        self.set_theme("light" if self.theme_name == "dark" else "dark")

    def set_theme(self, theme: str) -> None:
        theme = normalize_theme(theme)
        if theme == self.theme_name:
            return
        self.theme_name = theme
        self.config.theme = theme
        self.palette = style.theme_for(theme)
        self._apply_page_theme()
        self._save_config_now()
        self._rebuild_ui()

    def set_language(self, language: str) -> None:
        language = normalize_language(language)
        if language == self.lang:
            return
        self.lang = language
        self.config.language = language
        self._save_config_now()
        self._rebuild_ui()

    # ======================================================================
    # Persistence
    # ======================================================================
    def _save_config_now(self) -> None:
        save_config(self.config)

    def _save_soon(self) -> None:
        if self._save_task is not None and not self._save_task.done():
            self._save_task.cancel()
        try:
            self._save_task = self._spawn(self._save_later())
        except Exception:
            self._save_config_now()

    async def _save_later(self) -> None:
        try:
            await asyncio.sleep(0.4)
        except asyncio.CancelledError:
            return
        if not self._closed:
            self._save_config_now()

    # ======================================================================
    # Async helpers
    # ======================================================================
    def _spawn(self, coro) -> asyncio.Task:
        loop = self._loop or asyncio.get_running_loop()
        return loop.create_task(coro)

    def _run_task(self, coro) -> None:
        try:
            self.page.run_task(lambda: coro)
        except Exception:
            self._spawn(coro)

    def _refresh_view(self) -> None:
        if self._closed:
            return
        try:
            self.page.update()
        except Exception:
            pass

    def _show_toast(self, text: str, kind: str = "info") -> None:
        show_toast(self.page, self.palette, text, kind)

    def _debug(self, message: str) -> None:
        path = os.environ.get("PRINTXEN_DEBUG_LOG")
        if not path:
            return
        try:
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(message + "\n")
        except Exception:
            pass

    # ======================================================================
    # Service events (worker loop -> Flet loop)
    # ======================================================================
    def _subscribe_service(self) -> None:
        events = (
            "scan_started", "scan_finished", "scan_failed",
            "connecting", "connected", "connect_failed",
            "disconnecting", "disconnected", "disconnect_failed",
            "print_started", "print_finished", "print_failed",
            "motion_started", "motion_finished", "motion_failed",
            "status",
        )
        for event in events:
            self.service.on(event, lambda *args, _e=event: self._service_event_threadsafe(_e, *args))

    def _service_event_threadsafe(self, event: str, *args) -> None:
        loop = self._loop
        if loop is None or loop.is_closed() or self._closed:
            return
        try:
            loop.call_soon_threadsafe(self._handle_service_event, event, *args)
        except RuntimeError:
            pass

    def _handle_service_event(self, event: str, *args) -> None:
        if self._closed:
            return
        handler = getattr(self, f"_svc_{event}", None)
        if handler is not None:
            handler(*args)

    # ---- scan --------------------------------------------------------------
    def _svc_scan_started(self) -> None:
        self._scan_busy = True
        self._scan_error = None
        self._update_scan_status_text()
        self._update_devices_controls()
        self._refresh_view()

    def _svc_scan_finished(self, outcome: ScanOutcome) -> None:
        self._scan_busy = False
        self._outcome = outcome
        valid_keys = [("device", i) for i in range(len(outcome.devices))] + [
            ("manual", i) for i in range(len(outcome.manual_targets))
        ]
        if self._selected not in valid_keys:
            if outcome.devices:
                self._selected = ("device", 0)
            elif outcome.manual_targets:
                self._selected = ("manual", 0)
            else:
                self._selected = None
        self._rebuild_device_rows()
        self._update_scan_status_text()
        self._update_devices_controls()
        self._refresh_view()

    _ERROR_TRANSLATION_KEYS = (
        ("bluetooth_disabled", "devices.bluetooth.off"),
        ("location_disabled", "devices.location.off"),
        ("bluetooth_unauthorized", "devices.permission.denied"),
        ("permission_denied", "devices.permission.denied"),
        ("bluetooth_unsupported", "devices.bluetooth.unavailable"),
        ("not_connected", "devices.error.not_connected"),
        ("characteristic_not_found", "devices.error.characteristic"),
        ("connect_timeout", "devices.error.connect_timeout"),
    )

    def _friendly_error(self, detail: str) -> str:
        """Map technical service errors to localized explanations."""
        lowered = detail.lower()
        if "bridge is not available" in lowered:
            return self._t("devices.scan.android_unavailable")
        for code, key in self._ERROR_TRANSLATION_KEYS:
            if code in lowered:
                return self._t(key)
        return detail

    def _svc_scan_failed(self, detail: str) -> None:
        detail = self._friendly_error(detail)
        self._scan_busy = False
        self._scan_error = detail
        self._update_scan_status_text()
        self._update_devices_controls()
        self._refresh_view()
        self._show_toast(self._t("devices.scan.failed", detail=detail), "error")

    # ---- connection --------------------------------------------------------
    def _svc_connecting(self, name: str) -> None:
        self._connecting_name = name or "printer"
        self._update_pill_and_connected_text()
        self._update_header_status()
        self._update_devices_controls()
        self._refresh_view()

    def _svc_connected(self, device: PrinterDevice) -> None:
        self._connecting_name = None
        self._connected_device = device
        self._runtime_caps = self.service.capabilities()
        self._status = self.service.last_status
        self._print_error_message = None
        self._update_printer_card()
        self._refresh_device_context(render=False)
        self._update_pill_and_connected_text()
        self._update_header_status()
        self._update_print_state()
        self._update_devices_controls()
        self._refresh_view()
        self._show_toast(
            self._t("connection.connected_to", name=device.display_name or device.profile_key.upper()),
            "success",
        )
        if self.current_path:
            self._schedule_preview()

    def _svc_connect_failed(self, detail: str) -> None:
        self._connecting_name = None
        self._update_pill_and_connected_text()
        self._update_header_status()
        self._update_devices_controls()
        self._refresh_view()
        text = self._t(
            "devices.connect_failed", detail=self._friendly_error(detail) or self._t("common.unknown_error")
        )
        self._show_toast(text, "error")

    def _svc_disconnecting(self) -> None:
        self._disconnecting = True
        self._update_pill_and_connected_text()
        self._update_header_status()
        self._update_connected_card()
        self._update_devices_controls()
        self._refresh_view()

    def _svc_disconnected(self) -> None:
        self._disconnecting = False
        self._connecting_name = None
        self._connected_device = None
        self._runtime_caps = None
        self._status = None
        self._motion_busy = False
        self._update_printer_card()
        self._refresh_device_context(render=False)
        self._update_pill_and_connected_text()
        self._update_header_status()
        self._update_print_state()
        self._update_devices_controls()
        self._refresh_view()
        if self.current_path:
            self._schedule_preview()

    def _svc_disconnect_failed(self, detail: str) -> None:
        self._disconnecting = False
        self._update_pill_and_connected_text()
        self._update_header_status()
        self._update_connected_card()
        self._update_devices_controls()
        self._refresh_view()
        self._show_toast(self._t("devices.disconnect_failed", detail=detail), "error")

    # ---- printing ----------------------------------------------------------
    def _svc_print_started(self) -> None:
        self._printing = True
        self._print_error_message = None
        self._update_print_state()
        self._update_header_status()
        self._refresh_view()

    def _svc_print_finished(self) -> None:
        self._printing = False
        self._update_print_state()
        self._update_header_status()
        self._refresh_view()
        self._show_toast(self._t("print.status.sent"), "success")

    def _svc_print_failed(self, detail: str, issue: PrinterIssue | None) -> None:
        self._printing = False
        if issue is not None:
            message = issue.text(self.lang)
        else:
            message = self._t("print.failed", detail=detail or self._t("common.unknown_error"))
        self._print_error_message = message
        self._update_print_state()
        self._update_header_status()
        self._refresh_view()
        self._show_toast(message, "error")

    def _svc_status(self, status: V5XStatus) -> None:
        self._status = status
        self._debug(
            f"V5X status: task={status.task_state} battery={status.battery_percent} "
            f"temp={status.temperature_c} error={status.error_group}/{status.error_code}"
        )
        self._update_pill_and_connected_text()
        self._update_connected_card()
        self._refresh_view()

    # ---- paper motion ------------------------------------------------------
    def _svc_motion_started(self, _action: str) -> None:
        self._motion_busy = True
        self._update_pill_and_connected_text()
        self._update_print_state()
        self._update_header_status()
        self._update_connected_card()
        self._refresh_view()

    def _svc_motion_finished(self, action: str) -> None:
        self._motion_busy = False
        self._update_print_state()
        self._update_pill_and_connected_text()
        self._update_header_status()
        self._update_connected_card()
        self._refresh_view()
        self._show_toast(self._t(f"print.paper_done.{action}"), "success")

    def _svc_motion_failed(self, _action: str, detail: str) -> None:
        self._motion_busy = False
        self._update_print_state()
        self._update_pill_and_connected_text()
        self._update_header_status()
        self._update_connected_card()
        self._refresh_view()
        self._show_toast(
            self._t("print.paper_failed", detail=detail or self._t("common.unknown_error")), "error"
        )

    # ======================================================================
    # Responsive layout
    # ======================================================================
    def _on_resized(self, event) -> None:
        width = float(getattr(event, "width", 0) or 0)
        height = float(getattr(event, "height", 0) or 0)
        self._apply_viewport(width, height)

    def _on_root_size_change(self, event) -> None:
        """Reliable resize signal: the root container fills the whole page."""
        width = float(getattr(event, "width", 0) or 0)
        height = float(getattr(event, "height", 0) or 0)
        self._apply_viewport(width, height)

    def _apply_viewport(self, width: float, height: float) -> None:
        if width <= 0 or self._closed:
            return
        self._viewport = (width, height or self._viewport[1])
        mobile = width < MOBILE_BREAKPOINT
        no_sidebar = (not mobile) and width < SIDEBAR_BREAKPOINT
        self._debug(
            f"viewport {width}x{height} mobile={mobile} no_sidebar={no_sidebar} "
            f"current={self.is_mobile}/{self._no_sidebar}"
        )
        if mobile != self.is_mobile or no_sidebar != self._no_sidebar:
            self.is_mobile = mobile
            self._no_sidebar = no_sidebar
            self._rebuild_ui()
            return
        if self.is_mobile and self._preview_panel is not None:
            self._preview_panel.set_mobile_height(self._mobile_preview_height())
            self._refresh_view()

    def _mobile_preview_height(self) -> float:
        height = self._viewport[1] or float(self.page.height or 760)
        return max(300.0, min(440.0, height * 0.44))

    def _rebuild_ui(self) -> None:
        if self._closed:
            return
        self._build_ui()

    def _sync_tab_labels(self) -> None:
        tabs = self.c.get("tabs")
        if isinstance(tabs, Segmented):
            tabs.set_label(0, self._t("tab.print"))
            tabs.set_label(1, self._t("tab.adjust"))
            tabs.set_label(2, self._t("tab.printer"))
            tabs.set_label(3, self._t("tab.about"))

    def _build_ui(self) -> None:
        if self._adjust_sheet_open:
            try:
                self.page.pop_dialog()
            except Exception:
                pass
            self._adjust_sheet_open = False
            self._adjust_sheet = None
        self._debug(f"build ui mobile={self.is_mobile} viewport={self._viewport} tab={self._desktop_tab}/{self._mobile_tab}")
        self.c = {}
        self._preview_panel = None
        self._dropzone = None
        self._mobile_bodies = {}
        self._mobile_body_host = None
        if self.is_mobile:
            content = self._build_mobile()
        else:
            content = self._build_desktop()
        root = ft.Container(
            content=content,
            expand=True,
            bgcolor=self.palette.bg,
            on_size_change=self._on_root_size_change,
            size_change_interval=120,
        )
        self.c["root"] = root
        self.page.controls = [root]
        self._sync_all()
        self._refresh_view()

    # ---- desktop -----------------------------------------------------------
    def _build_desktop(self) -> ft.Control:
        p = self.palette
        sidebar = None if self._no_sidebar else panels.build_sidebar(self)

        panel = PreviewPanel(
            self.page, p, self.lang, compact=False,
            on_choose=self._on_choose_file, on_tab=self._on_preview_tab_changed,
            on_page_delta=self._change_preview_page, on_replace=self._on_choose_file,
            on_remove=self._clear_file,
        )
        self._preview_panel = panel
        self.c["preview"] = panel
        preview_col = ft.Container(
            content=self._wrap_dropzone(panel.control, expand=True), expand=True,
            padding=ft.Padding.only(left=20, top=20, right=16, bottom=20),
        )

        tabs = Segmented(
            p,
            [self._t("tab.print"), self._t("tab.adjust"), self._t("tab.printer"), self._t("tab.about")],
            on_change=self._on_desktop_tab, current=self._desktop_tab, expand=True, font_size=11, padding_h=8,
        )
        self.c["tabs"] = tabs
        title, subtitle = self._tab_texts(self._desktop_tab)
        header_status = StatusPill(p)
        self.c["header_status"] = header_status
        self.c["header_title"] = ft.Text(title, size=24, weight=W700, color=p.page_title)
        self.c["header_subtitle"] = ft.Text(subtitle, size=12, color=p.muted)
        theme_btn = ActionButton(
            p, "", icon=ft.Icons.LIGHT_MODE_OUTLINED if self.theme_name == "dark" else ft.Icons.DARK_MODE_OUTLINED,
            kind="secondary", on_click=self.toggle_theme, height=36, width=40, padding_h=0, font_size=1,
        )
        header = ft.Row(
            controls=[
                ft.Column(
                    controls=[self.c["header_title"], self.c["header_subtitle"]],
                    spacing=2,
                    tight=True,
                    expand=True,
                ),
                theme_btn.control,
                header_status.control,
            ],
            spacing=10,
            vertical_alignment=ft.CrossAxisAlignment.START,
        )
        tab_content = ft.Container(expand=True)
        self.c["tab_content"] = tab_content
        right = ft.Container(
            width=428 if not self._no_sidebar else 404,
            padding=ft.Padding.only(left=0, top=20, right=20, bottom=20),
            content=ft.Column(
                controls=[header, tabs.control, tab_content, panels.build_action_card(self)],
                spacing=12,
                expand=True,
            ),
        )
        tab_content.content = self._desktop_tab_body(self._desktop_tab)

        if sidebar is not None:
            return ft.Container(
                content=ft.Row(
                    controls=[sidebar, preview_col, right],
                    spacing=0,
                    expand=True,
                    vertical_alignment=ft.CrossAxisAlignment.STRETCH,
                ),
                bgcolor=p.bg,
                expand=True,
            )

        # Medium desktop: brand + theme/language controls in a slim top bar.
        logo = ft.Image(src="icon_rounded.png", width=34, height=34, fit=ft.BoxFit.COVER, border_radius=9)
        lang_seg = Segmented(
            p, [self._t("lang.ru"), self._t("lang.en")],
            on_change=lambda i: self.set_language("en" if i == 1 else "ru"),
            current=1 if self.lang == "en" else 0, font_size=11,
        )
        top_bar = ft.Row(
            controls=[
                logo,
                ft.Text("PrintXen", size=19, weight=W700, color=p.brand_name),
                ft.Text(self._t("app.tagline"), size=9, weight=W700, color=p.brand_tag),
                ft.Container(expand=True),
                lang_seg.control,
                theme_btn.control,
            ],
            spacing=10,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        return ft.Container(
            content=ft.Column(
                controls=[
                    top_bar,
                    ft.Row(
                        controls=[preview_col, right],
                        spacing=0,
                        expand=True,
                        vertical_alignment=ft.CrossAxisAlignment.STRETCH,
                    ),
                ],
                spacing=4,
                expand=True,
            ),
            bgcolor=p.bg,
            expand=True,
            padding=ft.Padding.only(left=16, top=10, right=0, bottom=0),
        )

    def _tab_texts(self, index: int) -> tuple[str, str]:
        title_key, subtitle_key = _TAB_CONTENT_KEYS[index]
        return self._t(title_key), self._t(subtitle_key)

    def _desktop_tab_body(self, index: int) -> ft.Control:
        if index == 1:
            content: ft.Control = panels.build_adjust_panel(self)
            self._sync_adjust_controls()
        elif index == 2:
            content = panels.build_devices_panel(self)
            self._sync_devices_controls()
        elif index == 3:
            content = panels.build_about_panel(self)
        else:
            content = panels.build_print_settings_panel(self)
            self._sync_print_settings_controls()
            self._update_printer_card()
            self._update_pill_and_connected_text()
            self._update_print_state()
        return ft.Column(
            controls=[ft.Container(content=content, padding=ft.Padding.only(right=6, bottom=4))],
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        )

    def _on_desktop_tab(self, index: int) -> None:
        if not (0 <= index <= 3):
            return
        self._desktop_tab = index
        tabs = self.c.get("tabs")
        if isinstance(tabs, Segmented):
            tabs.set_current(index)
        tab_content = self.c.get("tab_content")
        if isinstance(tab_content, ft.Container):
            tab_content.content = self._desktop_tab_body(index)
        title, subtitle = self._tab_texts(index)
        self._update_header_texts(title, subtitle)
        self._update_header_status()
        self._refresh_view()

    def _update_header_texts(self, title: str, subtitle: str) -> None:
        title_control = self.c.get("header_title")
        if isinstance(title_control, ft.Text):
            title_control.value = title
        subtitle_control = self.c.get("header_subtitle")
        if isinstance(subtitle_control, ft.Text):
            subtitle_control.value = subtitle

    # ---- mobile ------------------------------------------------------------
    def _build_mobile(self) -> ft.Control:
        p = self.palette
        if self._mobile_tab not in (0, 2, 3):
            self._mobile_tab = 0

        panel = PreviewPanel(
            self.page, p, self.lang, compact=True,
            on_choose=self._on_choose_file, on_tab=self._on_preview_tab_changed,
            on_page_delta=self._change_preview_page, on_replace=self._on_choose_file,
            on_remove=self._clear_file,
        )
        panel.set_mobile_height(self._mobile_preview_height())
        self._preview_panel = panel
        self.c["preview"] = panel

        print_body = ft.Column(
            controls=[
                ft.Container(content=self._wrap_dropzone(panel.control, expand=False),
                             padding=ft.Padding.only(bottom=2)),
                panels.build_print_settings_panel(self),
            ],
            spacing=12,
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        )
        printer_body = ft.Column(
            controls=[panels.build_devices_panel(self)],
            spacing=12,
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        )
        about_body = ft.Column(
            controls=[panels.build_about_panel(self, compact=True)],
            spacing=12,
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        )
        self._mobile_bodies = {0: print_body, 2: printer_body, 3: about_body}
        self._mobile_body_host = ft.Container(content=self._mobile_bodies[self._mobile_tab], expand=True)
        self._sync_print_settings_controls()
        self._update_printer_card()
        self._update_pill_and_connected_text()
        self._update_print_state()
        self._sync_devices_controls()

        top_status = StatusPill(p)
        self.c["top_status"] = top_status
        theme_btn = ActionButton(
            p, "", icon=ft.Icons.LIGHT_MODE_OUTLINED if self.theme_name == "dark" else ft.Icons.DARK_MODE_OUTLINED,
            kind="secondary", on_click=self.toggle_theme, height=36, width=38, padding_h=0, font_size=1,
        )
        top = ft.Row(
            controls=[
                ft.Image(src="icon_rounded.png", width=32, height=32, fit=ft.BoxFit.COVER, border_radius=9),
                ft.Text("PrintXen", size=19, weight=W700, color=p.brand_name),
                ft.Container(expand=True),
                top_status.control,
                theme_btn.control,
            ],
            spacing=8,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

        action_card = panels.build_action_card(self, compact=True)
        self.c["mobile_action"] = action_card
        action_host = ft.Container(
            content=action_card,
            padding=ft.Padding.only(left=12, right=12, bottom=8, top=4),
            visible=self._mobile_tab == 0,
        )
        self.c["mobile_action_host"] = action_host

        nav = ft.NavigationBar(
            selected_index=self._mobile_tab,
            on_change=self._on_mobile_nav,
            bgcolor=p.nav_bar_bg,
            indicator_color=p.segment_checked_bg,
            elevation=0,
            height=68,
            label_behavior=ft.NavigationBarLabelBehavior.ALWAYS_SHOW,
            border=ft.Border.only(top=ft.BorderSide(1, p.border_soft)),
            destinations=[
                ft.NavigationBarDestination(
                    icon=ft.Icons.PRINT_OUTLINED, selected_icon=ft.Icons.PRINT, label=self._t("tab.print")
                ),
                ft.NavigationBarDestination(
                    icon=ft.Icons.TUNE, selected_icon=ft.Icons.TUNE, label=self._t("tab.adjust")
                ),
                ft.NavigationBarDestination(
                    icon=ft.Icons.BLUETOOTH, selected_icon=ft.Icons.BLUETOOTH, label=self._t("tab.printer")
                ),
                ft.NavigationBarDestination(
                    icon=ft.Icons.INFO_OUTLINE, selected_icon=ft.Icons.INFO, label=self._t("tab.about")
                ),
            ],
        )
        self.c["mobile_nav"] = nav
        body = ft.Container(
            content=ft.Column(
                controls=[top, self._mobile_body_host, action_host, nav],
                spacing=6,
                expand=True,
            ),
            bgcolor=p.bg,
            expand=True,
            padding=ft.Padding.only(left=12, right=12, top=4),
        )
        try:
            return ft.SafeArea(content=body, expand=True)
        except Exception:
            return body

    def _on_mobile_nav(self, event) -> None:
        nav = self.c.get("mobile_nav")
        try:
            index = int(event.control.selected_index)
        except Exception:
            index = 0
        if index == 1:
            if isinstance(nav, ft.NavigationBar):
                nav.selected_index = self._mobile_tab
            self._open_adjust_sheet()
            self._refresh_view()
            return
        if index not in self._mobile_bodies:
            index = 0
        self._mobile_tab = index
        host = self._mobile_body_host
        if host is not None:
            host.content = self._mobile_bodies[index]
        action_host = self.c.get("mobile_action_host")
        if isinstance(action_host, ft.Container):
            action_host.visible = index == 0
        if isinstance(nav, ft.NavigationBar):
            nav.selected_index = index
        self._refresh_view()

    def _open_adjust_sheet(self) -> None:
        if self._adjust_sheet_open or self._closed:
            return
        p = self.palette
        content = panels.build_adjust_panel(self, in_sheet=True)
        self._sync_adjust_controls()
        height = max(340.0, min(620.0, (self._viewport[1] or 760.0) * 0.74))
        sheet = ft.BottomSheet(
            content=ft.Container(
                content=ft.Column(controls=[content], scroll=ft.ScrollMode.AUTO, expand=True),
                height=height,
                padding=ft.Padding.only(left=16, right=16, top=6, bottom=10),
            ),
            bgcolor=p.sheet_bg,
            show_drag_handle=True,
            draggable=True,
            dismissible=True,
            use_safe_area=True,
            on_dismiss=self._on_adjust_sheet_dismissed,
        )
        self._adjust_sheet = sheet
        self._adjust_sheet_open = True
        try:
            self.page.show_dialog(sheet)
        except Exception:
            self._adjust_sheet_open = False
            self._adjust_sheet = None

    def _close_adjust_sheet(self) -> None:
        if not self._adjust_sheet_open:
            return
        try:
            self.page.pop_dialog()
        except Exception:
            pass
        self._on_adjust_sheet_dismissed(None)

    def _on_adjust_sheet_dismissed(self, _event=None) -> None:
        if not self._adjust_sheet_open and self._adjust_sheet is None:
            return
        self._adjust_sheet_open = False
        self._adjust_sheet = None
        for key in ("adjust_box", "adjust_note", "adjust_reset_btn", "brightness", "contrast", "gamma",
                    "black_point", "white_point", "sharpness", "invert", "autocontrast"):
            self.c.pop(key, None)
        self._refresh_view()

    def _open_printer_tab(self) -> None:
        if self.is_mobile:
            nav = self.c.get("mobile_nav")
            self._mobile_tab = 2
            host = self._mobile_body_host
            if host is not None:
                host.content = self._mobile_bodies.get(2)
            action_host = self.c.get("mobile_action_host")
            if isinstance(action_host, ft.Container):
                action_host.visible = False
            if isinstance(nav, ft.NavigationBar):
                nav.selected_index = 2
            self._refresh_view()
            return
        self._on_desktop_tab(2)

    # ======================================================================
    # Global sync after (re)build
    # ======================================================================
    def _sync_all(self) -> None:
        self._sync_preview_panel()
        self._sync_print_settings_controls()
        self._sync_adjust_controls()
        self._sync_devices_controls()
        self._update_printer_card()
        self._update_pill_and_connected_text()
        self._update_header_status()
        self._update_print_state()
        self._update_permission_banner()

    def _sync_preview_panel(self) -> None:
        panel = self._preview_panel
        if panel is None:
            return
        has_file = self.current_path is not None
        if not has_file:
            panel.set_file("", "")
            panel.set_pages(False, "", False, False)
            panel.set_info("", False)
            panel.set_note_visible(False)
            panel.show_empty()
            return
        path = Path(self.current_path or "")
        panel.set_mode(self._preview_mode)
        panel.set_file(path.name, self._file_meta(path))
        self._update_preview_info()
        self._update_page_controls()
        panel.set_note_visible(self._preview_ok)
        if self._preview_ok and self._preview_result is not None:
            result = self._preview_result
            sw, sh = self._source_size
            panel.set_result(
                result.thermal_png, result.thermal_width, result.thermal_height,
                result.source_png, sw, sh,
            )
        elif self._preview_dirty or self._preview_loading:
            panel.show_loading(self._t("preview.loading"))
        else:
            panel.show_empty()

    # ======================================================================
    # Preview pipeline
    # ======================================================================
    def _effective_device(self) -> PrinterDevice | None:
        if self._connected_device is not None:
            return self._connected_device
        try:
            return self.catalog.device_from_model(self.config.model_key)
        except Exception:
            try:
                return self.catalog.device_from_model(self.catalog.models[0].model_key)
            except Exception:
                return None

    def _safe_image_mode(self) -> ImageMode | None:
        try:
            return ImageMode(self.config.image_mode)
        except ValueError:
            return None

    def _current_settings(self):
        mode = self._safe_image_mode() or ImageMode.ATKINSON
        return print_settings_from_config(
            self.config, image_mode=mode, paper_preset_key=self.config.paper_preset_key
        )

    def _build_preview_request(self) -> PreviewRequest | None:
        if not self.current_path:
            return None
        device = self._effective_device()
        if device is None:
            return None
        return PreviewRequest(
            path=self.current_path,
            page_index=self._page_index,
            device=device,
            settings=self._current_settings(),
            adjustments=ImageAdjustments.from_config(self.config),
            runtime_capabilities=self._runtime_caps,
        )

    def _schedule_preview(self) -> None:
        if not self.current_path:
            return
        self._preview_dirty = True
        self._update_print_state()
        if self._preview_timer is not None and not self._preview_timer.done():
            self._preview_timer.cancel()
        try:
            self._preview_timer = self._spawn(self._preview_debounced())
        except Exception:
            pass
        self._refresh_view()

    async def _preview_debounced(self) -> None:
        try:
            await asyncio.sleep(PREVIEW_DEBOUNCE_SECONDS)
        except asyncio.CancelledError:
            return
        await self._start_preview_render()

    def _request_preview_now(self) -> None:
        if self._preview_timer is not None and not self._preview_timer.done():
            self._preview_timer.cancel()
        self._preview_dirty = True
        self._update_print_state()
        self._spawn(self._start_preview_render())
        self._refresh_view()

    async def _start_preview_render(self) -> None:
        if self._closed:
            return
        request = self._build_preview_request()
        if request is None:
            return
        self._preview_generation += 1
        generation = self._preview_generation
        self._preview_loading = True
        if self._preview_result is None and self._preview_panel is not None:
            self._preview_panel.show_loading(self._t("preview.loading"))
            self._refresh_view()
        try:
            loop = asyncio.get_running_loop()
            result = await loop.run_in_executor(None, render_preview, request)
        except Exception as exc:
            if generation == self._preview_generation and not self._closed:
                self._preview_loading = False
                self._on_preview_error(generation, error_text(exc))
            return
        if generation != self._preview_generation or self._closed:
            return
        self._preview_loading = False
        self._on_preview_done(generation, result)

    def _on_preview_done(self, generation: int, result: PreviewResult) -> None:
        if generation != self._preview_generation or self._closed:
            return
        self._preview_dirty = False
        self._preview_ok = True
        self._preview_result = result
        self._page_index = result.page_index
        self._page_count = result.page_count
        try:
            with Image.open(BytesIO(result.source_png)) as src:
                self._source_size = (src.width, src.height)
        except Exception:
            self._source_size = (result.thermal_width, result.thermal_height)
        panel = self._preview_panel
        if panel is not None:
            panel.set_result(
                result.thermal_png, result.thermal_width, result.thermal_height,
                result.source_png, self._source_size[0], self._source_size[1],
            )
            panel.set_mode(self._preview_mode)
            panel.set_note_visible(True)
        self._update_preview_info()
        self._update_page_controls()
        self._update_print_state()
        self._refresh_view()

    def _on_preview_error(self, generation: int, detail: str) -> None:
        if generation != self._preview_generation or self._closed:
            return
        self._preview_dirty = False
        self._preview_ok = False
        self._preview_result = None
        panel = self._preview_panel
        if panel is not None:
            panel.set_info("", False)
            panel.set_note_visible(False)
            panel.show_error(self._t("preview.error.title"), detail)
        self._update_page_controls()
        self._update_print_state()
        self._refresh_view()

    def _update_preview_info(self) -> None:
        panel = self._preview_panel
        result = self._preview_result
        if panel is None:
            return
        if result is None or not self._preview_ok:
            panel.set_info("", False)
            return
        if self._preview_mode == "original":
            width, height = self._source_size
            text = self._t("preview.info.px", w=width, h=height)
        else:
            mode_value = self.config.image_mode
            mode_label = self._t(f"settings.mode.{mode_value}")
            text = self._t(
                "preview.info.detail", w=result.raster_width, h=result.raster_height, mode=mode_label
            )
        panel.set_info(text, True)

    def _on_preview_tab_changed(self, mode: str) -> None:
        self._preview_mode = "original" if mode == "original" else "thermal"
        self._update_preview_info()
        self._refresh_view()

    def _update_page_controls(self) -> None:
        panel = self._preview_panel
        if panel is None:
            return
        multi = self.current_path is not None and self._current_kind == "pdf" and self._page_count > 1
        if multi:
            text = self._t(
                "preview.page", current=self._page_index + 1, total=self._page_count
            )
            panel.set_pages(True, text, self._page_index > 0, self._page_index < self._page_count - 1)
        else:
            panel.set_pages(False, "", False, False)

    def _change_preview_page(self, delta: int) -> None:
        if self._current_kind != "pdf" or self._page_count <= 1 or self._printing:
            return
        target = max(0, min(self._page_count - 1, self._page_index + delta))
        if target == self._page_index:
            return
        self._page_index = target
        self._update_page_controls()
        self._request_preview_now()

    # ======================================================================
    # Device context / options
    # ======================================================================
    def _refresh_device_context(self, *, render: bool) -> None:
        device = self._effective_device()
        if device is None:
            self._options = None
            self._available_modes = []
            return
        self._runtime_caps = self.service.capabilities() if self._connected_device is not None else None
        settings = print_settings_from_config(
            self.config, image_mode=self._safe_image_mode(), paper_preset_key=self.config.paper_preset_key
        )
        try:
            options = describe_print_options(device, settings, runtime_capabilities=self._runtime_caps)
        except Exception:
            fallback = replace(settings, paper_preset_key=None, image_mode=None)
            try:
                options = describe_print_options(device, fallback, runtime_capabilities=self._runtime_caps)
            except Exception:
                self._options = None
                return
        self._options = options
        self._available_modes = list(options.image_modes)
        self._apply_options_to_controls(device)
        if render and self.current_path:
            self._schedule_preview()

    def _apply_options_to_controls(self, _device: PrinterDevice | None = None) -> None:
        options = self._options
        if options is None:
            return
        paper_dd = self.c.get("paper_dd")
        if isinstance(paper_dd, ft.Dropdown):
            labels = [preset.label for preset in options.paper_presets]
            duplicates = {label for label in labels if labels.count(label) > 1}
            rows: list[ft.DropdownOption] = []
            selected_key = None
            for preset in options.paper_presets:
                text = f"{preset.label} ({preset.key})" if preset.label in duplicates else preset.label
                rows.append(ft.DropdownOption(key=preset.key, text=text))
                if preset.key == options.paper_preset_key:
                    selected_key = preset.key
            if selected_key is None and rows:
                selected_key = rows[0].key
            paper_dd.options = rows
            paper_dd.value = selected_key
            paper_dd.disabled = len(rows) <= 1
            if selected_key is not None:
                self.config.paper_preset_key = selected_key

        mode_dd = self.c.get("mode_dd")
        if isinstance(mode_dd, ft.Dropdown):
            mode_rows = [
                ft.DropdownOption(key=mode.value, text=self._t(f"settings.mode.{mode.value}"))
                for mode in options.image_modes
            ]
            selected_mode = options.image_mode.value
            if not any(row.key == selected_mode for row in mode_rows) and mode_rows:
                selected_mode = mode_rows[0].key
            mode_dd.options = mode_rows
            mode_dd.value = selected_mode
            mode_dd.disabled = len(mode_rows) <= 1
            self.config.image_mode = selected_mode
        self._update_mode_hint()
        self._update_density_state()

    def _update_mode_hint(self) -> None:
        value = self.config.image_mode
        key = f"settings.mode.{value}.hint"
        text = self._t(key)
        if text == key:
            text = self._t("settings.mode.hint")
        mode_hint = self.c.get("mode_hint")
        if isinstance(mode_hint, ft.Text):
            mode_hint.value = text

    def _update_density_state(self) -> None:
        density = self.c.get("density")
        if density is None:
            return
        supported = bool(self._options and self._options.blackening_levels)
        density.set_enabled(supported)
        hint_key = "settings.density.hint" if supported else "settings.density.unavailable"
        density.set_texts(self._t("settings.density"), self._fmt_density, self._t(hint_key))

    def _sync_print_settings_controls(self) -> None:
        c = self.c
        cfg = self.config
        for key, attr in (("density", "blackening"), ("feed", "feed_padding"), ("pdf_gap", "pdf_gap_mm"),
                          ("text_columns", "text_columns")):
            row = c.get(key)
            if row is not None:
                row.set_value(getattr(cfg, attr))
        for key, attr in (("rotate", "rotate_90"), ("trim_side", "trim_side_margins"),
                          ("trim_tb", "trim_top_bottom_margins"), ("text_wrap", "text_wrap")):
            toggle = c.get(key)
            if toggle is not None:
                toggle.set_value(getattr(cfg, attr))
        model_dd = c.get("model_dd")
        if isinstance(model_dd, ft.Dropdown):
            model_dd.options = [ft.DropdownOption(key=key, text=label) for label, key in self._model_items]
            keys = [key for _label, key in self._model_items]
            model_dd.value = cfg.model_key if cfg.model_key in keys else (keys[0] if keys else None)
            model_dd.disabled = not bool(keys)
        edit = c.get("pdf_pages_edit")
        if isinstance(edit, ft.TextField):
            edit.value = cfg.pdf_pages
        self._apply_options_to_controls()

    # ======================================================================
    # Formatting helpers
    # ======================================================================
    @staticmethod
    def _fmt_signed(value: int) -> str:
        return f"+{value}" if value > 0 else str(value)

    @staticmethod
    def _fmt_unsigned(value: int) -> str:
        return str(value)

    def _fmt_density(self, value: int) -> str:
        return self._t("settings.density.value", value=value)

    def _fmt_feed(self, value: int) -> str:
        return self._t("settings.feed.value", value=value)

    def _fmt_gap(self, value: int) -> str:
        return self._t("settings.pdf.gap.value", value=value)

    def _fmt_columns(self, value: int) -> str:
        if value <= 0:
            return self._t("settings.text.columns.auto")
        return self._t("settings.text.columns.value", value=value)

    def _format_file_size(self, size: int) -> str:
        if size < 1024 * 1024:
            value = max(1, round(size / 1024))
            return self._t("file.size.kb", value=value)
        value = f"{size / (1024 * 1024):.1f}"
        if self.lang == "ru":
            value = value.replace(".", ",")
        return self._t("file.size.mb", value=value)

    def _file_meta(self, path: Path) -> str:
        try:
            return self._format_file_size(path.stat().st_size)
        except OSError:
            return ""

    # ======================================================================
    # Print settings handlers
    # ======================================================================
    def _on_model_selected(self, _event=None) -> None:
        dd = self.c.get("model_dd")
        if not isinstance(dd, ft.Dropdown) or self._connected_device is not None:
            return
        key = dd.value
        if not key or key == self.config.model_key:
            return
        self._set_model_key(str(key))

    def _set_model_key(self, key: str) -> None:
        if key != self.config.model_key:
            self.config.model_key = key
            self.config.paper_preset_key = None
        self._save_config_now()
        self._refresh_device_context(render=True)
        self._update_print_state()
        self._refresh_view()

    def _on_paper_selected(self, _event=None) -> None:
        dd = self.c.get("paper_dd")
        if not isinstance(dd, ft.Dropdown) or not dd.value:
            return
        self.config.paper_preset_key = str(dd.value)
        self._save_soon()
        self._print_error_message = None
        self._refresh_device_context(render=True)
        self._refresh_view()

    def _on_mode_selected(self, _event=None) -> None:
        dd = self.c.get("mode_dd")
        if not isinstance(dd, ft.Dropdown) or not dd.value:
            return
        value = str(dd.value)
        if value == self.config.image_mode:
            self._update_mode_hint()
            return
        self.config.image_mode = value
        self._save_soon()
        self._print_error_message = None
        self._update_mode_hint()
        if self.current_path:
            self._schedule_preview()
        self._refresh_view()

    def _on_density_changed(self, value: int) -> None:
        self.config.blackening = int(value)
        self._save_soon()

    def _on_feed_changed(self, value: int) -> None:
        self.config.feed_padding = int(value)
        self._save_soon()

    def _on_pdf_pages_changed(self, event) -> None:
        value = getattr(getattr(event, "control", None), "value", None) or ""
        self.config.pdf_pages = value.strip()
        self._save_soon()
        self._print_error_message = None
        if self.current_path:
            self._schedule_preview()

    def _on_print_toggle(self, _value=None) -> None:
        c = self.c
        if "rotate" in c:
            self.config.rotate_90 = c["rotate"].value()
        if "trim_side" in c:
            self.config.trim_side_margins = c["trim_side"].value()
        if "trim_tb" in c:
            self.config.trim_top_bottom_margins = c["trim_tb"].value()
        if "text_wrap" in c:
            self.config.text_wrap = c["text_wrap"].value()
        self._after_print_settings_changed()

    def _on_print_slider_changed(self, _value=None) -> None:
        c = self.c
        if "pdf_gap" in c:
            self.config.pdf_gap_mm = c["pdf_gap"].value()
        if "text_columns" in c:
            self.config.text_columns = c["text_columns"].value()
        self._after_print_settings_changed()

    def _after_print_settings_changed(self) -> None:
        self._save_soon()
        self._print_error_message = None
        if self.current_path:
            self._schedule_preview()

    def _reset_print_settings(self) -> None:
        cfg = self.config
        cfg.paper_preset_key = None
        cfg.image_mode = "atkinson"
        cfg.blackening = 3
        cfg.feed_padding = 12
        cfg.rotate_90 = False
        cfg.trim_side_margins = True
        cfg.trim_top_bottom_margins = True
        cfg.pdf_pages = ""
        cfg.pdf_gap_mm = 5
        cfg.text_columns = 0
        cfg.text_wrap = True
        self._sync_print_settings_controls()
        self._save_soon()
        self._print_error_message = None
        self._refresh_device_context(render=True)
        self._update_print_state()
        self._refresh_view()

    # ======================================================================
    # Adjustment handlers
    # ======================================================================
    def _sync_adjust_controls(self) -> None:
        c = self.c
        cfg = self.config
        for key, attr in (("brightness", "brightness"), ("contrast", "contrast"), ("gamma", "gamma"),
                          ("black_point", "black_point"), ("white_point", "white_point"),
                          ("sharpness", "sharpness")):
            row = c.get(key)
            if row is not None:
                row.set_value(getattr(cfg, attr))
        for key, attr in (("invert", "invert"), ("autocontrast", "autocontrast")):
            toggle = c.get(key)
            if toggle is not None:
                toggle.set_value(getattr(cfg, attr))
        is_image = self.current_path is not None and self._current_kind == "image"
        box = c.get("adjust_box")
        if box is not None:
            box.visible = is_image
        note = c.get("adjust_note")
        if note is not None:
            note.visible = not is_image
        reset_btn = c.get("adjust_reset_btn")
        if reset_btn is not None:
            reset_btn.set_enabled(is_image)

    def _on_adjust_changed(self, _value=None) -> None:
        c = self.c
        cfg = self.config
        for key, attr in (("brightness", "brightness"), ("contrast", "contrast"), ("gamma", "gamma"),
                          ("black_point", "black_point"), ("white_point", "white_point"),
                          ("sharpness", "sharpness")):
            row = c.get(key)
            if row is not None:
                setattr(cfg, attr, row.value())
        for key, attr in (("invert", "invert"), ("autocontrast", "autocontrast")):
            toggle = c.get(key)
            if toggle is not None:
                setattr(cfg, attr, toggle.value())
        self._save_soon()
        self._print_error_message = None
        if self.current_path:
            self._schedule_preview()

    def _reset_adjustments(self) -> None:
        cfg = self.config
        cfg.brightness = 0
        cfg.contrast = 0
        cfg.gamma = 0
        cfg.black_point = 0
        cfg.white_point = 0
        cfg.sharpness = 0
        cfg.invert = False
        cfg.autocontrast = False
        self._sync_adjust_controls()
        self._save_soon()
        self._print_error_message = None
        if self.current_path:
            self._schedule_preview()
        self._refresh_view()

    # ======================================================================
    # Drag-and-drop (flet-dropzone / desktop_drop)
    # ======================================================================
    def _wrap_dropzone(self, content: ft.Control, *, expand: bool) -> ft.Control:
        if Dropzone is None or not self._dropzone_enabled:
            return content
        try:
            zone = Dropzone(
                content=content,
                allowed_file_types=list(FILE_EXTENSIONS),
                on_dropped=self._on_files_dropped,
                on_entered=self._on_drag_enter,
                on_exited=self._on_drag_exit,
                expand=expand,
            )
        except Exception:
            return content
        self._dropzone = zone
        return zone

    def _on_drag_enter(self, _event=None) -> None:
        self._set_drag_active(True)

    def _on_drag_exit(self, _event=None) -> None:
        self._set_drag_active(False)

    def _set_drag_active(self, active: bool) -> None:
        self._drag_active = bool(active)
        if self._preview_panel is not None:
            self._preview_panel.set_drag_active(self._drag_active)
            self._refresh_view()

    def _on_files_dropped(self, event) -> None:
        files = list(getattr(event, "files", None) or [])
        self._set_drag_active(False)
        if not files or self._printing:
            return
        for item in files:
            path = getattr(item, "path", "") or ""
            name = getattr(item, "name", "") or ""
            candidate = path or name
            if not candidate:
                continue
            if file_kind(candidate) is None:
                self._show_toast(self._t("file.unsupported"), "error")
                continue
            if path and Path(path).is_file():
                self.load_file(path)
                return
            self._run_task(self._load_dropped_file(item))
            return
        self._show_toast(self._t("file.unsupported"), "error")

    async def _load_dropped_file(self, item) -> None:
        dropzone = self._dropzone
        if dropzone is None:
            self._show_toast(self._t("file.not_found"), "error")
            return
        try:
            data = await dropzone.read_bytes(item)
        except Exception as exc:
            self._show_toast(self._t("file.not_found") + f": {error_text(exc)}", "error")
            return
        name = getattr(item, "name", "") or "dropped"
        path = self._store_picked_bytes(name, data)
        if path:
            self.load_file(path)

    # ======================================================================
    # File handling
    # ======================================================================
    def _on_choose_file(self) -> None:
        self._run_task(self._choose_file())

    async def _choose_file(self) -> None:
        if self._printing or self._file_picker is None:
            return
        initial_dir = None
        if not self.page.web and self.page.platform not in (ft.PagePlatform.ANDROID, ft.PagePlatform.IOS):
            last = self.config.last_dir
            if last and Path(last).is_dir():
                initial_dir = last
        try:
            files = await self._file_picker.pick_files(
                dialog_title=self._t("file.dialog.title"),
                initial_directory=initial_dir,
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=FILE_EXTENSIONS,
                allow_multiple=False,
                with_data=bool(self.page.web),
            )
        except Exception as exc:
            self._show_toast(self._t("file.not_found") + f": {error_text(exc)}", "error")
            return
        if not files:
            return
        picked = files[0]
        path = picked.path
        if not path and picked.bytes is not None:
            path = self._store_picked_bytes(picked.name, picked.bytes)
        if not path:
            self._show_toast(self._t("file.not_found"), "error")
            return
        self.load_file(path)

    def _store_picked_bytes(self, name: str, data: bytes) -> str | None:
        try:
            folder = Path(tempfile.gettempdir()) / "printxen_picked"
            folder.mkdir(parents=True, exist_ok=True)
            safe_name = Path(name or "file").name
            target = folder / safe_name
            target.write_bytes(data)
            return str(target)
        except Exception:
            return None

    def load_file(self, path: str) -> bool:
        file_path = Path(path)
        kind = file_kind(file_path)
        if kind is None:
            self._show_toast(self._t("file.unsupported"), "error")
            return False
        if not file_path.is_file():
            self._show_toast(self._t("file.not_found"), "error")
            return False
        if kind == "pdf" and not pdf_support_available():
            self._show_toast(self._t("file.pdf_unavailable"), "error")
            return False
        self.current_path = str(file_path)
        self._current_kind = kind
        self._page_index = 0
        self._page_count = 1
        self._preview_result = None
        self._preview_ok = False
        self._preview_dirty = True
        self._print_error_message = None
        self.config.last_dir = str(file_path.parent)
        self._save_soon()
        panel = self._preview_panel
        if panel is not None:
            panel.set_file(file_path.name, self._file_meta(file_path))
            panel.set_info("", False)
            panel.set_note_visible(False)
            panel.show_loading(self._t("preview.loading"))
        self._apply_file_ui()
        self._refresh_device_context(render=False)
        self._update_print_state()
        self._refresh_view()
        self._request_preview_now()
        return True

    def _clear_file(self) -> None:
        if self._printing:
            return
        if self._preview_timer is not None and not self._preview_timer.done():
            self._preview_timer.cancel()
        self._preview_generation += 1
        self._preview_loading = False
        self.current_path = None
        self._current_kind = None
        self._page_index = 0
        self._page_count = 1
        self._preview_result = None
        self._preview_ok = False
        self._preview_dirty = False
        self._print_error_message = None
        panel = self._preview_panel
        if panel is not None:
            panel.set_file("", "")
            panel.set_info("", False)
            panel.set_note_visible(False)
            panel.set_pages(False, "", False, False)
            panel.show_empty()
        self._apply_file_ui()
        self._update_print_state()
        self._refresh_view()

    def _apply_file_ui(self) -> None:
        c = self.c
        has_file = self.current_path is not None
        kind = self._current_kind
        pdf_box = c.get("pdf_box")
        if pdf_box is not None:
            pdf_box.visible = has_file and kind == "pdf"
        text_box = c.get("text_box")
        if text_box is not None:
            text_box.visible = has_file and kind == "text"
        self._sync_adjust_controls()
        self._update_page_controls()

    # ======================================================================
    # Print state / pills
    # ======================================================================
    def _update_printer_card(self) -> None:
        c = self.c
        connected = self._connected_device is not None
        disc = c.get("printer_disc")
        if disc is not None:
            disc.visible = not connected
        conn = c.get("printer_conn")
        if conn is not None:
            conn.visible = connected
        label = c.get("printer_model_label")
        if isinstance(label, ft.Text):
            label.value = self._t("printer.model.connected" if connected else "printer.model.preview")

    def _status_suffix(self) -> str:
        status = self._status
        parts: list[str] = []
        if status is not None:
            if status.battery_percent is not None:
                parts.append(self._t("printer.v5x.battery", percent=status.battery_percent))
            if status.temperature_c is not None:
                parts.append(self._t("printer.v5x.temp", temp=status.temperature_c))
        return "  ·  ".join(parts)

    def _update_pill_and_connected_text(self) -> None:
        c = self.c
        device = self._connected_device
        pill = c.get("printer_pill")
        if isinstance(pill, StatusPill):
            if device is not None:
                if self._printing:
                    pill.set(self._t("print.status.printing"), "busy")
                elif self._motion_busy:
                    pill.set(self._t("print.status.motion"), "busy")
                else:
                    pill.set(self._t("printer.connected"), "connected")
            elif self._connecting_name is not None:
                pill.set(self._t("connection.connecting"), "busy")
            else:
                pill.set(self._t("printer.not_connected"), "offline")
        if device is None:
            return
        name = c.get("connected_name")
        if isinstance(name, ft.Text):
            name.value = device.display_name or device.profile_key.upper()
        meta = c.get("connected_meta")
        if isinstance(meta, ft.Text):
            paper_key = self.config.paper_preset_key
            paper_label = ""
            if self._options is not None:
                for preset in self._options.paper_presets:
                    if preset.key == paper_key:
                        paper_label = preset.label
                        break
            lines = [self._t("printer.profile", profile=device.profile_key.upper())]
            if paper_label:
                lines.append(self._t("printer.paper", paper=paper_label))
            if device.address:
                lines.append(self._t("printer.address", address=device.address))
            suffix = self._status_suffix()
            if suffix:
                lines.append(suffix)
            meta.value = "  ·  ".join(lines)
        supports_feed = self.service.supports_motion("feed")
        supports_retract = self.service.supports_motion("retract")
        busy = self._printing or self._motion_busy or self._disconnecting
        for key, visible in (("feed_btn", supports_feed), ("retract_btn", supports_retract)):
            btn = c.get(key)
            if btn is not None:
                btn.set_visible(visible)
                btn.set_enabled(visible and not busy)
        disconnect_btn = c.get("disconnect_btn")
        if disconnect_btn is not None:
            disconnect_btn.set_enabled(not busy)

    def _update_print_state(self) -> None:
        c = self.c
        print_btn = c.get("print_btn")
        status = c.get("action_status")
        if self._printing:
            if print_btn is not None:
                print_btn.set_text(self._t("print.button.printing"))
                print_btn.set_enabled(False)
            if isinstance(status, ft.Text):
                status.value = self._t("print.status.printing")
            self._update_pill_and_connected_text()
            return
        if print_btn is not None:
            print_btn.set_text(self._t("print.button"))
        can_print = bool(
            self._connected_device is not None
            and self.current_path is not None
            and self._preview_ok
            and not self._preview_dirty
            and not self._preview_loading
            and not self._motion_busy
            and not self._connecting_name
        )
        if print_btn is not None:
            print_btn.set_enabled(can_print)
        if isinstance(status, ft.Text):
            if self._connected_device is None:
                status.value = self._t("print.status.need_printer")
            elif self.current_path is None:
                status.value = self._t("print.status.need_file")
            elif self._preview_dirty or self._preview_loading:
                status.value = self._t("preview.updating")
            elif not self._preview_ok:
                status.value = self._t("preview.failed")
            elif self._print_error_message:
                status.value = self._print_error_message
            else:
                status.value = self._t("print.status.ready")
        self._update_pill_and_connected_text()

    def _update_header_status(self) -> None:
        c = self.c
        if self._connected_device is not None:
            if self._printing:
                text, state = self._t("print.status.printing"), "busy"
            elif self._motion_busy:
                text, state = self._t("print.status.motion"), "busy"
            else:
                text, state = self._t("connection.connected"), "connected"
        elif self._connecting_name is not None:
            text, state = self._t("connection.connecting"), "busy"
        elif self._disconnecting:
            text, state = self._t("connection.disconnecting"), "busy"
        else:
            text, state = self._t("connection.disconnected"), "offline"
        for key in ("header_status", "sidebar_status", "top_status"):
            pill = c.get(key)
            if isinstance(pill, StatusPill):
                pill.set(text, state)
        device_line = c.get("sidebar_device")
        if isinstance(device_line, ft.Text):
            device = self._connected_device
            device_line.value = (device.display_name or device.profile_key.upper()) if device else ""

    # ======================================================================
    # Printing actions
    # ======================================================================
    def _on_print_clicked(self) -> None:
        self._run_task(self._print_now())

    async def _print_now(self) -> None:
        if self._connected_device is None:
            self._show_toast(self._t("print.status.need_printer"), "error")
            return
        if not self.current_path:
            self._show_toast(self._t("print.status.need_file"), "error")
            return
        if not self._preview_ok or self._preview_dirty or self._printing or self._preview_loading:
            return
        self._print_error_message = None
        await self.service.print_file(
            self.current_path, self._current_settings(), ImageAdjustments.from_config(self.config)
        )

    def _on_feed(self) -> None:
        self._run_task(self.service.feed())

    def _on_retract(self) -> None:
        self._run_task(self.service.retract())

    def _on_disconnect(self) -> None:
        self._run_task(self.service.disconnect_printer())

    # ======================================================================
    # Devices panel
    # ======================================================================
    def _build_model_items(self) -> None:
        entries: list[tuple[str, str]] = []
        for model in self.catalog.models:
            names = ", ".join(model.names[:2])
            if names and names.lower() != model.model_key.lower():
                label = f"{names}  ·  {model.model_key}"
            else:
                label = model.model_key
            entries.append((label, model.model_key))
        entries.sort(key=lambda item: (item[1].lower(), item[0].lower()))
        self._model_items = entries

    def _model_search_text(self, key: str) -> str:
        try:
            model = self.catalog.require_model(key)
        except Exception:
            return key.lower()
        names = " ".join(model.names)
        origins = " ".join(self.catalog.origin_names(model.origin_ids))
        return f"{key} {names} {origins}".lower()

    def _sync_devices_controls(self) -> None:
        c = self.c
        search = c.get("model_search")
        if isinstance(search, ft.TextField):
            search.value = self._model_search
        self._refresh_devices_model_dropdown()
        self._rebuild_device_rows()
        self._update_scan_status_text()
        self._update_devices_controls()
        self._update_permission_banner()
        self._refresh_model_current()

    def _refresh_devices_model_dropdown(self) -> None:
        dd = self.c.get("devices_model_dd")
        if not isinstance(dd, ft.Dropdown):
            return
        query = self._model_search.strip().lower()
        matches: list[tuple[str, str]] = []
        for label, key in self._model_items:
            if not query or query in self._model_search_text(key) or query in label.lower():
                matches.append((label, key))
        dd.options = [ft.DropdownOption(key=key, text=label) for label, key in matches]
        keys = [key for _label, key in matches]
        if self.config.model_key in keys:
            dd.value = self.config.model_key
        elif keys:
            dd.value = keys[0]
        else:
            dd.value = None
        dd.disabled = not bool(matches)

    def _refresh_model_current(self) -> None:
        current = self.c.get("model_current")
        if not isinstance(current, ft.Text):
            return
        key = self.config.model_key
        try:
            model = self.catalog.require_model(key)
            names = ", ".join(model.names[:3]) or key
            origins = ", ".join(self.catalog.origin_names(model.origin_ids)) or "—"
            text = self._t("devices.manual.current", model=f"{names} ({key})")
            origin = self._t("devices.manual.origin", origin=origins)
            current.value = f"{text}\n{origin}"
        except Exception:
            current.value = self._t("devices.manual.current", model=key)

    def _on_model_search(self, event) -> None:
        value = getattr(getattr(event, "control", None), "value", None)
        self._model_search = value if value is not None else ""
        self._refresh_devices_model_dropdown()
        self._refresh_view()

    def _on_devices_model_selected(self, _event=None) -> None:
        dd = self.c.get("devices_model_dd")
        if not isinstance(dd, ft.Dropdown) or not dd.value:
            return
        key = str(dd.value)
        if key == self.config.model_key:
            return
        self.config.model_key = key
        self.config.paper_preset_key = None
        self._refresh_model_current()
        self._save_config_now()
        self._refresh_device_context(render=True)
        self._update_print_state()
        self._refresh_view()

    def _on_scan_clicked(self) -> None:
        self._run_task(self._start_scan())

    async def _start_scan(self) -> None:
        if self._scan_busy or self._connected_device is not None or self._connecting_name is not None:
            return
        if self.page.platform == ft.PagePlatform.ANDROID:
            allowed = await self._ensure_android_permissions()
            if not allowed:
                self._show_toast(self._t("devices.permission.denied"), "error")
                self._refresh_view()
                return
            await self._refresh_ble_status()
            problem = self._android_problem_key()
            if problem is not None:
                self._show_toast(self._t(problem), "error")
                self._refresh_view()
                return
        self._scan_error = None
        await self.service.scan()

    def _device_subtitle(self, device: PrinterDevice) -> str:
        parts = [device.model_key or "—", device.profile_key.upper()]
        sources = ", ".join(self.catalog.origin_names(device.origin_ids))
        if sources:
            parts.append(sources)
        if device.address:
            parts.append(device.address)
        return "  ·  ".join(parts)

    def _manual_subtitle(self, target: ResolvedBluetoothTarget) -> str:
        parts = [self._t("devices.scan.unknown")]
        if target.transport_target.display_address:
            parts.append(target.transport_target.display_address)
        return "  ·  ".join(parts)

    def _build_device_row(self, kind: str, index: int, title: str, subtitle: str, transport: str,
                          selected: bool) -> ft.Container:
        p = self.palette
        controls: list[ft.Control] = [
            ft.Column(
                controls=[
                    ft.Text(title, size=13, weight=W600, color=p.file_name),
                    ft.Text(subtitle, size=12, color=p.muted),
                ],
                spacing=3,
                tight=True,
                expand=True,
            )
        ]
        if transport:
            controls.append(chip(p, transport))
        check = ft.Container(
            content=ft.Icon(
                ft.Icons.CHECK_ROUNDED, size=15,
                color=p.check_icon if selected else p.check_unselected_icon,
            ),
            width=22,
            height=22,
            alignment=ft.Alignment.CENTER,
            bgcolor=p.check_bg if selected else None,
            border=ft.Border.all(1, p.check_border if selected else p.check_unselected_border),
            border_radius=11,
        )
        controls.append(check)
        return ft.Container(
            content=ft.Row(
                controls=controls,
                spacing=12,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            bgcolor=p.device_selected_bg if selected else p.device_bg,
            border=ft.Border.all(1, p.accent if selected else p.device_border),
            border_radius=15,
            padding=ft.Padding.symmetric(horizontal=14, vertical=12),
            ink=True,
            on_click=lambda _e, k=kind, i=index: self._select_row(k, i),
        )

    def _rebuild_device_rows(self) -> None:
        rows_col = self.c.get("rows_col")
        if rows_col is None:
            return
        rows: list[ft.Control] = []
        outcome = self._outcome
        if outcome is not None:
            for index, device in enumerate(outcome.devices):
                title = device.display_name or device.model_key or device.address or self._t("devices.scan.unknown")
                transport = (device.transport_badge or "").strip("[] ").upper()
                rows.append(
                    self._build_device_row(
                        "device", index, title, self._device_subtitle(device), transport,
                        self._selected == ("device", index),
                    )
                )
            for index, target in enumerate(outcome.manual_targets):
                title = target.display_name or target.transport_target.display_address or self._t(
                    "devices.scan.unknown"
                )
                transport = (target.transport_target.transport_badge or "").strip("[] ").upper()
                rows.append(
                    self._build_device_row(
                        "manual", index, title, self._manual_subtitle(target), transport,
                        self._selected == ("manual", index),
                    )
                )
        rows_col.controls = rows
        self._update_devices_visibility()

    def _update_devices_visibility(self) -> None:
        c = self.c
        rows_col = c.get("rows_col")
        has_rows = bool(rows_col is not None and rows_col.controls)
        empty_box = c.get("empty_box")
        if empty_box is not None:
            empty_box.visible = (not has_rows) and (not self._scan_busy) and self._scan_error is None
        footer = c.get("scan_footer")
        if footer is not None:
            footer.visible = bool(has_rows or self._connected_device is not None)

    def _select_row(self, kind: str, index: int) -> None:
        if self._connected_device is not None or self._connecting_name is not None or self._scan_busy:
            return
        self._selected = (kind, index)
        self._rebuild_device_rows()
        self._update_devices_controls()
        self._refresh_view()

    def _selected_device_to_connect(self) -> PrinterDevice | None:
        if self._selected is None or self._outcome is None:
            return None
        kind, index = self._selected
        if kind == "device":
            if 0 <= index < len(self._outcome.devices):
                return self._outcome.devices[index]
            return None
        if 0 <= index < len(self._outcome.manual_targets):
            target = self._outcome.manual_targets[index]
            model_key = self.config.model_key
            try:
                return self.catalog.device_from_model(
                    str(model_key),
                    display_name=target.display_name,
                    transport_target=target.transport_target,
                )
            except Exception:
                return None
        return None

    def _connect_selected(self) -> None:
        self._run_task(self._connect_selected_async())

    async def _connect_selected_async(self) -> None:
        device = self._selected_device_to_connect()
        if device is None:
            return
        await self.service.connect_device(device)

    def _update_scan_status_text(self) -> None:
        c = self.c
        status = c.get("scan_status")
        failure = c.get("failure_label")
        if not isinstance(status, ft.Text):
            return
        if self._scan_busy:
            status.value = self._t("devices.scan.scanning")
            if isinstance(failure, ft.Text):
                failure.visible = False
            return
        if self._scan_error is not None:
            status.value = self._t("devices.scan.failed", detail=self._scan_error)
            if isinstance(failure, ft.Text):
                failure.visible = False
            return
        outcome = self._outcome
        if outcome is None:
            status.value = ""
            if isinstance(failure, ft.Text):
                failure.visible = False
            return
        total = len(outcome.devices) + len(outcome.manual_targets)
        status.value = "" if total == 0 else self._t("devices.scan.found", count=total)
        if isinstance(failure, ft.Text):
            if outcome.failures:
                parts = [
                    self._t("devices.scan.failure", transport=transport.upper(), detail=detail)
                    for transport, detail in outcome.failures
                ]
                failure.value = "\n".join(parts)
                failure.visible = True
            else:
                failure.visible = False

    def _selection_text(self) -> str:
        if self._selected is None or self._outcome is None:
            return ""
        kind, index = self._selected
        if kind == "manual":
            return self._t("devices.scan.choose_model")
        if 0 <= index < len(self._outcome.devices):
            dev = self._outcome.devices[index]
            return f"{dev.model_key}  ·  {dev.profile_key.upper()}"
        return ""

    def _update_devices_controls(self) -> None:
        c = self.c
        connected = self._connected_device is not None
        connecting = self._connecting_name is not None
        selection = c.get("selection_label")
        if isinstance(selection, ft.Text):
            selection.value = self._selection_text()
        scan_btn = c.get("scan_btn")
        can_scan = not (self._scan_busy or connected or connecting or self._disconnecting)
        if scan_btn is not None:
            scan_btn.set_enabled(can_scan)
            if self._scan_busy:
                scan_btn.set_text(self._t("devices.scan.scanning"))
                scan_btn.set_icon(ft.Icons.REFRESH_ROUNDED)
            else:
                scan_btn.set_text(self._t("devices.scan.button"))
                scan_btn.set_icon(ft.Icons.BLUETOOTH_SEARCHING)
        selected_device = self._selected_device_to_connect() if not connected and not connecting else None
        can_connect = bool(
            selected_device is not None and not self._scan_busy and not connecting
            and not self._disconnecting and not connected
        )
        connect_btn = c.get("connect_btn")
        if connect_btn is not None:
            connect_btn.set_enabled(can_connect)
            connect_btn.set_text(self._t("devices.connecting") if connecting else self._t("devices.connect"))
        self._update_devices_visibility()
        self._update_connected_card()

    def _update_connected_card(self) -> None:
        c = self.c
        card_box = c.get("connected_card")
        if card_box is None:
            return
        device = self._connected_device
        card_box.visible = device is not None
        if device is None:
            return
        pill = c.get("connected_pill")
        if isinstance(pill, StatusPill):
            if self._motion_busy:
                pill.set(self._t("print.status.motion"), "busy")
            else:
                pill.set(self._t("printer.connected"), "connected")
        name = c.get("dev_connected_name")
        if isinstance(name, ft.Text):
            name.value = device.display_name or device.profile_key.upper()
        info = c.get("connected_info")
        if isinstance(info, ft.Text):
            lines = [
                self._t("devices.connected.profile") + f": {device.profile_key.upper()}",
                self._t("devices.connected.transport")
                + f": {(device.transport_badge or '—').strip('[] ').upper()}",
            ]
            if device.address:
                lines.append(self._t("devices.connected.address") + f": {device.address}")
            suffix = self._status_suffix()
            if suffix:
                lines.append(suffix)
            info.value = "\n".join(lines)
        supports_feed = self.service.supports_motion("feed")
        supports_retract = self.service.supports_motion("retract")
        busy = self._motion_busy or self._disconnecting
        feed_btn = c.get("feed_btn2")
        if feed_btn is not None:
            feed_btn.set_visible(supports_feed)
            feed_btn.set_enabled(not busy and supports_feed)
        retract_btn = c.get("retract_btn2")
        if retract_btn is not None:
            retract_btn.set_visible(supports_retract)
            retract_btn.set_enabled(not busy and supports_retract)
        caption = c.get("motion_caption")
        if caption is not None:
            caption.visible = supports_feed or supports_retract
        disconnect_btn = c.get("disconnect_btn2")
        if disconnect_btn is not None:
            disconnect_btn.set_enabled(not busy)
            disconnect_btn.set_text(
                self._t("devices.disconnecting") if self._disconnecting else self._t("devices.disconnect")
            )

    # ======================================================================
    # Android permissions and radio state
    # ======================================================================
    def _android_problem_key(self) -> str | None:
        if self.page.platform != ft.PagePlatform.ANDROID:
            return None
        if self._permission_state == "denied":
            return "devices.permission.denied"
        status = self._ble_status
        if not status:
            return None
        state = str(status.get("adapter_state") or "").strip().lower()
        if state == "unavailable" or status.get("supported") is False:
            return "devices.bluetooth.unavailable"
        if state == "unauthorized":
            return "devices.permission.denied"
        if state in ("off", "turningoff", "turningon"):
            return "devices.bluetooth.off"
        if status.get("location_enabled") is False:
            return "devices.location.off"
        return None

    def _update_permission_banner(self) -> None:
        c = self.c
        banner = c.get("perm_banner")
        if banner is None:
            return
        problem = self._android_problem_key()
        banner.visible = problem is not None
        title = c.get("perm_title")
        if isinstance(title, ft.Text):
            title_key = {
                "devices.permission.denied": "devices.permission.title",
                "devices.bluetooth.off": "devices.bluetooth.off.title",
                "devices.bluetooth.unavailable": "devices.bluetooth.unavailable.title",
                "devices.location.off": "devices.location.off.title",
            }.get(problem or "", "devices.permission.title")
            title.value = self._t(title_key)
        text = c.get("perm_text")
        if isinstance(text, ft.Text):
            text.value = self._t(problem) if problem else self._t("devices.permission.text")
        allow = c.get("perm_allow")
        if allow is not None:
            denied = problem == "devices.permission.denied"
            allow.set_visible(problem is not None and not denied)
            if hasattr(allow, "set_text"):
                allow.set_text(self._t("devices.permission.retry"))
        settings_btn = c.get("perm_settings")
        if settings_btn is not None:
            settings_btn.set_visible(problem == "devices.permission.denied")

    async def _refresh_ble_status(self) -> dict | None:
        bridge = self._ble_bridge
        if self.page.platform != ft.PagePlatform.ANDROID or bridge is None or not bridge.available:
            self._ble_status = None
            self._update_permission_banner()
            return None
        try:
            status = await bridge.acall("status", timeout=5.0)
        except Exception:
            status = None
        self._ble_status = status if isinstance(status, dict) else None
        self._update_permission_banner()
        return self._ble_status

    async def _ensure_android_permissions(self, *, interactive: bool = True) -> bool:
        if self.page.platform != ft.PagePlatform.ANDROID:
            return True
        handler = self._permission_handler
        if handler is None or Permission is None:
            self._permission_state = "denied"
            self._ble_status = None
            self._update_permission_banner()
            return False
        ok = True
        for permission in (Permission.BLUETOOTH_SCAN, Permission.BLUETOOTH_CONNECT, Permission.LOCATION):
            try:
                status = await handler.get_status(permission)
                if status != PermissionStatus.GRANTED and interactive:
                    status = await handler.request(permission)
                if status not in (PermissionStatus.GRANTED, PermissionStatus.LIMITED):
                    ok = False
            except Exception:
                ok = False
        self._permission_state = "granted" if ok else "denied"
        if ok:
            await self._refresh_ble_status()
        else:
            self._ble_status = None
            self._update_permission_banner()
        self._refresh_view()
        return ok

    def _on_permission_allow(self) -> None:
        self._run_task(self._retry_android_state())

    async def _retry_android_state(self) -> None:
        allowed = await self._ensure_android_permissions()
        if allowed:
            problem = self._android_problem_key()
            if problem is not None:
                self._show_toast(self._t(problem), "error")
        self._refresh_view()

    def _on_permission_settings(self) -> None:
        handler = self._permission_handler
        if handler is None:
            return

        async def _open() -> None:
            try:
                await handler.open_app_settings()
            except Exception:
                pass

        self._run_task(_open())


def main(page: ft.Page) -> None:
    """Flet entry point (also used by ``flet build``)."""
    if page.platform == ft.PagePlatform.ANDROID or is_mobile_platform():
        os.environ.setdefault("PRINTXEN_PLATFORM", "android")
        storage = os.environ.get("FLET_APP_STORAGE_DATA")
        if storage:
            set_config_dir(storage)
    config = load_config()
    try:
        catalog = PrinterCatalog.load()
    except Exception as exc:  # pragma: no cover - catastrophic installation issue
        page.add(ft.Text(f"PrintXen: cannot load printer catalog: {exc}"))
        return
    # Services (FilePicker, PermissionHandler, PrintXenBle) register themselves
    # with the current page when constructed, so they must be created here.
    file_picker: ft.FilePicker | None = None
    try:
        file_picker = ft.FilePicker()
    except Exception:
        file_picker = None
    permission_handler = None
    ble_bridge = None
    if page.platform == ft.PagePlatform.ANDROID:
        if PermissionHandler is not None:
            try:
                permission_handler = PermissionHandler()
            except Exception:
                permission_handler = None
        try:
            from printxen_ble import PrintXenBle

            from .services.mobile_ble import MobileBridge
        except Exception:
            PrintXenBle = None
            MobileBridge = None
        if PrintXenBle is not None and MobileBridge is not None:
            try:
                bridge = MobileBridge()
                control = PrintXenBle(
                    on_notification=bridge.handle_notification,
                    on_disconnected=bridge.handle_disconnected,
                )
                bridge.attach(control)
                ble_bridge = bridge
            except Exception:
                ble_bridge = None
    app = PrintXenApp(
        page,
        config,
        catalog,
        file_picker=file_picker,
        permission_handler=permission_handler,
        ble_bridge=ble_bridge,
    )
    page.run_task(app.start)


def run() -> None:
    """Launch PrintXen as a native Flet desktop/mobile application."""
    ft.run(main)


if __name__ == "__main__":
    run()
