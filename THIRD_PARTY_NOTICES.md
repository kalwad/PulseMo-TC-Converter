# Third-party notices

Conversion Studio 1.0.0 (Pulsemo) incorporates or is built with the software
listed below. Copyrights remain with their respective owners. The licenses
described here apply only to the named third-party components, not to the
application as a whole.

This source-tree notice is a curated baseline. The Windows build also places
`dependency-versions.txt` and the license files exposed by the exact installed
Python distributions beside the application. Those generated records are the
release inventory of record and must be reviewed before distribution.

## Runtime components

| Component | Expected version | License / option | Upstream |
|---|---:|---|---|
| CPython | 3.11.x | Python Software Foundation License | <https://www.python.org/> |
| Qt / PySide6 / Shiboken6 | 6.11.1 | Community licenses include LGPLv3/GPLv3, depending on component; commercial licensing is available separately | <https://doc.qt.io/qtforpython-6/> |
| PyQtDarkTheme | 2.1.0 | MIT | <https://github.com/5yutan5/PyQtDarkTheme> |
| QExtraWidgets | 0.2.13 | MIT | <https://github.com/gpedrosobernardes/QExtraWidgets> |
| QtAwesome | 1.4.1 | MIT; bundled icon/font assets have their own licenses | <https://github.com/spyder-ide/qtawesome> |
| darkdetect | 0.7.1 | BSD 3-Clause | <https://github.com/albertosottile/darkdetect> |
| Font Awesome Free assets | version bundled by QtAwesome | Fonts: SIL OFL 1.1; icons: CC BY 4.0; code: MIT | <https://fontawesome.com/license/free> |
| IBM Plex Sans / Mono | bundled OTFs in `assets/fonts/` | SIL OFL 1.1 | <https://github.com/IBM/plex> |
| openpyxl | project pin | MIT | <https://pypi.org/project/openpyxl/> |
| PyYAML | project pin | MIT | <https://pypi.org/project/PyYAML/> |

## Optional external local-AI components

The application can connect to an Ollama server already installed on the same
computer and request an approved Qwen model (default recommendation: `qwen3:4b`).
Neither Ollama nor the model weights are bundled in the application or Windows
installer.

| Component | Tested version | License | Upstream |
|---|---:|---|---|
| Ollama server/CLI | 0.31.2 | MIT for the open-source repository | <https://github.com/ollama/ollama> |
| Qwen3 weights | Ollama model cards (`qwen3:4b`, `qwen3:8b`, `qwen3:14b`, …) | See each model card | <https://ollama.com/library/qwen3> |

See `LICENSES/Ollama-MIT.txt` and `LICENSES/Apache-2.0.txt`. The company must
review the exact Ollama installer/runtime and model artifact selected for
customer deployment rather than assuming that repository or model-card terms
cover every separately distributed package.

### IBM Plex

Copyright © IBM Corp. and other contributors.

Bundled IBM Plex Sans and IBM Plex Mono OpenType fonts are distributed under the
SIL Open Font License 1.1. See `LICENSES/IBM-Plex-OFL-NOTICE.txt` and
`LICENSES/SIL-OFL-1.1.txt`.

### Qt and PySide6

Copyright © The Qt Company Ltd. and other contributors.

The planned community-edition distribution uses the LGPLv3 option for eligible
Qt/PySide6 libraries. Qt and PySide6 are also offered under GPL and commercial
terms. See `LICENSES/Qt-PySide6-LGPL-NOTICE.txt` and the full license files copied
from the installed PySide6 wheels during the Windows build.

The release owner must verify the final Qt module set, preserve dynamic-library
replacement/relinking rights, avoid contractual restrictions forbidden by the
LGPL, provide all required notices, and make the exact corresponding Qt/PySide6
source available by a compliant method. If those obligations do not fit the
product's distribution model, obtain an appropriate commercial Qt license.

### PyQtDarkTheme

Copyright © 2021–2022 Yunosuke Ohsugi.

PyQtDarkTheme is distributed under the MIT License. Its upstream notice also
identifies Material Design icons under Apache License 2.0, stylesheet work
derived from QDarkStyleSheet under MIT, and darkdetect-inspired code under the
BSD 3-Clause License. See `LICENSES/PyQtDarkTheme-MIT.txt`,
`LICENSES/Apache-2.0.txt`, and `LICENSES/darkdetect-BSD-3-Clause.txt`.

### QExtraWidgets

Copyright © 2026 Gustavo Pedroso Bernardes.

QExtraWidgets is distributed under the MIT License. See
`LICENSES/QExtraWidgets-MIT.txt`. QExtraWidgets has optional/transitive assets
with additional licenses; only imported and bundled components should appear in
the final installer, and the generated inventory must be checked.

### QtAwesome and Font Awesome Free

QtAwesome copyright © 2015 The Spyder development team. QtAwesome is distributed
under the MIT License; see `LICENSES/QtAwesome-MIT.txt`.

QtAwesome can bundle multiple icon packs. Font Awesome Free is attributed to the
Fonticons, Inc. project at <https://fontawesome.com/>. Font files are licensed
under SIL OFL 1.1, icon assets under CC BY 4.0, and code under MIT. See
`LICENSES/Font-Awesome-Free.txt` and `LICENSES/SIL-OFL-1.1.txt`. Inspect the
actual QtAwesome data directory for any other shipped packs before release.

### darkdetect

Copyright © 2019 Alberto Sottile. Distributed under the BSD 3-Clause License.
See `LICENSES/darkdetect-BSD-3-Clause.txt`.

## Build-only tools

| Component | Expected version | License | Distribution note |
|---|---:|---|---|
| Nuitka | 4.0 | AGPLv3 with the upstream created-binary/runtime exception | Build tool; not intended to be bundled as an importable package |
| ordered-set | resolved at build | MIT | Build dependency |
| zstandard | resolved at build | BSD | Build dependency/runtime compression support as selected by Nuitka |
| Inno Setup | 6.7 | Upstream Inno Setup license | Installer compiler; not bundled as a compiler |

Current Nuitka 4.x is **not** licensed under Apache License 2.0. Historical
Nuitka releases used Apache-2.0, but Nuitka later changed to AGPLv3 with an
exception for generated binaries. See `LICENSES/Nuitka-NOTICE.txt` and the exact
license/runtime-exception files collected from the installed Nuitka package.

Inno Setup's publisher requests that commercial users purchase a license.
Company licensing review and any required purchase are release gates. See
`LICENSES/Inno-Setup-NOTICE.txt`.

## Release responsibility

This file is informational and is not legal advice. Package metadata and license
terms can change. Before every customer release:

1. compare this notice with the generated dependency and license inventory;
2. scan the standalone directory, not only the Python dependency manifest;
3. resolve every missing or unknown license;
4. complete the Qt/PySide6 LGPL or commercial-license review;
5. review the selected Ollama distribution and Qwen model artifact;
6. complete the Inno Setup commercial-use review; and
7. obtain approval from the distributing company's legal/compliance owner.
