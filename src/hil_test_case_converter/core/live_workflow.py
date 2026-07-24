"""Live BMS Convert orchestration (Qwen worker thread).

Owns the background :class:`LiveConversionWorker` for BMS Mode. Demo Mode
timer conversion stays on :class:`WorkflowService`. This module does not own
Review edits or Export writes.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import QObject, Qt, QThread, QTimer

from hil_test_case_converter.core.domain import WorkflowStage
from hil_test_case_converter.core.live_conversion import LiveConversionWorker

if TYPE_CHECKING:
    from hil_test_case_converter.core.services import WorkflowService


class LiveBmsConvertController(QObject):
    """Start / progress / finish / cancel live Qwen conversion for BMS Mode."""

    def __init__(self, host: WorkflowService) -> None:
        super().__init__(host)
        self._host = host
        self._live_thread: QThread | None = None
        self._live_worker: LiveConversionWorker | None = None
        self._live_case_started_at = 0.0
        self._live_run_started_at = 0.0
        self._live_elapsed_timer = QTimer(self)
        self._live_elapsed_timer.setInterval(500)
        self._live_elapsed_timer.timeout.connect(self.tick_elapsed)

    @property
    def worker(self) -> LiveConversionWorker | None:
        return self._live_worker

    @property
    def is_active(self) -> bool:
        thread = self._live_thread
        return thread is not None and thread.isRunning()

    def start(self) -> bool:
        host = self._host
        state = host.state

        # Refuse before mutating session state — a late restart during teardown
        # must not wipe Review/Export results from the completed run.
        if self._live_thread is not None and self._live_thread.isRunning():
            state.toast_requested.emit(
                "Conversion still stopping",
                "Wait a moment for the previous run to finish tearing down, then try again.",
            )
            return False

        selected = [row for row in state.source_rows if row.selected]
        workbook = str(getattr(state, "input_workbook_path", "") or "")
        if not workbook:
            from hil_test_case_converter.core.bms_workspace import DEFAULT_INPUT

            workbook = str(DEFAULT_INPUT)

        host._run_started_at = host._clock()
        host._begin_activity_cycle()
        host._elapsed_ms = 0
        state.export_succeeded = False
        state.last_export_path = ""
        state.set_conversion_completed(False)
        state.conversion_failure_count = 0
        state.last_conversion_id = ""
        state.last_audit_path = ""
        state.proposed_steps = []
        state.issues = []
        state.compliance_summary = {
            "case_count": 0,
            "step_count": 0,
            "issue_count": 0,
            "compliant_steps": 0,
        }
        state.conversion_case_timings = []
        state.conversion_total_seconds = 0.0
        state.conversion_case_total = len(selected)
        state.conversion_case_index = 0
        state.conversion_current_case = ""
        state.conversion_case_elapsed_seconds = 0.0
        state.steps_changed.emit()
        state.issues_changed.emit()
        state.accuracy_changed.emit()

        state.set_workflow(
            WorkflowStage.CONVERTING,
            0,
            f"Starting live Qwen on {len(selected)} selected BMS case(s)…",
            running=True,
            elapsed_seconds=0,
        )
        host._add_activity(
            "INFO",
            f"Live Qwen conversion started · {len(selected)} case(s) · {state.model_id}",
            progress=0,
            details={
                "workbook": state.workbook_name,
                "cases": len(selected),
                "template": "TC2.xlsx",
                "model": state.model_id,
            },
        )

        # Do not parent the QThread to the main-thread host. Parenting +
        # deleteLater previously raced into SIGSEGV in QObject::~QObject on the
        # worker thread right when a ~15–30s single-case run finished.
        thread = QThread()
        worker = LiveConversionWorker(
            selected_rows=selected,
            workbook_path=workbook,
            model_id=str(getattr(state, "model_id", "qwen3:4b")),
            endpoint=str(
                getattr(state, "model_endpoint", "http://127.0.0.1:11434")
            ),
        )
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        # Cross-thread UI updates must be queued onto the GUI thread.
        worker.progress.connect(
            self.on_progress, Qt.ConnectionType.QueuedConnection
        )
        # Order matters: handle payload on the GUI thread, then quit the worker
        # thread. Keep Python refs until thread.finished so sip wrappers are not
        # GC'd while Qt is still destroying the C++ objects (crash root cause).
        worker.finished.connect(
            self.on_finished, Qt.ConnectionType.QueuedConnection
        )
        worker.finished.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        thread.finished.connect(self._release_live_thread)
        thread.finished.connect(thread.deleteLater)
        self._live_thread = thread
        self._live_worker = worker
        self._live_case_started_at = time.monotonic()
        self._live_run_started_at = time.monotonic()
        self._live_elapsed_timer.start()
        thread.start()
        host.started.emit()
        return True

    def _release_live_thread(self) -> None:
        """Drop worker/thread refs only after the QThread has fully stopped."""

        self._live_elapsed_timer.stop()
        self._live_worker = None
        self._live_thread = None

    def request_cancel(self) -> bool:
        if self._live_worker is None:
            return False
        host = self._host
        state = host.state
        state.set_workflow(
            WorkflowStage.CONVERTING,
            state.progress,
            "Cancelling… stopping live Qwen now",
            running=True,
            elapsed_seconds=state.elapsed_seconds,
        )
        state.toast_requested.emit(
            "Cancelling conversion",
            "Stopping the current Qwen request. This should take only a moment.",
        )
        self._live_worker.request_cancel()
        return True

    def tick_elapsed(self) -> None:
        host = self._host
        state = host.state
        if not state.is_running or self._live_worker is None:
            return
        overall = time.monotonic() - self._live_run_started_at
        case = time.monotonic() - self._live_case_started_at
        state.conversion_total_seconds = overall
        state.conversion_case_elapsed_seconds = case
        state.elapsed_seconds = int(overall)
        case_index = int(getattr(state, "conversion_case_index", 0) or 0)
        case_total = int(getattr(state, "conversion_case_total", 0) or 0)
        if case_total > 0 and case_index > 0:
            band_start = ((case_index - 1) / case_total) * 100.0
            band_end = (case_index / case_total) * 100.0
            frac = case / (case + 28.0)
            soft = band_start + (band_end - band_start) * min(0.9, frac)
            soft_progress = max(int(state.progress), int(soft))
            if soft_progress > int(state.progress):
                state.progress = soft_progress
        action = state.current_action
        if " · " in action and "calling live Qwen" in action:
            base = action.split(" · calling live Qwen")[0]
            action = f"{base} · calling live Qwen… ({case:.0f}s)"
            state.current_action = action
        state.progress_changed.emit(state.progress, state.current_action)

    def on_progress(self, percent: int, action: str, details: dict) -> None:
        host = self._host
        state = host.state
        state.conversion_case_index = int(details.get("case_index") or 0)
        state.conversion_case_total = int(details.get("case_total") or 0)
        state.conversion_current_case = str(details.get("case_id") or "")
        stage = str(details.get("stage") or "")
        if stage == "model":
            self._live_case_started_at = time.monotonic()
        state.conversion_case_elapsed_seconds = float(
            details.get("case_elapsed") or 0.0
        )
        total_elapsed = float(details.get("total_elapsed") or 0.0)
        state.conversion_total_seconds = total_elapsed
        state.set_workflow(
            WorkflowStage.CONVERTING,
            percent,
            action,
            running=True,
            elapsed_seconds=int(total_elapsed),
        )
        if stage in {"complete_case", "error"}:
            self._record_case_activity(details, progress=percent)
        host.ticked.emit(percent, WorkflowStage.CONVERTING)

    def _record_case_activity(
        self, details: dict, *, progress: int | None = None
    ) -> None:
        host = self._host
        state = host.state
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
        timing: dict[str, Any] = {
            "case_id": case_id,
            "seconds": round(seconds, 2),
            "ok": ok,
            "step_count": step_count,
        }
        if not ok and error:
            timing["error"] = error
        state.conversion_case_timings = [
            *list(state.conversion_case_timings or []),
            timing,
        ]
        if ok:
            message = f"{case_id}: {seconds:.1f}s · {step_count} steps"
            level = "INFO"
        else:
            message = f"{case_id}: failed after {seconds:.1f}s · {error}"
            level = "ERROR"
        host._add_activity(level, message, progress=progress)

    def on_finished(self, success: bool, payload: object) -> None:
        host = self._host
        state = host.state
        self._live_elapsed_timer.stop()
        data = payload if isinstance(payload, dict) else {}
        # Refs cleared in _release_live_thread after thread.finished — not here.
        total_seconds = float(data.get("total_seconds") or 0.0)
        state.conversion_total_seconds = total_seconds
        state.conversion_case_timings = list(data.get("timings") or [])

        try:
            if data.get("cancelled"):
                state.set_workflow(
                    WorkflowStage.CANCELLED,
                    state.progress,
                    "Conversion cancelled · restart when ready",
                    running=False,
                    elapsed_seconds=int(total_seconds),
                )
                host._add_activity(
                    "WARNING",
                    f"Live conversion cancelled after {total_seconds:.1f}s",
                    progress=state.progress,
                )
                state.toast_requested.emit(
                    "Conversion cancelled",
                    "Live Qwen run stopped. Select cases and start again when ready.",
                )
                host._append_run(WorkflowStage.CANCELLED)
                host.cancelled.emit()
                host.finished.emit(False)
                return

            if not success:
                error = str(data.get("error") or "Unknown conversion error")
                state.set_workflow(
                    WorkflowStage.FAILED,
                    state.progress,
                    f"Conversion failed · {error}",
                    running=False,
                    elapsed_seconds=int(total_seconds),
                )
                host._add_activity(
                    "ERROR", f"Live conversion failed: {error}", progress=0
                )
                state.toast_requested.emit("Conversion failed", error)
                host._append_run(WorkflowStage.FAILED)
                host.finished.emit(False)
                return

            proposed = list(data.get("proposed_steps") or [])
            issues = list(data.get("issues") or [])
            summary = dict(data.get("summary") or {})
            failures = list(data.get("failures") or [])
            state.proposed_steps = proposed
            state.issues = issues
            state.compliance_summary = summary
            state.conversion_failure_count = len(failures)
            case_count = int(summary.get("case_count") or 0)
            step_count = int(summary.get("step_count") or 0)
            issue_count = int(summary.get("issue_count") or 0)
            failed_count = len(failures)
            succeeded = case_count > 0 and bool(proposed)
            state.set_conversion_completed(succeeded)
            state.steps_changed.emit()
            state.issues_changed.emit()
            state.accuracy_changed.emit()
            if failed_count and not succeeded:
                action = (
                    f"Failed · 0 succeeded · {failed_count} failed · "
                    f"{total_seconds:.1f}s total — fix Ollama/model, then Restart conversion"
                )
                state.toast_requested.emit(
                    "Conversion produced no steps",
                    "Review stays locked until at least one case succeeds. "
                    "Check Run activity, confirm the local model is ready, then restart Convert.",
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
            state.set_workflow(
                WorkflowStage.COMPLETE,
                100,
                action,
                running=False,
                elapsed_seconds=int(total_seconds),
            )
            finished_timings = list(data.get("timings") or [])
            if finished_timings:
                state.conversion_case_timings = finished_timings
            host._add_activity(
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
            state.last_conversion_id = conversion_id
            try:
                audit_path = write_conversion_audit(
                    conversion_id=conversion_id,
                    model_id=str(data.get("model_id") or state.model_id),
                    workbook_path=str(getattr(state, "input_workbook_path", "")),
                    summary=summary,
                    timings=list(state.conversion_case_timings),
                    failures=failures,
                    total_seconds=total_seconds,
                )
                state.last_audit_path = str(audit_path)
                host._add_activity(
                    "INFO",
                    f"Audit trail written · {audit_path.name}",
                    progress=100,
                    details={
                        "audit_path": str(audit_path),
                        "conversion_id": conversion_id,
                    },
                )
            except OSError as exc:
                host._add_activity(
                    "WARNING",
                    f"Could not write conversion audit: {exc}",
                    progress=100,
                )

            if failures:
                state.toast_requested.emit(
                    (
                        f"Conversion finished with {len(failures)} failed case(s). "
                        f"{case_count} succeeded in {total_seconds:.1f}s — Export is blocked "
                        "until Convert succeeds with no failures."
                    ),
                    "warning",
                )
            else:
                state.toast_requested.emit(
                    f"{case_count} cases standardized to TC2 in {total_seconds:.1f}s.",
                    "success",
                )
            host._append_run(WorkflowStage.COMPLETE)
            host.finished.emit(True)
        finally:
            host._end_activity_cycle()
