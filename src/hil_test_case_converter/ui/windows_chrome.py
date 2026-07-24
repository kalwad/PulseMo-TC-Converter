"""Windows-specific window chrome helpers."""

from __future__ import annotations

import logging
import sys

logger = logging.getLogger(__name__)


def apply_windows_title_bar_theme(window, *, dark: bool) -> None:
    """Match the Windows 11 title bar to the app theme when possible."""

    if sys.platform != "win32":
        return
    try:
        import ctypes

        hwnd = int(window.winId())
        # DWMWA_USE_IMMERSIVE_DARK_MODE = 20 (Win10 20H1+ / Win11)
        value = ctypes.c_int(1 if dark else 0)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            hwnd,
            20,
            ctypes.byref(value),
            ctypes.sizeof(value),
        )
    except Exception as exc:  # noqa: BLE001 — optional polish; never block startup
        logger.debug("Windows title-bar theme not applied: %s", exc)
