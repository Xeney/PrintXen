"""Reusable Flet building blocks for the PrintXen interface."""
from __future__ import annotations

from collections.abc import Callable, Iterable

import flet as ft

from .style import Theme

W500 = ft.FontWeight.W_500
W600 = ft.FontWeight.W_600
W700 = ft.FontWeight.W_700


# ---------------------------------------------------------------------------
# Typography helpers
# ---------------------------------------------------------------------------
def label(text: str, *, size: float = 12, color: str = "#FFFFFF", weight=None, **kwargs) -> ft.Text:
    return ft.Text(text, size=size, color=color, weight=weight, **kwargs)


def is_mounted(control) -> bool:
    """True when ``control`` is attached to a page (Flet raises otherwise)."""
    try:
        return control.page is not None
    except RuntimeError:
        return False


def hint(palette: Theme, text: str, *, visible: bool = True) -> ft.Text:
    return ft.Text(text, size=11, color=palette.muted, visible=visible)


def section_title(palette: Theme, text: str) -> ft.Text:
    return ft.Text(text, size=14, weight=W600, color=palette.section_title)


def icon_badge(palette: Theme, icon, size: float = 34, icon_size: float = 18) -> ft.Container:
    return ft.Container(
        content=ft.Icon(icon, size=icon_size, color=palette.icon_color),
        width=size,
        height=size,
        alignment=ft.Alignment.CENTER,
        bgcolor=palette.icon_badge_bg,
        border=ft.Border.all(1, palette.icon_badge_border),
        border_radius=size / 2,
    )


def section_header(palette: Theme, icon, title: str, trailing=None, *, badge: bool = True) -> ft.Row:
    controls = []
    if icon is not None:
        controls.append(
            icon_badge(palette, icon, 32, 17) if badge else ft.Icon(icon, size=18, color=palette.icon_color)
        )
    controls.append(ft.Text(title, size=14, weight=W600, color=palette.section_title))
    controls.append(ft.Container(expand=True))
    if trailing is not None:
        controls.append(trailing)
    return ft.Row(controls=controls, spacing=9, vertical_alignment=ft.CrossAxisAlignment.CENTER)


# ---------------------------------------------------------------------------
# Cards
# ---------------------------------------------------------------------------
def card(palette: Theme, content, *, soft: bool = False, padding: float | None = None, expand: bool = False,
         col=None, bgcolor: str | None = None, border_color: str | None = None) -> ft.Container:
    return ft.Container(
        content=content,
        bgcolor=bgcolor or (palette.card_soft if soft else palette.card),
        border=ft.Border.all(1, border_color or (palette.border_soft if soft else palette.border)),
        border_radius=20 if not soft else 16,
        padding=padding if padding is not None else (16 if soft else 18),
        expand=expand,
        col=col,
    )


def divider(palette: Theme) -> ft.Container:
    return ft.Container(height=1, bgcolor=palette.divider)


# ---------------------------------------------------------------------------
# Buttons
# ---------------------------------------------------------------------------
class ActionButton:
    """Gradient primary / outlined secondary / ghost / danger button."""

    def __init__(
        self,
        palette: Theme,
        text: str = "",
        *,
        icon=None,
        on_click: Callable | None = None,
        kind: str = "primary",
        height: float = 44,
        width: float | None = None,
        expand: bool = False,
        font_size: float = 13,
        padding_h: float = 18,
    ) -> None:
        self.palette = palette
        self.kind = kind
        self._on_click = on_click
        self._enabled = True
        self._height = height
        self._expand = expand
        self._icon = ft.Icon(icon, size=17) if icon is not None else None
        self._text = ft.Text(text, size=font_size, weight=W600)
        self.control = ft.Container(
            content=ft.Row(
                controls=[c for c in (self._icon, self._text) if c is not None],
                spacing=8,
                alignment=ft.MainAxisAlignment.CENTER,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                tight=True,
            ),
            height=height,
            width=width,
            expand=expand,
            alignment=ft.Alignment.CENTER,
            border_radius=12,
            padding=ft.Padding.symmetric(horizontal=padding_h),
            on_click=self._handle_click,
            ink=True,
        )
        self._apply()

    def _handle_click(self, _event=None) -> None:
        if self._enabled and self._on_click is not None:
            self._on_click()

    def _apply(self) -> None:
        p = self.palette
        enabled = self._enabled
        kind = self.kind
        if kind == "primary":
            self.control.gradient = (
                ft.LinearGradient(
                    begin=ft.Alignment.CENTER_LEFT,
                    end=ft.Alignment.CENTER_RIGHT,
                    colors=[p.primary_start, p.primary_end],
                )
                if enabled
                else None
            )
            self.control.bgcolor = None if enabled else p.primary_disabled_bg
            self.control.border = None
            text_color = p.primary_text if enabled else p.primary_disabled_text
        elif kind == "secondary":
            self.control.gradient = None
            self.control.bgcolor = p.secondary_bg if enabled else p.secondary_disabled_bg
            self.control.border = ft.Border.all(
                1, p.secondary_border if enabled else p.secondary_disabled_border
            )
            text_color = p.secondary_text if enabled else p.secondary_disabled_text
        elif kind == "danger":
            self.control.gradient = None
            self.control.bgcolor = p.danger_bg
            self.control.border = ft.Border.all(1, p.danger_border if enabled else p.border_soft)
            text_color = p.danger_text if enabled else p.danger_disabled_text
        else:  # ghost
            self.control.gradient = None
            self.control.bgcolor = None
            self.control.border = None
            text_color = p.ghost_text if enabled else p.ghost_disabled
        self._text.color = text_color
        if self._icon is not None:
            self._icon.color = text_color
        self.control.opacity = 1.0 if enabled or kind == "primary" else 0.6
        self.control.on_click = self._handle_click if enabled else None
        self.control.ink = enabled

    def set_text(self, text: str) -> None:
        self._text.value = text

    def set_icon(self, icon) -> None:
        if self._icon is not None:
            self._icon.icon = icon

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = bool(enabled)
        self._apply()

    @property
    def enabled(self) -> bool:
        return self._enabled

    @property
    def text(self) -> str:
        return self._text.value or ""

    def set_visible(self, visible: bool) -> None:
        self.control.visible = bool(visible)


