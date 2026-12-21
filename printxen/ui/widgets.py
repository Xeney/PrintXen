"""Reusable custom widgets for the PrintXen interface."""
from __future__ import annotations

from collections.abc import Callable, Iterable

from PySide6.QtCore import (
    Property,
    QEasingCurve,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QAbstractButton,
    QButtonGroup,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from . import style as ui_style

ASSETS_DIR = ui_style.ASSETS_DIR

_ICON_PATHS: dict[str, str] = {
    "print": (
        '<path d="M6 9V3h12v6"/><path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/>'
        '<rect x="6" y="14" width="12" height="7" rx="1"/>'
    ),
    "printer": (
        '<path d="M7 8V4h10v4"/><rect x="3" y="8" width="18" height="9" rx="2"/>'
        '<path d="M7 17h10v4H7z"/><path d="M17 12h.01"/>'
    ),
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v5"/><path d="M12 8h.01"/>',
    "upload": (
        '<path d="M12 16V4"/><path d="m7 9 5-5 5 5"/>'
        '<path d="M4 17v2a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-2"/>'
    ),
    "image": (
        '<rect x="3" y="4" width="18" height="16" rx="3"/><circle cx="8.5" cy="9.5" r="1.5"/>'
        '<path d="m21 16-5-5L5 20"/>'
    ),
    "sparkles": (
        '<path d="m12 3 1.7 4.8L18.5 9.5l-4.8 1.7L12 16l-1.7-4.8L5.5 9.5l4.8-1.7z"/>'
        '<path d="m19 15 .7 2.3L22 18l-2.3.7L19 21l-.7-2.3L16 18l2.3-.7z"/>'
    ),
    "sliders": (
        '<path d="M4 6h10"/><path d="M18 6h2"/><circle cx="16" cy="6" r="2"/>'
        '<path d="M4 12h2"/><path d="M10 12h10"/><circle cx="8" cy="12" r="2"/>'
        '<path d="M4 18h8"/><path d="M16 18h4"/><circle cx="14" cy="18" r="2"/>'
    ),
    "check": '<path d="m5 12 4.5 4.5L19 7"/>',
    "refresh": '<path d="M21 12a9 9 0 1 1-2.64-6.36"/><path d="M21 3v6h-6"/>',
    "x": '<path d="m6 6 12 12"/><path d="m18 6-12 12"/>',
    "trash": (
        '<path d="M4 7h16"/><path d="M9 7V4h6v3"/><path d="m6 7 1 13h10l1-13"/>'
        '<path d="M10 11v6"/><path d="M14 11v6"/>'
    ),
    "bluetooth": '<path d="m7 7 10 10-5 4V3l5 4L7 17"/>',
    "globe": (
        '<circle cx="12" cy="12" r="9"/><path d="M3 12h18"/>'
        '<path d="M12 3a14 14 0 0 1 0 18a14 14 0 0 1 0-18z"/>'
    ),
    "shield": '<path d="M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6z"/><path d="m9 12 2 2 4-4"/>',
    "bolt": '<path d="M13 2 4 14h7l-1 8 9-12h-7z"/>',
    "folder": '<path d="M3 7a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    "arrow_down": '<path d="M12 4v16"/><path d="m6 14 6 6 6-6"/>',
    "arrow_up": '<path d="M12 20V4"/><path d="m6 10 6-6 6 6"/>',
    "chevron_left": '<path d="m15 6-6 6 6 6"/>',
    "chevron_right": '<path d="m9 6 6 6-6 6"/>',
    "sun": (
        '<circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/>'
        '<path d="m4.9 4.9 1.4 1.4"/><path d="m17.7 17.7 1.4 1.4"/>'
        '<path d="M2 12h2"/><path d="M20 12h2"/><path d="m4.9 19.1 1.4-1.4"/><path d="m17.7 6.3 1.4-1.4"/>'
    ),
    "moon": '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>',
}

_icon_cache: dict[tuple[str, str, int], QIcon] = {}


def svg_icon(name: str, color: str = "#C9D3EE", size: int = 18) -> QIcon:
    key = (name, color, size)
    cached = _icon_cache.get(key)
    if cached is not None:
        return cached
    body = _ICON_PATHS.get(name, _ICON_PATHS["info"])
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" '
        f'fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
        f"{body}</svg>"
    ).encode()
    renderer = QSvgRenderer(svg)
    scale = 2
    pixmap = QPixmap(size * scale, size * scale)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    renderer.render(painter, QRectF(0, 0, size * scale, size * scale))
    painter.end()
    pixmap.setDevicePixelRatio(scale)
    icon = QIcon(pixmap)
    _icon_cache[key] = icon
    return icon


