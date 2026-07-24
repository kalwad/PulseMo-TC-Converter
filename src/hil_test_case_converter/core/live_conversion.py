"""Background live Qwen conversion of selected BMS cases into TC2 steps.

``LiveConversionWorker`` runs off the UI thread (one case at a time), emits
progress/finished, and does not own Review gates or Export writes.
"""

from __future__ import annotations

import threading
import time
import traceback
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, Signal

from hil_test_case_converter.core.domain import (
    ApprovalStatus,
    ProposedStep,
    SourceRow,
    ValidationIssue,
    ValidationSeverity,
)
from hil_test_case_converter.domains.registry import get_default_registry
from hil_test_case_converter.pipeline.bms_reader import read_bms_sheet
from hil_test_case_converter.pipeline.compliance import check_step
from hil_test_case_converter.pipeline.converter import QwenConverter
from hil_test_case_converter.pipeline.domain_config import DomainConfig, load_domain_config
from hil_test_case_converter.pipeline.models import ConversionResult, NormalizedTestCase
from hil_test_case_converter.pipeline.ollama_client import (
    OllamaCancelled,
    PipelineOllamaClient,
)


def _source_cue(case: NormalizedTestCase, limit: int = 100) -> str:
    text = " ".join((case.objective or case.procedure or case.test_case_id).split())
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def _trim_case_text(case: NormalizedTestCase, *, max_chars: int = 2200) -> NormalizedTestCase:
    """Keep prompts bounded so local Qwen stays responsive."""

    procedure = case.procedure or ""
    acceptance = case.acceptance or ""
    if len(procedure) > max_chars:
        procedure = procedure[: max_chars - 1].rstrip() + "…"
    if len(acceptance) > 800:
        acceptance = acceptance[:799].rstrip() + "…"
    return NormalizedTestCase(
        test_case_id=case.test_case_id,
        sheet=case.sheet,
        requirement_id=case.requirement_id,
        objective=case.objective,
        procedure=procedure,
        acceptance=acceptance,
        excel_row=case.excel_row,
        output_tc_id=case.output_tc_id,
    )


def results_to_proposed(
    results: list[ConversionResult],
    config: DomainConfig,
) -> tuple[list[ProposedStep], list[ValidationIssue], dict[str, int]]:
    """Flatten conversion results into GUI steps + compliance issues."""

    steps: list[ProposedStep] = []
    issues: list[ValidationIssue] = []
    step_number = 1
    issue_seq = 1
    compliant_steps = 0
    for result in results:
        case = result.source
        cue = _source_cue(case, 80)
        active = [s for s in result.steps if s.function and s.function != "empty"]
        for _index, pipeline_step in enumerate(active, start=1):
            compliance = check_step(pipeline_step, config)
            severity = (
                ValidationSeverity.VALID
                if compliance.compliant
                else ValidationSeverity.REVIEW_REQUIRED
            )
            if compliance.compliant:
                compliant_steps += 1
            steps.append(
                ProposedStep(
                    step_number=step_number,
                    function=pipeline_step.function,
                    p1=pipeline_step.p1,
                    p2=pipeline_step.p2,
                    p3=pipeline_step.p3,
                    p4=pipeline_step.p4,
                    p5=pipeline_step.p5,
                    source_row=case.excel_row,
                    description=f"{case.test_case_id} · {cue}",
                    validation_severity=severity,
                    approval_status=(
                        ApprovalStatus.APPROVED
                        if compliance.compliant
                        else ApprovalStatus.PENDING
                    ),
                    confidence=1.0 if compliance.compliant else 0.55,
                    # Used by TC2 export grouping (TC1, TC2, …).
                    notes=result.output_tc_id or case.output_tc_id or case.test_case_id,
                )
            )
            for finding in compliance.issues:
                issues.append(
                    ValidationIssue(
                        issue_id=f"CMP-{issue_seq:04d}",
                        step_number=step_number,
                        severity=ValidationSeverity.REVIEW_REQUIRED,
                        title=finding.message,
                        message=finding.message,
                        field=finding.field,
                        suggested_value=finding.suggested_value,
                        source_reference=case.test_case_id,
                        confidence=0.8,
                    )
                )
                issue_seq += 1
            step_number += 1
    summary = {
        "case_count": len(results),
        "step_count": len(steps),
        "issue_count": len(issues),
        "compliant_steps": compliant_steps,
    }
    return steps, issues, summary


