<div align="center">

<img src="printxen/assets/icon_rounded.png" width="128" alt="PrintXen logo">

# PrintXen

**Термопечать, которая выглядит как надо · Thermal printing that looks right**

[![Build & Test](https://github.com/Xeney/PrintXen/actions/workflows/build.yml/badge.svg)](https://github.com/Xeney/PrintXen/actions/workflows/build.yml)
![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11-7C5CFF)
![Python](https://img.shields.io/badge/python-3.10%2B-3CB8FF)
![License](https://img.shields.io/badge/license-MIT-43DEA1)

</div>

PrintXen — красивое настольное приложение для Windows для печати фотографий, PDF и текста на Bluetooth-термопринтерах. Интерфейс переключается между **русским и английским** языками, а результат печати можно оценить заранее в **живом предпросмотре термопечати**.

![PrintXen — предпросмотр термопечати](docs/screenshots/preview_ru.jpg)

## Возможности

- **Точный предпросмотр**: строится из того же растрового рисунка, который отправляется в принтер; 1-битные точки показываются чётко, без размытия. Переключатель «Термопечать / Оригинал».
- **Русский и английский интерфейс**: переключение на лету, выбор языка сохраняется.
- **Тёмно-зелёная и светлая темы**: почти чёрный интерфейс с ярко-зелёными акцентами, белой карточкой печати и обновлённым логотипом; переключение кнопкой в правом верхнем углу, выбор темы сохраняется.
- **Коррекция фото**: яркость, контраст, гамма (полутона), уровень чёрного и белого, резкость, инверсия и автоконтраст — с пояснением к каждому ползунку и мгновенным обновлением предпросмотра.
- **Детальные параметры печати с подсказками**: бумага (пресеты модели), алгоритм (Atkinson, Floyd–Steinberg, Bayer 4×4/8×8, порог, grayscale) с описанием каждого, плотность 1–5, подача после печати, поворот на 90°, обрезка белых полей, страницы PDF и отступ между ними, колонки и перенос строк для текста.
- **Защита от рассинхрона**: кнопка печати блокируется, пока предпросмотр обновляется после изменения настроек.
- **Поддержка 144 моделей** термопринтеров: автоматическое определение при сканировании Bluetooth и ручной выбор модели для предпросмотра или неизвестных устройств.
- **Печать и управление бумагой**: подключение по Bluetooth (BLE / Classic SPP), подача и втягивание бумаги для поддерживаемых моделей.
- **Форматы**: PNG, JPG/JPEG, WEBP, BMP, GIF, PDF, TXT. Перетаскивание файла прямо в окно.
- **Без телеметрии**: приложение работает локально; настройки хранятся в `%LOCALAPPDATA%\PrintXen\settings.json`.

| Тёмно-зелёная тема | Подсказки в настройках |
| --- | --- |
| ![PrintXen Dark Green](docs/screenshots/preview_ru.jpg) | ![PrintXen settings hints](docs/screenshots/settings_hints.jpg) |

| Светлая тема | Печать (EN) |
| --- | --- |
| ![PrintXen Light](docs/screenshots/preview_light.jpg) | ![PrintXen English](docs/screenshots/preview_en_light.jpg) |

| Принтер |
| --- |
| ![PrintXen Devices](docs/screenshots/devices_ru.jpg) |

## Скачать / Download

Готовый `PrintXen.exe` публикуется в разделе [Releases](https://github.com/Xeney/PrintXen/releases). Сборка для Windows x64 не требует установленного Python.

> При первом запуске Windows может показать предупреждение SmartScreen, так как исполняемый файл не подписан сертификатом.

## Запуск из исходников

Требования: Windows 10/11 x64, Python 3.10+ (рекомендуется 3.12) и Bluetooth-адаптер для печати.

```powershell
git clone https://github.com/Xeney/PrintXen.git
cd PrintXen
python -m venv .venv
.\.venv\Scripts\activate
python -m pip install -e .
python -m printxen
```

Также можно запустить `python run_printxen.py` или после установки — команду `printxen`.

## Сборка PrintXen.exe

```powershell
.\.venv\Scripts\activate
python -m pip install "pyinstaller>=6,<7"
powershell -ExecutionPolicy Bypass -File tools\build_windows.ps1
```

Готовый файл появится в `dist\PrintXen.exe`. Скрипт сборки сам добавляет необходимые DLL (`libffi-8.dll`, библиотеки Qt/PySide6) и запускает smoke-тест готового exe. Тот же процесс выполняет GitHub Actions (`.github/workflows/build.yml`) при каждом push и публикует exe в Releases при push тега `v*`.

> Если ранее собранный exe выдавал ошибку `DLL load failed while importing _ctypes`, скачайте свежий файл из [Releases](https://github.com/Xeney/PrintXen/releases) — начиная с версии 1.1.0 сборка исправлена.

## Как пользоваться

1. Откройте раздел **«Принтер»**, включите термопринтер и нажмите **«Найти принтеры»**. Выберите найденное устройство и нажмите **«Подключить»**. Если модель не определилась, выберите её в карточке **«Модель принтера»**.
2. Для предпросмотра без принтера выберите модель в списке — по умолчанию используется `GT01` (Tiny Print, 384 px).
3. В разделе **«Печать»** перетащите фото (или PDF/TXT) в окно либо нажмите **«Выбрать файл»**.
4. Настройте коррекцию фото и параметры печати справа — предпросмотр обновится автоматически. Переключайтесь между вкладками **«Термопечать»** и **«Оригинал»**.
5. Нажмите **«Напечатать»**.

Горячие клавиши: `Ctrl+O` — выбрать файл, `Ctrl+Enter` — печать.

### Скриншоты

| Пустое состояние (светлая тема) | О программе |
| --- | --- |
| ![PrintXen light empty state](docs/screenshots/empty_light.jpg) | ![PrintXen about](docs/screenshots/about_ru.jpg) |

## Архитектура

- `printxen/app.py` — главное окно, навигация, drag-and-drop, сохранение настроек.
- `printxen/ui/` — страницы и кастомные виджеты Qt: `print_page.py`, `devices_page.py`, `about_page.py`, `widgets.py`, `style.py`.
- `printxen/services/preview.py` — подготовка изображения и рендеринг термопредпросмотра через `timiniprint`.
- `printxen/services/printer.py` — фоновый asyncio-цикл, сканирование, подключение, печать и управление бумагой.
- `printxen/config.py`, `printxen/i18n.py` — настройки и переводы RU/EN.
- `printxen/assets/` — сгенерированные иконка, иллюстрация и ресурсы интерфейса.

Протоколы и каталог принтеров реализованы открытой библиотекой [timini-print](https://github.com/Dejniel/TiMini-Print) (Apache-2.0); она подключена как зависимость и не изменялась. См. [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Лицензия

Код PrintXen распространяется по лицензии [MIT](LICENSE). Сторонние компоненты распространяются под своими лицензиями.