def repolish(widget: QWidget) -> None:
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()


class ToggleSwitch(QAbstractButton):
    """Compact animated on/off switch."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(46, 26)
        self._offset = 0.0
        self._animation = QPropertyAnimation(self, b"offset", self)
        self._animation.setDuration(140)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.toggled.connect(self._animate)

    def sizeHint(self) -> QSize:
        return QSize(46, 26)

    def _get_offset(self) -> float:
        return self._offset

    def _set_offset(self, value: float) -> None:
        self._offset = value
        self.update()

    offset = Property(float, _get_offset, _set_offset)

    def _animate(self, checked: bool) -> None:
        self._animation.stop()
        self._animation.setStartValue(self._offset)
        self._animation.setEndValue(1.0 if checked else 0.0)
        self._animation.start()

    def setChecked(self, checked: bool) -> None:
        super().setChecked(checked)
        self._animation.stop()
        self._offset = 1.0 if checked else 0.0
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        palette = ui_style.current_palette()
        rect = QRectF(1, 3, self.width() - 2, self.height() - 6)
        radius = rect.height() / 2
        disabled = not self.isEnabled()
        t = self._offset
        off_color = QColor(palette.toggle_off)
        on_color = QColor(palette.accent)
        r = int(off_color.red() + (on_color.red() - off_color.red()) * t)
        g = int(off_color.green() + (on_color.green() - off_color.green()) * t)
        b = int(off_color.blue() + (on_color.blue() - off_color.blue()) * t)
        track = QColor(r, g, b)
        if disabled:
            track.setAlpha(110)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(track)
        painter.drawRoundedRect(rect, radius, radius)
        knob = rect.height() - 6
        x = rect.left() + 3 + t * (rect.width() - knob - 6)
        knob_rect = QRectF(x, rect.top() + 3, knob, knob)
        knob_color = palette.toggle_knob if not disabled else palette.toggle_disabled_knob
        painter.setBrush(QColor(knob_color))
        painter.drawEllipse(knob_rect)
        painter.end()


class SliderRow(QWidget):
    value_changed = Signal(int)

    def __init__(
        self,
        title: str,
        minimum: int,
        maximum: int,
        value: int,
        formatter: Callable[[int], str] | None = None,
        parent: QWidget | None = None,
        hint: str = "",
    ) -> None:
        super().__init__(parent)
        self._formatter = formatter or (lambda v: str(v))
        self._hint_text = ""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)
        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(8)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("FieldLabel")
        self.value_label = QLabel()
        self.value_label.setObjectName("ValueLabel")
        self.value_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        header.addWidget(self.title_label)
        header.addStretch(1)
        header.addWidget(self.value_label)
        layout.addLayout(header)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setMinimum(minimum)
        self.slider.setMaximum(maximum)
        self.slider.setValue(value)
        self.slider.setSingleStep(1)
        self.slider.setPageStep(max(1, (maximum - minimum) // 10))
        self.slider.setCursor(Qt.CursorShape.PointingHandCursor)
        self.slider.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        layout.addWidget(self.slider)
        self.hint_label = QLabel("")
        self.hint_label.setObjectName("Hint")
        self.hint_label.setWordWrap(True)
        self.hint_label.hide()
        layout.addWidget(self.hint_label)
        self._value = value
        self._update_value_label(value)
        self.set_hint(hint)
        self.slider.valueChanged.connect(self._on_changed)

    def set_hint(self, text: str) -> None:
        self._hint_text = text or ""
        self.hint_label.setText(self._hint_text)
        self.hint_label.setVisible(bool(self._hint_text))
        tooltip = self._hint_text
        self.setToolTip(tooltip)
        self.title_label.setToolTip(tooltip)
        self.slider.setToolTip(tooltip)

    def _on_changed(self, value: int) -> None:
        self._value = value
        self._update_value_label(value)
        self.value_changed.emit(value)

    def _update_value_label(self, value: int) -> None:
        self.value_label.setText(self._formatter(value))

    def value(self) -> int:
        return int(self.slider.value())

    def set_value(self, value: int) -> None:
        value = max(self.slider.minimum(), min(self.slider.maximum(), int(value)))
        if self.slider.value() == value:
            self._update_value_label(value)
            return
        self.slider.blockSignals(True)
        self.slider.setValue(value)
        self.slider.blockSignals(False)
        self._update_value_label(value)

    def set_texts(
        self,
        title: str,
        formatter: Callable[[int], str] | None = None,
        hint: str | None = None,
    ) -> None:
        self.title_label.setText(title)
        if formatter is not None:
            self._formatter = formatter
        if hint is not None:
            self.set_hint(hint)
        self._update_value_label(self.slider.value())


class Card(QFrame):
    def __init__(self, parent: QWidget | None = None, *, soft: bool = False) -> None:
        super().__init__(parent)
        self.setObjectName("CardSoft" if soft else "Card")
        self.body = QVBoxLayout(self)
        margins = (16, 14, 16, 14) if soft else (20, 18, 20, 18)
        self.body.setContentsMargins(*margins)
        self.body.setSpacing(13)


class SegmentedControl(QFrame):
    changed = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Segmented")
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(3, 3, 3, 3)
        self._layout.setSpacing(2)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._buttons: list[QPushButton] = []
        self._group.idClicked.connect(self._on_clicked)

    def set_items(self, labels: Iterable[str], current: int = 0) -> None:
        for button in self._buttons:
            self._group.removeButton(button)
            button.deleteLater()
        self._buttons.clear()
        labels = list(labels)
        for index, text in enumerate(labels):
            button = QPushButton(text)
            button.setObjectName("SegmentButton")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            self._group.addButton(button, index)
            self._layout.addWidget(button)
            self._buttons.append(button)
        if labels:
            index = max(0, min(current, len(labels) - 1))
            self._buttons[index].setChecked(True)

    def set_label(self, index: int, text: str) -> None:
        if 0 <= index < len(self._buttons):
            self._buttons[index].setText(text)

    def set_current(self, index: int, *, emit: bool = False) -> None:
        if not (0 <= index < len(self._buttons)):
            return
        self._buttons[index].setChecked(True)
        if emit:
            self.changed.emit(index)

    def current_index(self) -> int:
        for index, button in enumerate(self._buttons):
            if button.isChecked():
                return index
        return 0

    def _on_clicked(self, index: int) -> None:
        self.changed.emit(index)


class StatusPill(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("StatusPill")
        self._state = "offline"
        layout = QHBoxLayout(self)
        layout.setContentsMargins(11, 5, 12, 5)
        layout.setSpacing(7)
        self.dot = QLabel("●")
        self.text_label = QLabel("")
        self.text_label.setObjectName("StatusText")
        layout.addWidget(self.dot)
        layout.addWidget(self.text_label)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self._apply_dot_color()

    def _apply_dot_color(self) -> None:
        palette = ui_style.current_palette()
        colors = {
            "connected": palette.status_dot_connected,
            "busy": palette.status_dot_busy,
            "error": palette.status_dot_error,
            "offline": palette.status_dot_offline,
        }
        color = colors.get(self._state, palette.status_dot_offline)
        self.dot.setStyleSheet(f"color: {color}; font-size: 10px; background: transparent;")

    def set_state(self, text: str, state: str = "offline") -> None:
        self.text_label.setText(text)
        self._state = state
        self._apply_dot_color()
        self.setProperty("state", state)
        repolish(self)

    def on_theme_changed(self) -> None:
        self._apply_dot_color()
        repolish(self)


class Toast(QFrame):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("Toast")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setVisible(False)
        self._kind = "info"
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 10, 16, 10)
        layout.setSpacing(10)
        self.dot = QLabel("●")
        self.label = QLabel("")
        layout.addWidget(self.dot)
        layout.addWidget(self.label)
        self._effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._effect)
        self._effect.setOpacity(0.0)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._fade_out)
        self._anim = QPropertyAnimation(self._effect, b"opacity", self)
        self._anim.setDuration(180)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._apply_dot_color()

    def _apply_dot_color(self) -> None:
        palette = ui_style.current_palette()
        color = {
            "success": palette.success,
            "error": palette.danger,
            "info": palette.accent_2,
        }.get(self._kind, palette.accent_2)
        self.dot.setStyleSheet(f"color: {color}; font-size: 11px; background: transparent;")

    def on_theme_changed(self) -> None:
        self._apply_dot_color()
        repolish(self)

    def show_message(self, text: str, kind: str = "info", duration_ms: int = 3000) -> None:
        self.label.setText(text)
        self._kind = kind
        self._apply_dot_color()
        self.setProperty("kind", kind)
        repolish(self)
        self.adjustSize()
        self.reposition()
        self.raise_()
        self.setVisible(True)
        self._anim.stop()
        self._anim.setStartValue(self._effect.opacity())
        self._anim.setEndValue(1.0)
        self._anim.start()
        self._timer.start(duration_ms)

    def _fade_out(self) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._effect.opacity())
        self._anim.setEndValue(0.0)
        try:
            self._anim.finished.disconnect()
        except (RuntimeError, TypeError):
            pass
        self._anim.finished.connect(self._hide_after_fade)
        self._anim.start()

    def _hide_after_fade(self) -> None:
        if self._effect.opacity() <= 0.01:
            self.setVisible(False)

    def reposition(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        self.adjustSize()
        x = max(16, (parent.width() - self.width()) // 2)
        y = max(16, parent.height() - self.height() - 28)
        self.move(x, y)


class ElidedLabel(QLabel):
    """Single-line label that elides its text to fit the available width."""

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._full_text = ""
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(60)
        self.set_full_text(text)

    def set_full_text(self, text: str) -> None:
        self._full_text = text or ""
        self.setToolTip(self._full_text)
        self._refresh_text()

    def full_text(self) -> str:
        return self._full_text

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._refresh_text()

    def _refresh_text(self) -> None:
        width = max(24, self.width())
        metrics = self.fontMetrics()
        self.setText(metrics.elidedText(self._full_text, Qt.TextElideMode.ElideMiddle, width))


class PreviewSurface(QWidget):
    """Paints a realistic thermal paper preview with an empty/loading overlay."""

    choose_clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(360, 360)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._pixmap: QPixmap | None = None
        self._mode = "thermal"
        self._state = "empty"
        self._loading = False
        self._loading_text = ""
        self._drag_active = False
        self._spinner_angle = 0
        self._spinner_timer = QTimer(self)
        self._spinner_timer.setInterval(30)
        self._spinner_timer.timeout.connect(self._spin)

        self._empty_container = QWidget(self)
        self._empty_container.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        empty_layout = QVBoxLayout(self._empty_container)
        empty_layout.setContentsMargins(28, 18, 28, 18)
        empty_layout.setSpacing(10)
        empty_layout.addStretch(1)
        self._illustration = QLabel()
        self._illustration.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_layout.addWidget(self._illustration, 0, Qt.AlignmentFlag.AlignHCenter)
        self._empty_title = QLabel("")
        self._empty_title.setObjectName("EmptyTitle")
        self._empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_title.setWordWrap(True)
        empty_layout.addWidget(self._empty_title)
        self._empty_text = QLabel("")
        self._empty_text.setObjectName("EmptyText")
        self._empty_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_text.setWordWrap(True)
        self._empty_text.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        empty_layout.addWidget(self._empty_text, 0, Qt.AlignmentFlag.AlignHCenter)
        self._choose_button = QPushButton("")
        self._choose_button.setObjectName("PrimaryButton")
        self._choose_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._choose_button.setFixedHeight(44)
        self._choose_button.setMinimumWidth(180)
        self._choose_button.clicked.connect(self.choose_clicked.emit)
        empty_layout.addWidget(self._choose_button, 0, Qt.AlignmentFlag.AlignHCenter)
        self._formats_label = QLabel("")
        self._formats_label.setObjectName("EmptyFormats")
        self._formats_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_layout.addWidget(self._formats_label)
        empty_layout.addStretch(1)
        self._load_illustration()
        self._full_layout = QVBoxLayout(self)
        self._full_layout.setContentsMargins(0, 0, 0, 0)
        self._full_layout.addWidget(self._empty_container)

    def _load_illustration(self) -> None:
        filename = "empty_state_light.png" if ui_style.current_theme_name() == "light" else "empty_state.png"
        path = ASSETS_DIR / filename
        pixmap = QPixmap(str(path))
        if pixmap.isNull():
            pixmap = QPixmap(str(ASSETS_DIR / "empty_state.png"))
        if not pixmap.isNull():
            scaled = pixmap.scaled(
                270,
                270,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self._illustration.setPixmap(scaled)
            self._illustration.setFixedSize(scaled.size())
            if self._state == "empty":
                self._illustration.show()
        else:
            self._illustration.hide()

    def _primary_icon_color(self) -> str:
        return ui_style.current_palette().primary_text

    def on_theme_changed(self) -> None:
        self._load_illustration()
        color = self._primary_icon_color()
        self._choose_button.setIcon(svg_icon("upload", color, 17))

    # ---- public state ----------------------------------------------------
    def _update_empty_wrapping(self) -> None:
        width = max(250, min(430, self.width() - 96))
        self._empty_text.setFixedWidth(width)
        self._empty_text.setFixedHeight(max(22, self._empty_text.heightForWidth(width)))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._update_empty_wrapping()

    def set_empty_texts(self, title: str, text: str, button: str, formats: str) -> None:
        self._empty_title.setText(title)
        self._empty_text.setText(text)
        self._choose_button.setText(button)
        self._choose_button.setIcon(svg_icon("upload", self._primary_icon_color(), 17))
        self._formats_label.setText(formats)
        self._update_empty_wrapping()
        if self._state == "empty":
            self._illustration.show()
            self._formats_label.show()

    def set_loading_text(self, text: str) -> None:
        self._loading_text = text
        if self._loading:
            self.update()

    def show_empty(self) -> None:
        self._pixmap = None
        self._state = "empty"
        self._set_loading(False)
        self._illustration.show()
        self._formats_label.show()
        self._empty_container.show()
        self.update()

    def show_error(self, title: str, detail: str, button_text: str) -> None:
        self._pixmap = None
        self._state = "error"
        self._set_loading(False)
        self._empty_title.setText(title)
        self._empty_text.setText(detail)
        self._update_empty_wrapping()
        self._choose_button.setText(button_text)
        self._choose_button.setIcon(svg_icon("upload", self._primary_icon_color(), 17))
        self._illustration.hide()
        self._formats_label.hide()
        self._empty_container.show()
        self.update()

    def set_preview(self, pixmap: QPixmap, mode: str) -> None:
        self._pixmap = pixmap
        self._mode = mode
        self._state = "preview"
        self._set_loading(False)
        self._empty_container.hide()
        self.update()

    def set_mode(self, mode: str) -> None:
        self._mode = mode
        self.update()

    def set_loading(self, loading: bool) -> None:
        self._set_loading(loading)

    def _set_loading(self, loading: bool) -> None:
        self._loading = loading
        if loading:
            self._spinner_timer.start()
            self._empty_container.hide()
        else:
            self._spinner_timer.stop()
        self.update()

    def set_drag_active(self, active: bool) -> None:
        self._drag_active = active
        self.update()

    def _spin(self) -> None:
        self._spinner_angle = (self._spinner_angle + 12) % 360
        self.update()

    # ---- painting --------------------------------------------------------
    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        palette = ui_style.current_palette()
        w, h = self.width(), self.height()
        # Soft dotted background texture.
        painter.setPen(QPen(QColor(*palette.dot_texture), 1.2))
        spacing = 26
        for y in range(18, h, spacing):
            for x in range(18 + ((y // spacing) % 2) * 13, w, spacing):
                painter.drawPoint(x, y)
        # Ambient glow.
        glow = QRadialGradient(QPointF(w * 0.5, h * 0.45), max(w, h) * 0.55)
        glow.setColorAt(0.0, QColor(*palette.preview_glow_1))
        glow.setColorAt(0.55, QColor(*palette.preview_glow_2))
        glow.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.fillRect(self.rect(), QBrush(glow))

        if self._pixmap is not None and not self._pixmap.isNull():
            self._paint_paper(painter, self._pixmap)

        if self._loading:
            self._paint_loading(painter)

        if self._drag_active:
            pen = QPen(QColor(palette.accent_2), 2, Qt.PenStyle.DashLine)
            painter.setPen(pen)
            drag_fill = QColor(palette.accent_2)
            drag_fill.setAlpha(20)
            painter.setBrush(drag_fill)
            painter.drawRoundedRect(QRectF(12, 12, w - 24, h - 24), 16, 16)
        painter.end()

    def _paint_paper(self, painter: QPainter, pixmap: QPixmap) -> None:
        palette = ui_style.current_palette()
        w, h = self.width(), self.height()
        avail = QRectF(38, 26, max(40, w - 76), max(40, h - 52))
        pw, ph = pixmap.width(), pixmap.height()
        if pw <= 0 or ph <= 0:
            return
        thermal = self._mode == "thermal"
        max_w = min(avail.width(), 470)
        scale = min(max_w / pw, avail.height() / ph)
        if thermal and scale >= 1.0:
            # Prefer whole-number magnification for crisp 1-bit thermal dots.
            scale = float(max(1, int(scale)))
        paper_w = max(80.0, pw * scale)
        paper_h = max(60.0, ph * scale)
        x = avail.left() + (avail.width() - paper_w) / 2.0
        y = avail.top() + (avail.height() - paper_h) / 2.0
        if thermal:
            # Keep dot boundaries on integer pixels.
            x, y = round(x), round(y)
            paper_w, paper_h = round(paper_w), round(paper_h)
        rect = QRectF(x, y, paper_w, paper_h)
        teeth = max(8, int(paper_w / 15))
        tooth_h = 7.0
        path = self._paper_path(rect, 10.0, teeth, tooth_h)

        # Soft drop shadow layers.
        shadow_rgb = tuple(palette.paper_shadow)
        for offset, alpha in zip((9, 6, 3), palette.paper_shadow_alphas):
            shadow = QPainterPath()
            shadow.addRoundedRect(rect.translated(1.5, offset), 12, 12)
            painter.fillPath(shadow, QColor(*shadow_rgb, alpha))

        painter.fillPath(path, QColor(palette.paper_fill))
        painter.save()
        painter.setClipPath(path)
        target = QRectF(rect.left(), rect.top(), paper_w, paper_h)
        if thermal:
            # Nearest-neighbour scaling preserves the exact dot pattern; smooth
            # scaling would blur 1-bit dots into grey and misrepresent the print.
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Multiply)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            painter.drawPixmap(target, pixmap, QRectF(pixmap.rect()))
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        else:
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            painter.drawPixmap(target, pixmap, QRectF(pixmap.rect()))
        # Subtle top shadow where the paper leaves the printer.
        top_shadow = QLinearGradient(rect.left(), rect.top(), rect.left(), rect.top() + 26)
        ts = palette.paper_top_shadow
        top_shadow.setColorAt(0.0, QColor(*ts))
        top_shadow.setColorAt(1.0, QColor(ts[0], ts[1], ts[2], 0))
        painter.fillRect(QRectF(rect.left(), rect.top(), paper_w, 26), QBrush(top_shadow))
        painter.restore()
        painter.setPen(QPen(QColor(*palette.paper_border), 1.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)

    @staticmethod
    def _paper_path(rect: QRectF, radius: float, teeth: int, tooth_h: float) -> QPainterPath:
        path = QPainterPath()
        path.moveTo(rect.left() + radius, rect.top())
        path.lineTo(rect.right() - radius, rect.top())
        path.quadTo(rect.right(), rect.top(), rect.right(), rect.top() + radius)
        path.lineTo(rect.right(), rect.bottom())
        step = rect.width() / teeth
        for i in range(teeth):
            right = rect.right() - i * step
            mid = right - step / 2.0
            left = right - step
            path.lineTo(mid, rect.bottom() + tooth_h)
            path.lineTo(left, rect.bottom())
        path.lineTo(rect.left(), rect.top() + radius)
        path.quadTo(rect.left(), rect.top(), rect.left() + radius, rect.top())
        path.closeSubpath()
        return path

    def _paint_loading(self, painter: QPainter) -> None:
        palette = ui_style.current_palette()
        w, h = self.width(), self.height()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(*palette.loading_overlay))
        painter.drawRoundedRect(QRectF(0, 0, w, h), 14, 14)
        cx, cy = w / 2.0, h / 2.0 - 12
        rect = QRectF(cx - 16, cy - 16, 32, 32)
        pen = QPen(QColor(palette.accent_2), 3.2)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawArc(rect, int(self._spinner_angle * 16), 250 * 16)
        painter.setPen(QColor(palette.loading_text))
        font = QFont(self.font())
        font.setPointSize(10)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.drawText(
            QRectF(20, cy + 26, w - 40, 30),
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
            self._loading_text,
        )