class IconAction:
    """Small square icon button (page navigation, close, etc.)."""

    def __init__(self, palette: Theme, icon, *, on_click: Callable | None = None, size: float = 34,
                 icon_size: float = 18, tooltip: str | None = None, bgcolor: str | None = None) -> None:
        self.palette = palette
        self._on_click = on_click
        self._enabled = True
        self._icon = ft.Icon(icon, size=icon_size, color=palette.ghost_text)
        self.control = ft.Container(
            content=self._icon,
            width=size,
            height=size,
            alignment=ft.Alignment.CENTER,
            border_radius=10,
            bgcolor=bgcolor,
            on_click=self._handle_click,
            ink=True,
            tooltip=tooltip,
        )

    def _handle_click(self, _event=None) -> None:
        if self._enabled and self._on_click is not None:
            self._on_click()

    @property
    def enabled(self) -> bool:
        return self._enabled

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = bool(enabled)
        self._icon.color = self.palette.ghost_text if enabled else self.palette.ghost_disabled
        self.control.on_click = self._handle_click if enabled else None
        self.control.ink = enabled


# ---------------------------------------------------------------------------
# Segmented control
# ---------------------------------------------------------------------------
class Segmented:
    def __init__(
        self,
        palette: Theme,
        labels: Iterable[str] = (),
        *,
        on_change: Callable[[int], None] | None = None,
        current: int = 0,
        expand: bool = False,
        font_size: float = 12,
        padding_h: float = 14,
    ) -> None:
        self.palette = palette
        self._on_change = on_change
        self._expand = expand
        self._font_size = font_size
        self._padding_h = padding_h
        self._labels: list[str] = []
        self._buttons: list[ft.Container] = []
        self._texts: list[ft.Text] = []
        self._current = 0
        self._row = ft.Row(spacing=2, tight=True)
        self.control = ft.Container(
            content=self._row,
            bgcolor=palette.segmented_bg,
            border=ft.Border.all(1, palette.segmented_border),
            border_radius=12,
            padding=3,
        )
        if labels:
            self.set_items(list(labels), current)

    def set_items(self, labels: list[str], current: int = 0) -> None:
        self._labels = list(labels)
        self._buttons = []
        self._texts = []
        self._row.controls = []
        for index, text in enumerate(self._labels):
            label_text = ft.Text(
                text, size=self._font_size, weight=W600, color=self.palette.segment_text, no_wrap=True
            )
            button = ft.Container(
                content=label_text,
                padding=ft.Padding.symmetric(horizontal=self._padding_h, vertical=8),
                border_radius=9,
                alignment=ft.Alignment.CENTER,
                on_click=lambda _e, i=index: self._click(i),
                ink=True,
                expand=self._expand,
            )
            self._buttons.append(button)
            self._texts.append(label_text)
            self._row.controls.append(button)
        self._current = max(0, min(current, max(0, len(self._buttons) - 1)))
        self._apply()

    def _apply(self) -> None:
        for index, button in enumerate(self._buttons):
            active = index == self._current
            button.bgcolor = self.palette.segment_checked_bg if active else None
            self._texts[index].color = (
                self.palette.segment_checked_text if active else self.palette.segment_text
            )

    def _click(self, index: int) -> None:
        changed = index != self._current
        self._current = index
        self._apply()
        if self._on_change is not None:
            self._on_change(index)
        if not changed and is_mounted(self.control):
            self.control.update()

    def set_label(self, index: int, text: str) -> None:
        if 0 <= index < len(self._texts):
            self._labels[index] = text
            self._texts[index].value = text

    def set_current(self, index: int, *, emit: bool = False) -> None:
        if not (0 <= index < len(self._buttons)):
            return
        self._current = index
        self._apply()
        if emit and self._on_change is not None:
            self._on_change(index)

    def current(self) -> int:
        return self._current


