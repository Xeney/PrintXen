# Third-party notices

PrintXen is built with open-source software. The main components are:

| Component | Version / source | License |
| --- | --- | --- |
| timini-print | 0.9.1 · https://github.com/Dejniel/TiMini-Print | Apache-2.0 |
| Qt for Python (PySide6-Essentials) | 6.8 · https://doc.qt.io/qtforpython-6/ | LGPL-3.0 / GPL / commercial |
| Pillow | https://python-pillow.org/ | MIT-CMU |
| bleak | https://github.com/hbldh/bleak | MIT |
| pypdfium2 | https://github.com/pypdfium2-team/pypdfium2 | BSD-3-Clause / Apache-2.0 / component licenses |
| pyserial | https://github.com/pyserial/pyserial | BSD-3-Clause |
| platformdirs | https://github.com/platformdirs/platformdirs | MIT |
| winsdk / winrt | https://github.com/pywinrt/pywinrt | MIT |

PrintXen does not include or modify the source code of these libraries; they are
used as dependencies. The bundled printer profiles and protocol recipes come
from the timini-print project and retain its Apache-2.0 license. When
redistributing frozen builds, include the license texts required by the
respective dependencies.
