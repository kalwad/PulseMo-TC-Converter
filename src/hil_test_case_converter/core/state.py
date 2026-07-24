"""Signal-driven application state for the desktop prototype."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping

from PySide6.QtCore import QObject, Signal

from .bms_workspace import build_bms_workspace, empty_bms_failure_fixture
from .domain import (
    ActivityEvent,
    DemoFixture,
    DocumentRecord,
    EvidenceItem,
    LibraryDefinition,
    ModelStatus,
    ProposedStep,
    RunRecord,
    SourceRow,
    ValidationIssue,
    ValidationSeverity,
    WorkflowStage,
)
from .fixtures import build_demo_fixture


class AppState(QObject):
    """Observable session state shared by all pages.

    Lists contain mutable typed records so Qt table models can efficiently
    expose them without translating an additional storage layer.  Mutations
    should be performed through :class:`WorkflowService`, which emits the
    corresponding change signals.
    """

    reset_completed = Signal()
    state_changed = Signal()
    source_rows_changed = Signal()
    workflow_changed = Signal(object)
    progress_changed = Signal(int, str)
    activity_added = Signal(object)
    activities_changed = Signal()
    steps_changed = Signal()
    issues_changed = Signal()
    documents_changed = Signal()
    runs_changed = Signal()
    model_status_changed = Signal(object)
    export_eligibility_changed = Signal(bool)
    export_completed = Signal(bool, str)
    toast_requested = Signal(str, str)
    navigation_requested = Signal(str)
    accuracy_changed = Signal()
    conversion_lock_changed = Signal(bool)

    def __init__(
        self,
        fixture: DemoFixture | None = None,
        parent: QObject | None = None,
        *,
        use_bms_workspace: bool = False,
    ) -> None:
        super().__init__(parent)
        self._last_export_eligibility = False
        # Format example from TC2.xlsx (not expected answers).
        self.format_reference_steps: list[ProposedStep] = []
        self.gold_steps: list[ProposedStep] = []  # alias kept for older Review code
        self.accuracy_report = None
        self.accuracy_percent = 0.0
        self.compliance_summary: dict[str, int] = {
            "case_count": 0,
            "step_count": 0,
            "issue_count": 0,
            "compliant_steps": 0,
        }
        self.workspace_mode = "demo"
        self.conversion_completed = False
        self.conversion_failure_count = 0
        self.last_conversion_id = ""
        self.last_audit_path = ""
        self.conversion_case_timings: list[dict[str, object]] = []
        self.conversion_total_seconds = 0.0
        self.conversion_current_case = ""
        self.conversion_case_index = 0
        self.conversion_case_total = 0
        self.conversion_case_elapsed_seconds = 0.0
        self.input_workbook_path = ""
        self.workspace_load_error = ""
        load_bms = bool(use_bms_workspace)
        if fixture is not None:
            self._apply_fixture(fixture, emit=False)
        elif load_bms:
            self._load_bms_workspace(emit=False)
        else:
            self._apply_fixture(build_demo_fixture(), emit=False)
            self.conversion_completed = True  # demo fixture already has review steps
        self._last_export_eligibility = self.export_eligible

    def _load_bms_workspace(self, *, emit: bool) -> None:
        """Load live BMS workbook or enter a blocked BMS error state (never demo)."""

        from hil_test_case_converter.core.runtime_paths import default_bms_input

        try:
            bms_fixture, format_steps, _blocks = build_bms_workspace()
            self._apply_fixture(bms_fixture, emit=emit)
            self.format_reference_steps = format_steps
            self.gold_steps = format_steps
            self.workspace_mode = "bms"
            self.conversion_completed = False
            self.conversion_failure_count = 0
            self.last_conversion_id = ""
            self.last_audit_path = ""
            self.workspace_load_error = ""
            self.input_workbook_path = str(default_bms_input())
            self.current_action = (
                f"BMS workbook ready · {self.selected_row_count} cases selected · "
                "run Convert for live Qwen → TC2"
            )
        except Exception as exc:  # noqa: BLE001 — keep BMS mode; do not disguise as demo
            self._apply_fixture(empty_bms_failure_fixture(str(exc)), emit=emit)
            self.format_reference_steps = []
            self.gold_steps = []
            self.workspace_mode = "bms"
            self.conversion_completed = False
            self.conversion_failure_count = 0
            self.last_conversion_id = ""
            self.last_audit_path = ""
            self.workspace_load_error = str(exc)
            self.input_workbook_path = ""
            self.current_action = f"BMS workbook failed to load: {exc}"
            self.toast_requested.emit(
                f"BMS workbook failed to load — Convert is blocked. {exc}",
                "error",
            )

    def _apply_fixture(self, fixture: DemoFixture, *, emit: bool) -> None:
        self.workspace_name = fixture.workspace_name
        self.workbook_name = fixture.workbook_name
        self.worksheet_name = fixture.worksheet_name
        self.output_template = fixture.output_template
        self.report_name = fixture.report_name
        self.log_name = fixture.log_name
        self.mdf_format = fixture.mdf_format
        self.domain_profile = "Battery Management System (BMS)"
        self.configuration_options = {
            "Use approved reference documents when a mapping is unclear": True,
            "Keep the original Excel row number with each proposed step": True,
            "Standardize engineering units": True,
            "Suggest corrections for review": True,
            "Prevent export while critical issues remain": True,
            "Fill unused TC2 step columns with empty": True,
        }
        self.variable_count = fixture.variable_count
        self.variable_categories = fixture.variable_categories
        self.enabled_variable_categories = set(fixture.variable_categories)
        self.enabled_variable_count = fixture.variable_count

        self.source_rows: list[SourceRow] = fixture.source_rows
        self.proposed_steps: list[ProposedStep] = fixture.proposed_steps
        self.issues: list[ValidationIssue] = fixture.issues
        self.evidence_items: list[EvidenceItem] = fixture.evidence_items
        self.library_definitions: list[LibraryDefinition] = fixture.library_definitions
        self.documents: list[DocumentRecord] = fixture.documents
        self.runs: list[RunRecord] = fixture.runs
        self.activity_events: list[ActivityEvent] = []

        self.workflow_stage = WorkflowStage.READY
        self.progress = 0
        self.current_action = "Workspace ready"
        self.is_running = False
        self.elapsed_seconds = 0
        self.model_status = ModelStatus.READY
        self.model_name = "Qwen3 14B Q4_K_M"
        self.model_id = "qwen3:14b"
        self.model_endpoint = "http://127.0.0.1:11434"
        self.model_provider = "Ollama"
        self.model_runtime_version = ""
        self.model_installed = False
        self.model_last_error = ""
        self.agent_last_result = None
        from hil_test_case_converter.core.model_profiles import APPROVED_MODEL_DISPLAY_NAMES

        self.approved_models = APPROVED_MODEL_DISPLAY_NAMES
        self.export_succeeded = False
        self.last_export_path = ""
        self.source_selection_mode = "all"
        # BMS mode clears conversion results on fixture reload.
        if getattr(self, "workspace_mode", "demo") == "bms":
            self.conversion_completed = False
            self.proposed_steps = list(fixture.proposed_steps)
            self.conversion_case_timings = []
            self.conversion_total_seconds = 0.0

        if emit:
            self.source_rows_changed.emit()
            self.steps_changed.emit()
            self.issues_changed.emit()
            self.documents_changed.emit()
            self.runs_changed.emit()
            self.model_status_changed.emit(self.model_status)
            self.workflow_changed.emit(self.workflow_stage)
            self.progress_changed.emit(self.progress, self.current_action)
            self.accuracy_changed.emit()
            self.reset_completed.emit()
            self.state_changed.emit()
            self._emit_eligibility_if_changed(force=True)

    @property
    def steps(self) -> list[ProposedStep]:
        """Compatibility alias for pages that use the shorter collection name."""

        return self.proposed_steps

    @property
    def libraries(self) -> list[LibraryDefinition]:
        return self.library_definitions

    @property
    def activities(self) -> list[ActivityEvent]:
        return self.activity_events

    @property
    def row_count(self) -> int:
        return len(self.source_rows)

    @property
    def selected_row_count(self) -> int:
        return sum(row.selected for row in self.source_rows)

    @property
    def step_count(self) -> int:
        return sum(step.active for step in self.proposed_steps)

    @property
    def function_count(self) -> int:
        return sum(definition.enabled for definition in self.library_definitions)

    @property
    def function_total_count(self) -> int:
        return len(self.library_definitions)

    @property
    def document_count(self) -> int:
        return len(self.documents)

    @property
    def unresolved_issues(self) -> list[ValidationIssue]:
        return [issue for issue in self.issues if not issue.resolved]

    @property
    def unresolved_issue_count(self) -> int:
        return len(self.unresolved_issues)

    @property
    def critical_issue_count(self) -> int:
        return self.issue_count(ValidationSeverity.CRITICAL)

    @property
    def warning_issue_count(self) -> int:
        return self.issue_count(ValidationSeverity.WARNING)

    @property
    def review_issue_count(self) -> int:
        return self.issue_count(ValidationSeverity.REVIEW_REQUIRED)

    @property
    def valid_step_count(self) -> int:
        return sum(
            step.active and step.validation_severity is ValidationSeverity.VALID
            for step in self.proposed_steps
        )

    @property
    def issue_counts(self) -> dict[ValidationSeverity, int]:
        counts = Counter(issue.severity for issue in self.unresolved_issues)
        return {severity: counts[severity] for severity in ValidationSeverity}

    def issue_count(self, severity: ValidationSeverity) -> int:
        return sum(not issue.resolved and issue.severity is severity for issue in self.issues)

    @property
    def export_eligible(self) -> bool:
        return not self.export_blocking_reasons

    @property
    def export_configuration_blockers(self) -> tuple[str, ...]:
        """Explain setup that makes the review output unsafe to export."""

        blockers: list[str] = []
        if self.workspace_mode == "bms" and not self.conversion_completed:
            blockers.append("Run Convert so live Qwen can build TC2 steps.")
        if self.workspace_mode == "bms" and int(getattr(self, "conversion_failure_count", 0) or 0) > 0:
            blockers.append(
                "One or more cases failed during Convert — re-run Convert without failed cases, "
                "or fix Ollama/model errors first."
            )
        if not self.proposed_steps:
            blockers.append("No proposed TC2 steps are available.")
        if self.selected_row_count <= 0:
            blockers.append("Select at least one source case.")
        if self.enabled_variable_count <= 0:
            blockers.append("Enable at least one BMS signal group.")

        enabled_functions = {
            definition.name
            for definition in self.library_definitions
            if definition.enabled
        }
        used_functions = {
            step.function
            for step in self.proposed_steps
            if step.active and step.function
        }
        disabled_used = sorted(used_functions - enabled_functions)
        if not enabled_functions:
            blockers.append("Enable the approved TC2 functions used by the proposal.")
        elif disabled_used:
            names = ", ".join(disabled_used[:3])
            suffix = f" and {len(disabled_used) - 3} more" if len(disabled_used) > 3 else ""
            blockers.append(f"Re-enable proposal function(s): {names}{suffix}.")
        return tuple(blockers)

    @property
    def export_blocking_reasons(self) -> tuple[str, ...]:
        reasons = list(self.export_configuration_blockers)
        if self.is_running:
            reasons.append("Wait for the current conversion to finish or cancel it.")
        # Only CRITICAL findings block Export. REVIEW_REQUIRED stays visible in
        # Review for human judgment — otherwise a clean Convert with naming nits
        # could trap an investor demo with steps but no Export.
        if any(
            (not issue.resolved and issue.severity is ValidationSeverity.CRITICAL)
            for issue in self.issues
        ):
            reasons.append("Resolve all critical findings before export.")
        return tuple(reasons)

    def set_conversion_completed(self, completed: bool) -> None:
        if self.conversion_completed == completed:
            return
        self.conversion_completed = completed
        self.conversion_lock_changed.emit(completed)
        self.state_changed.emit()
        self._emit_eligibility_if_changed(force=True)

    def step_by_number(self, step_number: int) -> ProposedStep | None:
        return next(
            (step for step in self.proposed_steps if step.step_number == step_number),
            None,
        )

    def issue_by_id(self, issue_id: str) -> ValidationIssue | None:
        return next(
            (issue for issue in self.issues if issue.issue_id == issue_id),
            None,
        )

    def evidence_for_step(self, step_number: int) -> list[EvidenceItem]:
        return [item for item in self.evidence_items if item.step_number == step_number]

    def set_workflow(
        self,
        stage: WorkflowStage,
        progress: int,
        action: str,
        *,
        running: bool,
        elapsed_seconds: int | None = None,
    ) -> None:
        self.workflow_stage = stage
        self.progress = max(0, min(100, int(progress)))
        self.current_action = action
        self.is_running = running
        if elapsed_seconds is not None:
            self.elapsed_seconds = max(0, int(elapsed_seconds))
        self.workflow_changed.emit(stage)
        self.progress_changed.emit(self.progress, self.current_action)
        self.state_changed.emit()
        self._emit_eligibility_if_changed()

    def add_activity(self, event: ActivityEvent) -> None:
        self.activity_events.append(event)
        self.activity_added.emit(event)
        self.state_changed.emit()

    def remove_activity_cycle(self, cycle_id: str) -> int:
        """Remove all Run activity events belonging to one Convert cycle."""

        normalized = str(cycle_id or "").strip()
        if not normalized:
            return 0
        before = len(self.activity_events)
        self.activity_events = [
            event
            for event in self.activity_events
            if str(getattr(event, "cycle_id", "") or "") != normalized
        ]
        removed = before - len(self.activity_events)
        if removed:
            self.activities_changed.emit()
            self.state_changed.emit()
        return removed

    def notify_steps_changed(self) -> None:
        self.steps_changed.emit()
        self.state_changed.emit()
        self._emit_eligibility_if_changed()

    def notify_issues_changed(self) -> None:
        self.issues_changed.emit()
        self.state_changed.emit()
        self._emit_eligibility_if_changed()

    def notify_documents_changed(self) -> None:
        self.documents_changed.emit()
        self.state_changed.emit()

    def notify_runs_changed(self) -> None:
        self.runs_changed.emit()
        self.state_changed.emit()

    def set_model_status(self, status: ModelStatus) -> None:
        self.model_status = status
        self.model_status_changed.emit(status)
        self.state_changed.emit()

    def set_model_name(self, name: str) -> bool:
        """Select one of the approved model identities and sync its Ollama tag."""

        from hil_test_case_converter.core.model_profiles import MODEL_ID_BY_DISPLAY_NAME

        if name not in self.approved_models:
            return False
        model_id = MODEL_ID_BY_DISPLAY_NAME.get(name, "")
        if name == self.model_name and (not model_id or model_id == self.model_id):
            return True
        self.model_name = name
        if model_id:
            self.model_id = model_id
        self.state_changed.emit()
        return True

    def set_function_enabled(self, name: str, enabled: bool) -> bool:
        definition = next(
            (item for item in self.library_definitions if item.name == name),
            None,
        )
        if definition is None:
            return False
        if definition.enabled == enabled:
            return True
        definition.enabled = enabled
        self.state_changed.emit()
        self._emit_eligibility_if_changed()
        return True

    def set_all_functions_enabled(self, enabled: bool) -> None:
        changed = False
        for definition in self.library_definitions:
            if definition.enabled != enabled:
                definition.enabled = enabled
                changed = True
        if changed:
            self.state_changed.emit()
            self._emit_eligibility_if_changed()

    def set_variable_selection(
        self,
        categories: Iterable[str],
        enabled_count: int,
    ) -> None:
        """Record the signal-group scope shown in preflight summaries."""

        selected = set(categories)
        count = max(0, min(self.variable_count, int(enabled_count)))
        if (
            selected == self.enabled_variable_categories
            and count == self.enabled_variable_count
        ):
            return
        self.enabled_variable_categories = selected
        self.enabled_variable_count = count
        self.state_changed.emit()
        self._emit_eligibility_if_changed()

    def set_conversion_configuration(
        self,
        *,
        domain_profile: str,
        output_template: str,
        report_name: str,
        log_name: str,
        mdf_format: str,
        options: Mapping[str, bool],
    ) -> None:
        """Store the complete in-memory setup selected on Configuration."""

        updated_options = {str(key): bool(value) for key, value in options.items()}
        values = (
            str(domain_profile),
            str(output_template),
            str(report_name),
            str(log_name),
            str(mdf_format),
        )
        current = (
            self.domain_profile,
            self.output_template,
            self.report_name,
            self.log_name,
            self.mdf_format,
        )
        if values == current and updated_options == self.configuration_options:
            return
        (
            self.domain_profile,
            self.output_template,
            self.report_name,
            self.log_name,
            self.mdf_format,
        ) = values
        self.configuration_options = updated_options
        self.state_changed.emit()

    def set_selected_rows(
        self,
        row_numbers: Iterable[int],
        *,
        mode: str = "selected",
        worksheet: str | None = None,
    ) -> None:
        """Select cases by Excel row number, optionally limited to one sheet.

        BMS workbooks reuse the same Excel row numbers on every procedure sheet
        (row 12 is case 001 on Impact Response, SOC, SOH, …). Without a sheet
        scope, a range like 12–13 would select ~22 cases instead of 2.
        """

        selected = {int(value) for value in row_numbers}
        for row in self.source_rows:
            if worksheet is not None and str(getattr(row, "worksheet", "")) != worksheet:
                row.selected = False
                continue
            row.selected = int(getattr(row, "row_number", -1)) in selected
        self.source_selection_mode = mode
        self.source_rows_changed.emit()
        self.state_changed.emit()
        self._emit_eligibility_if_changed()

    def set_selected_case_ids(
        self,
        case_ids: Iterable[str],
        *,
        mode: str = "highlighted",
    ) -> None:
        """Select cases by stable test-case id (safe across multi-sheet BMS)."""

        selected = {str(value) for value in case_ids if str(value)}
        for row in self.source_rows:
            row.selected = str(getattr(row, "test_case_id", "")) in selected
        self.source_selection_mode = mode
        self.source_rows_changed.emit()
        self.state_changed.emit()
        self._emit_eligibility_if_changed()

    def set_all_rows_selected(self, selected: bool = True) -> None:
        for row in self.source_rows:
            row.selected = selected
        self.source_selection_mode = "all" if selected else "selected"
        self.source_rows_changed.emit()
        self.state_changed.emit()
        self._emit_eligibility_if_changed()

    def reset(self, fixture: DemoFixture | None = None) -> None:
        """Restore a fresh workspace snapshot and notify every interested page."""

        if fixture is not None:
            self.format_reference_steps = []
            self.gold_steps = []
            self.accuracy_report = None
            self.accuracy_percent = 0.0
            self.workspace_mode = "demo"
            self.conversion_completed = True
            self.conversion_failure_count = 0
            self.last_conversion_id = ""
            self.last_audit_path = ""
            self._apply_fixture(fixture, emit=True)
            return
        if self.workspace_mode == "bms":
            self.accuracy_report = None
            self.accuracy_percent = 0.0
            self.conversion_case_timings = []
            self.conversion_total_seconds = 0.0
            self.conversion_failure_count = 0
            self.last_conversion_id = ""
            self.last_audit_path = ""
            self._load_bms_workspace(emit=False)
            self.source_rows_changed.emit()
            self.steps_changed.emit()
            self.issues_changed.emit()
            self.documents_changed.emit()
            self.runs_changed.emit()
            self.model_status_changed.emit(self.model_status)
            self.workflow_changed.emit(self.workflow_stage)
            self.progress_changed.emit(self.progress, self.current_action)
            self.accuracy_changed.emit()
            self.conversion_lock_changed.emit(False)
            self.reset_completed.emit()
            self.state_changed.emit()
            self._emit_eligibility_if_changed(force=True)
            return
        self.format_reference_steps = []
        self.gold_steps = []
        self.accuracy_report = None
        self.accuracy_percent = 0.0
        self.workspace_mode = "demo"
        self.workspace_load_error = ""
        self.conversion_completed = True
        self.conversion_failure_count = 0
        self.last_conversion_id = ""
        self.last_audit_path = ""
        self._apply_fixture(build_demo_fixture(), emit=True)

    def _emit_eligibility_if_changed(self, *, force: bool = False) -> None:
        eligible = self.export_eligible
        if force or eligible != self._last_export_eligibility:
            self._last_export_eligibility = eligible
            self.export_eligibility_changed.emit(eligible)
