"""Extension protocols and deterministic Demo Mode workflow service."""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from PySide6.QtCore import QObject, QThread, QTimer, Signal

from .domain import (
    ActivityEvent,
    AgentRunResult,
    ApprovalStatus,
    DocumentRecord,
    DocumentStatus,
    ModelStatus,
    ProposedStep,
    RunRecord,
    SourceRow,
    ValidationIssue,
    ValidationSeverity,
    WorkflowStage,
)
from .live_conversion import LiveConversionWorker
from .ollama_service import OllamaModelService
from .state import AppState


@runtime_checkable
class WorkbookService(Protocol):
    def load_demo(self) -> Sequence[SourceRow]:
        """Load the approved synthetic workbook into the current session."""

    def preflight(self) -> Mapping[str, Any]:
        """Return a read-only readiness summary."""


@runtime_checkable
class ConversionService(Protocol):
    def start(self) -> bool:
        """Start a non-blocking conversion run."""

    def cancel(self) -> bool:
        """Cancel the active run, if any."""

    def restart(self) -> bool:
        """Start a fresh run after completion or cancellation."""


@runtime_checkable
class ValidationService(Protocol):
    def revalidate_step(
        self,
        step_number: int,
        *,
        notify: bool = True,
    ) -> ValidationSeverity:
        """Recalculate validation findings for one proposed step."""

    def resolve_issue(self, issue_id: str, *, apply_suggestion: bool = True) -> bool:
        """Resolve a finding, optionally applying its proposed correction."""


@runtime_checkable
class ModelService(Protocol):
    def test_model(self) -> bool:
        """Test the configured local model endpoint."""

    def start_model(self) -> bool:
        """Start or reconnect to the configured model."""

    def stop_model(self) -> bool:
        """Stop the model for the demo session."""


@runtime_checkable
class RagService(Protocol):
    def reindex_document(self, document_id: str) -> bool:
        """Simulate rebuilding one document index."""


@runtime_checkable
class ExportService(Protocol):
    def simulate_export(self, output_path: str | None = None) -> bool:
        """Validate export readiness without writing a workbook."""


