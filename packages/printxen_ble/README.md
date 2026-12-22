# printxen-ble

Локальное Flet-расширение PrintXen для Android: нативный Bluetooth LE (через
`flutter_blue_plus`) и рендеринг страниц PDF (через `pdfx`).

Пакет не публикуется и не входит в зависимости Windows-сборки. Скрипт
`tools/build_apk.py` (через `tools/flet_build.py`) собирает из этой папки
wheel, кладёт его в ASCII-площадку сборки и добавляет зависимость только в
`pyproject.toml` Android-этапа.

Состав:

- `printxen_ble/` — Python-контрол `PrintXenBle` (Flet-сервис с методами
  `status`, `scan`, `connect`, `start_notify`, `write_characteristic`,
  `pdf_open`, `pdf_render` и событиями `on_notification` / `on_disconnected`);
- `flutter/printxen_ble/` — Dart-расширение Flet (`Extension`, сервис
  `PrintXenBleService`), которое Flet CLI подключает к Flutter-проекту.
