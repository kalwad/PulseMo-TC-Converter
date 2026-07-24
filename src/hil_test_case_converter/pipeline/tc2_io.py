"""Load and save TC2-layout workbooks (steps as columns)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.worksheet.worksheet import Worksheet

from hil_test_case_converter.pipeline.models import PipelineStep, TestCaseBlock

TC2_SHEET_NAME = "TestCase"
LABEL_COLUMN = 5  # column E
FIRST_STEP_COLUMN = 6  # column F = Step1
DEFAULT_MAX_STEPS = 50
BLOCK_HEIGHT = 8  # header + function + 5 params + spacer
_LABEL_INDEX = LABEL_COLUMN - 1
_FIRST_STEP_INDEX = FIRST_STEP_COLUMN - 1


def _cell_str(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _is_tc_header(value: str) -> bool:
    return bool(re.fullmatch(r"TC\d+", value.strip(), flags=re.IGNORECASE))


def _row_value(row: tuple[Any, ...] | list[Any], index: int) -> object:
    if index < 0 or index >= len(row):
        return None
    return row[index]


def _read_block_from_rows(
    rows: list[tuple[Any, ...]],
    start_index: int,
) -> TestCaseBlock:
    header = rows[start_index] if start_index < len(rows) else ()
    tc_id = _cell_str(_row_value(header, _LABEL_INDEX)).upper()
    steps: list[PipelineStep] = []
    for offset in range(DEFAULT_MAX_STEPS):
        column = _FIRST_STEP_INDEX + offset

        def cell_at(row_offset: int, _column: int = column) -> str:
            row_index = start_index + row_offset
            if row_index >= len(rows):
                return ""
            return _cell_str(_row_value(rows[row_index], _column))

        function = cell_at(1)
        if not function:
            break
        steps.append(
            PipelineStep(
                function=function,
                p1=cell_at(2),
                p2=cell_at(3),
                p3=cell_at(4),
                p4=cell_at(5),
                p5=cell_at(6),
            )
        )
    return TestCaseBlock(tc_id=tc_id, steps=steps, start_row=start_index + 1)


def read_tc2_workbook(path: str | Path, sheet_name: str = TC2_SHEET_NAME) -> list[TestCaseBlock]:
    """Parse a TC2-layout workbook into ordered test-case blocks."""

    workbook = load_workbook(path, data_only=True, read_only=True)
    try:
        if sheet_name not in workbook.sheetnames:
            raise ValueError(f"Sheet {sheet_name!r} not found in {path}")
        worksheet = workbook[sheet_name]
        # Stream once — Worksheet.cell() in read_only mode is extremely slow.
        rows = [
            tuple(row)
            for row in worksheet.iter_rows(
                min_row=1,
                max_col=FIRST_STEP_COLUMN + DEFAULT_MAX_STEPS - 1,
                values_only=True,
            )
        ]
        blocks: list[TestCaseBlock] = []
        index = 0
        while index < len(rows):
            label = _cell_str(_row_value(rows[index], _LABEL_INDEX))
            if _is_tc_header(label):
                blocks.append(_read_block_from_rows(rows, index))
                index += BLOCK_HEIGHT
            else:
                index += 1
        return blocks
    finally:
        workbook.close()


def _read_block(worksheet: Worksheet, start_row: int) -> TestCaseBlock:
    """Compatibility helper for non-read-only worksheets."""

    tc_id = _cell_str(worksheet.cell(start_row, LABEL_COLUMN).value).upper()
    steps: list[PipelineStep] = []
    for offset in range(DEFAULT_MAX_STEPS):
        column = FIRST_STEP_COLUMN + offset
        function = _cell_str(worksheet.cell(start_row + 1, column).value)
        if not function:
            break
        steps.append(
            PipelineStep(
                function=function,
                p1=_cell_str(worksheet.cell(start_row + 2, column).value),
                p2=_cell_str(worksheet.cell(start_row + 3, column).value),
                p3=_cell_str(worksheet.cell(start_row + 4, column).value),
                p4=_cell_str(worksheet.cell(start_row + 5, column).value),
                p5=_cell_str(worksheet.cell(start_row + 6, column).value),
            )
        )
    return TestCaseBlock(tc_id=tc_id, steps=steps, start_row=start_row)


def write_tc2_workbook(
    blocks: list[TestCaseBlock],
    path: str | Path,
    *,
    max_steps: int = DEFAULT_MAX_STEPS,
    sheet_name: str = TC2_SHEET_NAME,
) -> Path:
    """Write TC2-layout workbook from ordered blocks."""

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = sheet_name

    row = 4
    for block in blocks:
        _write_block(worksheet, row, block, max_steps=max_steps)
        row += BLOCK_HEIGHT

    workbook.save(path)
    workbook.close()
    return path


def _write_block(
    worksheet: Worksheet,
    start_row: int,
    block: TestCaseBlock,
    *,
    max_steps: int,
) -> None:
    worksheet.cell(start_row, LABEL_COLUMN, block.tc_id)
    worksheet.cell(start_row + 1, LABEL_COLUMN, "Function")
    worksheet.cell(start_row + 2, LABEL_COLUMN, "Parameter 1")
    worksheet.cell(start_row + 3, LABEL_COLUMN, "Parameter 2")
    worksheet.cell(start_row + 4, LABEL_COLUMN, "Parameter 3")
    worksheet.cell(start_row + 5, LABEL_COLUMN, "Parameter 4")
    worksheet.cell(start_row + 6, LABEL_COLUMN, "Parameter 5")

    steps = list(block.steps)
    if len(steps) < max_steps:
        steps.extend(PipelineStep(function="empty") for _ in range(max_steps - len(steps)))
    steps = steps[:max_steps]

    for index, step in enumerate(steps, start=1):
        column = FIRST_STEP_COLUMN + index - 1
        worksheet.cell(start_row, column, f"Step{index}")
        worksheet.cell(start_row + 1, column, step.function)
        worksheet.cell(start_row + 2, column, step.p1)
        worksheet.cell(start_row + 3, column, step.p2)
        worksheet.cell(start_row + 4, column, step.p3)
        worksheet.cell(start_row + 5, column, step.p4)
        worksheet.cell(start_row + 6, column, step.p5)


def blocks_by_id(blocks: list[TestCaseBlock]) -> dict[str, TestCaseBlock]:
    return {block.tc_id.upper(): block for block in blocks}
