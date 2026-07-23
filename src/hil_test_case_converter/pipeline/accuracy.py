"""Compare a generated TC2 workbook against gold TC2.xlsx."""

from __future__ import annotations

from pathlib import Path

from hil_test_case_converter.pipeline.models import (
    AccuracyReport,
    PipelineStep,
    StepMismatch,
    TestCaseBlock,
)
from hil_test_case_converter.pipeline.tc2_io import (
    blocks_by_id,
    read_tc2_workbook,
)


def _norm_function(value: str) -> str:
    return str(value or "").strip()


def _norm_param(value: str) -> str:
    return str(value or "").strip()


def compare_blocks(
    gold_blocks: list[TestCaseBlock],
    actual_blocks: list[TestCaseBlock],
) -> AccuracyReport:
    """Score step cells: Function + P1–P5 for every aligned step column."""

    gold_map = blocks_by_id(gold_blocks)
    actual_map = blocks_by_id(actual_blocks)

    total_cells = 0
    matched_cells = 0
    function_total = 0
    function_matched = 0
    param_total = 0
    param_matched = 0
    mismatches: list[StepMismatch] = []
    per_tc: dict[str, float] = {}

    for tc_id, gold_block in gold_map.items():
        actual_block = actual_map.get(tc_id)
        tc_total = 0
        tc_matched = 0
        gold_steps = gold_block.steps
        actual_steps = actual_block.steps if actual_block is not None else []
        max_len = max(len(gold_steps), len(actual_steps))

        for index in range(max_len):
            gold_step = gold_steps[index] if index < len(gold_steps) else PipelineStep("")
            actual_step = (
                actual_steps[index] if index < len(actual_steps) else PipelineStep("")
            )
            step_number = index + 1

            fields = (
                ("function", _norm_function(gold_step.function), _norm_function(actual_step.function)),
                ("p1", _norm_param(gold_step.p1), _norm_param(actual_step.p1)),
                ("p2", _norm_param(gold_step.p2), _norm_param(actual_step.p2)),
                ("p3", _norm_param(gold_step.p3), _norm_param(actual_step.p3)),
                ("p4", _norm_param(gold_step.p4), _norm_param(actual_step.p4)),
                ("p5", _norm_param(gold_step.p5), _norm_param(actual_step.p5)),
            )
            for field_name, expected, actual in fields:
                total_cells += 1
                tc_total += 1
                if expected == actual:
                    matched_cells += 1
                    tc_matched += 1
                else:
                    mismatches.append(
                        StepMismatch(
                            tc_id=tc_id,
                            step_index=step_number,
                            field=field_name,
                            expected=expected,
                            actual=actual,
                        )
                    )

            function_total += 1
            if _norm_function(gold_step.function) == _norm_function(actual_step.function):
                function_matched += 1
                for expected, actual in (
                    (_norm_param(gold_step.p1), _norm_param(actual_step.p1)),
                    (_norm_param(gold_step.p2), _norm_param(actual_step.p2)),
                    (_norm_param(gold_step.p3), _norm_param(actual_step.p3)),
                    (_norm_param(gold_step.p4), _norm_param(actual_step.p4)),
                    (_norm_param(gold_step.p5), _norm_param(actual_step.p5)),
                ):
                    param_total += 1
                    if expected == actual:
                        param_matched += 1

        per_tc[tc_id] = (tc_matched / tc_total) if tc_total else 1.0

    # Penalize unexpected extra TC blocks.
    extras = sorted(set(actual_map) - set(gold_map))
    overall = (matched_cells / total_cells) if total_cells else 0.0
    return AccuracyReport(
        overall_accuracy=overall,
        function_accuracy=(function_matched / function_total) if function_total else 0.0,
        parameter_accuracy=(param_matched / param_total) if param_total else 0.0,
        total_cells=total_cells,
        matched_cells=matched_cells,
        per_tc=per_tc,
        mismatches=mismatches,
        details={"extra_tc_ids": extras, "gold_tc_ids": sorted(gold_map)},
    )


def compare_workbooks(
    gold_path: str | Path,
    actual_path: str | Path,
    *,
    sheet_name: str = "TestCase",
) -> AccuracyReport:
    gold_blocks = read_tc2_workbook(gold_path, sheet_name=sheet_name)
    actual_blocks = read_tc2_workbook(actual_path, sheet_name=sheet_name)
    report = compare_blocks(gold_blocks, actual_blocks)
    report.details["gold_path"] = str(gold_path)
    report.details["actual_path"] = str(actual_path)
    return report
