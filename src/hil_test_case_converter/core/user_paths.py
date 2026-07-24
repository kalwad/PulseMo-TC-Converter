"""User-facing writable paths that respect Windows Known Folders / OneDrive."""

from __future__ import annotations

from pathlib import Path

EXPORTS_DIR_NAME = "HIL Exports"


def documents_dir() -> Path:
    """Return the real Documents folder (OneDrive-aware when Qt is available)."""

    try:
        from PySide6.QtCore import QStandardPaths

        location = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DocumentsLocation
        )
        if location:
            return Path(location)
    except Exception:
        pass
    return Path.home() / "Documents"


def exports_dir() -> Path:
    path = documents_dir() / EXPORTS_DIR_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def audit_dir() -> Path:
    path = exports_dir() / "audit"
    path.mkdir(parents=True, exist_ok=True)
    return path


def logs_dir() -> Path:
    path = exports_dir() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path