# ---------------------------------------------------------------------------
# Sliders / toggles
# ---------------------------------------------------------------------------
class SliderRow:
    def __init__(
        self,
        palette: Theme,
        title: str = "",
        minimum: int = 0,
        maximum: int = 100,
        value: int = 0,
        *,
        formatter: Callable[[int], str] | None = None,
        hint_text: str = "",
        on_change: Callable[[int], None] | None = None,
        compact: bool = False,
    ) -> None:
        self.palette = palette
        self._minimum = int(minimum)
        self._maximum = int(maximum)
        self._formatter = formatter or (lambda v: str(v))
        self._on_change = on_change
        self._value = self._clamp(value)
        self._title = ft.Text(title, size=12, weight=W500, color=palette.field_label)
        self._value_text = ft.Text(
            self._formatter(self._value), size=12, weight=W700, color=palette.value_label
        )
        self._hint = ft.Text(hint_text, size=11, color=palette.muted, visible=bool(hint_text))
        self.slider = ft.Slider(
            min=self._minimum,
            max=self._maximum,
            value=self._value,
            divisions=max(1, self._maximum - self._minimum),
            active_color=palette.accent,
            inactive_color=palette.slider_groove,
            thumb_color=palette.slider_handle_bg,
            on_change=self._handle_change,
            label="{value}",
        )
        self.control = ft.Column(
            controls=[
                ft.Row(
                    controls=[self._title, ft.Container(expand=True), self._value_text],
                    spacing=8,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                ft.Container(content=self.slider, padding=ft.Padding.symmetric(horizontal=0, vertical=0)),
                self._hint,
            ],
            spacing=0 if compact else 2,
            tight=True,
        )
        self._enabled = True

    def _clamp(self, value) -> int:
        try:
            number = round(float(value))
        except (TypeError, ValueError):
            number = self._minimum
        return max(self._minimum, min(self._maximum, number))

    def _handle_change(self, event) -> None:
        raw = event.control.value if getattr(event, "control", None) is not None else event
        value = self._clamp(raw)
        if value == self._value:
            return
        self._value = value
        self._value_text.value = self._formatter(value)
        if self._on_change is not None:
            self._on_change(value)
        if is_mounted(self.control):
            self.control.update()

    def set_texts(self, title: str, formatter: Callable[[int], str] | None = None, hint_text: str | None = None) -> None:
        self._title.value = title
        if formatter is not None:
            self._formatter = formatter
        if hint_text is not None:
            self._hint.value = hint_text
            self._hint.visible = bool(hint_text)
        self._value_text.value = self._formatter(self._value)

    def value(self) -> int:
        return self._value

    def set_value(self, value: int) -> None:
        value = self._clamp(value)
        self._value = value
        self.slider.value = value
        self._value_text.value = self._formatter(value)

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = bool(enabled)
        self.slider.disabled = not enabled
        self.slider.active_color = self.palette.accent if enabled else self.palette.slider_disabled_bg
        self.slider.inactive_color = (
            self.palette.slider_groove if enabled else self.palette.slider_disabled_bg
        )
        self.slider.thumb_color = (
            self.palette.slider_handle_bg if enabled else self.palette.slider_disabled_handle
        )
        self.control.opacity = 1.0 if enabled else 0.65


class ToggleRow:
    def __init__(
        self,
        palette: Theme,
        label_text: str = "",
        value: bool = False,
        *,
        hint_text: str = "",
        on_change: Callable[[bool], None] | None = None,
        label_size: float = 12,
    ) -> None:
        self.palette = palette
        self._on_change = on_change
        self._enabled = True
        self._label = ft.Text(label_text, size=label_size, weight=W500, color=palette.field_label, expand=True)
        self.switch = ft.Switch(
            value=bool(value),
            on_change=self._handle_change,
            active_color="#FFFFFF",
            active_track_color=palette.accent,
            inactive_thumb_color=palette.toggle_knob,
            inactive_track_color=palette.toggle_off,
        )
        row = ft.Row(
            controls=[self._label, self.switch],
            spacing=10,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        controls = [row]
        self._hint = ft.Text(hint_text, size=11, color=palette.muted, visible=bool(hint_text))
        if hint_text:
            controls.append(self._hint)
        self.control = ft.Column(controls=controls, spacing=2, tight=True)

    def _handle_change(self, _event=None) -> None:
        if self._on_change is not None:
            self._on_change(bool(self.switch.value))

    def value(self) -> bool:
        return bool(self.switch.value)

    def set_value(self, value: bool) -> None:
        self.switch.value = bool(value)

    def set_texts(self, label_text: str, hint_text: str | None = None) -> None:
        self._label.value = label_text
        if hint_text is not None:
            self._hint.value = hint_text
            self._hint.visible = bool(hint_text)

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = bool(enabled)
        self.switch.disabled = not enabled
        self.control.opacity = 1.0 if enabled else 0.6


# ---------------------------------------------------------------------------
# Status pill / chip
# ---------------------------------------------------------------------------
class StatusPill:
    def __init__(self, palette: Theme, text: str = "", state: str = "offline") -> None:
        self.palette = palette
        self._dot = ft.Container(width=7, height=7, border_radius=4)
        self._text = ft.Text(text, size=11, weight=W600, color=palette.status_text)
        self.control = ft.Container(
            content=ft.Row(
                controls=[self._dot, self._text],
                spacing=7,
                tight=True,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            padding=ft.Padding.symmetric(horizontal=11, vertical=5),
            border_radius=16,
            border=ft.Border.all(1, palette.status_border),
            bgcolor=palette.status_bg,
        )
        self.set(text, state)

    def set(self, text: str, state: str = "offline") -> None:
        p = self.palette
        colors = {
            "connected": (p.status_dot_connected, p.status_connected_bg, p.status_connected_border),
            "busy": (p.status_dot_busy, p.status_busy_bg, p.status_busy_border),
            "error": (p.status_dot_error, p.status_error_bg, p.status_error_border),
            "offline": (p.status_dot_offline, p.status_bg, p.status_border),
        }
        dot, bg, border = colors.get(state, colors["offline"])
        self._dot.bgcolor = dot
        self._text.value = text
        self.control.bgcolor = bg
        self.control.border = ft.Border.all(1, border)

    @property
    def text(self) -> str:
        return self._text.value or ""


def chip(palette: Theme, text: str, *, bgcolor: str | None = None, color: str | None = None,
         border: str | None = None, size: float = 11, weight=None, padding_h: float = 9,
         padding_v: float = 4, radius: float = 9, icon=None, icon_size: float = 13) -> ft.Container:
    controls = []
    if icon is not None:
        controls.append(ft.Icon(icon, size=icon_size, color=color or palette.info_chip_text))
    text_control = ft.Text(text, size=size, color=color or palette.info_chip_text, weight=weight)
    controls.append(text_control)
    container = ft.Container(
        content=ft.Row(controls=controls, spacing=5, tight=True, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        bgcolor=bgcolor or palette.info_chip_bg,
        border=ft.Border.all(1, border or palette.info_chip_border),
        border_radius=radius,
        padding=ft.Padding.symmetric(horizontal=padding_h, vertical=padding_v),
    )
    container._label = text_control  # type: ignore[attr-defined]
    return container


# ---------------------------------------------------------------------------
# Snack bar toast
# ---------------------------------------------------------------------------
def show_toast(page: ft.Page, palette: Theme, message: str, kind: str = "info") -> None:
    import datetime

    if kind == "success":
        icon, color, bg = ft.Icons.CHECK_CIRCLE_ROUNDED, palette.success, palette.status_connected_bg
    elif kind == "error":
        icon, color, bg = ft.Icons.ERROR_OUTLINE_ROUNDED, palette.danger, palette.danger_bg
    else:
        icon, color, bg = ft.Icons.INFO_OUTLINE_ROUNDED, palette.accent_2, palette.card_soft
    snack = ft.SnackBar(
        content=ft.Row(
            controls=[
                ft.Icon(icon, size=18, color=color),
                ft.Text(message, size=12, weight=W600, color=palette.text, expand=True),
            ],
            spacing=10,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        bgcolor=bg,
        behavior=ft.SnackBarBehavior.FLOATING,
        shape=ft.RoundedRectangleBorder(radius=12),
        margin=12,
        duration=datetime.timedelta(milliseconds=3400),
        show_close_icon=False,
    )
    try:
        page.show_dialog(snack)
    except Exception:
        pass
