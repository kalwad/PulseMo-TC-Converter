from __future__ import annotations

import os
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

# The production table wrapper intentionally selects its stable QTableView fallback
# under headless Qt platforms.  Set this before pytest-qt creates QApplication.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from hil_test_case_converter.app import create_application  # noqa: E402
from hil_test_case_converter.ui.main_window import MainWindow  # noqa: E402


class ApplicationHarness(NamedTuple):
    app: QApplication
    window: MainWindow
    settings: QSettings
    settings_path: Path


@pytest.fixture
def application_harness(
    qtbot: QtBot,
    tmp_path: Path,
) -> Iterator[ApplicationHarness]:
    settings_path = tmp_path / "hil-converter-test.ini"
    settings = QSettings(str(settings_path), QSettings.Format.IniFormat)
    settings.clear()
    settings.sync()

    app, window = create_application(
        ["hil-test-case-converter-test"],
        settings=settings,
        enable_live_model=False,
        # Demo harness keeps AI & Knowledge so existing page tests stay stable.
        include_ai_rag=True,
    )
    window.show()
    qtbot.addWidget(window)
    qtbot.wait(1)

    yield ApplicationHarness(app, window, settings, settings_path)

    window.workflow_service.timer.stop()
    window.close()
    settings.sync()
