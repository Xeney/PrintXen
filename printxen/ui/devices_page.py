"""Printer discovery, connection and manual model selection page."""
from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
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
from timiniprint.devices import PrinterCatalog, PrinterDevice, ResolvedBluetoothTarget

from ..config import AppConfig
from ..i18n import tr
from ..services.printer import PrinterService, ScanOutcome
from . import style as ui_style
from .widgets import Card, StatusPill, repolish, svg_icon


class DeviceRow(QFrame):
    clicked = Signal()

    def __init__(
        self,
        title: str,
        subtitle: str,
        transport: str,
        selected: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("DeviceRow")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._selected = selected
        self.setProperty("selected", "true" if selected else "false")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(12)
        text_layout = QVBoxLayout()
        text_layout.setContentsMargins(0, 0, 0, 0)
        text_layout.setSpacing(3)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("FileName")
        self.title_label.setWordWrap(True)
        self.subtitle_label = QLabel(subtitle)
        self.subtitle_label.setObjectName("Muted")
        self.subtitle_label.setWordWrap(True)
        text_layout.addWidget(self.title_label)
        text_layout.addWidget(self.subtitle_label)
        layout.addLayout(text_layout, 1)
        if transport:
            chip = QLabel(transport)
            chip.setObjectName("InfoChip")
            layout.addWidget(chip, 0, Qt.AlignmentFlag.AlignTop)
        self.check_label = QLabel()
        self.check_label.setFixedSize(22, 22)
        self.check_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._update_check(selected)
        layout.addWidget(self.check_label, 0, Qt.AlignmentFlag.AlignVCenter)

    def _update_check(self, selected: bool) -> None:
        self._selected = selected
        palette = ui_style.current_palette()
        if selected:
            self.check_label.setPixmap(svg_icon("check", palette.check_icon, 17).pixmap(17, 17))
            self.check_label.setStyleSheet(
                f"background-color: {palette.check_bg}; border: 1px solid {palette.check_border}; border-radius: 11px;"
            )
        else:
            self.check_label.setPixmap(
                svg_icon("check", palette.check_unselected_icon, 17).pixmap(17, 17)
            )
            self.check_label.setStyleSheet(
                f"background-color: transparent; border: 1px solid {palette.check_unselected_border}; border-radius: 11px;"
            )

    def set_selected(self, selected: bool) -> None:
        self.setProperty("selected", "true" if selected else "false")
        self._update_check(selected)
        repolish(self)

    def on_theme_changed(self) -> None:
        self._update_check(self._selected)
        repolish(self)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


@dataclass(frozen=True)
class _RowEntry:
    kind: str  # "device" or "manual"
    index: int


class DevicesPage(QWidget):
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

        self._outcome: ScanOutcome | None = None
        self._rows_data: list[_RowEntry] = []
        self._row_widgets: list[DeviceRow] = []
        self._selected: tuple[str, int] | None = None
        self._scan_busy = False
        self._scan_error: str | None = None
        self._connecting_name: str | None = None
        self._connected_device: PrinterDevice | None = None
        self._motion_busy = False
        self._disconnecting = False
        self._model_items: list[tuple[str, str]] = []  # (display label, model key)

        self._build_ui()
        self._connect_service()
        self._populate_models()
        self.retranslate(self.lang)
        self._update_connected_card()
        self._update_controls()

    # ==================================================================
    # Construction
    # ==================================================================
    def _build_ui(self) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(20)

        # ---------------- Left: scanning card ----------------
        self.scan_card = Card()
        self.scan_card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        scan_header = QHBoxLayout()
        scan_header.setContentsMargins(0, 0, 0, 0)
        scan_header.setSpacing(10)
        header_text = QVBoxLayout()
        header_text.setContentsMargins(0, 0, 0, 0)
        header_text.setSpacing(3)
        title_row = QHBoxLayout()
        title_row.setContentsMargins(0, 0, 0, 0)
        title_row.setSpacing(8)
        self.scan_icon = QLabel()
        self.scan_icon.setPixmap(svg_icon("bluetooth", ui_style.current_palette().icon_color, 18).pixmap(18, 18))
        title_row.addWidget(self.scan_icon)
        self.scan_title = QLabel("")
        self.scan_title.setObjectName("SectionTitle")
        title_row.addWidget(self.scan_title)
        title_row.addStretch(1)
        header_text.addLayout(title_row)
        self.scan_subtitle = QLabel("")
        self.scan_subtitle.setObjectName("Muted")
        self.scan_subtitle.setWordWrap(True)
        header_text.addWidget(self.scan_subtitle)
        scan_header.addLayout(header_text, 1)
        self.scan_button = QPushButton("")
        self.scan_button.setObjectName("PrimaryButton")
        self.scan_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.scan_button.setMinimumHeight(42)
        self.scan_button.setMinimumWidth(176)
        self.scan_button.clicked.connect(self._start_scan)
        scan_header.addWidget(self.scan_button, 0, Qt.AlignmentFlag.AlignTop)
        self.scan_card.body.addLayout(scan_header)

        self.scan_status_label = QLabel("")
        self.scan_status_label.setObjectName("Muted")
        self.scan_status_label.setWordWrap(True)
        self.scan_card.body.addWidget(self.scan_status_label)

        self.failure_label = QLabel("")
        self.failure_label.setObjectName("Tiny")
        self.failure_label.setWordWrap(True)
        self.failure_label.hide()
        self.scan_card.body.addWidget(self.failure_label)

        self.rows_scroll = QScrollArea()
        self.rows_scroll.setWidgetResizable(True)
        self.rows_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.rows_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.rows_container = QWidget()
        self.rows_layout = QVBoxLayout(self.rows_container)
        self.rows_layout.setContentsMargins(0, 0, 8, 0)
        self.rows_layout.setSpacing(8)
        self.rows_layout.addStretch(1)
        self.rows_scroll.setWidget(self.rows_container)
        self.scan_card.body.addWidget(self.rows_scroll, 1)

        self.empty_state = QWidget()
        empty_layout = QVBoxLayout(self.empty_state)
        empty_layout.setContentsMargins(20, 24, 20, 24)
        empty_layout.setSpacing(8)
        empty_layout.addStretch(1)
        self.empty_icon = QLabel()
        self.empty_icon.setFixedSize(64, 64)
        self.empty_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        palette = ui_style.current_palette()
        self.empty_icon.setPixmap(svg_icon("bluetooth", palette.check_icon, 28).pixmap(28, 28))
        self.empty_icon.setStyleSheet(
            f"background-color: {palette.icon_badge_bg}; border: 1px solid {palette.icon_badge_border}; border-radius: 32px;"
        )
        empty_layout.addWidget(self.empty_icon, 0, Qt.AlignmentFlag.AlignHCenter)
        self.empty_title = QLabel("")
        self.empty_title.setObjectName("EmptyTitle")
        self.empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_layout.addWidget(self.empty_title)
        self.empty_hint = QLabel("")
        self.empty_hint.setObjectName("EmptyText")
        self.empty_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_hint.setWordWrap(True)
        empty_layout.addWidget(self.empty_hint)
        empty_layout.addStretch(1)
        self.scan_card.body.addWidget(self.empty_state)

        self.scan_footer = QWidget()
        footer_layout = QHBoxLayout(self.scan_footer)
        footer_layout.setContentsMargins(0, 2, 0, 0)
        footer_layout.setSpacing(12)
        self.selection_label = QLabel("")
        self.selection_label.setObjectName("Muted")
        self.selection_label.setWordWrap(True)
        footer_layout.addWidget(self.selection_label, 1)
        self.connect_button = QPushButton("")
        self.connect_button.setObjectName("PrimaryButton")
        self.connect_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.connect_button.setMinimumHeight(42)
        self.connect_button.setMinimumWidth(160)
        self.connect_button.clicked.connect(self._connect_selected)
        footer_layout.addWidget(self.connect_button)
        self.scan_card.body.addWidget(self.scan_footer)
        root.addWidget(self.scan_card, 1)

        # ---------------- Right column ----------------
        right = QWidget()
        right.setFixedWidth(382)
        right_outer = QVBoxLayout(right)
        right_outer.setContentsMargins(0, 0, 0, 0)
        right_outer.setSpacing(0)
        right_scroll = QScrollArea()
        right_scroll.setWidgetResizable(True)
        right_scroll.setFrameShape(QFrame.Shape.NoFrame)
        right_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        right_container = QWidget()
        right_layout = QVBoxLayout(right_container)
        right_layout.setContentsMargins(0, 0, 10, 4)
        right_layout.setSpacing(14)
        right_scroll.setWidget(right_container)
        right_outer.addWidget(right_scroll)
        root.addWidget(right)

        # Connected card
        self.connected_card = Card()
        conn_header = QHBoxLayout()
        conn_header.setContentsMargins(0, 0, 0, 0)
        conn_header.setSpacing(8)
        self.connected_title = QLabel("")
        self.connected_title.setObjectName("SectionTitle")
        conn_header.addWidget(self.connected_title)
        conn_header.addStretch(1)
        self.connected_pill = StatusPill()
        conn_header.addWidget(self.connected_pill)
        self.connected_card.body.addLayout(conn_header)
        self.connected_subtitle = QLabel("")
        self.connected_subtitle.setObjectName("Muted")
        self.connected_subtitle.setWordWrap(True)
        self.connected_card.body.addWidget(self.connected_subtitle)
        self.connected_name = QLabel("")
        self.connected_name.setObjectName("FileName")
        self.connected_name.setWordWrap(True)
        self.connected_card.body.addWidget(self.connected_name)
        self.connected_info = QLabel("")
        self.connected_info.setObjectName("Muted")
        self.connected_info.setWordWrap(True)
        self.connected_card.body.addWidget(self.connected_info)
        motion_label = QLabel("")
        motion_label.setObjectName("FieldLabel")
        self.motion_caption = motion_label
        self.connected_card.body.addWidget(motion_label)
        motion_row = QHBoxLayout()
        motion_row.setContentsMargins(0, 0, 0, 0)
        motion_row.setSpacing(8)
        self.feed_button = QPushButton("")
        self.feed_button.setObjectName("SecondaryButton")
        self.feed_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.feed_button.clicked.connect(self.service.feed)
        motion_row.addWidget(self.feed_button)
        self.retract_button = QPushButton("")
        self.retract_button.setObjectName("SecondaryButton")
        self.retract_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.retract_button.clicked.connect(self.service.retract)
        motion_row.addWidget(self.retract_button)
        motion_row.addStretch(1)
        self.connected_card.body.addLayout(motion_row)
        self.disconnect_button = QPushButton("")
        self.disconnect_button.setObjectName("DangerButton")
        self.disconnect_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.disconnect_button.clicked.connect(self.service.disconnect_printer)
        self.connected_card.body.addWidget(self.disconnect_button)
        self.connected_card.hide()
        right_layout.addWidget(self.connected_card)

        # Manual model card
        self.model_card = Card()
        model_header = QHBoxLayout()
        model_header.setContentsMargins(0, 0, 0, 0)
        model_header.setSpacing(8)
        self.model_icon = QLabel()
        self.model_icon.setPixmap(svg_icon("printer", ui_style.current_palette().icon_color, 18).pixmap(18, 18))
        model_header.addWidget(self.model_icon)
        self.model_title = QLabel("")
        self.model_title.setObjectName("SectionTitle")
        model_header.addWidget(self.model_title)
        model_header.addStretch(1)
        self.model_card.body.addLayout(model_header)
        self.model_subtitle = QLabel("")
        self.model_subtitle.setObjectName("Muted")
        self.model_subtitle.setWordWrap(True)
        self.model_card.body.addWidget(self.model_subtitle)
        self.model_search = QLineEdit()
        self.model_search.setAcceptDrops(False)
        self.model_search.setClearButtonEnabled(True)
        self.model_search.textChanged.connect(self._filter_models)
        self.model_card.body.addWidget(self.model_search)
        self.model_combo = QComboBox()
        self.model_combo.setMaxVisibleItems(16)
        self.model_combo.setCursor(Qt.CursorShape.PointingHandCursor)
        self.model_combo.currentIndexChanged.connect(self._on_model_changed)
        self.model_card.body.addWidget(self.model_combo)
        self.model_current = QLabel("")
        self.model_current.setObjectName("Tiny")
        self.model_current.setWordWrap(True)
        self.model_card.body.addWidget(self.model_current)
        right_layout.addWidget(self.model_card)

        # Tips card
        self.tips_card = Card(soft=True)
        tips_header = QHBoxLayout()
        tips_header.setContentsMargins(0, 0, 0, 0)
        tips_header.setSpacing(8)
        self.tips_icon = QLabel()
        self.tips_icon.setPixmap(svg_icon("sparkles", ui_style.current_palette().icon_color, 17).pixmap(17, 17))
        tips_header.addWidget(self.tips_icon)
        self.tips_title = QLabel("")
        self.tips_title.setObjectName("SectionTitle")
        tips_header.addWidget(self.tips_title)
        tips_header.addStretch(1)
        self.tips_card.body.addLayout(tips_header)
        self.tip_labels: list[QLabel] = []
        for _ in range(4):
            label = QLabel("")
            label.setObjectName("Muted")
            label.setWordWrap(True)
            self.tip_labels.append(label)
            self.tips_card.body.addWidget(label)
        right_layout.addWidget(self.tips_card)
        right_layout.addStretch(1)

    def _connect_service(self) -> None:
        service = self.service
        service.scan_started.connect(self._on_scan_started)
        service.scan_finished.connect(self._on_scan_finished)
        service.scan_failed.connect(self._on_scan_failed)
        service.connecting.connect(self._on_connecting)
        service.connected.connect(self._on_connected)
        service.connect_failed.connect(self._on_connect_failed)
        service.disconnecting.connect(self._on_disconnecting)
        service.disconnected.connect(self._on_disconnected)
        service.disconnect_failed.connect(self._on_disconnect_failed)
        service.motion_started.connect(self._on_motion_started)
        service.motion_finished.connect(self._on_motion_finished)
        service.motion_failed.connect(self._on_motion_failed)

    # ==================================================================
    # Translation
    # ==================================================================
    def retranslate(self, language: str) -> None:
        self.lang = language
        t = lambda key, **kw: tr(language, key, **kw)
        self.scan_title.setText(t("devices.scan.title"))
        self.scan_subtitle.setText(t("devices.scan.subtitle"))
        self.scan_button.setText(t("devices.scan.button"))
        self.empty_title.setText(t("devices.scan.empty"))
        self.empty_hint.setText(t("devices.scan.empty_hint"))
        self.connected_title.setText(t("devices.connected.title"))
        self.connected_subtitle.setText(t("devices.connected.subtitle"))
        self.motion_caption.setText(t("devices.connected.motion"))
        self.feed_button.setText(t("print.feed"))
        self.retract_button.setText(t("print.retract"))
        self.disconnect_button.setText(t("devices.disconnect"))
        self.model_title.setText(t("devices.manual.title"))
        self.model_subtitle.setText(t("devices.manual.subtitle"))
        self.model_search.setPlaceholderText(t("devices.manual.search"))
        self.tips_title.setText(t("devices.tips.title"))
        for index, label in enumerate(self.tip_labels, start=1):
            label.setText(t(f"devices.tips.{index}"))
        # Model combo labels can contain translated source names; rebuild text.
        self._refresh_model_current()
        self._update_connected_card()
        self._update_status_text()
        self._rebuild_rows()
        self._update_controls()

    def on_theme_changed(self) -> None:
        palette = ui_style.current_palette()
        self.scan_icon.setPixmap(svg_icon("bluetooth", palette.icon_color, 18).pixmap(18, 18))
        self.model_icon.setPixmap(svg_icon("printer", palette.icon_color, 18).pixmap(18, 18))
        self.tips_icon.setPixmap(svg_icon("sparkles", palette.icon_color, 17).pixmap(17, 17))
        self.empty_icon.setPixmap(svg_icon("bluetooth", palette.check_icon, 28).pixmap(28, 28))
        self.empty_icon.setStyleSheet(
            f"background-color: {palette.icon_badge_bg}; border: 1px solid {palette.icon_badge_border}; border-radius: 32px;"
        )
        for row in self._row_widgets:
            row.on_theme_changed()
        self._update_controls()

    # ==================================================================
    # Model selection
    # ==================================================================
    def _populate_models(self) -> None:
        entries: list[tuple[str, str]] = []
        for model in self.catalog.models:
            names = ", ".join(model.names[:2])
            label = f"{model.model_key}  ·  {names}" if names and names.lower() != model.model_key.lower() else model.model_key
            entries.append((label, model.model_key))
        entries.sort(key=lambda item: (item[1].lower(), item[0].lower()))
        self._model_items = entries
        self._filter_models(self.model_search.text())

    def _model_search_text(self, key: str) -> str:
        try:
            model = self.catalog.require_model(key)
        except Exception:
            return key.lower()
        names = " ".join(model.names)
        origins = " ".join(self.catalog.origin_names(model.origin_ids))
        return f"{key} {names} {origins}".lower()

    def _filter_models(self, text: str) -> None:
        query = text.strip().lower()
        current_key = self.config.model_key
        matches = []
        for label, key in self._model_items:
            if not query or query in self._model_search_text(key) or query in label.lower():
                matches.append((label, key))
        self.model_combo.blockSignals(True)
        self.model_combo.clear()
        for label, key in matches:
            self.model_combo.addItem(label, key)
        index = self.model_combo.findData(current_key)
        if index < 0 and self.model_combo.count():
            index = 0
        if index >= 0:
            self.model_combo.setCurrentIndex(index)
        self.model_combo.blockSignals(False)
        self._refresh_model_current()

    def _refresh_model_current(self) -> None:
        key = self.config.model_key
        try:
            model = self.catalog.require_model(key)
            names = ", ".join(model.names[:3]) or key
            origins = ", ".join(self.catalog.origin_names(model.origin_ids)) or "—"
            current = tr(self.lang, "devices.manual.current", model=f"{names} ({key})")
            origin = tr(self.lang, "devices.manual.origin", origin=origins)
            self.model_current.setText(f"{current}\n{origin}")
        except Exception:
            self.model_current.setText(tr(self.lang, "devices.manual.current", model=key))

    def _on_model_changed(self, _index: int) -> None:
        key = self.model_combo.currentData()
        if not key:
            return
        key = str(key)
        if key == self.config.model_key:
            return
        self.config.model_key = key
        self.config.paper_preset_key = None
        self._refresh_model_current()
        self.config_changed.emit()
        self.model_changed.emit(key)
        self._update_controls()

    def set_model_key(self, model_key: str) -> None:
        if model_key == self.config.model_key:
            self._refresh_model_current()
            return
        self.config.model_key = model_key
        self.config.paper_preset_key = None
        index = self.model_combo.findData(model_key)
        if index >= 0:
            self.model_combo.blockSignals(True)
            self.model_combo.setCurrentIndex(index)
            self.model_combo.blockSignals(False)
        self._refresh_model_current()
        self._update_controls()

    # ==================================================================
    # Scan results
    # ==================================================================
    def _start_scan(self) -> None:
        if self._scan_busy or self._connected_device is not None or self._connecting_name is not None:
            return
        self._scan_error = None
        self.service.scan()

    def _on_scan_started(self) -> None:
        self._scan_busy = True
        self._scan_error = None
        self._update_status_text()
        self._update_controls()

    def _on_scan_finished(self, outcome: ScanOutcome) -> None:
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
        self._rebuild_rows()
        self._update_status_text()
        self._update_controls()

    def _on_scan_failed(self, detail: str) -> None:
        self._scan_busy = False
        self._scan_error = detail
        self._update_status_text()
        self._update_controls()
        self.notification.emit(tr(self.lang, "devices.scan.failed", detail=detail), "error")

    def _device_subtitle(self, device: PrinterDevice) -> str:
        parts = [device.model_key or "—", device.profile_key.upper()]
        sources = ", ".join(self.catalog.origin_names(device.origin_ids))
        if sources:
            parts.append(sources)
        if device.address:
            parts.append(device.address)
        return "  ·  ".join(parts)

    def _manual_subtitle(self, target: ResolvedBluetoothTarget) -> str:
        parts = [tr(self.lang, "devices.scan.unknown")]
        if target.transport_target.display_address:
            parts.append(target.transport_target.display_address)
        return "  ·  ".join(parts)

    def _rebuild_rows(self) -> None:
        # Clear existing widgets except the trailing stretch.
        while self.rows_layout.count() > 1:
            item = self.rows_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._row_widgets.clear()
        self._rows_data.clear()
        outcome = self._outcome
        if outcome is None:
            self._update_empty_visibility()
            return
        entries: list[tuple[_RowEntry, str, str, str]] = []
        for index, device in enumerate(outcome.devices):
            title = device.display_name or device.model_key or device.address or tr(self.lang, "devices.scan.unknown")
            transport = (device.transport_badge or "").strip("[] ").upper()
            entries.append((_RowEntry("device", index), title, self._device_subtitle(device), transport))
        for index, target in enumerate(outcome.manual_targets):
            title = target.display_name or target.transport_target.display_address or tr(self.lang, "devices.scan.unknown")
            transport = (target.transport_target.transport_badge or "").strip("[] ").upper()
            entries.append((_RowEntry("manual", index), title, self._manual_subtitle(target), transport))
        for position, (entry, title, subtitle, transport) in enumerate(entries):
            selected = self._selected == (entry.kind, entry.index)
            row = DeviceRow(title, subtitle, transport, selected=selected)
            row.clicked.connect(lambda kind=entry.kind, idx=entry.index: self._select_row(kind, idx))
            self.rows_layout.insertWidget(position, row)
            self._row_widgets.append(row)
            self._rows_data.append(entry)
        self._update_empty_visibility()

    def _update_empty_visibility(self) -> None:
        has_rows = bool(self._rows_data)
        self.rows_scroll.setVisible(has_rows)
        self.empty_state.setVisible(not has_rows and not self._scan_busy and self._scan_error is None)
        self.scan_footer.setVisible(bool(has_rows or self._connected_device is not None))

    def _select_row(self, kind: str, index: int) -> None:
        if self._connected_device is not None or self._connecting_name is not None or self._scan_busy:
            return
        self._selected = (kind, index)
        for entry, row in zip(self._rows_data, self._row_widgets):
            row.set_selected((entry.kind, entry.index) == self._selected)
        self._update_controls()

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
            model_key = self.model_combo.currentData() or self.config.model_key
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
        device = self._selected_device_to_connect()
        if device is None:
            return
        self.service.connect_device(device)

    def _update_status_text(self) -> None:
        if self._scan_busy:
            self.scan_status_label.setText(tr(self.lang, "devices.scan.scanning"))
            self.failure_label.hide()
            return
        if self._scan_error is not None:
            self.scan_status_label.setText(tr(self.lang, "devices.scan.failed", detail=self._scan_error))
            self.failure_label.hide()
            return
        outcome = self._outcome
        if outcome is None:
            self.scan_status_label.setText("")
            self.failure_label.hide()
            return
        total = len(outcome.devices) + len(outcome.manual_targets)
        if total == 0:
            self.scan_status_label.setText("")
        else:
            self.scan_status_label.setText(tr(self.lang, "devices.scan.found", count=total))
        if outcome.failures:
            parts = [
                tr(self.lang, "devices.scan.failure", transport=transport.upper(), detail=detail)
                for transport, detail in outcome.failures
            ]
            self.failure_label.setText("\n".join(parts))
            self.failure_label.show()
        else:
            self.failure_label.hide()

    def _selection_text(self) -> str:
        if self._selected is None or self._outcome is None:
            return ""
        kind, index = self._selected
        if kind == "manual":
            return tr(self.lang, "devices.scan.choose_model")
        if 0 <= index < len(self._outcome.devices):
            dev = self._outcome.devices[index]
            return f"{dev.model_key}  ·  {dev.profile_key.upper()}"
        return ""

    def _update_controls(self) -> None:
        connected = self._connected_device is not None
        connecting = self._connecting_name is not None
        self.selection_label.setText(self._selection_text())
        palette = ui_style.current_palette()
        can_scan = not (self._scan_busy or connected or connecting or self._disconnecting)
        self.scan_button.setEnabled(can_scan)
        if self._scan_busy:
            self.scan_button.setText(tr(self.lang, "devices.scan.scanning"))
            self.scan_button.setIcon(svg_icon("refresh", palette.primary_text, 16))
        else:
            self.scan_button.setText(tr(self.lang, "devices.scan.button"))
            self.scan_button.setIcon(svg_icon("bluetooth", palette.primary_text, 16))
        self.scan_button.setIconSize(QSize(16, 16))
        selected_device = self._selected_device_to_connect() if not connected and not connecting else None
        can_connect = bool(selected_device is not None and not self._scan_busy and not connecting and not self._disconnecting and not connected)
        self.connect_button.setEnabled(can_connect)
        if connecting:
            self.connect_button.setText(tr(self.lang, "devices.connecting"))
        else:
            self.connect_button.setText(tr(self.lang, "devices.connect"))
        self.connect_button.setIcon(svg_icon("bluetooth", palette.primary_text, 16))
        self.connect_button.setIconSize(QSize(16, 16))
        self._update_empty_visibility()
        self._update_connected_card()

    # ==================================================================
    # Connected card
    # ==================================================================
    def _update_connected_card(self) -> None:
        device = self._connected_device
        self.connected_card.setVisible(device is not None)
        if device is None:
            return
        if self._motion_busy:
            self.connected_pill.set_state(tr(self.lang, "print.status.motion"), "busy")
        else:
            self.connected_pill.set_state(tr(self.lang, "printer.connected"), "connected")
        self.connected_name.setText(device.display_name or device.profile_key.upper())
        lines = [
            tr(self.lang, "devices.connected.profile") + f": {device.profile_key.upper()}",
            tr(self.lang, "devices.connected.transport") + f": {(device.transport_badge or '—').strip('[] ').upper()}",
        ]
        if device.address:
            lines.append(tr(self.lang, "devices.connected.address") + f": {device.address}")
        self.connected_info.setText("\n".join(lines))
        supports_feed = self.service.supports_motion("feed")
        supports_retract = self.service.supports_motion("retract")
        self.feed_button.setVisible(supports_feed)
        self.retract_button.setVisible(supports_retract)
        self.motion_caption.setVisible(supports_feed or supports_retract)
        busy = self._motion_busy or self._disconnecting
        self.feed_button.setEnabled(not busy and supports_feed)
        self.retract_button.setEnabled(not busy and supports_retract)
        self.feed_button.setText(tr(self.lang, "print.feed"))
        self.retract_button.setText(tr(self.lang, "print.retract"))
        self.disconnect_button.setEnabled(not busy)
        if self._disconnecting:
            self.disconnect_button.setText(tr(self.lang, "devices.disconnecting"))
        else:
            self.disconnect_button.setText(tr(self.lang, "devices.disconnect"))

    # ==================================================================
    # Service callbacks
    # ==================================================================
    def _on_connecting(self, name: str) -> None:
        self._connecting_name = name or "printer"
        self._update_controls()

    def _on_connected(self, device: PrinterDevice) -> None:
        self._connecting_name = None
        self._connected_device = device
        self._update_controls()
        self._update_connected_card()
        self.notification.emit(
            tr(self.lang, "connection.connected_to", name=device.display_name or device.profile_key.upper()),
            "success",
        )

    def _on_connect_failed(self, detail: str) -> None:
        self._connecting_name = None
        self._update_controls()
        text = tr(self.lang, "devices.connect_failed", detail=detail or tr(self.lang, "common.unknown_error"))
        self.notification.emit(text, "error")

    def _on_disconnecting(self) -> None:
        self._disconnecting = True
        self._update_controls()
        self._update_connected_card()

    def _on_disconnected(self) -> None:
        self._disconnecting = False
        self._connected_device = None
        self._motion_busy = False
        self._update_controls()
        self._update_connected_card()

    def _on_disconnect_failed(self, _detail: str) -> None:
        self._disconnecting = False
        self._update_controls()
        self._update_connected_card()

    def _on_motion_started(self, _action: str) -> None:
        self._motion_busy = True
        self._update_connected_card()

    def _on_motion_finished(self, _action: str) -> None:
        self._motion_busy = False
        self._update_connected_card()

    def _on_motion_failed(self, _action: str, _detail: str) -> None:
        self._motion_busy = False
        self._update_connected_card()