class DemoWorkflowService(QObject):
    """Timer-driven implementation used by the UI-first prototype.

    The service never reads or writes customer files.  Its public
    ``advance_once`` method performs exactly one timer tick, allowing unit tests
    to exercise the complete lifecycle without waiting for wall-clock time.
    """

    started = Signal()
    cancelled = Signal()
    finished = Signal(bool)
    ticked = Signal(int, object)

    _STAGE_ACTIONS: tuple[tuple[int, WorkflowStage, str], ...] = (
        (20, WorkflowStage.EXTRACTING, "Extracting selected source cases"),
        (40, WorkflowStage.RETRIEVING, "Retrieving function and signal context"),
        (80, WorkflowStage.CONVERTING, "Generating standardized TC2 steps"),
        (100, WorkflowStage.VALIDATING, "Validating functions and P1–P5 values"),
    )

    def __init__(
        self,
        state: AppState,
        *,
        model_service: OllamaModelService | None = None,
        tick_interval_ms: int = 250,
        progress_increment: int = 5,
        clock: Callable[[], datetime] | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        if tick_interval_ms <= 0:
            raise ValueError("tick_interval_ms must be positive")
        if not 1 <= progress_increment <= 100:
            raise ValueError("progress_increment must be between 1 and 100")

        self.state = state
        self.model_service = model_service
        self.tick_interval_ms = tick_interval_ms
        self.progress_increment = progress_increment
        # Local wall clock for Run activity — UTC made the Time column look "wrong"
        # (e.g. 05:00 when the machine was 01:00).
        self._clock = clock or (lambda: datetime.now().astimezone())
        self._timer = QTimer(self)
        self._timer.setInterval(tick_interval_ms)
        self._timer.timeout.connect(self.advance_once)
        self._run_started_at: datetime | None = None
        self._run_sequence = 0
        self._event_sequence = 0
        self._elapsed_ms = 0
        self._conversion_operation_id = ""
        self._used_live_agent = False
        self._agent_fallback_reason = ""
        self._live_thread: QThread | None = None
        self._live_worker: LiveConversionWorker | None = None
        self._live_elapsed_timer = QTimer(self)
        self._live_elapsed_timer.setInterval(500)
        self._live_elapsed_timer.timeout.connect(self._tick_live_elapsed)
        if self.model_service is not None:
            self.model_service.operation_succeeded.connect(
                self._model_operation_succeeded
            )
            self.model_service.operation_failed.connect(self._model_operation_failed)

    @property
    def timer(self) -> QTimer:
        """Expose the owned timer for Qt tests and diagnostics."""

        return self._timer

    @property
    def is_bms_mode(self) -> bool:
        return getattr(self.state, "workspace_mode", "") == "bms"

    @property
    def allowed_functions(self) -> tuple[str, ...]:
        return tuple(
            item.name for item in self.state.library_definitions if item.enabled
        )

    @property
    def has_live_model(self) -> bool:
        return self.model_service is not None

    def load_demo(self) -> Sequence[SourceRow]:
        self.reset()
        return tuple(self.state.source_rows)

    def preflight(self) -> dict[str, Any]:
        failed_documents = sum(
            document.status is DocumentStatus.FAILED for document in self.state.documents
        )
        usable_documents = max(0, self.state.document_count - failed_documents)
        has_selected_rows = self.state.selected_row_count > 0
        has_functions = self.state.function_count > 0
        has_variables = self.state.enabled_variable_count > 0
        bms_mode = self.is_bms_mode
        load_error = str(getattr(self.state, "workspace_load_error", "") or "")
        # Live Convert requires a ready local model. Demo timer path is more lenient.
        model_ready = self.state.model_status in {
            ModelStatus.READY,
            ModelStatus.RUNNING,
        }
        docs_ok = usable_documents > 0 or bms_mode
        # BMS mode does not require preloaded proposed steps — Convert creates them.
        has_output_or_ready_to_build = bool(self.state.proposed_steps) or bms_mode
        ok = bool(
            self.state.source_rows
            and has_output_or_ready_to_build
            and has_selected_rows
            and has_functions
            and has_variables
            and model_ready
            and docs_ok
            and not load_error
        )
        return {
            "ok": ok,
            "mode": "BMS Mode" if bms_mode else "Demo Mode",
            "bms_mode": bms_mode,
            "gold_mode": False,
            "workbook": self.state.workbook_name,
            "worksheet": self.state.worksheet_name,
            "selected_rows": self.state.selected_row_count,
            "source_rows": self.state.row_count,
            "proposed_steps": self.state.step_count,
            "variables": self.state.enabled_variable_count,
            "functions": self.state.function_count,
            "documents": self.state.document_count,
            "usable_documents": usable_documents,
            "documents_with_errors": failed_documents,
            "model_ready": model_ready,
            "workspace_load_error": load_error,
            "template": self.state.output_template,
            "domain": self.state.domain_profile,
            "model": self.state.model_name,
            "model_status": self.state.model_status,
            "issues": self.state.unresolved_issue_count,
            "conversion_completed": bool(
                getattr(self.state, "conversion_completed", False)
            ),
            "compliance_summary": dict(
                getattr(self.state, "compliance_summary", {}) or {}
            ),
        }

    def start(self) -> bool:
        if self.state.is_running:
            return False
        preflight = self.preflight()
        if not preflight["ok"]:
            missing: list[str] = []
            load_error = str(preflight.get("workspace_load_error") or "")
            if load_error:
                missing.append(f"BMS workbook ({load_error})")
            if not preflight["selected_rows"]:
                missing.append("selected BMS cases")
            if not preflight["functions"]:
                missing.append("approved actions")
            if not preflight["variables"]:
                missing.append("signal groups")
            if not preflight["model_ready"]:
                missing.append("local Qwen model (start it on AI & Knowledge)")
            if not preflight["usable_documents"] and not self.is_bms_mode:
                missing.append("a usable reference document")
            self.state.toast_requested.emit(
                "Make ready: " + ", ".join(missing) + ".",
                "error",
            )
            return False

        if self.is_bms_mode:
            return self._start_live_bms_conversion()
        return self._start_demo_timer_conversion()

    def _start_demo_timer_conversion(self) -> bool:
        self._run_started_at = self._clock()
        self._run_sequence += 1
        self._elapsed_ms = 0
        self._conversion_operation_id = ""
        self._used_live_agent = False
        self._agent_fallback_reason = ""
        self.state.export_succeeded = False
        self.state.last_export_path = ""
        self.state.set_workflow(
            WorkflowStage.EXTRACTING,
            0,
            "Preparing the approved demo workbook",
            running=True,
            elapsed_seconds=0,
        )
        self._add_activity(
            "INFO",
            (
                f"AI-assisted sample conversion started with {self.state.model_name}"
                if self.has_live_model
                else "Demo conversion started"
            ),
            progress=0,
            details={
                "workbook": self.state.workbook_name,
                "rows": self.state.selected_row_count,
                "template": self.state.output_template,
                "reference": self.state.workbook_name,
            },
        )
        self._timer.start()
        self.started.emit()
        return True

    def _start_live_bms_conversion(self) -> bool:
        selected = [row for row in self.state.source_rows if row.selected]
        workbook = str(
            getattr(self.state, "input_workbook_path", "")
            or ""
        )
        if not workbook:
            from hil_test_case_converter.core.gold_workspace import DEFAULT_INPUT

            workbook = str(DEFAULT_INPUT)

        self._run_started_at = self._clock()
        self._run_sequence += 1
        self._elapsed_ms = 0
        self.state.export_succeeded = False
        self.state.last_export_path = ""
        self.state.set_conversion_completed(False)
        self.state.conversion_failure_count = 0
        self.state.last_conversion_id = ""
        self.state.last_audit_path = ""
        self.state.proposed_steps = []
        self.state.issues = []
        self.state.compliance_summary = {
            "case_count": 0,
            "step_count": 0,
            "issue_count": 0,
            "compliant_steps": 0,
        }
        self.state.conversion_case_timings = []
        self.state.conversion_total_seconds = 0.0
        self.state.conversion_case_total = len(selected)
        self.state.conversion_case_index = 0
        self.state.conversion_current_case = ""
        self.state.conversion_case_elapsed_seconds = 0.0
        self.state.steps_changed.emit()
        self.state.issues_changed.emit()
        self.state.accuracy_changed.emit()

        self.state.set_workflow(
            WorkflowStage.CONVERTING,
            0,
            f"Starting live Qwen on {len(selected)} selected BMS case(s)…",
            running=True,
            elapsed_seconds=0,
        )
        self._add_activity(
            "INFO",
            f"Live Qwen conversion started · {len(selected)} case(s) · {self.state.model_id}",
            progress=0,
            details={
                "workbook": self.state.workbook_name,
                "cases": len(selected),
                "template": "TC2.xlsx",
                "model": self.state.model_id,
            },
        )

        thread = QThread(self)
        worker = LiveConversionWorker(
            selected_rows=selected,
            workbook_path=workbook,
            model_id=str(getattr(self.state, "model_id", "qwen3:4b")),
            endpoint=str(
                getattr(self.state, "model_endpoint", "http://127.0.0.1:11434")
            ),
        )
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.progress.connect(self._on_live_progress)
        worker.finished.connect(self._on_live_finished)
        worker.finished.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        self._live_thread = thread
        self._live_worker = worker
        self._live_case_started_at = time.monotonic()
        self._live_run_started_at = time.monotonic()
        self._live_elapsed_timer.start()
        thread.start()
        self.started.emit()
        return True

    def _tick_live_elapsed(self) -> None:
        if not self.state.is_running or self._live_worker is None:
            return
        overall = time.monotonic() - getattr(self, "_live_run_started_at", time.monotonic())
        case = time.monotonic() - getattr(self, "_live_case_started_at", time.monotonic())
        self.state.conversion_total_seconds = overall
        self.state.conversion_case_elapsed_seconds = case
        self.state.elapsed_seconds = int(overall)
        # Soft-fill progress within the current case band so the bar creeps
        # forward while Qwen is working (not only when a case completes).
        case_index = int(getattr(self.state, "conversion_case_index", 0) or 0)
        case_total = int(getattr(self.state, "conversion_case_total", 0) or 0)
        if case_total > 0 and case_index > 0:
            band_start = ((case_index - 1) / case_total) * 100.0
            band_end = (case_index / case_total) * 100.0
            # Asymptotic fill: approaches ~90% of the band, never the end.
            frac = case / (case + 28.0)
            soft = band_start + (band_end - band_start) * min(0.9, frac)
            soft_progress = max(int(self.state.progress), int(soft))
            if soft_progress > int(self.state.progress):
                self.state.progress = soft_progress
        # Refresh action text timestamps.
        action = self.state.current_action
        if " · " in action and "calling live Qwen" in action:
            base = action.split(" · calling live Qwen")[0]
            action = f"{base} · calling live Qwen… ({case:.0f}s)"
            self.state.current_action = action
        self.state.progress_changed.emit(self.state.progress, self.state.current_action)

    def _on_live_progress(self, percent: int, action: str, details: dict) -> None:
        self.state.conversion_case_index = int(details.get("case_index") or 0)
        self.state.conversion_case_total = int(details.get("case_total") or 0)
        self.state.conversion_current_case = str(details.get("case_id") or "")
        stage = str(details.get("stage") or "")
        if stage == "model":
            self._live_case_started_at = time.monotonic()
        self.state.conversion_case_elapsed_seconds = float(
            details.get("case_elapsed") or 0.0
        )
        total_elapsed = float(details.get("total_elapsed") or 0.0)
        self.state.conversion_total_seconds = total_elapsed
        self.state.set_workflow(
            WorkflowStage.CONVERTING,
            percent,
            action,
            running=True,
            elapsed_seconds=int(total_elapsed),
        )
        # Log each case as it finishes so Run activity fills during the run
        # (not only after the whole batch completes).
        if stage in {"complete_case", "error"}:
            self._record_live_case_activity(details, progress=percent)
        self.ticked.emit(percent, WorkflowStage.CONVERTING)

    def _record_live_case_activity(
        self, details: dict, *, progress: int | None = None
    ) -> None:
        case_id = str(details.get("case_id") or "?")
        seconds = float(
            details.get("case_elapsed")
            or details.get("last_case_seconds")
            or details.get("seconds")
            or 0.0
        )
        ok = bool(details.get("ok", str(details.get("stage") or "") == "complete_case"))
        step_count = int(details.get("step_count") or 0)
        error = str(details.get("error") or "")
        timing = {
            "case_id": case_id,
            "seconds": round(seconds, 2),
            "ok": ok,
            "step_count": step_count,
        }
        if not ok and error:
            timing["error"] = error
        self.state.conversion_case_timings = [
            *list(self.state.conversion_case_timings or []),
            timing,
        ]
        if ok:
            message = f"{case_id}: {seconds:.1f}s · {step_count} steps"
            level = "INFO"
        else:
            message = f"{case_id}: failed after {seconds:.1f}s · {error}"
            level = "ERROR"
        self._add_activity(level, message, progress=progress)

    def _on_live_finished(self, success: bool, payload: object) -> None:
        self._live_elapsed_timer.stop()
        data = payload if isinstance(payload, dict) else {}
        self._live_worker = None
        self._live_thread = None
        total_seconds = float(data.get("total_seconds") or 0.0)
        self.state.conversion_total_seconds = total_seconds
        self.state.conversion_case_timings = list(data.get("timings") or [])

        if data.get("cancelled"):
            # Partial results discarded on cancel for a clean restart.
            self.state.set_workflow(
                WorkflowStage.CANCELLED,
                self.state.progress,
                "Conversion cancelled · restart when ready",
                running=False,
                elapsed_seconds=int(total_seconds),
            )
            self._add_activity(
                "WARNING",
                f"Live conversion cancelled after {total_seconds:.1f}s",
                progress=self.state.progress,
            )
            self.state.toast_requested.emit(
                "Conversion cancelled",
                "Live Qwen run stopped. Select cases and start again when ready.",
            )
            self._append_run(WorkflowStage.CANCELLED)
            self.cancelled.emit()
            self.finished.emit(False)
            return

        if not success:
            error = str(data.get("error") or "Unknown conversion error")
            self.state.set_workflow(
                WorkflowStage.FAILED,
                self.state.progress,
                f"Conversion failed · {error}",
                running=False,
                elapsed_seconds=int(total_seconds),
            )
            self._add_activity("ERROR", f"Live conversion failed: {error}", progress=0)
            self.state.toast_requested.emit("Conversion failed", error)
            self._append_run(WorkflowStage.FAILED)
            self.finished.emit(False)
            return

        proposed = list(data.get("proposed_steps") or [])
        issues = list(data.get("issues") or [])
        summary = dict(data.get("summary") or {})
        failures = list(data.get("failures") or [])
        self.state.proposed_steps = proposed
        self.state.issues = issues
        self.state.compliance_summary = summary
        self.state.conversion_failure_count = len(failures)
        case_count = int(summary.get("case_count") or 0)
        step_count = int(summary.get("step_count") or 0)
        issue_count = int(summary.get("issue_count") or 0)
        failed_count = len(failures)
        # Unlock Review/Export only when at least one case produced steps.
        succeeded = case_count > 0 and bool(proposed)
        self.state.set_conversion_completed(succeeded)
        self.state.steps_changed.emit()
        self.state.issues_changed.emit()
        self.state.accuracy_changed.emit()
        if failed_count and not succeeded:
            action = (
                f"Failed · 0 succeeded · {failed_count} failed · "
                f"{total_seconds:.1f}s total — fix Ollama/model, then Restart conversion"
            )
            self.state.toast_requested.emit(
                "Conversion produced no steps",
                "Review stays locked until at least one case succeeds. "
                "Check Run activity, confirm Qwen3 14B is ready, then restart Convert.",
            )
        elif failed_count:
            action = (
                f"Finished · {case_count} succeeded · {failed_count} failed · "
                f"{step_count} steps · {total_seconds:.1f}s total"
            )
        else:
            action = (
                f"Complete · {case_count} succeeded · {step_count} steps · "
                f"{total_seconds:.1f}s total"
            )
        self.state.set_workflow(
            WorkflowStage.COMPLETE,
            100,
            action,
            running=False,
            elapsed_seconds=int(total_seconds),
        )
        # Prefer worker timings (authoritative) when present; per-case Run
        # activity lines were already emitted live in _on_live_progress.
        finished_timings = list(data.get("timings") or [])
        if finished_timings:
            self.state.conversion_case_timings = finished_timings
        self._add_activity(
            "INFO",
            (
                f"Live Qwen finished · overall {total_seconds:.1f}s · "
                f"{case_count} succeeded · {failed_count} failed · "
                f"{issue_count} naming/format issue(s)"
            ),
            progress=100,
            details={"total_seconds": total_seconds, "summary": summary},
        )

        from hil_test_case_converter.core.audit import (
            new_conversion_id,
            write_conversion_audit,
        )

        conversion_id = new_conversion_id()
        self.state.last_conversion_id = conversion_id
        try:
            audit_path = write_conversion_audit(
                conversion_id=conversion_id,
                model_id=str(data.get("model_id") or self.state.model_id),
                workbook_path=str(getattr(self.state, "input_workbook_path", "")),
                summary=summary,
                timings=list(self.state.conversion_case_timings),
                failures=failures,
                total_seconds=total_seconds,
            )
            self.state.last_audit_path = str(audit_path)
            self._add_activity(
                "INFO",
                f"Audit trail written · {audit_path.name}",
                progress=100,
                details={"audit_path": str(audit_path), "conversion_id": conversion_id},
            )
        except OSError as exc:
            self._add_activity(
                "WARNING",
                f"Could not write conversion audit: {exc}",
                progress=100,
            )

        if failures:
            self.state.toast_requested.emit(
                (
                    f"Conversion finished with {len(failures)} failed case(s). "
                    f"{case_count} succeeded in {total_seconds:.1f}s — Export is blocked "
                    "until Convert succeeds with no failures."
                ),
                "warning",
            )
        else:
            self.state.toast_requested.emit(
                f"{case_count} cases standardized to TC2 in {total_seconds:.1f}s.",
                "success",
            )
        self._append_run(WorkflowStage.COMPLETE)
        self.finished.emit(True)

    def cancel(self) -> bool:
        if not self.state.is_running:
            return False

        self._timer.stop()
        if self._live_worker is not None:
            # Interrupt the in-flight Ollama stream immediately; finished handler
            # will clear running state once the worker acknowledges cancel.
            self.state.set_workflow(
                WorkflowStage.CONVERTING,
                self.state.progress,
                "Cancelling… stopping live Qwen now",
                running=True,
                elapsed_seconds=self.state.elapsed_seconds,
            )
            self.state.toast_requested.emit(
                "Cancelling conversion",
                "Stopping the current Qwen request. This should take only a moment.",
            )
            self._live_worker.request_cancel()
            return True
        if self._conversion_operation_id and self.model_service is not None:
            self.model_service.cancel(self._conversion_operation_id)
            self._conversion_operation_id = ""
        self.state.set_workflow(
            WorkflowStage.CANCELLED,
            self.state.progress,
            "Conversion cancelled safely; ready to restart",
            running=False,
            elapsed_seconds=self.state.elapsed_seconds,
        )
        self._add_activity(
            "WARNING",
            "Conversion cancelled by the user",
            progress=self.state.progress,
        )
        self.state.toast_requested.emit(
            "Conversion cancelled",
            "The run stopped safely and can be restarted.",
        )
        self._append_run(WorkflowStage.CANCELLED)
        self.cancelled.emit()
        self.finished.emit(False)
        return True

    def restart(self) -> bool:
        if self.state.is_running:
            self.cancel()
        return self.start()

    def advance_once(self) -> None:
        """Advance one deterministic QTimer tick (demo mode only)."""

        if not self.state.is_running:
            return
        if self.is_bms_mode or self._live_worker is not None:
            # Live BMS conversion is driven by the worker thread, not the timer.
            return

        if self._conversion_operation_id:
            previous_seconds = self._elapsed_ms // 1000
            self._elapsed_ms += self.tick_interval_ms
            current_seconds = self._elapsed_ms // 1000
            if current_seconds == previous_seconds:
                return
            self.state.set_workflow(
                WorkflowStage.CONVERTING,
                self.state.progress,
                f"{self.state.model_name} is creating structured TC2 suggestions",
                running=True,
                elapsed_seconds=self._elapsed_ms // 1000,
            )
            self.ticked.emit(self.state.progress, WorkflowStage.CONVERTING)
            return

        previous_stage = self.state.workflow_stage
        next_progress = min(
            100,
            self.state.progress + self.progress_increment,
        )
        self._elapsed_ms += self.tick_interval_ms
        stage, action = self._stage_for_progress(next_progress)
        self.state.set_workflow(
            stage,
            next_progress,
            action,
            running=True,
            elapsed_seconds=self._elapsed_ms // 1000,
        )

        if stage is not previous_stage:
            reference = {
                WorkflowStage.EXTRACTING: self.state.workbook_name,
                WorkflowStage.RETRIEVING: f"{self.state.document_count} demo documents",
                WorkflowStage.CONVERTING: (
                    f"{self.state.selected_row_count} selected source rows"
                ),
                WorkflowStage.VALIDATING: "approved TC2 functions and parameters",
            }.get(stage, "")
            self._add_activity(
                "INFO",
                action,
                progress=next_progress,
                details={"reference": reference},
            )

        self.ticked.emit(next_progress, stage)
        if next_progress >= 40 and not self._used_live_agent and self.has_live_model:
            self._start_agent_conversion()
        if next_progress >= 100 and not self._conversion_operation_id:
            self._complete_run()

    def edit_step(self, step_number: int, field_name: str, value: str) -> bool:
        step = self.state.step_by_number(step_number)
        if step is None:
            return False
        try:
            old_value = step.value_for(field_name)
            step.set_value(field_name, value)
        except ValueError:
            return False
        if old_value == step.value_for(field_name):
            return True

        step.approval_status = ApprovalStatus.PENDING
        self.revalidate_step(step_number)
        self._add_activity(
            "INFO",
            f"Step {step_number} updated and revalidated",
            details={
                "field": field_name,
                "previous": old_value,
                "current": step.value_for(field_name),
                "reference": step.source_reference,
            },
        )
        return True

    def revalidate_step(
        self,
        step_number: int,
        *,
        notify: bool = True,
    ) -> ValidationSeverity:
        step = self.state.step_by_number(step_number)
        if step is None:
            raise ValueError(f"Unknown step number: {step_number}")

        current_specs = {issue.issue_id: issue for issue in self._expected_issues_for(step)}
        existing = {
            issue.issue_id: issue for issue in self.state.issues if issue.step_number == step_number
        }

        for issue_id, issue in existing.items():
            if issue_id not in current_specs:
                issue.resolved = True
                if not issue.resolution:
                    issue.resolution = "Resolved by editing the proposed step"

        for issue_id, expected in current_specs.items():
            if issue_id in existing:
                current = existing[issue_id]
                was_manually_resolved = (
                    current.resolved
                    and current.resolution
                    and not current.resolution.startswith("Resolved by editing")
                )
                current.severity = expected.severity
                current.title = expected.title
                current.message = expected.message
                current.field = expected.field
                current.suggested_value = expected.suggested_value
                current.source_reference = expected.source_reference
                current.confidence = expected.confidence
                if not was_manually_resolved:
                    current.resolved = False
                    current.resolution = ""
            else:
                self.state.issues.append(expected)

        unresolved = [
            issue.severity
            for issue in self.state.issues
            if issue.step_number == step_number and not issue.resolved
        ]
        step.validation_severity = max(
            unresolved,
            key=lambda severity: severity.rank,
            default=ValidationSeverity.VALID,
        )
        if step.validation_severity is ValidationSeverity.VALID:
            step.confidence = max(step.confidence, 0.96)

        if notify:
            self.state.notify_steps_changed()
            self.state.notify_issues_changed()
        return step.validation_severity

    def approve_step(self, step_number: int) -> bool:
        step = self.state.step_by_number(step_number)
        if step is None:
            return False
        step.approval_status = ApprovalStatus.APPROVED
        severity = self.revalidate_step(step_number)
        if severity is ValidationSeverity.VALID:
            step.approval_status = ApprovalStatus.RESOLVED
            self.state.notify_steps_changed()
        self._add_activity(
            "INFO",
            f"Step {step_number} approved by reviewer",
            details={
                "remaining_status": severity.value,
                "reference": step.source_reference,
            },
        )
        return True

    def move_step(self, step_number: int, new_position: int) -> bool:
        """Move and renumber a step while preserving issue/evidence links."""

        if not 1 <= new_position <= len(self.state.proposed_steps):
            return False
        old_index = next(
            (
                index
                for index, step in enumerate(self.state.proposed_steps)
                if step.step_number == step_number
            ),
            None,
        )
        if old_index is None:
            return False
        new_index = new_position - 1
        if old_index == new_index:
            return True

        old_numbers = {id(step): step.step_number for step in self.state.proposed_steps}
        moved = self.state.proposed_steps.pop(old_index)
        self.state.proposed_steps.insert(new_index, moved)
        old_to_new: dict[int, int] = {}
        for index, step in enumerate(self.state.proposed_steps, start=1):
            old_to_new[old_numbers[id(step)]] = index
            step.step_number = index
        for issue in self.state.issues:
            issue.step_number = old_to_new.get(
                issue.step_number,
                issue.step_number,
            )
        for evidence in self.state.evidence_items:
            evidence.step_number = old_to_new.get(
                evidence.step_number,
                evidence.step_number,
            )

        self.state.notify_steps_changed()
        self.state.notify_issues_changed()
        self._add_activity(
            "INFO",
            f"Moved step {step_number} to position {new_position}",
        )
        return True

    reorder_step = move_step

    def resolve_issue(
        self,
        issue_id: str,
        *,
        apply_suggestion: bool = True,
    ) -> bool:
        issue = self.state.issue_by_id(issue_id)
        if issue is None or issue.resolved:
            return False
        if issue.severity is ValidationSeverity.CRITICAL and not apply_suggestion:
            self.state.toast_requested.emit(
                "Critical correction required",
                "Apply the recommended correction before this finding can be resolved.",
            )
            return False

        clears_unused_parameter = (
            issue.title == "Unexpected parameter"
            and issue.field.lower() in ProposedStep.EDITABLE_FIELDS
        )
        if apply_suggestion and (issue.suggested_value or clears_unused_parameter):
            if issue.field.lower() == "approval":
                return self.approve_step(issue.step_number)
            if issue.field.lower() in ProposedStep.EDITABLE_FIELDS:
                return self.edit_step(
                    issue.step_number,
                    issue.field,
                    issue.suggested_value,
                )

        issue.resolved = True
        issue.resolution = "Accepted by reviewer in Demo Mode"
        step = self.state.step_by_number(issue.step_number)
        if step is not None:
            unresolved = [
                candidate.severity
                for candidate in self.state.issues
                if candidate.step_number == step.step_number and not candidate.resolved
            ]
            step.validation_severity = max(
                unresolved,
                key=lambda severity: severity.rank,
                default=ValidationSeverity.VALID,
            )
            if not unresolved:
                step.approval_status = ApprovalStatus.RESOLVED
        self.state.notify_steps_changed()
        self.state.notify_issues_changed()
        self._add_activity(
            "INFO",
            f"{issue.issue_id} resolved by reviewer",
            details={
                "apply_suggestion": apply_suggestion,
                "reference": issue.source_reference,
            },
        )
        return True

    def reset(self) -> None:
        self._timer.stop()
        if self.model_service is not None:
            self.model_service.cancel_all()
        self._run_started_at = None
        self._elapsed_ms = 0
        self._conversion_operation_id = ""
        self._used_live_agent = False
        self._agent_fallback_reason = ""
        self.state.reset()
        if self.model_service is not None:
            self.model_service.configure(
                endpoint=self.state.model_endpoint,
                model_id=self.state.model_id,
            )
            self.model_service.check_connection()
        mode = getattr(self.state, "workspace_mode", "demo")
        self._add_activity(
            "INFO",
            (
                "BMS workspace reloaded · select cases and run live Qwen Convert"
                if mode == "bms"
                else "Demo workspace reset to its original showcase data"
            ),
            progress=0,
        )

    def simulate_export(
        self,
        output_path: str | None = None,
        *,
        include_compliance_report: bool = True,
    ) -> bool:
        """Export readiness gate. BMS mode writes a real TC2 workbook."""

        if self.is_bms_mode:
            return self.export_tc2_workbook(
                output_path,
                include_compliance_report=include_compliance_report,
            )
        return self._simulate_demo_export(output_path)

    def _simulate_demo_export(self, output_path: str | None = None) -> bool:
        if not self.state.export_eligible:
            self.state.export_succeeded = False
            message = (
                f"Export blocked by {self.state.critical_issue_count} critical "
                f"and {self.state.review_issue_count} review-required issue(s)"
            )
            self._add_activity("ERROR", message)
            self.state.export_completed.emit(False, message)
            return False

        from hil_test_case_converter.core.user_paths import exports_dir

        path = output_path or str(exports_dir() / "BMS_Validation_Standardized.xlsx")
        self.state.export_succeeded = True
        self.state.last_export_path = path
        message = f"Demo export simulation completed: {path}"
        self._add_activity(
            "SUCCESS",
            message,
            details={"file_written": False, "mode": "Demo Mode"},
        )
        self.state.export_completed.emit(True, path)
        self.state.state_changed.emit()
        return True

    def export_tc2_workbook(
        self,
        output_path: str | None = None,
        *,
        include_compliance_report: bool = True,
    ) -> bool:
        """Write selected conversion results to a real TC2-layout .xlsx file."""

        if not self.state.export_eligible:
            self.state.export_succeeded = False
            message = (
                f"Export blocked by {self.state.critical_issue_count} critical "
                f"and {self.state.review_issue_count} review-required issue(s)"
            )
            self._add_activity("ERROR", message)
            self.state.export_completed.emit(False, message)
            return False

        from hil_test_case_converter.pipeline.export_blocks import (
            proposed_steps_to_tc2_blocks,
        )
        from hil_test_case_converter.pipeline.tc2_io import write_tc2_workbook

        from hil_test_case_converter.core.user_paths import exports_dir

        default_dir = exports_dir()
        path = Path(
            output_path
            or (default_dir / "BMS_Pack_Validation_Converted.xlsx")
        )
        if path.suffix.lower() not in {".xlsx", ".xlsm"}:
            path = path.with_suffix(".xlsx")

        blocks = proposed_steps_to_tc2_blocks(self.state.proposed_steps)
        if not blocks:
            self.state.export_succeeded = False
            message = "No active TC2 steps available to export."
            self._add_activity("ERROR", message)
            self.state.export_completed.emit(False, message)
            return False

        report_path: Path | None = None
        try:
            written = write_tc2_workbook(blocks, path)
            if include_compliance_report:
                report_path = written.with_suffix(".compliance.json")
                report_path.write_text(
                    json.dumps(
                        {
                            "workbook": str(written),
                            "case_count": len(blocks),
                            "step_count": sum(len(block.steps) for block in blocks),
                            "compliance_summary": dict(
                                getattr(self.state, "compliance_summary", {}) or {}
                            ),
                            "issue_count": int(getattr(self.state, "review_issue_count", 0))
                            + int(getattr(self.state, "critical_issue_count", 0)),
                        "model_id": str(getattr(self.state, "model_id", "")),
                        "conversion_id": str(
                            getattr(self.state, "last_conversion_id", "") or ""
                        ),
                        "audit_path": str(getattr(self.state, "last_audit_path", "") or ""),
                    },
                        indent=2,
                    ),
                    encoding="utf-8",
                )
        except OSError as exc:
            self.state.export_succeeded = False
            message = f"Could not write TC2 workbook: {exc}"
            self._add_activity("ERROR", message)
            self.state.export_completed.emit(False, message)
            return False

        self.state.export_succeeded = True
        self.state.last_export_path = str(written)
        message = f"TC2 workbook written: {written}"
        self._add_activity(
            "SUCCESS",
            message,
            details={
                "file_written": True,
                "mode": "bms",
                "cases": len(blocks),
                "report": str(report_path) if report_path is not None else "",
            },
        )
        self.state.export_completed.emit(True, str(written))
        self.state.state_changed.emit()
        return True

    def test_model(self) -> bool:
        if self.model_service is not None:
            self.model_service.check_connection()
            return True
        ready = self.state.model_status not in {
            ModelStatus.UNAVAILABLE,
            ModelStatus.ERROR,
        }
        stopped = self.state.model_status is ModelStatus.STOPPED
        self._add_activity(
            "SUCCESS" if ready else "ERROR",
            (
                (
                    "Ollama endpoint responded; "
                    f"{self.state.model_name} remains stopped"
                )
                if ready and stopped
                else f"Ollama connection verified; {self.state.model_name} is ready"
                if ready
                else "Ollama model test failed"
            ),
            details={"simulated": True},
        )
        return ready

    def start_model(self) -> bool:
        if self.model_service is not None:
            self.model_service.warm_model()
            return True
        if self.state.model_status in {ModelStatus.READY, ModelStatus.RUNNING}:
            return False
        self.state.set_model_status(ModelStatus.READY)
        self._add_activity("SUCCESS", f"{self.state.model_name} started")
        return True

    def stop_model(self) -> bool:
        if self.model_service is not None:
            self.model_service.stop_model()
            return True
        if self.state.model_status is ModelStatus.STOPPED:
            return False
        self.state.set_model_status(ModelStatus.STOPPED)
        self._add_activity("INFO", f"{self.state.model_name} stopped")
        return True

    def update_model(self) -> bool:
        if self.model_service is not None:
            self.model_service.check_connection()
            return True
        previous_status = self.state.model_status
        self.state.set_model_status(ModelStatus.UPDATING)
        self._add_activity(
            "INFO",
            f"Checked {self.state.model_name} for updates (simulated)",
        )
        self.state.set_model_status(
            ModelStatus.STOPPED
            if previous_status is ModelStatus.STOPPED
            else ModelStatus.READY
        )
        return True

    def set_model_configuration(
        self,
        *,
        endpoint: str | None = None,
        model_id: str | None = None,
    ) -> bool:
        if self.model_service is None:
            return False
        if self.state.is_running:
            self.state.toast_requested.emit(
                "Cannot change the model while conversion is running. Cancel first.",
                "warning",
            )
            return False
        self.model_service.configure(endpoint=endpoint, model_id=model_id)
        self.model_service.check_connection()
        return True

    def analyze_prepared_sample(
        self,
        *,
        temperature: float = 0.1,
        top_p: float = 0.9,
        context_size: int = 32768,
        response_limit: int = 4096,
    ) -> str:
        if self.model_service is None:
            return ""
        return self.model_service.analyze_source_rows(
            tuple(self.state.source_rows),
            tuple(self.state.library_definitions),
            sample_data=True,
            temperature=temperature,
            top_p=top_p,
            context_size=context_size,
            response_limit=response_limit,
        )

    def reindex_document(self, document_id: str) -> bool:
        document = self._document_by_id(document_id)
        if document is None:
            return False
        document.status = DocumentStatus.INDEXING
        document.error = ""
        self.state.notify_documents_changed()
        self._add_activity("INFO", f"Reindexing {document.name} (simulated)")

        # The prototype completes immediately after exposing the transient state.
        document.status = DocumentStatus.READY
        document.indexed_at = self._clock()
        if document.chunk_count == 0:
            document.chunk_count = 112
        self.state.notify_documents_changed()
        return True

    def remove_document(self, document_id: str) -> bool:
        document = self._document_by_id(document_id)
        if document is None:
            return False
        self.state.documents.remove(document)
        self.state.notify_documents_changed()
        self._add_activity("INFO", f"Removed {document.name} from Demo Mode")
        return True

    def add_demo_document(self, name: str = "Customer_Safety_Notes.pdf") -> DocumentRecord:
        index = len(self.state.documents) + 1
        document = DocumentRecord(
            document_id=f"DOC-NEW-{index:03d}",
            name=name,
            status=DocumentStatus.READY,
            category="Customer reference",
            file_type=name.rsplit(".", 1)[-1].upper() if "." in name else "FILE",
            chunk_count=48,
            size_kb=640,
            indexed_at=self._clock(),
            modified_at=self._clock(),
        )
        self.state.documents.append(document)
        self.state.notify_documents_changed()
        self._add_activity("SUCCESS", f"Added {name} to Demo Mode")
        return document

    def _complete_run(self) -> None:
        self._timer.stop()
        if self._used_live_agent:
            action = (
                f"Local Qwen proposal ready; {self.state.step_count} steps require review"
            )
            activity = (
                f"Accepted {self.state.step_count} structured suggestions from "
                f"{self.state.model_name} and completed deterministic checks"
            )
        else:
            action = (
                "Sample conversion complete; prepared fallback steps are ready for review"
            )
            activity = (
                "Loaded the prepared 16-step review fixture and completed scripted checks"
            )
        self.state.set_workflow(
            WorkflowStage.COMPLETE,
            100,
            action,
            running=False,
            elapsed_seconds=self.state.elapsed_seconds,
        )
        self._add_activity(
            "SUCCESS",
            activity,
            progress=100,
            details={
                "warnings": self.state.warning_issue_count,
                "review_required": self.state.review_issue_count,
                "critical": self.state.critical_issue_count,
                "reference": f"TC2 steps 1–{self.state.step_count}",
            },
        )
        self.state.toast_requested.emit(
            "Conversion complete",
            "The proposed TC2 steps are ready for review.",
        )
        self._append_run(WorkflowStage.COMPLETE)
        self.finished.emit(True)

    def _start_agent_conversion(self) -> None:
        if self.model_service is None or self._conversion_operation_id:
            return
        row_limit = int(
            getattr(self.model_service.client, "MAX_SAMPLE_ROWS", 8)
        )
        selected_source_rows = tuple(
            row.row_number
            for row in self.state.source_rows
            if row.selected
        )[:row_limit]
        cached = getattr(self.state, "agent_last_result", None)
        if (
            isinstance(cached, AgentRunResult)
            and cached.model_id == self.state.model_id
            and cached.input_source_rows == selected_source_rows
        ):
            self._apply_agent_result(cached)
            self._add_activity(
                "INFO",
                "Reused the most recent local Qwen result for the same sample rows",
                details={"request_id": cached.request_id, "cached": True},
            )
            return
        try:
            self._conversion_operation_id = self.analyze_prepared_sample()
        except (RuntimeError, ValueError) as exc:
            self._agent_fallback_reason = str(exc)
            self._add_activity(
                "WARNING",
                "The local model could not start; the prepared review fixture will be used",
                details={"reason": str(exc), "fallback": True},
            )
            return
        self._add_activity(
            "INFO",
            f"Sent {min(self.state.selected_row_count, row_limit)} of "
            f"{self.state.selected_row_count} selected normalized sample rows to "
            f"{self.state.model_name}",
            details={
                "model": self.state.model_id,
                "endpoint": self.state.model_endpoint,
                "sample_data": True,
            },
        )

    def _model_operation_succeeded(
        self,
        operation_id: str,
        kind: str,
        result: object,
    ) -> None:
        if (
            kind != "analysis"
            or not self._conversion_operation_id
            or operation_id != self._conversion_operation_id
        ):
            return
        self._conversion_operation_id = ""
        if not isinstance(result, AgentRunResult):
            self._agent_fallback_reason = "The model returned an unexpected result"
            return
        self._apply_agent_result(result)

    def _model_operation_failed(
        self,
        operation_id: str,
        kind: str,
        message: str,
    ) -> None:
        if (
            kind != "analysis"
            or not self._conversion_operation_id
            or operation_id != self._conversion_operation_id
        ):
            return
        self._conversion_operation_id = ""
        self._agent_fallback_reason = message
        self._add_activity(
            "WARNING",
            "Qwen could not complete this sample run; the prepared review fixture remains",
            details={"reason": message, "fallback": True},
        )
        self.state.toast_requested.emit(
            "Local AI fallback used",
            "Qwen did not finish, so the prepared sample proposal remains available.",
        )

    def _apply_agent_result(self, result: AgentRunResult) -> None:
        self.state.proposed_steps = list(result.proposed_steps)
        self.state.issues.clear()
        self.state.evidence_items.clear()
        for step in self.state.proposed_steps:
            step.approval_status = ApprovalStatus.PENDING
            self.revalidate_step(step.step_number, notify=False)
        self._append_agent_completeness_warnings(result)
        self.state.notify_steps_changed()
        self.state.notify_issues_changed()
        self._used_live_agent = True
        self._add_activity(
            "SUCCESS",
            f"{self.state.model_name} returned {result.step_count} structured TC2 suggestions",
            details={
                "elapsed_seconds": round(result.elapsed_seconds, 2),
                "input_rows": result.input_row_count,
                "model": result.model_id,
                "sample_data": result.used_sample_data,
            },
        )

    def _append_agent_completeness_warnings(
        self,
        result: AgentRunResult,
    ) -> None:
        source_lookup = {
            row.row_number: row
            for row in self.state.source_rows
            if row.row_number in result.input_source_rows
        }
        for source_row, source in source_lookup.items():
            related = [
                step
                for step in self.state.proposed_steps
                if step.source_row == source_row
            ]
            if not related:
                anchor = self.state.proposed_steps[0]
                self.state.issues.append(
                    ValidationIssue(
                        issue_id=f"ISS-SOURCE-{source_row:03d}-OMITTED",
                        step_number=anchor.step_number,
                        severity=ValidationSeverity.WARNING,
                        title="Source row omitted",
                        message=(
                            f"Qwen returned no TC2 step for normalized source row "
                            f"{source_row}."
                        ),
                        field="Coverage",
                        source_reference=source.source_reference,
                        confidence=1.0,
                    )
                )
                anchor.validation_severity = max(
                    anchor.validation_severity,
                    ValidationSeverity.WARNING,
                    key=lambda severity: severity.rank,
                )
                continue
            if (
                not source.expected_result.strip()
                or any(step.function == "xILReadCompare" for step in related)
            ):
                continue
            anchor = related[0]
            self.state.issues.append(
                ValidationIssue(
                    issue_id=(
                        f"ISS-{anchor.step_number:03d}-EXPECTED-RESULT-COVERAGE"
                    ),
                    step_number=anchor.step_number,
                    severity=ValidationSeverity.WARNING,
                    title="Expected result not verified",
                    message=(
                        "The source row includes an expected result, but Qwen did not "
                        "propose an xILReadCompare observation."
                    ),
                    field="Coverage",
                    source_reference=source.source_reference,
                    confidence=1.0,
                )
            )
            anchor.validation_severity = max(
                anchor.validation_severity,
                ValidationSeverity.WARNING,
                key=lambda severity: severity.rank,
            )

    def _append_run(self, status: WorkflowStage) -> None:
        started_at = self._run_started_at or self._clock()
        record = RunRecord(
            run_id=f"RUN-DEMO-{self._run_sequence:03d}",
            started_at=started_at,
            finished_at=self._clock(),
            status=status,
            row_count=self.state.selected_row_count,
            step_count=self.state.step_count if status is WorkflowStage.COMPLETE else 0,
            warning_count=self.state.warning_issue_count,
            critical_count=self.state.critical_issue_count,
            duration_seconds=self.state.elapsed_seconds,
            output_name="BMS_Validation_Standardized.xlsx",
        )
        self.state.runs.insert(0, record)
        self.state.notify_runs_changed()

    def _stage_for_progress(self, progress: int) -> tuple[WorkflowStage, str]:
        for upper_bound, stage, action in self._STAGE_ACTIONS:
            if progress <= upper_bound:
                return stage, action
        return WorkflowStage.VALIDATING, self._STAGE_ACTIONS[-1][2]

    def _expected_issues_for(self, step: ProposedStep) -> list[ValidationIssue]:
        issues: list[ValidationIssue] = []
        reference = step.source_reference
        definition = next(
            (
                item
                for item in self.state.library_definitions
                if item.name == step.function
            ),
            None,
        )

        if definition is None or not definition.enabled:
            issues.append(
                ValidationIssue(
                    issue_id=f"ISS-{step.step_number:03d}-UNKNOWN-FUNCTION",
                    step_number=step.step_number,
                    severity=ValidationSeverity.CRITICAL,
                    title="Unknown function",
                    message=f"{step.function or 'Blank'} is not in the approved library.",
                    field="Function",
                    suggested_value="empty",
                    source_reference=reference,
                    confidence=1.0,
                )
            )
        else:
            for index, value in enumerate(step.parameters, start=1):
                if index <= len(definition.parameters) or not value:
                    continue
                issues.append(
                    ValidationIssue(
                        issue_id=(
                            f"ISS-{step.step_number:03d}-UNUSED-PARAMETER-P{index}"
                        ),
                        step_number=step.step_number,
                        severity=ValidationSeverity.REVIEW_REQUIRED,
                        title="Unexpected parameter",
                        message=(
                            f"{step.function} defines {len(definition.parameters)} "
                            f"parameter(s); P{index} should be empty."
                        ),
                        field=f"P{index}",
                        suggested_value="",
                        source_reference=reference,
                        confidence=1.0,
                    )
                )

            source = next(
                (
                    row
                    for row in self.state.source_rows
                    if row.row_number == step.source_row
                ),
                None,
            )
            parameter_names = tuple(
                name.strip().lower() for name in definition.parameters
            )
            if source is not None and source.unit and "unit" in parameter_names:
                unit_index = parameter_names.index("unit") + 1
                unit_value = step.parameters[unit_index - 1]
                if unit_value and unit_value.casefold() != source.unit.casefold():
                    issues.append(
                        ValidationIssue(
                            issue_id=(
                                f"ISS-{step.step_number:03d}-UNIT-P{unit_index}"
                            ),
                            step_number=step.step_number,
                            severity=ValidationSeverity.REVIEW_REQUIRED,
                            title="Unit differs from source",
                            message=(
                                f"P{unit_index} uses {unit_value}; the normalized "
                                f"source row uses {source.unit}."
                            ),
                            field=f"P{unit_index}",
                            suggested_value=source.unit,
                            source_reference=reference,
                            confidence=1.0,
                        )
                    )

        if step.function == "xILWrite" and step.p1 == "CrashDetection":
            issues.append(
                ValidationIssue(
                    issue_id="ISS-007-SAFETY",
                    step_number=step.step_number,
                    severity=ValidationSeverity.WARNING,
                    title="Safety stimulus requires awareness",
                    message=(
                        "CrashDetection is safety-relevant. Confirm the bench is "
                        "safe before running this step."
                    ),
                    field="P1",
                    source_reference=reference,
                    confidence=0.82,
                )
            )

        if step.function == "xILReadCompare" and step.p1 == "LOI" and step.p2.upper() != "INACTIVE":
            issues.append(
                ValidationIssue(
                    issue_id="ISS-010-ENUM",
                    step_number=step.step_number,
                    severity=ValidationSeverity.REVIEW_REQUIRED,
                    title="Ambiguous expected state",
                    message="Normalize the expected LOI state to INACTIVE.",
                    field="P2",
                    suggested_value="INACTIVE",
                    source_reference=reference,
                    confidence=0.89,
                )
            )

        if step.function == "xILReadCompare" and step.p1 == "BusVoltage" and not step.p3:
            issues.append(
                ValidationIssue(
                    issue_id="ISS-012-TOLERANCE",
                    step_number=step.step_number,
                    severity=ValidationSeverity.WARNING,
                    title="Comparison tolerance not specified",
                    message="Review or add the customer-approved bus-voltage tolerance.",
                    field="P3",
                    suggested_value="±5",
                    source_reference=reference,
                    confidence=0.79,
                )
            )

        if (
            step.p1 == "ContactorStatus"
            and step.p2 == "CLOSED"
            and "verify" in step.description.lower()
            and step.function != "xILReadCompare"
        ):
            issues.append(
                ValidationIssue(
                    issue_id="ISS-014-FUNCTION",
                    step_number=step.step_number,
                    severity=ValidationSeverity.CRITICAL,
                    title="Write function used for feedback verification",
                    message="Use xILReadCompare to observe ContactorStatus feedback.",
                    field="Function",
                    suggested_value="xILReadCompare",
                    source_reference=reference,
                    confidence=0.97,
                )
            )

        if (
            step.function == "xILRevert"
            and step.p1 == "VCUPowerSupply"
            and step.approval_status is ApprovalStatus.PENDING
        ):
            issues.append(
                ValidationIssue(
                    issue_id="ISS-015-APPROVAL",
                    step_number=step.step_number,
                    severity=ValidationSeverity.REVIEW_REQUIRED,
                    title="Cleanup boundary needs approval",
                    message="Confirm this targeted revert before the final cleanup.",
                    field="Approval",
                    suggested_value="Approved",
                    source_reference=reference,
                    confidence=0.74,
                )
            )
        return issues

    def _add_activity(
        self,
        level: str,
        message: str,
        *,
        progress: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> ActivityEvent:
        self._event_sequence += 1
        event = ActivityEvent(
            event_id=f"EVT-{self._event_sequence:04d}",
            timestamp=self._clock(),
            stage=self.state.workflow_stage,
            level=level.upper(),
            message=message,
            progress=progress,
            details=details or {},
        )
        self.state.add_activity(event)
        return event

    def _document_by_id(self, document_id: str) -> DocumentRecord | None:
        return next(
            (document for document in self.state.documents if document.document_id == document_id),
            None,
        )
