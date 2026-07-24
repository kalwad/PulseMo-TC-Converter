"""Resolve bundled assets (fonts, logos) for source runs and frozen Windows builds."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from hil_test_case_converter.core.runtime_paths import application_roots

logger = logging.getLogger(__name__)


def asset_roots() -> list[Path]:
    """Roots that may contain the top-level ``assets/`` directory."""

    roots = list(application_roots())
    module = Path(__file__).resolve()
    # ui/assets.py → ui → hil_test_case_converter → src → repo
    for depth in (2, 3, 4):
        if len(module.parents) > depth:
            roots.append(module.parents[depth])
    if getattr(sys, "frozen", False):
        roots.insert(0, Path(sys.executable).resolve().parent)
    # Nuitka places package under <dist>/hil_test_case_converter/; assets sit beside exe.
    try:
        package_parent = module.parents[1].parent  # hil_test_case_converter parent
        roots.append(package_parent)
    except IndexError:
        pass

    unique: list[Path] = []
    seen: set[str] = set()
    for root in roots:
        key = str(root)
        if key in seen:
            continue
        seen.add(key)
        unique.append(root)
    return unique


def resolve_asset(*relative_parts: str) -> Path | None:
    """Return the first existing asset path or None."""

    searched: list[Path] = []
    for root in asset_roots():
        candidate = root.joinpath(*relative_parts)
        searched.append(candidate)
        if candidate.is_file() or candidate.is_dir():
            return candidate
    logger.warning(
        "Asset not found (%s). Searched %s candidate(s).",
        "/".join(relative_parts),
        len(searched),
    )
    return None


def fonts_dir() -> Path | None:
    return resolve_asset("assets", "fonts")
