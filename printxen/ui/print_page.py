"""Print Studio page: live preview, photo controls and print settings."""
from __future__ import annotations

import threading
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QObject, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)
from timiniprint.devices import PrinterCatalog, PrinterDevice
from timiniprint.printing.options import PrintOptions, describe_print_options
from timiniprint.printing.settings import ImageMode
from timiniprint.protocol.runtime import RuntimePrintCapabilities

from ..config import AppConfig
from ..i18n import tr
from ..services.preview import (
    ImageAdjustments,
    PreviewRequest,
    PreviewResult,
    file_kind,
    print_settings_from_config,
    render_preview,
)
from ..services.printer import PrinterService
from . import style as ui_style
from .widgets import (
    Card,
    ElidedLabel,
    PreviewSurface,
    SegmentedControl,
    SliderRow,
    StatusPill,
    ToggleSwitch,
    svg_icon,
)


class _PreviewBridge(QObject):
    done = Signal(object)


class PrintPage(QWidget):
    open_devices_requested = Signal()
    model_changed = Signal(str)
    config_changed = Signal()
    notification = Signal(str, str)

    def __init__(
        self,
        service: PrinterService,
        config: AppConfig,
        catalog: PrinterCatalog,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.service = service
        self.config = config
        self.catalog = catalog
        self.lang = config.language

        self.current_path: str | None = None
        self._current_kind: str | None = None
        self._page_index = 0
        self._page_count = 1
        self._preview_mode = "thermal"
        self._preview_result: PreviewResult | None = None
        self._thermal_pixmap: QPixmap | None = None
        self._source_pixmap: QPixmap | None = None
        self._preview_ok = False
        self._preview_dirty = False
        self._preview_generation = 0
        self._preview_loading = False
        self._closing = False

        self._connected_device: PrinterDevice | None = None
        self._runtime_caps: RuntimePrintCapabilities | None = None
        self._connecting_name: str | None = None
        self._printing = False
        self._motion_busy = False

        self._options: PrintOptions | None = None
        self._available_modes: list[ImageMode] = []
        self._paper_key_by_index: list[str] = []
        self._mode_value_by_index: list[str] = []

        self._preview_bridge = _PreviewBridge(self)
        self._preview_bridge.done.connect(self._on_preview_done)
        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(120)
        self._preview_timer.timeout.connect(self._start_preview_render)

        self._build_ui()
        self._connect_service()
        self.retranslate(self.lang)
        self._load_model_combo()
        self._apply_file_ui()
        self._refresh_device_context(render=False)

    # ==================================================================
    # Construction
    # ==================================================================
    def _build_ui(self) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(20)

        # ---------------- Left: live preview card ----------------
        self.preview_card = Card()
        self.preview_card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.preview_card.body.setSpacing(12)

        preview_header = QHBoxLayout()
        preview_header.setContentsMargins(0, 0, 0, 0)
        preview_header.setSpacing(10)
        self.preview_tabs = SegmentedControl()
        self.preview_tabs.set_items(["", ""], 0)
        self.preview_tabs.changed.connect(self._on_preview_tab_changed)
        preview_header.addWidget(self.preview_tabs)
        preview_header.addStretch(1)
        self.badge_label = QLabel("")
        self.badge_label.setObjectName("PreviewBadge")
        preview_header.addWidget(self.badge_label)
        self.info_chip = QLabel("")
        self.info_chip.setObjectName("InfoChip")
        self.info_chip.hide()
        preview_header.addWidget(self.info_chip)
        self.preview_card.body.addLayout(preview_header)

        self.surface = PreviewSurface()
        self.surface.choose_clicked.connect(self.choose_file)
        self.preview_card.body.addWidget(self.surface, 1)

        self.preview_note = QLabel("")
        self.preview_note.setObjectName("Hint")
        self.preview_note.setWordWrap(True)
        self.preview_note.hide()

        self.preview_footer = QWidget()
        footer_layout = QHBoxLayout(self.preview_footer)
        footer_layout.setContentsMargins(2, 0, 2, 0)
        footer_layout.setSpacing(8)
        self.page_prev_button = QPushButton()
        self.page_prev_button.setObjectName("GhostButton")
        self.page_prev_button.setIcon(svg_icon("chevron_left", ui_style.current_palette().ghost_text, 17))
        self.page_prev_button.setFixedSize(30, 30)
        self.page_prev_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.page_prev_button.clicked.connect(lambda: self._change_preview_page(-1))
        footer_layout.addWidget(self.page_prev_button)
        self.page_label = QLabel("")
        self.page_label.setObjectName("Muted")
        footer_layout.addWidget(self.page_label)
        self.page_next_button = QPushButton()
        self.page_next_button.setObjectName("GhostButton")
        self.page_next_button.setIcon(svg_icon("chevron_right", ui_style.current_palette().ghost_text, 17))
        self.page_next_button.setFixedSize(30, 30)
        self.page_next_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.page_next_button.clicked.connect(lambda: self._change_preview_page(1))
        footer_layout.addWidget(self.page_next_button)
        footer_layout.addSpacing(6)
        self.file_name_label = ElidedLabel("")
        self.file_name_label.setObjectName("FileName")
        footer_layout.addWidget(self.file_name_label, 1)
        self.file_meta_label = QLabel("")
        self.file_meta_label.setObjectName("Muted")
        footer_layout.addWidget(self.file_meta_label)
        self.replace_button = QPushButton("")
        self.replace_button.setObjectName("SecondaryButton")
        self.replace_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.replace_button.clicked.connect(self.choose_file)
        footer_layout.addWidget(self.replace_button)
        self.remove_button = QPushButton("")
        self.remove_button.setObjectName("GhostButton")
        self.remove_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.remove_button.clicked.connect(self.clear_file)
        footer_layout.addWidget(self.remove_button)
        self.preview_card.body.addWidget(self.preview_footer)
        self.preview_card.body.addWidget(self.preview_note)
        root.addWidget(self.preview_card, 1)

        # ---------------- Right: settings column ----------------
        right = QWidget()
        right.setFixedWidth(424)
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(12)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        container = QWidget()
        container_layout = QVBoxLayout(container)
        container_layout.setContentsMargins(0, 0, 10, 4)
        container_layout.setSpacing(14)
        scroll.setWidget(container)
        right_layout.addWidget(scroll, 1)

        container_layout.addWidget(self._build_printer_card())
        container_layout.addWidget(self._build_adjust_card())
        container_layout.addWidget(self._build_settings_card())
        container_layout.addStretch(1)

        # Sticky action card (light focal panel, like the reference dashboard)
        self.action_card = QFrame()
        self.action_card.setObjectName("CardLight")
        action_row = QHBoxLayout(self.action_card)
        action_row.setContentsMargins(18, 12, 14, 12)
        action_row.setSpacing(12)
        action_text = QVBoxLayout()
        action_text.setContentsMargins(0, 0, 0, 0)
        action_text.setSpacing(2)
        self.action_caption = QLabel("")
        self.action_caption.setObjectName("ActionSecondary")
        self.action_caption.setWordWrap(True)
        action_text.addWidget(self.action_caption)
        self.status_label = QLabel("")
        self.status_label.setObjectName("ActionStatus")
        self.status_label.setWordWrap(True)
        action_text.addWidget(self.status_label)
        action_row.addLayout(action_text, 1)
        self.print_button = QPushButton("")
        self.print_button.setObjectName("PrimaryButton")
        self.print_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.print_button.setMinimumHeight(46)
        self.print_button.setMinimumWidth(176)
        self.print_button.clicked.connect(self._print_now)
        action_row.addWidget(self.print_button)
        right_layout.addWidget(self.action_card)
        root.addWidget(right)

    def _build_printer_card(self) -> QWidget:
        card = Card()
        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(9)
        self.printer_icon = QLabel()
        self.printer_icon.setPixmap(svg_icon("printer", ui_style.current_palette().icon_color, 18).pixmap(18, 18))
        header.addWidget(self.printer_icon)
        self.printer_title = QLabel("")
        self.printer_title.setObjectName("SectionTitle")
        header.addWidget(self.printer_title)
        header.addStretch(1)
        self.printer_pill = StatusPill()
        header.addWidget(self.printer_pill)
        card.body.addLayout(header)

        # Disconnected: preview model selector
        self.printer_disconnected_box = QWidget()
        disc_layout = QVBoxLayout(self.printer_disconnected_box)
        disc_layout.setContentsMargins(0, 0, 0, 0)
        disc_layout.setSpacing(8)
        self.model_label = QLabel("")
        self.model_label.setObjectName("FieldLabel")
        disc_layout.addWidget(self.model_label)
        self.model_combo = QComboBox()
        self.model_combo.setMaxVisibleItems(18)
        self.model_combo.setCursor(Qt.CursorShape.PointingHandCursor)
        self.model_combo.currentIndexChanged.connect(self._on_model_combo_changed)
        disc_layout.addWidget(self.model_combo)
        hint_row = QHBoxLayout()
        hint_row.setContentsMargins(0, 2, 0, 0)
        hint_row.setSpacing(8)
        self.printer_hint = QLabel("")
        self.printer_hint.setObjectName("Muted")
        self.printer_hint.setWordWrap(True)
        hint_row.addWidget(self.printer_hint, 1)
        self.open_devices_button = QPushButton("")
        self.open_devices_button.setObjectName("GhostButton")
        self.open_devices_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_devices_button.clicked.connect(self.open_devices_requested.emit)
        hint_row.addWidget(self.open_devices_button)
        disc_layout.addLayout(hint_row)
        card.body.addWidget(self.printer_disconnected_box)

        # Connected: device summary and paper controls
        self.printer_connected_box = QWidget()
        conn_layout = QVBoxLayout(self.printer_connected_box)
        conn_layout.setContentsMargins(0, 0, 0, 0)
        conn_layout.setSpacing(7)
        self.connected_name = QLabel("")
        self.connected_name.setObjectName("FileName")
        self.connected_name.setWordWrap(True)
        conn_layout.addWidget(self.connected_name)
        self.connected_meta = QLabel("")
        self.connected_meta.setObjectName("Muted")
        self.connected_meta.setWordWrap(True)
        conn_layout.addWidget(self.connected_meta)
        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 4, 0, 0)
        buttons.setSpacing(8)
        self.feed_button = QPushButton("")
        self.feed_button.setObjectName("SecondaryButton")
        self.feed_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.feed_button.setIcon(svg_icon("arrow_down", ui_style.current_palette().secondary_text, 15))
        self.feed_button.clicked.connect(self.service.feed)
        buttons.addWidget(self.feed_button)
        self.retract_button = QPushButton("")
        self.retract_button.setObjectName("SecondaryButton")
        self.retract_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.retract_button.setIcon(svg_icon("arrow_up", ui_style.current_palette().secondary_text, 15))
        self.retract_button.clicked.connect(self.service.retract)
        buttons.addWidget(self.retract_button)
        buttons.addStretch(1)
        self.disconnect_button = QPushButton("")
        self.disconnect_button.setObjectName("DangerButton")
        self.disconnect_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.disconnect_button.clicked.connect(self.service.disconnect_printer)
        buttons.addWidget(self.disconnect_button)
        conn_layout.addLayout(buttons)
        card.body.addWidget(self.printer_connected_box)
        self.printer_connected_box.hide()
        return card

    def _build_adjust_card(self) -> QWidget:
        card = Card()
        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(9)
        self.adjust_icon = QLabel()
        self.adjust_icon.setPixmap(svg_icon("sun", ui_style.current_palette().icon_color, 18).pixmap(18, 18))
        header.addWidget(self.adjust_icon)
        self.adjust_title = QLabel("")
        self.adjust_title.setObjectName("SectionTitle")
        header.addWidget(self.adjust_title)
        header.addStretch(1)
        self.adjust_reset_button = QPushButton("")
        self.adjust_reset_button.setObjectName("GhostButton")
        self.adjust_reset_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.adjust_reset_button.clicked.connect(self._reset_adjustments)
        header.addWidget(self.adjust_reset_button)
        card.body.addLayout(header)

        self.adjust_controls = QWidget()
        controls_layout = QVBoxLayout(self.adjust_controls)
        controls_layout.setContentsMargins(0, 0, 0, 0)
        controls_layout.setSpacing(12)
        self.brightness_row = SliderRow("", -50, 50, self.config.brightness)
        self.contrast_row = SliderRow("", -50, 50, self.config.contrast)
        self.gamma_row = SliderRow("", -50, 50, self.config.gamma)
        self.black_point_row = SliderRow("", 0, 60, self.config.black_point)
        self.white_point_row = SliderRow("", 0, 60, self.config.white_point)
        self.sharpness_row = SliderRow("", 0, 100, self.config.sharpness)
        controls_layout.addWidget(self.brightness_row)
        controls_layout.addWidget(self.contrast_row)
        controls_layout.addWidget(self.gamma_row)
        controls_layout.addWidget(self.black_point_row)
        controls_layout.addWidget(self.white_point_row)
        controls_layout.addWidget(self.sharpness_row)
        toggles_row = QHBoxLayout()
        toggles_row.setContentsMargins(0, 2, 0, 0)
        toggles_row.setSpacing(14)
        self.invert_label = QLabel("")
        self.invert_label.setObjectName("FieldLabel")
        self.invert_switch = ToggleSwitch()
        self.autocontrast_label = QLabel("")
        self.autocontrast_label.setObjectName("FieldLabel")
        self.autocontrast_switch = ToggleSwitch()
        toggles_row.addWidget(self.invert_switch)
        toggles_row.addWidget(self.invert_label)
        toggles_row.addStretch(1)
        toggles_row.addWidget(self.autocontrast_switch)
        toggles_row.addWidget(self.autocontrast_label)
        controls_layout.addLayout(toggles_row)
        card.body.addWidget(self.adjust_controls)

        self.adjust_note = QLabel("")
        self.adjust_note.setObjectName("Muted")
        card.body.addWidget(self.adjust_note)
        self.adjust_note.hide()

        self.brightness_row.value_changed.connect(self._on_adjust_changed)
        self.contrast_row.value_changed.connect(self._on_adjust_changed)
        self.gamma_row.value_changed.connect(self._on_adjust_changed)
        self.black_point_row.value_changed.connect(self._on_adjust_changed)
        self.white_point_row.value_changed.connect(self._on_adjust_changed)
        self.sharpness_row.value_changed.connect(self._on_adjust_changed)
        self.invert_switch.toggled.connect(self._on_adjust_changed)
        self.autocontrast_switch.toggled.connect(self._on_adjust_changed)
        return card

    def _build_settings_card(self) -> QWidget:
        card = Card()
        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(9)
        self.settings_icon = QLabel()
        self.settings_icon.setPixmap(svg_icon("sliders", ui_style.current_palette().icon_color, 18).pixmap(18, 18))
        header.addWidget(self.settings_icon)
        self.settings_title = QLabel("")
        self.settings_title.setObjectName("SectionTitle")
        header.addWidget(self.settings_title)
        header.addStretch(1)
        self.settings_reset_button = QPushButton("")
        self.settings_reset_button.setObjectName("GhostButton")
        self.settings_reset_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.settings_reset_button.clicked.connect(self._reset_print_settings)
        header.addWidget(self.settings_reset_button)
        card.body.addLayout(header)

        # Paper preset
        self.paper_label = QLabel("")
        self.paper_label.setObjectName("FieldLabel")
        card.body.addWidget(self.paper_label)
        self.paper_combo = QComboBox()
        self.paper_combo.setCursor(Qt.CursorShape.PointingHandCursor)
        self.paper_combo.currentIndexChanged.connect(self._on_paper_changed)
        card.body.addWidget(self.paper_combo)
        self.paper_hint = QLabel("")
        self.paper_hint.setObjectName("Hint")
        self.paper_hint.setWordWrap(True)
        card.body.addWidget(self.paper_hint)

        # Dithering mode
        self.mode_label = QLabel("")
        self.mode_label.setObjectName("FieldLabel")
        card.body.addWidget(self.mode_label)
        self.mode_combo = QComboBox()
        self.mode_combo.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mode_combo.currentIndexChanged.connect(self._on_mode_changed)
        card.body.addWidget(self.mode_combo)
        self.mode_hint = QLabel("")
        self.mode_hint.setObjectName("Hint")
        self.mode_hint.setWordWrap(True)
        card.body.addWidget(self.mode_hint)

        self.density_row = SliderRow("", 1, 5, self.config.blackening)
        card.body.addWidget(self.density_row)
        self.feed_row = SliderRow("", 0, 40, self.config.feed_padding)
        card.body.addWidget(self.feed_row)

        # Rotation toggle
        rotate_row = QHBoxLayout()
        rotate_row.setContentsMargins(0, 0, 0, 0)
        self.rotate_label = QLabel("")
        self.rotate_label.setObjectName("FieldLabel")
        self.rotate_switch = ToggleSwitch()
        rotate_row.addWidget(self.rotate_label)
        rotate_row.addStretch(1)
        rotate_row.addWidget(self.rotate_switch)
        card.body.addLayout(rotate_row)
        self.rotate_hint = QLabel("")
        self.rotate_hint.setObjectName("Hint")
        self.rotate_hint.setWordWrap(True)
        card.body.addWidget(self.rotate_hint)

        trim_row = QHBoxLayout()
        trim_row.setContentsMargins(0, 0, 0, 0)
        self.trim_side_label = QLabel("")
        self.trim_side_label.setObjectName("FieldLabel")
        self.trim_side_switch = ToggleSwitch()
        trim_row.addWidget(self.trim_side_label)
        trim_row.addStretch(1)
        trim_row.addWidget(self.trim_side_switch)
        card.body.addLayout(trim_row)

        trim_tb_row = QHBoxLayout()
        trim_tb_row.setContentsMargins(0, 0, 0, 0)
        self.trim_tb_label = QLabel("")
        self.trim_tb_label.setObjectName("FieldLabel")
        self.trim_tb_switch = ToggleSwitch()
        trim_tb_row.addWidget(self.trim_tb_label)
        trim_tb_row.addStretch(1)
        trim_tb_row.addWidget(self.trim_tb_switch)
        card.body.addLayout(trim_tb_row)
        self.trim_hint = QLabel("")
        self.trim_hint.setObjectName("Hint")
        self.trim_hint.setWordWrap(True)
        card.body.addWidget(self.trim_hint)

        # PDF options
        self.pdf_box = QWidget()
        pdf_layout = QVBoxLayout(self.pdf_box)
        pdf_layout.setContentsMargins(0, 4, 0, 0)
        pdf_layout.setSpacing(10)
        self.pdf_pages_label = QLabel("")
        self.pdf_pages_label.setObjectName("FieldLabel")
        pdf_layout.addWidget(self.pdf_pages_label)
        self.pdf_pages_edit = QLineEdit()
        self.pdf_pages_edit.setAcceptDrops(False)
        self.pdf_pages_edit.setText(self.config.pdf_pages)
        self.pdf_pages_edit.textEdited.connect(self._on_pdf_pages_changed)
        pdf_layout.addWidget(self.pdf_pages_edit)
        self.pdf_pages_hint = QLabel("")
        self.pdf_pages_hint.setObjectName("Hint")
        self.pdf_pages_hint.setWordWrap(True)
        pdf_layout.addWidget(self.pdf_pages_hint)
        self.pdf_gap_row = SliderRow("", 0, 30, self.config.pdf_gap_mm)
        self.pdf_gap_row.value_changed.connect(self._on_print_control_changed)
        pdf_layout.addWidget(self.pdf_gap_row)
        card.body.addWidget(self.pdf_box)
        self.pdf_box.hide()

        # Text options
        self.text_box = QWidget()
        text_layout = QVBoxLayout(self.text_box)
        text_layout.setContentsMargins(0, 4, 0, 0)
        text_layout.setSpacing(10)
        self.text_columns_row = SliderRow("", 0, 80, self.config.text_columns)
        self.text_columns_row.value_changed.connect(self._on_print_control_changed)
        text_layout.addWidget(self.text_columns_row)
        wrap_row = QHBoxLayout()
        wrap_row.setContentsMargins(0, 0, 0, 0)
        self.text_wrap_label = QLabel("")
        self.text_wrap_label.setObjectName("FieldLabel")
        self.text_wrap_switch = ToggleSwitch()
        wrap_row.addWidget(self.text_wrap_label)
        wrap_row.addStretch(1)
        wrap_row.addWidget(self.text_wrap_switch)
        text_layout.addLayout(wrap_row)
        self.text_wrap_hint = QLabel("")
        self.text_wrap_hint.setObjectName("Hint")
        self.text_wrap_hint.setWordWrap(True)
        text_layout.addWidget(self.text_wrap_hint)
        card.body.addWidget(self.text_box)
        self.text_box.hide()

        self.settings_hint = QLabel("")
        self.settings_hint.setObjectName("Hint")
        card.body.addWidget(self.settings_hint)

        self.density_row.value_changed.connect(self._on_density_changed)
        self.feed_row.value_changed.connect(self._on_feed_changed)
        self.rotate_switch.toggled.connect(self._on_print_control_changed)
        self.trim_side_switch.toggled.connect(self._on_print_control_changed)
        self.trim_tb_switch.toggled.connect(self._on_print_control_changed)
        self.text_wrap_switch.toggled.connect(self._on_print_control_changed)
        self._sync_controls_from_config()
        return card

    def _connect_service(self) -> None:
        service = self.service
        service.connecting.connect(self._on_connecting)
        service.connected.connect(self._on_connected)
        service.connect_failed.connect(self._on_connect_failed)
        service.disconnecting.connect(self._on_disconnecting)
        service.disconnected.connect(self._on_disconnected)
        service.disconnect_failed.connect(self._on_disconnect_failed)
        service.print_started.connect(self._on_print_started)
        service.print_finished.connect(self._on_print_finished)
        service.print_failed.connect(self._on_print_failed)
        service.motion_started.connect(self._on_motion_started)
        service.motion_finished.connect(self._on_motion_finished)
        service.motion_failed.connect(self._on_motion_failed)

    # ==================================================================
    # Translation / static UI
    # ==================================================================
    def retranslate(self, language: str) -> None:
        self.lang = language
        t = lambda key, **kw: tr(language, key, **kw)
        self.preview_tabs.set_label(0, t("preview.tab.thermal"))
        self.preview_tabs.set_label(1, t("preview.tab.original"))
        self.action_caption.setText(t("print.action.caption"))
        self.badge_label.setText(t("preview.badge"))
        self.preview_note.setText(t("preview.truth_note"))
        self.replace_button.setText(t("preview.file.replace"))
        self.remove_button.setText(t("preview.file.remove"))
        self.surface.set_empty_texts(
            t("preview.empty.title"),
            t("preview.empty.text"),
            t("preview.empty.button"),
            t("preview.empty.formats"),
        )
        self.surface.set_loading_text(t("preview.loading"))

        self.printer_title.setText(t("printer.section"))
        self.model_label.setText(t("printer.model.preview"))
        self.printer_hint.setText(t("printer.model.hint"))
        self.open_devices_button.setText(t("printer.open_devices"))
        self.feed_button.setText(t("print.feed"))
        self.retract_button.setText(t("print.retract"))
        self.disconnect_button.setText(t("printer.disconnect"))

        self.adjust_title.setText(t("adjust.section"))
        self.adjust_reset_button.setText(t("adjust.reset"))
        self.invert_label.setText(t("adjust.invert"))
        self.invert_label.setToolTip(t("adjust.invert.hint"))
        self.invert_switch.setToolTip(t("adjust.invert.hint"))
        self.autocontrast_label.setText(t("adjust.autocontrast"))
        self.autocontrast_label.setToolTip(t("adjust.autocontrast.hint"))
        self.autocontrast_switch.setToolTip(t("adjust.autocontrast.hint"))
        self.adjust_note.setText(t("adjust.images_only"))
        self.brightness_row.set_texts(
            t("adjust.brightness"), self._fmt_signed, t("adjust.brightness.hint")
        )
        self.contrast_row.set_texts(
            t("adjust.contrast"), self._fmt_signed, t("adjust.contrast.hint")
        )
        self.gamma_row.set_texts(
            t("adjust.gamma"), self._fmt_signed, t("adjust.gamma.hint")
        )
        self.black_point_row.set_texts(
            t("adjust.black_point"), self._fmt_unsigned, t("adjust.black_point.hint")
        )
        self.white_point_row.set_texts(
            t("adjust.white_point"), self._fmt_unsigned, t("adjust.white_point.hint")
        )
        self.sharpness_row.set_texts(
            t("adjust.sharpness"), self._fmt_unsigned, t("adjust.sharpness.hint")
        )

        self.settings_title.setText(t("settings.section"))
        self.settings_reset_button.setText(t("settings.reset"))
        self.paper_label.setText(t("settings.paper"))
        self.paper_label.setToolTip(t("settings.paper.hint"))
        self.paper_combo.setToolTip(t("settings.paper.hint"))
        self.paper_hint.setText(t("settings.paper.hint"))
        self.mode_label.setText(t("settings.mode"))
        self.density_row.set_texts(t("settings.density"), self._fmt_density)
        self.feed_row.set_texts(t("settings.feed"), self._fmt_feed, t("settings.feed.hint"))
        self.rotate_label.setText(t("settings.rotate"))
        self.rotate_label.setToolTip(t("settings.rotate.hint"))
        self.rotate_switch.setToolTip(t("settings.rotate.hint"))
        self.rotate_hint.setText(t("settings.rotate.hint"))
        self.trim_side_label.setText(t("settings.trim.side"))
        self.trim_side_label.setToolTip(t("settings.trim.side.hint"))
        self.trim_side_switch.setToolTip(t("settings.trim.side.hint"))
        self.trim_tb_label.setText(t("settings.trim.top_bottom"))
        self.trim_tb_label.setToolTip(t("settings.trim.top_bottom.hint"))
        self.trim_tb_switch.setToolTip(t("settings.trim.top_bottom.hint"))
        self.trim_hint.setText(t("settings.trim.hint"))
        self.pdf_pages_label.setText(t("settings.pdf.pages"))
        self.pdf_pages_edit.setPlaceholderText(t("settings.pdf.pages.placeholder"))
        self.pdf_pages_edit.setToolTip(t("settings.pdf.pages.hint"))
        self.pdf_pages_hint.setText(t("settings.pdf.pages.hint"))
        self.pdf_gap_row.set_texts(
            t("settings.pdf.gap"), self._fmt_gap, t("settings.pdf.gap.hint")
        )
        self.text_columns_row.set_texts(
            t("settings.text.columns"), self._fmt_columns, t("settings.text.columns.hint")
        )
        self.text_wrap_label.setText(t("settings.text.wrap"))
        self.text_wrap_label.setToolTip(t("settings.text.wrap.hint"))
        self.text_wrap_switch.setToolTip(t("settings.text.wrap.hint"))
        self.text_wrap_hint.setText(t("settings.text.wrap.hint"))
        self.settings_hint.setText(t("settings.hint"))

        self._retranslate_mode_combo()
        self._update_density_state()
        self._refresh_dynamic_texts()

    def on_theme_changed(self) -> None:
        palette = ui_style.current_palette()
        icon_color = palette.icon_color
        self.printer_icon.setPixmap(svg_icon("printer", icon_color, 18).pixmap(18, 18))
        self.adjust_icon.setPixmap(svg_icon("sun", icon_color, 18).pixmap(18, 18))
        self.settings_icon.setPixmap(svg_icon("sliders", icon_color, 18).pixmap(18, 18))
        self.page_prev_button.setIcon(svg_icon("chevron_left", palette.ghost_text, 17))
        self.page_next_button.setIcon(svg_icon("chevron_right", palette.ghost_text, 17))
        self.feed_button.setIcon(svg_icon("arrow_down", palette.secondary_text, 15))
        self.retract_button.setIcon(svg_icon("arrow_up", palette.secondary_text, 15))
        self.print_button.setIcon(svg_icon("print", palette.primary_text, 18))

    def _retranslate_mode_combo(self) -> None:
        if self._mode_value_by_index:
            current_data = self.mode_combo.currentData()
            self.mode_combo.blockSignals(True)
            for index, value in enumerate(self._mode_value_by_index):
                self.mode_combo.setItemText(index, tr(self.lang, f"settings.mode.{value}"))
            found = self.mode_combo.findData(current_data)
            if found >= 0:
                self.mode_combo.setCurrentIndex(found)
            self.mode_combo.blockSignals(False)
        self._update_mode_hint()

    def _update_mode_hint(self) -> None:
        value = self.mode_combo.currentData() or self.config.image_mode
        key = f"settings.mode.{value}.hint"
        text = tr(self.lang, key)
        if text == key:
            text = tr(self.lang, "settings.mode.hint")
        self.mode_hint.setText(text)
        self.mode_label.setToolTip(text)
        self.mode_combo.setToolTip(text)

    def _update_density_state(self) -> None:
        supported = bool(self._options and self._options.blackening_levels)
        self.density_row.setEnabled(supported)
        hint = tr(
            self.lang,
            "settings.density.hint" if supported else "settings.density.unavailable",
        )
        self.density_row.set_texts(
            tr(self.lang, "settings.density"),
            self._fmt_density,
            hint,
        )

    def _refresh_dynamic_texts(self) -> None:
        self._update_printer_card()
        self._update_file_ui_text()
        self._update_preview_info()
        self._update_page_controls()
        self._update_print_state()
        self._update_pill_and_connected_text()

    # ==================================================================
    # Formatting helpers
    # ==================================================================
    def _fmt_signed(self, value: int) -> str:
        return f"+{value}" if value > 0 else str(value)

    def _fmt_unsigned(self, value: int) -> str:
        return str(value)

    def _fmt_density(self, value: int) -> str:
        return tr(self.lang, "settings.density.value", value=value)

    def _fmt_feed(self, value: int) -> str:
        return tr(self.lang, "settings.feed.value", value=value)

    def _fmt_gap(self, value: int) -> str:
        return tr(self.lang, "settings.pdf.gap.value", value=value)

    def _fmt_columns(self, value: int) -> str:
        if value <= 0:
            return tr(self.lang, "settings.text.columns.auto")
        return tr(self.lang, "settings.text.columns.value", value=value)

    def _format_file_size(self, size: int) -> str:
        if size < 1024 * 1024:
            value = max(1, round(size / 1024))
            return tr(self.lang, "file.size.kb", value=value)
        value = f"{size / (1024 * 1024):.1f}"
        if self.lang == "ru":
            value = value.replace(".", ",")
        return tr(self.lang, "file.size.mb", value=value)

    # ==================================================================
    # Model selector / options
    # ==================================================================
    def _model_display_label(self, model_key: str) -> str:
        try:
            model = self.catalog.require_model(model_key)
        except Exception:
            return model_key
        names = ", ".join(model.names[:2])
        if names and names.lower() != model_key.lower():
            return f"{names}  ·  {model_key}"
        return model_key

    def _load_model_combo(self) -> None:
        self.model_combo.blockSignals(True)
        self.model_combo.clear()
        rows: list[tuple[str, str]] = []
        for model in self.catalog.models:
            rows.append((self._model_display_label(model.model_key), model.model_key))
        rows.sort(key=lambda item: (item[1].lower(), item[0].lower()))
        for label, key in rows:
            self.model_combo.addItem(label, key)
        index = self.model_combo.findData(self.config.model_key)
        if index < 0 and self.model_combo.count():
            index = 0
            self.config.model_key = self.model_combo.itemData(0)
        self.model_combo.setCurrentIndex(max(0, index))
        self.model_combo.blockSignals(False)

    def set_model_key(self, model_key: str) -> None:
        index = self.model_combo.findData(model_key)
        if index >= 0:
            self.model_combo.blockSignals(True)
            self.model_combo.setCurrentIndex(index)
            self.model_combo.blockSignals(False)
        if model_key != self.config.model_key:
            self.config.model_key = model_key
            self.config.paper_preset_key = None
        if self._connected_device is None:
            self._refresh_device_context(render=True)

    def _on_model_combo_changed(self, _index: int) -> None:
        if self._connected_device is not None:
            return
        key = self.model_combo.currentData()
        if not key or key == self.config.model_key:
            return
        self.config.model_key = str(key)
        self.config.paper_preset_key = None
        self.config_changed.emit()
        self.model_changed.emit(self.config.model_key)
        self._refresh_device_context(render=True)

    def _effective_device(self) -> PrinterDevice | None:
        if self._connected_device is not None:
            return self._connected_device
        key = self.config.model_key
        try:
            return self.catalog.device_from_model(key)
        except Exception:
            try:
                return self.catalog.device_from_model(self.catalog.models[0].model_key)
            except Exception:
                return None

    def _refresh_device_context(self, *, render: bool) -> None:
        device = self._effective_device()
        if device is None:
            self._options = None
            self._available_modes = []
            return
        if self._connected_device is not None:
            self._runtime_caps = self.service.capabilities()
        else:
            self._runtime_caps = None
        settings = print_settings_from_config(
            self.config,
            image_mode=self._safe_image_mode(),
            paper_preset_key=self.config.paper_preset_key,
        )
        try:
            options = describe_print_options(
                device,
                settings,
                runtime_capabilities=self._runtime_caps,
            )
        except Exception:
            # A stale paper preset or mode can fail; retry with defaults.
            fallback = replace(settings, paper_preset_key=None, image_mode=None)
            try:
                options = describe_print_options(
                    device,
                    fallback,
                    runtime_capabilities=self._runtime_caps,
                )
            except Exception:
                self._options = None
                return
        self._options = options
        self._available_modes = list(options.image_modes)
        self._apply_options_to_controls(device)
        if render and self.current_path:
            self._schedule_preview()

    def _safe_image_mode(self) -> ImageMode | None:
        try:
            return ImageMode(self.config.image_mode)
        except ValueError:
            return None

    def _apply_options_to_controls(self, device: PrinterDevice) -> None:
        options = self._options
        if options is None:
            return
        # Paper presets
        self._paper_key_by_index = []
        self.paper_combo.blockSignals(True)
        self.paper_combo.clear()
        labels = [preset.label for preset in options.paper_presets]
        duplicates = {label for label in labels if labels.count(label) > 1}
        selected_paper_index = -1
        for index, preset in enumerate(options.paper_presets):
            label = preset.label
            if label in duplicates:
                label = f"{label} ({preset.key})"
            self.paper_combo.addItem(label, preset.key)
            self._paper_key_by_index.append(preset.key)
            if preset.key == options.paper_preset_key:
                selected_paper_index = index
        if selected_paper_index < 0 and self.paper_combo.count():
            selected_paper_index = 0
        if selected_paper_index >= 0:
            self.paper_combo.setCurrentIndex(selected_paper_index)
            self.config.paper_preset_key = self._paper_key_by_index[selected_paper_index]
        self.paper_combo.setEnabled(self.paper_combo.count() > 1)
        self.paper_combo.blockSignals(False)

        # Image modes
        self._mode_value_by_index = []
        self.mode_combo.blockSignals(True)
        self.mode_combo.clear()
        selected_mode_index = -1
        for index, mode in enumerate(options.image_modes):
            self.mode_combo.addItem(tr(self.lang, f"settings.mode.{mode.value}"), mode.value)
            self._mode_value_by_index.append(mode.value)
            if mode is options.image_mode:
                selected_mode_index = index
        if selected_mode_index < 0 and self.mode_combo.count():
            selected_mode_index = 0
        if selected_mode_index >= 0:
            self.mode_combo.setCurrentIndex(selected_mode_index)
            self.config.image_mode = self._mode_value_by_index[selected_mode_index]
        self.mode_combo.setEnabled(self.mode_combo.count() > 1)
        self.mode_combo.blockSignals(False)
        self._retranslate_mode_combo()
        self._update_density_state()

    # ==================================================================
    # Controls sync & handlers
    # ==================================================================
    def _sync_controls_from_config(self) -> None:
        switches = (
            self.invert_switch,
            self.autocontrast_switch,
            self.rotate_switch,
            self.trim_side_switch,
            self.trim_tb_switch,
            self.text_wrap_switch,
        )
        for switch in switches:
            switch.blockSignals(True)
        try:
            self.brightness_row.set_value(self.config.brightness)
            self.contrast_row.set_value(self.config.contrast)
            self.gamma_row.set_value(self.config.gamma)
            self.black_point_row.set_value(self.config.black_point)
            self.white_point_row.set_value(self.config.white_point)
            self.sharpness_row.set_value(self.config.sharpness)
            self.invert_switch.setChecked(self.config.invert)
            self.autocontrast_switch.setChecked(self.config.autocontrast)
            self.density_row.set_value(self.config.blackening)
            self.feed_row.set_value(self.config.feed_padding)
            self.rotate_switch.setChecked(self.config.rotate_90)
            self.trim_side_switch.setChecked(self.config.trim_side_margins)
            self.trim_tb_switch.setChecked(self.config.trim_top_bottom_margins)
            self.pdf_pages_edit.blockSignals(True)
            self.pdf_pages_edit.setText(self.config.pdf_pages)
            self.pdf_pages_edit.blockSignals(False)
            self.pdf_gap_row.set_value(self.config.pdf_gap_mm)
            self.text_columns_row.set_value(self.config.text_columns)
            self.text_wrap_switch.setChecked(self.config.text_wrap)
        finally:
            for switch in switches:
                switch.blockSignals(False)

    def _on_adjust_changed(self, *_args) -> None:
        self.config.brightness = self.brightness_row.value()
        self.config.contrast = self.contrast_row.value()
        self.config.gamma = self.gamma_row.value()
        self.config.black_point = self.black_point_row.value()
        self.config.white_point = self.white_point_row.value()
        self.config.sharpness = self.sharpness_row.value()
        self.config.invert = self.invert_switch.isChecked()
        self.config.autocontrast = self.autocontrast_switch.isChecked()
        self.config_changed.emit()
        if self.current_path:
            self._schedule_preview()

    def _reset_adjustments(self) -> None:
        self.config.brightness = 0
        self.config.contrast = 0
        self.config.gamma = 0
        self.config.black_point = 0
        self.config.white_point = 0
        self.config.sharpness = 0
        self.config.invert = False
        self.config.autocontrast = False
        self._sync_controls_from_config()
        self.config_changed.emit()
        if self.current_path:
            self._schedule_preview()

    def _on_paper_changed(self, _index: int) -> None:
        key = self.paper_combo.currentData()
        if not key:
            return
        self.config.paper_preset_key = str(key)
        self.config_changed.emit()
        device = self._effective_device()
        if device is not None:
            # Paper can change available image modes.
            self._refresh_device_context(render=True)

    def _on_mode_changed(self, _index: int) -> None:
        self._update_mode_hint()
        value = self.mode_combo.currentData()
        if not value:
            return
        if value == self.config.image_mode:
            return
        self.config.image_mode = str(value)
        self.config_changed.emit()
        if self.current_path:
            self._schedule_preview()

    def _on_density_changed(self, value: int) -> None:
        self.config.blackening = int(value)
        self.config_changed.emit()

    def _on_feed_changed(self, value: int) -> None:
        self.config.feed_padding = int(value)
        self.config_changed.emit()

    def _on_pdf_pages_changed(self, text: str) -> None:
        self.config.pdf_pages = text.strip()
        self.config_changed.emit()
        if self.current_path:
            self._schedule_preview()

    def _on_print_control_changed(self, *_args) -> None:
        self.config.rotate_90 = self.rotate_switch.isChecked()
        self.config.trim_side_margins = self.trim_side_switch.isChecked()
        self.config.trim_top_bottom_margins = self.trim_tb_switch.isChecked()
        self.config.pdf_gap_mm = self.pdf_gap_row.value()
        self.config.text_columns = self.text_columns_row.value()
        self.config.text_wrap = self.text_wrap_switch.isChecked()
        self.config_changed.emit()
        if self.current_path:
            self._schedule_preview()

    def _reset_print_settings(self) -> None:
        self.config.paper_preset_key = None
        self.config.image_mode = "atkinson"
        self.config.blackening = 3
        self.config.feed_padding = 12
        self.config.rotate_90 = False
        self.config.trim_side_margins = True
        self.config.trim_top_bottom_margins = True
        self.config.pdf_pages = ""
        self.config.pdf_gap_mm = 5
        self.config.text_columns = 0
        self.config.text_wrap = True
        self._sync_controls_from_config()
        self.config_changed.emit()
        self._refresh_device_context(render=True)

    # ==================================================================
    # File handling
    # ==================================================================
    def choose_file(self) -> None:
        if self._printing:
            return
        start_dir = self.config.last_dir
        if not start_dir or not Path(start_dir).is_dir():
            pictures = Path.home() / "Pictures"
            start_dir = str(pictures if pictures.is_dir() else Path.home())
        path, _filter = QFileDialog.getOpenFileName(
            self,
            tr(self.lang, "file.dialog.title"),
            start_dir,
            tr(self.lang, "file.dialog.filter"),
        )
        if path:
            self.load_file(path)

    def load_file(self, path: str) -> bool:
        file_path = Path(path)
        kind = file_kind(file_path)
        if kind is None:
            self.notification.emit(tr(self.lang, "file.unsupported"), "error")
            return False
        if not file_path.is_file():
            self.notification.emit(tr(self.lang, "file.not_found"), "error")
            return False
        self.current_path = str(file_path)
        self._current_kind = kind
        self._page_index = 0
        self._page_count = 1
        self._preview_result = None
        self._thermal_pixmap = None
        self._source_pixmap = None
        self._preview_ok = False
        self._preview_dirty = True
        self.config.last_dir = str(file_path.parent)
        self.config_changed.emit()
        self._apply_file_ui()
        self._refresh_device_context(render=False)
        self._retranslate_mode_combo()
        self.surface.set_loading(True)
        self.surface.set_loading_text(tr(self.lang, "preview.loading"))
        self._update_print_state()
        self._request_preview_now()
        return True

    def clear_file(self) -> None:
        if self._printing:
            return
        self._preview_timer.stop()
        self._preview_generation += 1
        self.current_path = None
        self._current_kind = None
        self._page_index = 0
        self._page_count = 1
        self._preview_result = None
        self._thermal_pixmap = None
        self._source_pixmap = None
        self._preview_ok = False
        self._preview_dirty = False
        self.preview_note.hide()
        self.surface.show_empty()
        self._apply_file_ui()
        self._update_print_state()

    def _apply_file_ui(self) -> None:
        has_file = self.current_path is not None
        self.preview_footer.setVisible(has_file)
        kind = self._current_kind
        self.pdf_box.setVisible(has_file and kind == "pdf")
        self.text_box.setVisible(has_file and kind == "text")
        is_image = has_file and kind == "image"
        self.adjust_controls.setVisible(is_image)
        self.adjust_note.setVisible(not is_image)
        self.adjust_reset_button.setEnabled(is_image)
        self.info_chip.setVisible(has_file and self._preview_result is not None)
        self.preview_note.setVisible(has_file and self._preview_ok)
        self._update_file_ui_text()
        self._update_page_controls()

    def _update_file_ui_text(self) -> None:
        if not self.current_path:
            self.file_name_label.set_full_text("")
            self.file_meta_label.setText("")
            return
        path = Path(self.current_path)
        self.file_name_label.set_full_text(path.name)
        try:
            size = path.stat().st_size
            meta = self._format_file_size(size)
        except OSError:
            meta = ""
        self.file_meta_label.setText(meta)

    # ==================================================================
    # Preview pipeline
    # ==================================================================
    def _on_preview_tab_changed(self, index: int) -> None:
        self._preview_mode = "original" if index == 1 else "thermal"
        if self._show_current_preview():
            self._update_preview_info()

    def _show_current_preview(self) -> bool:
        pixmap = self._source_pixmap if self._preview_mode == "original" else self._thermal_pixmap
        if pixmap is None or pixmap.isNull():
            return False
        self.surface.set_preview(pixmap, self._preview_mode)
        return True

    def _schedule_preview(self) -> None:
        if not self.current_path:
            return
        self._preview_dirty = True
        self._preview_timer.start()
        self._update_print_state()

    def _request_preview_now(self) -> None:
        self._preview_timer.stop()
        self._preview_dirty = True
        self._start_preview_render()
        self._update_print_state()

    def _start_preview_render(self) -> None:
        if not self.current_path or self._closing:
            return
        device = self._effective_device()
        if device is None:
            return
        mode_value = self.mode_combo.currentData() or self.config.image_mode
        try:
            mode = ImageMode(mode_value)
        except ValueError:
            mode = ImageMode.ATKINSON
        settings = print_settings_from_config(
            self.config,
            image_mode=mode,
            paper_preset_key=self.config.paper_preset_key,
        )
        request = PreviewRequest(
            path=self.current_path,
            page_index=self._page_index,
            device=device,
            settings=settings,
            adjustments=ImageAdjustments.from_config(self.config),
            runtime_capabilities=self._runtime_caps,
        )
        self._preview_generation += 1
        generation = self._preview_generation
        if self._preview_result is None:
            self.surface.set_loading(True)
            self.surface.set_loading_text(tr(self.lang, "preview.loading"))

        def worker() -> None:
            try:
                result = render_preview(request)
                payload = ("ok", generation, result)
            except Exception as exc:
                text = str(exc).strip() or exc.__class__.__name__
                payload = ("error", generation, text)
            if not self._closing:
                self._preview_bridge.done.emit(payload)

        threading.Thread(target=worker, name="printxen-preview", daemon=True).start()

    def _on_preview_done(self, payload) -> None:
        if self._closing:
            return
        status, generation, data = payload
        if generation != self._preview_generation:
            return
        self._preview_dirty = False
        if status == "error":
            self._preview_ok = False
            self._preview_result = None
            self._thermal_pixmap = None
            self._source_pixmap = None
            detail = str(data)
            self.preview_note.hide()
            self.surface.show_error(
                tr(self.lang, "preview.error.title"),
                detail,
                tr(self.lang, "preview.empty.button"),
            )
            self.info_chip.hide()
            self._update_print_state()
            return
        result: PreviewResult = data
        self._preview_ok = True
        self._preview_result = result
        self.preview_note.setVisible(self.current_path is not None)
        self._page_index = result.page_index
        self._page_count = result.page_count
        thermal = QPixmap()
        thermal.loadFromData(result.thermal_png, "PNG")
        source = QPixmap()
        source.loadFromData(result.source_png, "PNG")
        self._thermal_pixmap = thermal
        self._source_pixmap = source
        self._show_current_preview()
        self.info_chip.show()
        self._update_preview_info()
        self._update_page_controls()
        self._update_print_state()

    def _update_preview_info(self) -> None:
        result = self._preview_result
        if result is None or not self._preview_ok:
            self.info_chip.hide()
            return
        if self._preview_mode == "original":
            width, height = self._source_pixmap.width(), self._source_pixmap.height()
            self.info_chip.setText(tr(self.lang, "preview.info.px", w=width, h=height))
        else:
            mode_value = self.mode_combo.currentData() or self.config.image_mode
            mode_label = tr(self.lang, f"settings.mode.{mode_value}")
            self.info_chip.setText(
                tr(
                    self.lang,
                    "preview.info.detail",
                    w=result.raster_width,
                    h=result.raster_height,
                    mode=mode_label,
                )
            )
        self.info_chip.show()

    def _update_page_controls(self) -> None:
        multi = self.current_path is not None and self._current_kind == "pdf" and self._page_count > 1
        self.page_prev_button.setVisible(multi)
        self.page_label.setVisible(multi)
        self.page_next_button.setVisible(multi)
        if multi:
            self.page_label.setText(
                tr(
                    self.lang,
                    "preview.page",
                    current=self._page_index + 1,
                    total=self._page_count,
                )
            )
            self.page_prev_button.setEnabled(self._page_index > 0)
            self.page_next_button.setEnabled(self._page_index < self._page_count - 1)

    def _change_preview_page(self, delta: int) -> None:
        if self._current_kind != "pdf" or self._page_count <= 1:
            return
        target = max(0, min(self._page_count - 1, self._page_index + delta))
        if target == self._page_index:
            return
        self._page_index = target
        self._preview_dirty = True
        self._update_page_controls()
        self.surface.set_loading(True)
        self.surface.set_loading_text(tr(self.lang, "preview.loading"))
        self._request_preview_now()

    # ==================================================================
    # Printer card / state
    # ==================================================================
    def _update_printer_card(self) -> None:
        connected = self._connected_device is not None
        self.printer_disconnected_box.setVisible(not connected)
        self.printer_connected_box.setVisible(connected)
        if connected:
            self.model_label.setText(tr(self.lang, "printer.model.connected"))
        else:
            self.model_label.setText(tr(self.lang, "printer.model.preview"))

    def _update_pill_and_connected_text(self) -> None:
        device = self._connected_device
        if device is not None:
            if self._printing:
                self.printer_pill.set_state(tr(self.lang, "print.status.printing"), "busy")
            elif self._motion_busy:
                self.printer_pill.set_state(tr(self.lang, "print.status.motion"), "busy")
            else:
                self.printer_pill.set_state(tr(self.lang, "printer.connected"), "connected")
            self.connected_name.setText(device.display_name or device.profile_key.upper())
            paper_key = self.config.paper_preset_key
            paper_label = ""
            if self._options is not None:
                for preset in self._options.paper_presets:
                    if preset.key == paper_key:
                        paper_label = preset.label
                        break
            lines = [tr(self.lang, "printer.profile", profile=device.profile_key.upper())]
            if paper_label:
                lines.append(tr(self.lang, "printer.paper", paper=paper_label))
            if device.address:
                lines.append(tr(self.lang, "printer.address", address=device.address))
            self.connected_meta.setText("  ·  ".join(lines))
            supports_feed = self.service.supports_motion("feed")
            supports_retract = self.service.supports_motion("retract")
            self.feed_button.setVisible(supports_feed)
            self.retract_button.setVisible(supports_retract)
            self.feed_button.setEnabled(not self._printing and not self._motion_busy)
            self.retract_button.setEnabled(not self._printing and not self._motion_busy)
            self.disconnect_button.setEnabled(not self._printing and not self._motion_busy)
        elif self._connecting_name is not None:
            self.printer_pill.set_state(tr(self.lang, "connection.connecting"), "busy")
        else:
            self.printer_pill.set_state(tr(self.lang, "printer.not_connected"), "offline")

    def _update_print_state(self) -> None:
        if self._printing:
            self.print_button.setText(tr(self.lang, "print.button.printing"))
            self.print_button.setEnabled(False)
            self.status_label.setText(tr(self.lang, "print.status.printing"))
            self._update_pill_and_connected_text()
            return
        self.print_button.setText(tr(self.lang, "print.button"))
        self.print_button.setIcon(svg_icon("print", ui_style.current_palette().primary_text, 18))
        self.print_button.setIconSize(QSize(18, 18))
        can_print = bool(
            self._connected_device is not None
            and self.current_path is not None
            and self._preview_ok
            and not self._preview_dirty
            and not self._motion_busy
        )
        self.print_button.setEnabled(can_print)
        if self._connected_device is None:
            self.status_label.setText(tr(self.lang, "print.status.need_printer"))
        elif self.current_path is None:
            self.status_label.setText(tr(self.lang, "print.status.need_file"))
        elif self._preview_dirty:
            self.status_label.setText(tr(self.lang, "preview.updating"))
        elif not self._preview_ok:
            if self._preview_result is None and self.surface._loading:
                self.status_label.setText(tr(self.lang, "preview.loading"))
            else:
                self.status_label.setText(tr(self.lang, "preview.failed"))
        else:
            self.status_label.setText(tr(self.lang, "print.status.ready"))
        self._update_pill_and_connected_text()

    def _print_now(self) -> None:
        if self._connected_device is None:
            self.notification.emit(tr(self.lang, "print.status.need_printer"), "error")
            return
        if not self.current_path:
            self.notification.emit(tr(self.lang, "print.status.need_file"), "error")
            return
        if not self._preview_ok or self._preview_dirty or self._printing:
            return
        mode_value = self.mode_combo.currentData() or self.config.image_mode
        try:
            mode = ImageMode(mode_value)
        except ValueError:
            mode = ImageMode.ATKINSON
        settings = print_settings_from_config(
            self.config,
            image_mode=mode,
            paper_preset_key=self.config.paper_preset_key,
        )
        self.service.print_file(
            self.current_path,
            settings,
            ImageAdjustments.from_config(self.config),
        )

    # ==================================================================
    # Service callbacks
    # ==================================================================
    def _on_connecting(self, name: str) -> None:
        self._connecting_name = name or ""
        self._update_pill_and_connected_text()

    def _on_connected(self, device: PrinterDevice) -> None:
        self._connecting_name = None
        self._connected_device = device
        self._runtime_caps = self.service.capabilities()
        self._update_printer_card()
        self._refresh_device_context(render=False)
        self._update_pill_and_connected_text()
        self._update_print_state()
        if self.current_path:
            self._schedule_preview()

    def _on_connect_failed(self, _detail: str) -> None:
        self._connecting_name = None
        self._update_pill_and_connected_text()
        self._update_print_state()

    def _on_disconnecting(self) -> None:
        self._update_pill_and_connected_text()

    def _on_disconnected(self) -> None:
        self._connecting_name = None
        self._connected_device = None
        self._runtime_caps = None
        self._update_printer_card()
        self._refresh_device_context(render=False)
        self._update_pill_and_connected_text()
        self._update_print_state()
        if self.current_path:
            self._schedule_preview()

    def _on_disconnect_failed(self, detail: str) -> None:
        self.notification.emit(tr(self.lang, "devices.disconnect_failed", detail=detail), "error")

    def _on_print_started(self) -> None:
        self._printing = True
        self._update_print_state()

    def _on_print_finished(self) -> None:
        self._printing = False
        self._update_print_state()
        self.notification.emit(tr(self.lang, "print.status.sent"), "success")

    def _on_print_failed(self, detail: str) -> None:
        self._printing = False
        text = tr(self.lang, "print.failed", detail=detail) if detail else tr(self.lang, "print.failed", detail=tr(self.lang, "common.unknown_error"))
        self._update_print_state()
        self.notification.emit(text, "error")

    def _on_motion_started(self, _action: str) -> None:
        self._motion_busy = True
        self._update_pill_and_connected_text()
        self._update_print_state()

    def _on_motion_finished(self, action: str) -> None:
        self._motion_busy = False
        self._update_print_state()
        self.notification.emit(tr(self.lang, f"print.paper_done.{action}"), "success")

    def _on_motion_failed(self, _action: str, detail: str) -> None:
        self._motion_busy = False
        self._update_print_state()
        self.notification.emit(tr(self.lang, "print.paper_failed", detail=detail or tr(self.lang, "common.unknown_error")), "error")

    # ==================================================================
    # Shutdown
    # ==================================================================
    def shutdown(self) -> None:
        self._closing = True
        self._preview_timer.stop()
        self._preview_generation += 1