def _load_selected_cases(
    workbook_path: Path,
    selected_rows: list[SourceRow],
) -> list[NormalizedTestCase]:
    """Load only the sheets needed for the selected cases (not the whole workbook)."""

    sheets = sorted({row.worksheet for row in selected_rows})
    by_key: dict[tuple[str, str, int], NormalizedTestCase] = {}
    by_id: dict[tuple[str, str], NormalizedTestCase] = {}
    for sheet in sheets:
        for case in read_bms_sheet(workbook_path, sheet):
            if case.excel_row is not None:
                by_key[(case.sheet, case.test_case_id, case.excel_row)] = case
            by_id[(case.sheet, case.test_case_id)] = case

    selected_cases: list[NormalizedTestCase] = []
    missing: list[str] = []
    for row in selected_rows:
        key = (row.worksheet, row.test_case_id, row.row_number)
        case = by_key.get(key) or by_id.get((row.worksheet, row.test_case_id))
        if case is None:
            missing.append(f"{row.worksheet}/{row.test_case_id} (row {row.row_number})")
            continue
        selected_cases.append(
            _trim_case_text(
                NormalizedTestCase(
                    test_case_id=case.test_case_id,
                    sheet=case.sheet,
                    requirement_id=case.requirement_id,
                    objective=case.objective,
                    procedure=case.procedure,
                    acceptance=case.acceptance,
                    excel_row=case.excel_row,
                    output_tc_id=f"TC{len(selected_cases) + 1}",
                )
            )
        )
    if missing:
        preview = ", ".join(missing[:5])
        more = f" (+{len(missing) - 5} more)" if len(missing) > 5 else ""
        raise ValueError(
            f"{len(missing)} selected case(s) could not be loaded from the workbook: "
            f"{preview}{more}"
        )
    return selected_cases


