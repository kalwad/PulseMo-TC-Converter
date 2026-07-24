"""Parse BMS customer procedure workbooks into normalized test cases."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from hil_test_case_converter.pipeline.models import NormalizedTestCase

HEADER_ALIASES = {
    "test_case_id": {"test case no.", "test case no", "test case id", "testcase no."},
    "requirement_id": {"requirement id", "req id", "requirement"},
    "objective": {"performance objective", "objective", "performance / objective"},
    "procedure": {"test name procedure", "procedure", "test procedure", "test name"},
    "acceptance": {"acceptance criteria", "acceptance", "expected result"},
}


def _norm_header(value: object) -> str:
    return " ".join(str(value or "").strip().lower().split())


def _cell_str(value: object) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    # Excel may store "18.1" as 18.100000000000001
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return text


def load_manifest(path: str | Path) -> dict[str, Any]:
    with Path(path).open(encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict) or "cases" not in data:
        raise ValueError(f"Invalid gold manifest: {path}")
    return data


def _find_header_row(worksheet, max_scan: int = 40) -> tuple[int, dict[str, int]]:
    for row in range(1, max_scan + 1):
        mapping: dict[str, int] = {}
        for column in range(1, 12):
            header = _norm_header(worksheet.cell(row, column).value)
            if not header:
                continue
            for field, aliases in HEADER_ALIASES.items():
                if header in aliases and field not in mapping:
                    mapping[field] = column
        if "test_case_id" in mapping and "procedure" in mapping:
            return row, mapping
    raise ValueError(f"Could not locate BMS header row in sheet {worksheet.title!r}")


def read_bms_sheet(path: str | Path, sheet_name: str) -> list[NormalizedTestCase]:
    """Read all populated test cases from one BMS sheet."""

    workbook = load_workbook(path, data_only=True, read_only=True)
    try:
        if sheet_name not in workbook.sheetnames:
            raise ValueError(f"Sheet {sheet_name!r} not found in {path}")
        worksheet = workbook[sheet_name]
        header_row, columns = _find_header_row(worksheet)
        cases: list[NormalizedTestCase] = []
        for row in range(header_row + 1, (worksheet.max_row or header_row) + 1):
            test_case_id = _cell_str(worksheet.cell(row, columns["test_case_id"]).value)
            if not test_case_id or test_case_id.lower().startswith("test case"):
                continue
            procedure = _cell_str(worksheet.cell(row, columns["procedure"]).value)
            acceptance = (
                _cell_str(worksheet.cell(row, columns["acceptance"]).value)
                if "acceptance" in columns
                else ""
            )
            if not procedure and not acceptance:
                continue
            cases.append(
                NormalizedTestCase(
                    test_case_id=test_case_id,
                    sheet=sheet_name,
                    requirement_id=_cell_str(
                        worksheet.cell(row, columns["requirement_id"]).value
                    )
                    if "requirement_id" in columns
                    else "",
                    objective=_cell_str(worksheet.cell(row, columns["objective"]).value)
                    if "objective" in columns
                    else "",
                    procedure=procedure,
                    acceptance=acceptance,
                    excel_row=row,
                )
            )
        return cases
    finally:
        workbook.close()


def load_cases_for_manifest(
    input_workbook: str | Path,
    manifest: dict[str, Any],
) -> list[NormalizedTestCase]:
    """Load only the cases listed in the gold manifest, preserving order."""

    by_sheet: dict[str, dict[str, NormalizedTestCase]] = {}
    selected: list[NormalizedTestCase] = []
    for entry in manifest["cases"]:
        sheet = str(entry["sheet"])
        test_case_id = str(entry["test_case_id"])
        output_tc_id = str(entry["output_tc_id"]).upper()
        if sheet not in by_sheet:
            sheet_cases = read_bms_sheet(input_workbook, sheet)
            by_sheet[sheet] = {case.test_case_id: case for case in sheet_cases}
        source = by_sheet[sheet].get(test_case_id)
        if source is None:
            raise KeyError(
                f"Manifest case {test_case_id!r} not found on sheet {sheet!r}"
            )
        selected.append(
            NormalizedTestCase(
                test_case_id=source.test_case_id,
                sheet=source.sheet,
                requirement_id=source.requirement_id,
                objective=source.objective,
                procedure=source.procedure,
                acceptance=source.acceptance,
                excel_row=source.excel_row,
                output_tc_id=output_tc_id,
            )
        )
    return selected


def list_bms_sheets(path: str | Path) -> list[str]:
    """Return procedure sheet names from a BMS workbook (skip Summary)."""

    workbook = load_workbook(path, read_only=True)
    try:
        return [name for name in workbook.sheetnames if name.strip().lower() != "summary"]
    finally:
        workbook.close()


def load_all_bms_cases(input_workbook: str | Path) -> list[NormalizedTestCase]:
    """Load every populated test case from all BMS procedure sheets.

    Opens the workbook once so GUI startup stays responsive across ~11 sheets.
    """

    path = Path(input_workbook)
    workbook = load_workbook(path, data_only=True, read_only=True)
    cases: list[NormalizedTestCase] = []
    try:
        sheet_names = [
            name for name in workbook.sheetnames if name.strip().lower() != "summary"
        ]
        for sheet_name in sheet_names:
            try:
                worksheet = workbook[sheet_name]
                header_row, columns = _find_header_row(worksheet)
            except ValueError:
                continue
            for row in range(header_row + 1, (worksheet.max_row or header_row) + 1):
                test_case_id = _cell_str(worksheet.cell(row, columns["test_case_id"]).value)
                if not test_case_id or test_case_id.lower().startswith("test case"):
                    continue
                procedure = _cell_str(worksheet.cell(row, columns["procedure"]).value)
                acceptance = (
                    _cell_str(worksheet.cell(row, columns["acceptance"]).value)
                    if "acceptance" in columns
                    else ""
                )
                if not procedure and not acceptance:
                    continue
                cases.append(
                    NormalizedTestCase(
                        test_case_id=test_case_id,
                        sheet=sheet_name,
                        requirement_id=(
                            _cell_str(worksheet.cell(row, columns["requirement_id"]).value)
                            if "requirement_id" in columns
                            else ""
                        ),
                        objective=(
                            _cell_str(worksheet.cell(row, columns["objective"]).value)
                            if "objective" in columns
                            else ""
                        ),
                        procedure=procedure,
                        acceptance=acceptance,
                        excel_row=row,
                    )
                )
    finally:
        workbook.close()
    return cases
