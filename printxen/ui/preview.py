"""Live preview panel: thermal paper / original image with crisp pixel scaling."""
from __future__ import annotations

import base64

import flet as ft

from ..i18n import tr
from . import style
from .components import (
    W600,
    W700,
    ActionButton,
    IconAction,
    Segmented,
    chip,
    icon_badge,
    is_mounted,
)

PAPER_BLUE = "#F7F7F2"


def _data_uri(png: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(png).decode("ascii")


class PreviewPanel:
    """Preview card used both in the desktop left column and the mobile screen."""

    def __init__(
        self,
        page: ft.Page,
        palette: style.Theme,
        lang: str,
        *,
        compact: bool = False,
        on_choose=None,
        on_tab=None,
        on_page_delta=None,
        on_replace=None,
        on_remove=None,
    ) -> None:
        self.page = page
        self.palette = palette
        self.lang = lang
        self.compact = compact
        self._on_choose = on_choose
        self._on_tab = on_tab
        self._on_page_delta = on_page_delta
        self._on_replace = on_replace
        self._on_remove = on_remove

        self.mode = "thermal"
        self.state = "empty"  # empty | loading | error | preview
        self._thermal: tuple[bytes, int, int] | None = None
        self._source: tuple[bytes, int, int] | None = None
        self._error: tuple[str, str] = ("", "")
        self._file_name = ""
        self._file_meta = ""
        self._page_text = ""
        self._pages_visible = False
        self._can_prev = False
        self._can_next = False
        self._info_text = ""
        self._info_visible = False
        self._note_visible = False
        self._footer_visible = False
        self._viewport = (0.0, 0.0)

        # ---- header --------------------------------------------------------
        self.tabs = Segmented(
            palette,
            [tr(lang, "preview.tab.thermal"), tr(lang, "preview.tab.original")],
            on_change=self._handle_tab,
            current=0,
            font_size=11,
        )
        self.badge = chip(
            palette,
            tr(lang, "preview.badge"),
            bgcolor=palette.badge_bg,
            color=palette.badge_text,
            border=palette.badge_border,
            size=9,
            weight=W700,
            icon=ft.Icons.BOLT,
            icon_size=12,
            padding_h=8,
            padding_v=3,
            radius=8,
        )
        self.info_chip = chip(palette, "")
        self.info_chip.visible = False
        header = ft.Row(
            controls=[
                self.tabs.control,
                ft.Container(expand=True),
                self.badge,
            ],
            spacing=8,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

        # ---- paper area ----------------------------------------------------
        self.paper_area = ft.Container(
            expand=not compact,
            height=300 if compact else None,
            bgcolor=palette.preview_panel,
            border=ft.Border.all(1, palette.preview_panel_border),
            border_radius=18,
            alignment=ft.Alignment.CENTER,
            clip_behavior=ft.ClipBehavior.HARD_EDGE,
            on_size_change=self._handle_size_change,
            size_change_interval=120,
        )

        # ---- footer --------------------------------------------------------
        self.prev_button = IconAction(
            palette,
            ft.Icons.CHEVRON_LEFT_ROUNDED,
            on_click=lambda: self._page_delta(-1),
            size=32,
            icon_size=20,
        )
        self.next_button = IconAction(
            palette,
            ft.Icons.CHEVRON_RIGHT_ROUNDED,
            on_click=lambda: self._page_delta(1),
            size=32,
            icon_size=20,
        )
        self.page_label = ft.Text("", size=12, color=palette.muted)
        self.file_name = ft.Text(
            "", size=13, weight=W600, color=palette.file_name, max_lines=1,
            overflow=ft.TextOverflow.ELLIPSIS, expand=True,
        )
        self.file_meta = ft.Text("", size=12, color=palette.muted)
        self.replace_button = ActionButton(
            palette, tr(lang, "preview.file.replace"), kind="secondary",
            on_click=self._replace, height=36, font_size=12, padding_h=14,
        )
        self.remove_button = ActionButton(
            palette, tr(lang, "preview.file.remove"), kind="ghost",
            on_click=self._remove, height=36, font_size=12, padding_h=12,
        )
        self.footer = ft.Row(
            controls=[
                self.prev_button.control,
                self.page_label,
                self.next_button.control,
                self.file_name,
                self.file_meta,
                self.replace_button.control,
                self.remove_button.control,
            ],
            spacing=8,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            visible=False,
        )
        self.note = ft.Text(
            tr(lang, "preview.truth_note"), size=11, color=palette.muted, visible=False
        )

        self.control = ft.Container(
            content=ft.Column(
                controls=[header, self.info_chip, self.paper_area, self.footer, self.note],
                spacing=10,
                expand=True,
            ),
            bgcolor=palette.card,
            border=ft.Border.all(1, palette.border),
            border_radius=22,
            padding=16 if compact else 18,
            expand=not compact,
        )
        self._refresh()

    # ---- callbacks ---------------------------------------------------------
    def _handle_tab(self, index: int) -> None:
        self.mode = "original" if index == 1 else "thermal"
        if self._on_tab is not None:
            self._on_tab(self.mode)
        self._refresh()
        self._update_self()

    def _page_delta(self, delta: int) -> None:
        if self._on_page_delta is not None:
            self._on_page_delta(delta)

    def _replace(self) -> None:
        if self._on_replace is not None:
            self._on_replace()

    def _remove(self) -> None:
        if self._on_remove is not None:
            self._on_remove()

    def _handle_size_change(self, event) -> None:
        width = float(getattr(event, "width", 0) or 0)
        height = float(getattr(event, "height", 0) or 0)
        if width <= 0 or height <= 0:
            return
        if abs(width - self._viewport[0]) < 2 and abs(height - self._viewport[1]) < 2:
            return
        self._viewport = (width, height)
        if self.state == "preview":
            self._refresh_surface()
            self._update_self()

    def _update_self(self) -> None:
        if is_mounted(self.paper_area):
            try:
                self.paper_area.update()
                self.footer.update()
                self.info_chip.update()
                self.note.update()
            except Exception:
                pass

    # ---- public API --------------------------------------------------------
    def retranslate(self, lang: str) -> None:
        self.lang = lang
        self.tabs.set_label(0, tr(lang, "preview.tab.thermal"))
        self.tabs.set_label(1, tr(lang, "preview.tab.original"))
        self.badge._label.value = tr(lang, "preview.badge")  # type: ignore[attr-defined]
        self.replace_button.set_text(tr(lang, "preview.file.replace"))
        self.remove_button.set_text(tr(lang, "preview.file.remove"))
        self.note.value = tr(lang, "preview.truth_note")
        self._refresh()

    def show_empty(self) -> None:
        self.state = "empty"
        self._refresh()

    def show_loading(self, text: str) -> None:
        self._loading_text = text
        self.state = "loading"
        self._refresh()

    def show_error(self, title: str, detail: str) -> None:
        self._error = (title, detail)
        self.state = "error"
        self._refresh()

    def set_result(self, thermal_png: bytes, thermal_w: int, thermal_h: int,
                   source_png: bytes, source_w: int, source_h: int) -> None:
        self._thermal = (thermal_png, int(thermal_w), int(thermal_h))
        self._source = (source_png, int(source_w), int(source_h))
        self.state = "preview"
        self._refresh()

    def set_mode(self, mode: str) -> None:
        self.mode = "original" if mode == "original" else "thermal"
        self.tabs.set_current(1 if self.mode == "original" else 0)
        self._refresh()

    def set_file(self, name: str, meta: str) -> None:
        self._file_name = name
        self._file_meta = meta
        self._footer_visible = bool(name)
        self.file_name.value = name
        self.file_name.tooltip = name or None
        self.file_meta.value = meta
        self.footer.visible = self._footer_visible

    def set_pages(self, visible: bool, text: str, can_prev: bool, can_next: bool) -> None:
        self._pages_visible = visible
        self._page_text = text
        self._can_prev = can_prev
        self._can_next = can_next
        self.page_label.value = text
        self.page_label.visible = visible
        self.prev_button.control.visible = visible
        self.next_button.control.visible = visible
        self.prev_button.set_enabled(can_prev)
        self.next_button.set_enabled(can_next)

    def set_info(self, text: str, visible: bool) -> None:
        self._info_text = text
        self._info_visible = visible
        self.info_chip._label.value = text  # type: ignore[attr-defined]
        self.info_chip.visible = visible

    def set_note_visible(self, visible: bool) -> None:
        self._note_visible = visible
        self.note.visible = visible

    def set_mobile_height(self, height: float) -> None:
        if self.compact:
            self.paper_area.height = max(220, height)

    def set_drag_active(self, active: bool) -> None:
        """Highlight the preview surface while a file is dragged over it."""
        p = self.palette
        self.paper_area.border = ft.Border.all(2, p.accent_2) if active else ft.Border.all(1, p.preview_panel_border)
        self.paper_area.bgcolor = p.segment_checked_bg if active else p.preview_panel

    # ---- rendering ---------------------------------------------------------
    def _current_image(self) -> tuple[bytes, int, int] | None:
        return self._source if self.mode == "original" else self._thermal

    def _refresh(self) -> None:
        self.footer.visible = self._footer_visible
        self.note.visible = self._note_visible
        self.info_chip.visible = self._info_visible
        self._refresh_surface()

    def _refresh_surface(self) -> None:
        if self.state == "preview":
            image = self._current_image()
            if image is None:
                self.paper_area.content = self._build_loading()
            else:
                self.paper_area.content = self._build_paper(image)
        elif self.state == "loading":
            self.paper_area.content = self._build_loading()
        elif self.state == "error":
            self.paper_area.content = self._build_empty(error=True)
        else:
            self.paper_area.content = self._build_empty(error=False)

    def _build_loading(self) -> ft.Control:
        p = self.palette
        return ft.Column(
            controls=[
                ft.ProgressRing(width=34, height=34, stroke_width=3, color=p.accent),
                ft.Text(
                    getattr(self, "_loading_text", None) or tr(self.lang, "preview.loading"),
                    size=12, color=p.loading_text, text_align=ft.TextAlign.CENTER,
                ),
            ],
            spacing=14,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            alignment=ft.MainAxisAlignment.CENTER,
            tight=True,
        )

    def _build_empty(self, *, error: bool) -> ft.Control:
        p = self.palette
        lang = self.lang
        if error:
            title_text = self._error[0] or tr(lang, "preview.error.title")
            body_text = self._error[1]
            button_text = tr(lang, "preview.empty.button")
        else:
            title_text = tr(lang, "preview.empty.title")
            body_text = tr(lang, "preview.empty.text")
            button_text = tr(lang, "preview.empty.button")
        controls: list[ft.Control] = []
        if not error:
            illustration = "empty_state_light.png" if p.name == "light" else "empty_state.png"
            controls.append(
                ft.Image(
                    src=illustration,
                    width=150 if self.compact else 240,
                    height=150 if self.compact else 240,
                    fit=ft.BoxFit.CONTAIN,
                )
            )
        else:
            controls.append(icon_badge(p, ft.Icons.ERROR_OUTLINE_ROUNDED, 56, 28))
        controls.append(
            ft.Text(
                title_text, size=18, weight=W700, color=p.empty_title,
                text_align=ft.TextAlign.CENTER,
            )
        )
        controls.append(
            ft.Text(
                body_text, size=12, color=p.empty_text, text_align=ft.TextAlign.CENTER,
                width=380 if not self.compact else 300,
            )
        )
        button = ActionButton(
            p, button_text, icon=ft.Icons.UPLOAD_FILE_ROUNDED, on_click=self._choose,
            height=44, width=None, font_size=13,
        )
        controls.append(ft.Container(content=button.control, padding=ft.Padding.only(top=4)))
        if not error:
            controls.append(
                ft.Text(tr(lang, "preview.empty.formats"), size=11, color=p.empty_formats,
                        text_align=ft.TextAlign.CENTER)
            )
        return ft.Container(
            content=ft.Column(
                controls=controls,
                spacing=8 if self.compact else 10,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                alignment=ft.MainAxisAlignment.CENTER,
                tight=True,
            ),
            padding=ft.Padding.symmetric(horizontal=16, vertical=10 if self.compact else 16),
            alignment=ft.Alignment.CENTER,
            expand=True,
        )

    def _choose(self) -> None:
        if self._on_choose is not None:
            self._on_choose()

    def _display_size(self, image_w: int, image_h: int) -> tuple[int, int]:
        vw, vh = self._viewport
        if vw <= 0 or vh <= 0:
            vw, vh = (360.0, 360.0) if self.compact else (460.0, 520.0)
        pad = 18 if self.compact else 34
        avail_w = max(40.0, vw - pad * 2)
        avail_h = max(40.0, vh - pad * 2)
        scale = min(avail_w / image_w, avail_h / image_h)
        if self.mode != "original":
            max_w = 470.0
            scale = min(scale, max_w / image_w)
            if scale >= 1.0:
                # Whole-number magnification keeps 1-bit thermal dots crisp.
                scale = float(max(1, int(scale)))
        return max(1, round(image_w * scale)), max(1, round(image_h * scale))

    def _build_paper(self, image: tuple[bytes, int, int]) -> ft.Control:
        png, image_w, image_h = image
        width, height = self._display_size(image_w, image_h)
        thermal = self.mode != "original"
        p = self.palette
        img = ft.Image(
            src=_data_uri(png),
            width=width,
            height=height,
            fit=ft.BoxFit.FILL,
            filter_quality=ft.FilterQuality.NONE if thermal else ft.FilterQuality.MEDIUM,
            gapless_playback=True,
        )
        shadow_color = ft.Colors.with_opacity(0.38 if p.name == "dark" else 0.22, p.paper_shadow)
        paper = ft.Container(
            content=img,
            bgcolor=p.paper_fill,
            border=ft.Border.all(1, p.paper_border),
            border_radius=4,
            clip_behavior=ft.ClipBehavior.HARD_EDGE,
            shadow=ft.BoxShadow(
                blur_radius=30, spread_radius=0, color=shadow_color,
                offset=ft.Offset(0, 10),
            ),
        )
        return ft.Container(
            content=paper,
            alignment=ft.Alignment.CENTER,
            padding=ft.Padding.all(0),
            expand=True,
        )
