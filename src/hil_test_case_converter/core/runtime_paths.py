"""Resolve workbook and data paths for source runs and packaged installs."""

from __future__ import annotations

import os
import sys
from pathlib import Path

BMS_WORKBOOK_NAME = "BMS_Test_Procedures_LB_6B_CR7.xlsx"
TC2_WORKBOOK_NAME = "TC2.xlsx"


def application_roots() -> list[Path]:
    """Candidate roots: env override, frozen exe dir, repo root, CWD."""

    roots: list[Path] = []
    env_root = str(os.environ.get("HIL_DATA_DIR", "") or "").strip()
    if env_root:
        roots.append(Path(env_root).expanduser().resolve())

    if getattr(sys, "frozen", False):
        roots.append(Path(sys.executable).resolve().parent)

    # runtime_paths.py → core → hil_test_case_converter → src → repo
    package_root = Path(__file__).resolve().parents[1]
    src_root = Path(__file__).resolve().parents[2]
    repo_root = Path(__file__).resolve().parents[3]
    roots.extend([repo_root, src_root, package_root, Path.cwd().resolve()])

    unique: list[Path] = []
    seen: set[str] = set()
    for root in roots:
        key = str(root)
        if key in seen:
            continue
        seen.add(key)
        unique.append(root)
    return unique


def resolve_data_file(filename: str) -> Path:
    """Find a required data file or raise FileNotFoundError with searched paths."""

    name = str(filename).strip()
    if not name:
        raise FileNotFoundError("Data filename cannot be blank")

    searched: list[Path] = []
    for root in application_roots():
        candidates = (
            root / name,
            root / "workbooks" / name,
            root / "assets" / "workbooks" / name,
            root / "assets" / name,
        )
        for candidate in candidates:
            searched.append(candidate)
            if candidate.is_file():
                return candidate

    preview = "\n".join(f"  - {path}" for path in searched[:12])
    raise FileNotFoundError(
        f"Required file {name!r} was not found. Searched:\n{preview}\n"
        "Place the workbook next to the app (workbooks/), set HIL_DATA_DIR, "
        "or run from the repository that contains the Excel files."
    )


def default_bms_input() -> Path:
    return resolve_data_file(BMS_WORKBOOK_NAME)


def default_tc2_reference() -> Path:
    return resolve_data_file(TC2_WORKBOOK_NAME)
