# License material

This directory contains the curated license and attribution baseline for HIL
Test Case Converter 0.1.0. It does not grant a license to the application itself.

| File | Applies to |
|---|---|
| `Qt-PySide6-LGPL-NOTICE.txt` | Qt, PySide6, and Shiboken6 community-edition distribution |
| `Python-NOTICE.txt` | CPython 3.11 runtime |
| `PyQtDarkTheme-MIT.txt` | PyQtDarkTheme |
| `QExtraWidgets-MIT.txt` | QExtraWidgets |
| `QtAwesome-MIT.txt` | QtAwesome |
| `darkdetect-BSD-3-Clause.txt` | darkdetect |
| `Font-Awesome-Free.txt` | Font Awesome Free attribution and license map |
| `SIL-OFL-1.1.txt` | Font Awesome Free font files; IBM Plex Sans/Mono |
| `IBM-Plex-OFL-NOTICE.txt` | Attribution for bundled IBM Plex OTFs |
| `Apache-2.0.txt` | Apache-licensed icon/code assets identified by upstream packages |
| `Ollama-MIT.txt` | Optional external Ollama server/CLI open-source repository |
| `Nuitka-NOTICE.txt` | Nuitka build-tool licensing |
| `Inno-Setup-NOTICE.txt` | Inno Setup release review |

The Windows build copies the exact CPython license from the selected Python 3.11
installation and collects license files exposed by every installed distribution
into `LICENSES/installed-package-licenses/`. Those generated files—including
the LGPL/GPL texts shipped with PySide6—must be preserved in the installer.

The build output also contains `dependency-versions.txt`. Review it together
with Nuitka's compilation report and a scan of the final standalone folder.
Package data such as fonts, icons, native DLLs, and compiler runtime libraries
may carry licenses that are not obvious from direct Python dependencies.

Ollama and Qwen model weights are not bundled by the current build. If a future
installer includes either one, the exact distributed artifacts and their
licenses must be added to the release inventory and reviewed separately.

This directory is a compliance aid, not legal advice. The distributing company
must approve the final notice set and distribution obligations.
