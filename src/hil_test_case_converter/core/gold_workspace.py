"""Compatibility shim — prefer :mod:`bms_workspace`.

Kept for one release so older imports of ``gold_workspace`` still resolve.
"""

from __future__ import annotations

from hil_test_case_converter.core.bms_workspace import (  # noqa: F401
    DEFAULT_FORMAT_REFERENCE,
    DEFAULT_INPUT,
    build_bms_workspace,
    empty_bms_failure_fixture,
)

__all__ = [
    "DEFAULT_FORMAT_REFERENCE",
    "DEFAULT_INPUT",
    "build_bms_workspace",
    "empty_bms_failure_fixture",
]
