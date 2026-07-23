"""Typed records for the BMS → TC2 conversion pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class PipelineStep:
    """One TC2 step (column) expressed in row-oriented form."""

    function: str
    p1: str = ""
    p2: str = ""
    p3: str = ""
    p4: str = ""
    p5: str = ""

    def as_tuple(self) -> tuple[str, str, str, str, str, str]:
        return (self.function, self.p1, self.p2, self.p3, self.p4, self.p5)

    def normalized(self) -> PipelineStep:
        return PipelineStep(
            function=str(self.function or "").strip(),
            p1=str(self.p1 or "").strip(),
            p2=str(self.p2 or "").strip(),
            p3=str(self.p3 or "").strip(),
            p4=str(self.p4 or "").strip(),
            p5=str(self.p5 or "").strip(),
        )


@dataclass(slots=True)
class NormalizedTestCase:
    """One customer test case extracted from a BMS workbook."""

    test_case_id: str
    sheet: str
    requirement_id: str = ""
    objective: str = ""
    procedure: str = ""
    acceptance: str = ""
    excel_row: int | None = None
    output_tc_id: str = ""

    @property
    def source_text(self) -> str:
        parts = [
            f"Test Case ID: {self.test_case_id}",
            f"Sheet: {self.sheet}",
            f"Requirement ID: {self.requirement_id}",
            f"Objective: {self.objective}",
            f"Procedure:\n{self.procedure}",
            f"Acceptance Criteria:\n{self.acceptance}",
        ]
        return "\n".join(parts)


@dataclass(slots=True)
class Tc2CaseBlock:
    """One TC2 block (TC1, TC2, …) with ordered steps."""

    tc_id: str
    steps: list[PipelineStep] = field(default_factory=list)
    start_row: int | None = None


# Backward-compatible alias (not collected by pytest).
TestCaseBlock = Tc2CaseBlock
TestCaseBlock.__test__ = False  # type: ignore[attr-defined]


@dataclass(slots=True)
class ConversionResult:
    """Converted output for one input case."""

    output_tc_id: str
    source: NormalizedTestCase
    steps: list[PipelineStep]
    model_id: str = ""
    elapsed_seconds: float = 0.0
    used_cache: bool = False
    raw_excerpt: str = ""


@dataclass(slots=True)
class StepMismatch:
    tc_id: str
    step_index: int
    field: str
    expected: str
    actual: str

    def describe(self) -> str:
        return (
            f"{self.tc_id} Step{self.step_index} {self.field}: "
            f"expected {self.expected!r} got {self.actual!r}"
        )


@dataclass(slots=True)
class AccuracyReport:
    """Measured accuracy of a generated TC2 workbook against gold."""

    overall_accuracy: float
    function_accuracy: float
    parameter_accuracy: float
    total_cells: int
    matched_cells: int
    per_tc: dict[str, float] = field(default_factory=dict)
    mismatches: list[StepMismatch] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "overall_accuracy_percent": round(self.overall_accuracy * 100, 4),
            "function_accuracy_percent": round(self.function_accuracy * 100, 4),
            "parameter_accuracy_percent": round(self.parameter_accuracy * 100, 4),
            "total_cells": self.total_cells,
            "matched_cells": self.matched_cells,
            "per_tc_accuracy_percent": {
                key: round(value * 100, 4) for key, value in self.per_tc.items()
            },
            "mismatch_count": len(self.mismatches),
            "mismatches": [item.describe() for item in self.mismatches[:200]],
            "details": self.details,
        }
