"""PrintXen entry point for Flet (`flet run`, `flet build windows`, `flet build apk`)."""
from __future__ import annotations

import flet as ft

from printxen.app import main as app_main


def main(page: ft.Page) -> None:
    app_main(page)


if __name__ == "__main__":
    ft.run(main)
