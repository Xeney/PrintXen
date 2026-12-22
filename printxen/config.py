"""Persistent application preferences."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any

from platformdirs import user_config_path

from .i18n import normalize_language

APP_DIR_NAME = "PrintXen"
CONFIG_FILENAME = "settings.json"
DEFAULT_MODEL_KEY = "gt01"
THEME_VALUES = ("dark", "light")

# Directory chosen at runtime by the host UI (on Android the app's private
# files directory is only known once the Flet page has started).
_runtime_config_dir: Path | None = None


def set_config_dir(path: str | Path | None) -> None:
    """Point settings persistence at a writable directory (mobile/portable use)."""
    global _runtime_config_dir
    _runtime_config_dir = Path(path) if path else None


def normalize_theme(value: object) -> str:
    text = str(value or "").strip().lower()
    return text if text in THEME_VALUES else "dark"


@dataclass
class AppConfig:
    language: str = "ru"
    theme: str = "dark"
    model_key: str = DEFAULT_MODEL_KEY
    paper_preset_key: str | None = None
    image_mode: str = "atkinson"
    blackening: int = 3
    feed_padding: int = 12
    rotate_90: bool = False
    trim_side_margins: bool = True
    trim_top_bottom_margins: bool = True
    brightness: int = 0
    contrast: int = 0
    sharpness: int = 0
    gamma: int = 0
    black_point: int = 0
    white_point: int = 0
    invert: bool = False
    autocontrast: bool = False
    pdf_pages: str = ""
    pdf_gap_mm: int = 5
    text_columns: int = 0
    text_wrap: bool = True
    last_dir: str = ""

    def normalized(self) -> AppConfig:
        return AppConfig(
            language=normalize_language(self.language),
            theme=normalize_theme(self.theme),
            model_key=str(self.model_key or DEFAULT_MODEL_KEY),
            paper_preset_key=(
                None if self.paper_preset_key in (None, "") else str(self.paper_preset_key)
            ),
            image_mode=str(self.image_mode or "atkinson"),
            blackening=_clamp_int(self.blackening, 1, 5, 3),
            feed_padding=_clamp_int(self.feed_padding, 0, 40, 12),
            rotate_90=bool(self.rotate_90),
            trim_side_margins=bool(self.trim_side_margins),
            trim_top_bottom_margins=bool(self.trim_top_bottom_margins),
            brightness=_clamp_int(self.brightness, -50, 50, 0),
            contrast=_clamp_int(self.contrast, -50, 50, 0),
            sharpness=_clamp_int(self.sharpness, 0, 100, 0),
            gamma=_clamp_int(self.gamma, -50, 50, 0),
            black_point=_clamp_int(self.black_point, 0, 60, 0),
            white_point=_clamp_int(self.white_point, 0, 60, 0),
            invert=bool(self.invert),
            autocontrast=bool(self.autocontrast),
            pdf_pages=str(self.pdf_pages or "").strip(),
            pdf_gap_mm=_clamp_int(self.pdf_gap_mm, 0, 30, 5),
            text_columns=_clamp_int(self.text_columns, 0, 80, 0),
            text_wrap=bool(self.text_wrap),
            last_dir=str(self.last_dir or ""),
        )

    def copy(self) -> AppConfig:
        return AppConfig(**asdict(self))

    def to_dict(self) -> dict[str, Any]:
        return asdict(self.normalized())


def _clamp_int(value: Any, minimum: int, maximum: int, default: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, number))


def default_config_path() -> Path:
    override = os.environ.get("PRINTXEN_CONFIG_DIR")
    if override:
        return Path(override) / CONFIG_FILENAME
    if _runtime_config_dir is not None:
        return _runtime_config_dir / CONFIG_FILENAME
    return user_config_path(APP_DIR_NAME, appauthor=False) / CONFIG_FILENAME


def load_config(path: Path | None = None) -> AppConfig:
    config_path = path or default_config_path()
    try:
        raw = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return AppConfig()
    if not isinstance(raw, dict):
        return AppConfig()
    known = {item.name for item in fields(AppConfig)}
    values = {key: value for key, value in raw.items() if key in known}
    try:
        return AppConfig(**values).normalized()
    except TypeError:
        return AppConfig()


def save_config(config: AppConfig, path: Path | None = None) -> None:
    config_path = path or default_config_path()
    try:
        config_path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = config_path.with_name(config_path.name + ".tmp")
        temp_path.write_text(
            json.dumps(config.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        os.replace(temp_path, config_path)
    except OSError:
        # Preference persistence must never break printing.
        pass
