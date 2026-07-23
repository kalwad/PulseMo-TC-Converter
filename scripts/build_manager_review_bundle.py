#!/usr/bin/env python3
"""Create the clean, reproducible manager-review source bundle."""

from __future__ import annotations

import argparse
import hashlib
import stat
import sys
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.1.0"
BUNDLE_NAME = f"HIL_Test_Case_Converter_Manager_Review_{VERSION}"
DEFAULT_OUTPUT = PROJECT_ROOT / "deliverables" / f"{BUNDLE_NAME}.zip"

INCLUDE_PATHS = (
    Path("README.md"),
    Path("UI_SPEC_REVIEW.md"),
    Path("THIRD_PARTY_NOTICES.md"),
    Path("pyproject.toml"),
    Path("LICENSES"),
    Path("assets"),
    Path("manager_review"),
    Path("packaging"),
    Path("scripts/build_manager_review_bundle.py"),
    Path("src"),
    Path("tests"),
)

EXCLUDED_DIRECTORY_NAMES = {
    ".git",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".venv",
    "__pycache__",
    "build",
    "deliverables",
    "dist",
}
EXCLUDED_FILE_NAMES = {".DS_Store"}
FIXED_ZIP_TIME = (2026, 1, 1, 0, 0, 0)


def is_excluded(relative_path: Path) -> bool:
    """Return whether a project-relative path is generated or local-only."""

    if relative_path.name in EXCLUDED_FILE_NAMES:
        return True
    if any(part in EXCLUDED_DIRECTORY_NAMES for part in relative_path.parts):
        return True
    return any(part.endswith(".egg-info") for part in relative_path.parts)


def collect_files() -> list[Path]:
    """Collect the explicit handoff inputs in stable project-relative order."""

    collected: set[Path] = set()
    missing: list[Path] = []

    for included_path in INCLUDE_PATHS:
        absolute_path = PROJECT_ROOT / included_path
        if not absolute_path.exists():
            missing.append(included_path)
            continue
        candidates = [absolute_path] if absolute_path.is_file() else absolute_path.rglob("*")
        for candidate in candidates:
            if not candidate.is_file():
                continue
            relative_path = candidate.relative_to(PROJECT_ROOT)
            if is_excluded(relative_path):
                continue
            if candidate.is_symlink():
                raise RuntimeError(f"Refusing to bundle symbolic link: {relative_path}")
            collected.add(relative_path)

    if missing:
        joined = ", ".join(path.as_posix() for path in missing)
        raise FileNotFoundError(f"Required bundle input is missing: {joined}")

    return sorted(collected, key=lambda path: path.as_posix())


def make_zip_info(archive_name: str) -> zipfile.ZipInfo:
    """Create a normalized ZipInfo so repeated builds have stable metadata."""

    info = zipfile.ZipInfo(archive_name, FIXED_ZIP_TIME)
    info.create_system = 3
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = (stat.S_IFREG | 0o644) << 16
    return info


def build_manifest(entries: list[tuple[str, bytes]]) -> bytes:
    """Build a checksum manifest for all source entries in the archive."""

    lines = [f"{hashlib.sha256(data).hexdigest()}  {name}" for name, data in entries]
    return ("\n".join(lines) + "\n").encode()


def validate_archive(output_path: Path, expected_names: set[str]) -> None:
    """Fail if the completed archive is incomplete, dirty, or corrupt."""

    with zipfile.ZipFile(output_path) as archive:
        bad_member = archive.testzip()
        if bad_member:
            raise RuntimeError(f"Archive integrity check failed at: {bad_member}")

        names = archive.namelist()
        if len(names) != len(set(names)):
            raise RuntimeError("Archive contains duplicate entries")

        actual_names = set(names)
        if actual_names != expected_names:
            missing = sorted(expected_names - actual_names)
            unexpected = sorted(actual_names - expected_names)
            raise RuntimeError(
                f"Archive contents differ from plan; missing={missing}, unexpected={unexpected}"
            )

        required_suffixes = {
            "README.md",
            "UI_SPEC_REVIEW.md",
            "THIRD_PARTY_NOTICES.md",
            "manager_review/START_HERE.md",
            "assets/templates/TC1.xlsx",
            "packaging/windows/build_windows.ps1",
        }
        relative_names = {
            name.removeprefix(f"{BUNDLE_NAME}/") for name in actual_names
        }
        missing_required = required_suffixes - relative_names
        if missing_required:
            raise RuntimeError(
                f"Archive is missing required handoff files: {sorted(missing_required)}"
            )

        for name in relative_names:
            path = Path(name)
            if name.startswith("artifacts/") or is_excluded(path):
                raise RuntimeError(f"Excluded local/generated file entered archive: {name}")


def create_bundle(output_path: Path) -> tuple[int, int, str]:
    """Write and validate the bundle; return file count, size, and SHA-256."""

    files = collect_files()
    entries = [
        (f"{BUNDLE_NAME}/{path.as_posix()}", (PROJECT_ROOT / path).read_bytes())
        for path in files
    ]
    manifest_name = f"{BUNDLE_NAME}/BUNDLE_MANIFEST.sha256"
    manifest_data = build_manifest(entries)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = output_path.with_suffix(f"{output_path.suffix}.tmp")
    temporary_path.unlink(missing_ok=True)

    try:
        with zipfile.ZipFile(
            temporary_path,
            mode="w",
            compression=zipfile.ZIP_DEFLATED,
            compresslevel=9,
            strict_timestamps=True,
        ) as archive:
            for archive_name, data in entries:
                archive.writestr(make_zip_info(archive_name), data, compresslevel=9)
            archive.writestr(
                make_zip_info(manifest_name),
                manifest_data,
                compresslevel=9,
            )
        temporary_path.replace(output_path)
    finally:
        temporary_path.unlink(missing_ok=True)

    expected_names = {name for name, _data in entries} | {manifest_name}
    validate_archive(output_path, expected_names)
    digest = hashlib.sha256(output_path.read_bytes()).hexdigest()
    return len(entries), output_path.stat().st_size, digest


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build the clean HIL Converter manager-review ZIP."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=f"Output ZIP path (default: {DEFAULT_OUTPUT.relative_to(PROJECT_ROOT)})",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    output_path = args.output.expanduser()
    if not output_path.is_absolute():
        output_path = PROJECT_ROOT / output_path

    try:
        file_count, archive_size, digest = create_bundle(output_path.resolve())
    except (FileNotFoundError, OSError, RuntimeError, zipfile.BadZipFile) as exc:
        print(f"Bundle failed: {exc}", file=sys.stderr)
        return 1

    print(f"Created: {output_path.resolve()}")
    print(f"Source files: {file_count}")
    print(f"Archive size: {archive_size:,} bytes")
    print(f"SHA-256: {digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
