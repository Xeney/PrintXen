# Third-party notices

PrintXen is built with open-source software. The main components are:

| Component | Version / source | License |
| --- | --- | --- |
| timini-print | 0.9.1 · https://github.com/Dejniel/TiMini-Print | Apache-2.0 |
| Flet | 1.1 · https://flet.dev | Apache-2.0 |
| flet-permission-handler | 1.1 · https://pypi.org/project/flet-permission-handler/ | Apache-2.0 |
| Pillow | https://python-pillow.org/ | MIT-CMU |
| bleak | https://github.com/hbldh/bleak | MIT |
| pypdfium2 | https://github.com/pypdfium2-team/pypdfium2 | BSD-3-Clause / Apache-2.0 / component licenses |
| pyserial | https://github.com/pyserial/pyserial | BSD-3-Clause |
| platformdirs | https://github.com/platformdirs/platformdirs | MIT |
| flutter_blue_plus (только Android) | 2.3.17 · https://github.com/chipweinberger/flutter_blue_plus | FlutterBluePlus License 1.6 (бесплатно для личного/некоммерческого/учебного использования; для коммерческого использования требуется отдельная лицензия) |
| pdfx (только Android) | 2.11.1 · https://github.com/ScerIO/packages.flutter/tree/main/packages/pdfx | MIT |
| permission_handler (только Android) | 12.0.1 · https://github.com/Baseflow/flutter-permission-handler | MIT |
| winsdk / winrt | https://github.com/pywinrt/pywinrt | MIT |
| Flutter (bundled by Flet) | https://flutter.dev | BSD-3-Clause |

PrintXen does not include or modify the source code of these libraries; they are
used as dependencies. The bundled printer profiles and protocol recipes come
from the timini-print project and retain its Apache-2.0 license. Flet builds
bundle the Flutter engine and its license notices automatically. When
redistributing builds, include the license texts required by the respective
dependencies.

Notes on the Android-only Flutter packages:

- `flutter_blue_plus` 2.3.17 is distributed under the FlutterBluePlus License
  1.6: it is free for personal, nonprofit and educational use, while any
  for-profit use requires a paid commercial license from the author. The
  package's Gradle script also attempts a build-time license ping (app name,
  version and date); failure to send it does not break the build.
- `pdfx` and `permission_handler` are MIT-licensed. On Android, `pdfx` uses the
  built-in Android `PdfRenderer` framework; `permission_handler` is already
  pulled in by `flet-permission-handler`.