class LiveConversionWorker(QObject):
    """Runs live Qwen conversion off the UI thread, one selected BMS case at a time."""

    progress = Signal(int, str, dict)  # percent, action, details
    finished = Signal(bool, object)  # success, payload dict
    cancelled = Signal()

    def __init__(
        self,
        *,
        selected_rows: list[SourceRow],
        workbook_path: str | Path,
        model_id: str = "qwen3:4b",
        endpoint: str = "http://127.0.0.1:11434",
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.selected_rows = list(selected_rows)
        self.workbook_path = Path(workbook_path)
        self.model_id = model_id
        self.endpoint = endpoint
        self._cancel = threading.Event()
        self._client: PipelineOllamaClient | None = None

    def request_cancel(self) -> None:
        self._cancel.set()
        if self._client is not None:
            self._client.request_cancel()

    def run(self) -> None:
        started = time.monotonic()
        try:
            config = load_domain_config(get_default_registry().get("bms"))
            self.progress.emit(
                0,
                f"Loading {len(self.selected_rows)} selected BMS case(s)…",
                {
                    "case_index": 0,
                    "case_total": len(self.selected_rows),
                    "case_id": "",
                    "case_elapsed": 0.0,
                    "total_elapsed": 0.0,
                    "stage": "load",
                },
            )
            selected_cases = _load_selected_cases(self.workbook_path, self.selected_rows)
            total = len(selected_cases)
            if total == 0:
                self.finished.emit(
                    False,
                    {"error": "No selected BMS cases could be loaded for conversion."},
                )
                return
            if self._cancel.is_set():
                self._emit_cancelled(started, [], [], [])
                return

            client = PipelineOllamaClient(
                endpoint=self.endpoint,
                model_id=self.model_id,
                # 14B demos often need 1–3 minutes/case; 45s was aborting warm runs.
                request_timeout=300.0,
                cancel_event=self._cancel,
            )
            self._client = client
            converter = QwenConverter(
                config,
                client=client,
                use_model=True,
                prefer_canonical_repair=False,
                context_size=3072,
            )

            # Load weights before the first real case so timing stays in the 15–30s band.
            self.progress.emit(
                0,
                f"Warming {self.model_id}…",
                {
                    "case_index": 0,
                    "case_total": total,
                    "case_id": "",
                    "case_elapsed": 0.0,
                    "total_elapsed": time.monotonic() - started,
                    "stage": "warm",
                },
            )
            try:
                client.chat(
                    system_prompt="Reply with valid JSON only.",
                    user_prompt='Return {"status":"ready"}.',
                    schema={
                        "type": "object",
                        "properties": {"status": {"type": "string"}},
                        "required": ["status"],
                        "additionalProperties": False,
                    },
                    temperature=0.0,
                    context_size=1024,
                    response_limit=32,
                )
            except OllamaCancelled:
                self._emit_cancelled(started, [], [], [])
                return

            results: list[ConversionResult] = []
            timings: list[dict[str, Any]] = []
            failures: list[dict[str, Any]] = []

            for index, case in enumerate(selected_cases, start=1):
                if self._cancel.is_set():
                    self._emit_cancelled(started, results, timings, failures)
                    return

                percent = int(((index - 1) / total) * 100)
                case_started = time.monotonic()
                self.progress.emit(
                    percent,
                    f"Case {index}/{total} · {case.test_case_id} · calling live Qwen…",
                    {
                        "case_index": index,
                        "case_total": total,
                        "case_id": case.test_case_id,
                        "case_elapsed": 0.0,
                        "total_elapsed": time.monotonic() - started,
                        "stage": "model",
                    },
                )
                try:
                    result = converter.convert(case)
                    case_seconds = float(
                        result.elapsed_seconds or (time.monotonic() - case_started)
                    )
                    results.append(result)
                    step_count = sum(
                        1
                        for step in result.steps
                        if step.function and step.function != "empty"
                    )
                    timings.append(
                        {
                            "case_id": case.test_case_id,
                            "output_tc_id": result.output_tc_id,
                            "seconds": round(case_seconds, 2),
                            "step_count": step_count,
                            "used_cache": bool(result.used_cache),
                            "model_id": result.model_id,
                            "ok": True,
                        }
                    )
                    self.progress.emit(
                        int((index / total) * 100),
                        (
                            f"Case {index}/{total} · {case.test_case_id} · "
                            f"done in {case_seconds:.1f}s"
                        ),
                        {
                            "case_index": index,
                            "case_total": total,
                            "case_id": case.test_case_id,
                            "case_elapsed": case_seconds,
                            "total_elapsed": time.monotonic() - started,
                            "stage": "complete_case",
                            "last_case_seconds": case_seconds,
                            "step_count": step_count,
                            "ok": True,
                        },
                    )
                except OllamaCancelled:
                    self._emit_cancelled(started, results, timings, failures)
                    return
                except Exception as exc:  # noqa: BLE001 — continue other cases
                    elapsed = time.monotonic() - case_started
                    raw_snippet = str(getattr(exc, "raw_response", "") or "")[:2000]
                    failure = {
                        "case_id": case.test_case_id,
                        "seconds": round(elapsed, 2),
                        "error": str(exc),
                    }
                    if raw_snippet:
                        failure["raw_response"] = raw_snippet
                    failures.append(failure)
                    timing = {
                        "case_id": case.test_case_id,
                        "seconds": round(elapsed, 2),
                        "ok": False,
                        "error": str(exc),
                    }
                    if raw_snippet:
                        timing["raw_response"] = raw_snippet
                    timings.append(timing)
                    self.progress.emit(
                        int((index / total) * 100),
                        f"Case {index}/{total} · {case.test_case_id} · failed ({elapsed:.1f}s)",
                        {
                            "case_index": index,
                            "case_total": total,
                            "case_id": case.test_case_id,
                            "case_elapsed": elapsed,
                            "total_elapsed": time.monotonic() - started,
                            "stage": "error",
                            "error": str(exc),
                            "ok": False,
                        },
                    )

            proposed, issues, summary = results_to_proposed(results, config)
            total_seconds = time.monotonic() - started
            self.finished.emit(
                True,
                {
                    "proposed_steps": proposed,
                    "issues": issues,
                    "summary": summary,
                    "timings": timings,
                    "failures": failures,
                    "total_seconds": total_seconds,
                    "model_id": self.model_id,
                },
            )
        except OllamaCancelled:
            self._emit_cancelled(started, [], [], [])
        except Exception as exc:  # noqa: BLE001
            self.finished.emit(
                False,
                {
                    "error": str(exc),
                    "traceback": traceback.format_exc(),
                    "total_seconds": time.monotonic() - started,
                },
            )
        finally:
            self._client = None

    def _emit_cancelled(
        self,
        started: float,
        results: list[ConversionResult],
        timings: list[dict[str, Any]],
        failures: list[dict[str, Any]],
    ) -> None:
        self.cancelled.emit()
        self.finished.emit(
            False,
            {
                "cancelled": True,
                "results": results,
                "timings": timings,
                "failures": failures,
                "total_seconds": time.monotonic() - started,
            },
        )
