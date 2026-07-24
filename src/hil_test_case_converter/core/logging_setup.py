"""Application logging for Conversion Studio."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from hil_test_case_converter.core.user_paths import logs_dir

LOG_FILE_NAME = "conversion-studio.log"


def default_log_dir() -> Path:
    return logs_dir()


# Compatibility alias used by Settings path display.
DEFAULT_LOG_DIR = Path.home() / "Documents" / "HIL Exports" / "logs"


def configure_logging(*, level: int = logging.INFO) -> Path:
    """Configure root logging once: stderr + rotating file under Documents."""

    log_dir = logs_dir()
    # Refresh alias so Settings shows the real (OneDrive-aware) path.
    global DEFAULT_LOG_DIR
    DEFAULT_LOG_DIR = log_dir
    log_path = log_dir / LOG_FILE_NAME

    root = logging.getLogger()
    if getattr(root, "_hil_configured", False):
        return log_path

    root.setLevel(level)
    formatter = logging.Formatter(
        "%(asctime)s %(levelname)s [%(name)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    stream = logging.StreamHandler()
    stream.setFormatter(formatter)
    root.addHandler(stream)

    file_handler = RotatingFileHandler(
        log_path,
        maxBytes=5 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    root.addHandler(file_handler)

    root._hil_configured = True  # type: ignore[attr-defined]
    logging.getLogger(__name__).info("Logging to %s", log_path)
    return log_path
