"""Build the GUI workspace from the real BMS input + TC2 format reference."""

from __future__ import annotations

from pathlib import Path

from hil_test_case_converter.core.domain import (
    ApprovalStatus,
    DemoFixture,
    ProposedStep,
    SourceRow,
    ValidationSeverity,
)
from hil_test_case_converter.core.fixtures import (
    VARIABLE_CATEGORIES,
    _documents,
    _library_definitions,
    _runs,
)
from hil_test_case_converter.domains.registry import get_default_registry
from hil_test_case_converter.pipeline.bms_reader import list_bms_sheets, read_bms_sheet
from hil_test_case_converter.pipeline.domain_config import load_domain_config
from hil_test_case_converter.pipeline.models import PipelineStep, TestCaseBlock
from hil_test_case_converter.pipeline.tc2_io import read_tc2_workbook

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_INPUT = REPO_ROOT / "BMS_Test_Procedures_LB_6B_CR7.xlsx"
DEFAULT_FORMAT_REFERENCE = REPO_ROOT / "TC2.xlsx"

# Pre-select a small Impact Response set so Convert is intentional.
_DEFAULT_SELECTED_PREFIX = "TC_ImpactResponse_"
_DEFAULT_SELECTED_COUNT = 10
# Full workbook has 11 sheets / 685 cases; GUI loads Impact Response first for
# responsiveness. Conversion still standardizes every *selected* case with live Qwen.
_DEFAULT_GUI_SHEETS = ("Impact Response",)


def _pipeline_to_proposed(
    blocks: list[TestCaseBlock],
    *,
    source_row_by_tc: dict[str, int] | None = None,
    confidence: float = 1.0,
) -> list[ProposedStep]:
    source_row_by_tc = source_row_by_tc or {}
    steps: list[ProposedStep] = []
    step_number = 1
    for block in blocks:
        for index, step in enumerate(block.steps, start=1):
            if step.function == "empty":
                continue
            steps.append(
                ProposedStep(
                    step_number=step_number,
                    function=step.function,
                    p1=step.p1,
                    p2=step.p2,
                    p3=step.p3,
                    p4=step.p4,
                    p5=step.p5,
                    source_row=source_row_by_tc.get(block.tc_id.upper()),
                    description=f"{block.tc_id} Step{index}",
                    validation_severity=ValidationSeverity.VALID,
                    approval_status=ApprovalStatus.PENDING,
                    confidence=confidence,
                    notes=block.tc_id,
                )
            )
            step_number += 1
    return steps


def _active_pipeline_steps(steps: list[PipelineStep]) -> list[PipelineStep]:
    return [step for step in steps if step.function and step.function != "empty"]


def _plain_objective(text: str, limit: int = 140) -> str:
    cleaned = " ".join(str(text or "").split())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 1].rstrip() + "…"


def build_bms_workspace(
    *,
    input_workbook: Path | None = None,
    format_workbook: Path | None = None,
) -> tuple[DemoFixture, list[ProposedStep], list[TestCaseBlock]]:
    """Load all BMS cases for selection and TC2.xlsx as a format example only.

    Does **not** pre-convert or score against TC2. Review stays empty until live
    Convert finishes. Returns ``(fixture, format_reference_steps, format_blocks)``.
    """

    input_path = input_workbook or DEFAULT_INPUT
    format_path = format_workbook or DEFAULT_FORMAT_REFERENCE
    config = load_domain_config(get_default_registry().get("bms"))
    available = list_bms_sheets(input_path)
    sheets = [name for name in available if name in _DEFAULT_GUI_SHEETS] or available[:1]
    cases = []
    for sheet_name in sheets:
        cases.extend(read_bms_sheet(input_path, sheet_name))

    impact_ids = sorted(
        case.test_case_id
        for case in cases
        if case.test_case_id.startswith(_DEFAULT_SELECTED_PREFIX)
    )[:_DEFAULT_SELECTED_COUNT]
    selected_ids = set(impact_ids)

    source_rows: list[SourceRow] = []
    for index, case in enumerate(cases, start=1):
        excel_row = case.excel_row or index
        source_rows.append(
            SourceRow(
                row_number=excel_row,
                worksheet=case.sheet,
                test_case_id=case.test_case_id,
                requirement_id=case.requirement_id,
                description=_plain_objective(case.objective or case.test_case_id),
                precondition=case.requirement_id,
                action=_plain_objective(case.procedure, limit=280),
                expected_result=_plain_objective(case.acceptance, limit=180),
                variable=case.sheet,
                value="",
                unit="",
                selected=case.test_case_id in selected_ids,
            )
        )

    format_blocks = read_tc2_workbook(format_path)
    format_active = [
        TestCaseBlock(tc_id=block.tc_id, steps=_active_pipeline_steps(block.steps))
        for block in format_blocks[:1]
    ]
    format_steps = _pipeline_to_proposed(format_active, confidence=1.0)

    sheets = sorted({row.worksheet for row in source_rows})
    fixture = DemoFixture(
        workspace_name="BMS → TC2 company format",
        workbook_name=input_path.name,
        worksheet_name=sheets[0] if len(sheets) == 1 else f"{len(sheets)} sheets",
        output_template="TC2.xlsx",
        report_name="BMS TC2 Conversion",
        log_name="BMS_TC2_Run",
        mdf_format="MDF 4.10",
        variable_count=len(config.canonical_variables),
        variable_categories=VARIABLE_CATEGORIES,
        source_rows=source_rows,
        proposed_steps=[],  # empty until live Convert
        issues=[],
        evidence_items=[],
        library_definitions=_library_definitions(),
        documents=_documents(),
        runs=_runs(),
    )
    return fixture, format_steps, format_blocks


def build_gold_workspace(
    *,
    input_workbook: Path | None = None,
    gold_workbook: Path | None = None,
    manifest_path: Path | None = None,
    use_model: bool = False,
):
    """Backward-compatible alias — now returns BMS format workspace (no scoring).

    The old gold exact-match preload is intentionally removed. ``use_model`` and
    ``manifest_path`` are ignored.
    """

    del use_model, manifest_path
    fixture, format_steps, _blocks = build_bms_workspace(
        input_workbook=input_workbook,
        format_workbook=gold_workbook,
    )

    class _NullReport:
        overall_accuracy = 0.0

        def to_dict(self) -> dict:
            return {
                "overall_accuracy_percent": 0.0,
                "function_accuracy_percent": 0.0,
                "parameter_accuracy_percent": 0.0,
                "mismatch_count": 0,
            }

    return fixture, _NullReport(), format_steps
