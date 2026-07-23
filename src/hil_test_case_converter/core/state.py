"""Signal-driven application state for the desktop prototype."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping

from PySide6.QtCore import QObject, Signal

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
    should be performed through :class:`DemoWorkflowService`, which emits the
    corresponding change signals.
    """

    reset_completed = Signal()
    state_changed = Signal()
    source_rows_changed = Signal()
    workflow_changed = Signal(object)
    progress_changed = Signal(int, str)
    activity_added = Signal(object)
    steps_changed = Signal()
    issues_changed = Signal()
    documents_changed = Signal()
    runs_changed = Signal()
    model_status_changed = Signal(object)
    export_eligibility_changed = Signal(bool)
    export_completed = Signal(bool, str)
    toast_requested = Signal(str, str)
    navigation_requested = Signal(str)

    def __init__(
        self,
        fixture: DemoFixture | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._last_export_eligibility = False
        self._apply_fixture(fixture or build_demo_fixture(), emit=False)
        self._last_export_eligibility = self.export_eligible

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
            "Fill unused TC1 rows through step 100": False,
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
        self.current_action = "Demo workspace ready"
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
        self.approved_models = (
            "Qwen3 14B Q4_K_M",
            "Qwen3.6 27B",
        )
        self.export_succeeded = False
        self.last_export_path = ""
        self.source_selection_mode = "all"

        if emit:
            self.source_rows_changed.emit()
            self.steps_changed.emit()
            self.issues_changed.emit()
            self.documents_changed.emit()
            self.runs_changed.emit()
            self.model_status_changed.emit(self.model_status)
            self.workflow_changed.emit(self.workflow_stage)
            self.progress_changed.emit(self.progress, self.current_action)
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
        """Explain stale or incomplete setup that makes the review output unsafe.

        The demo starts with a populated review fixture, so completing a timer
        run is intentionally not required.  The fixture must still agree with
        the *current* row and library scope before the Export page may present a
        ready state.
        """

        blockers: list[str] = []
        if not self.proposed_steps:
            blockers.append("No proposed TC1 steps are available.")
        if self.selected_row_count <= 0:
            blockers.append("Select at least one source row.")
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
            blockers.append("Enable the approved TC1 functions used by the proposal.")
        elif disabled_used:
            names = ", ".join(disabled_used[:3])
            suffix = f" and {len(disabled_used) - 3} more" if len(disabled_used) > 3 else ""
            blockers.append(f"Re-enable proposal function(s): {names}{suffix}.")
        return tuple(blockers)

    @property
    def export_blocking_reasons(self) -> tuple[str, ...]:
        reasons = list(self.export_configuration_blockers)
        if self.is_running:
            reasons.append("Wait for the current demo conversion to finish or cancel it.")
        if any(issue.blocking for issue in self.issues):
            reasons.append("Resolve all critical and review-required findings.")
        return tuple(reasons)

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
        """Select one of the approved demo model identities."""

        if name not in self.approved_models or name == self.model_name:
            return name == self.model_name
        self.model_name = name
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
    ) -> None:
        selected = set(row_numbers)
        for row in self.source_rows:
            row.selected = row.row_number in selected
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
        """Restore a fresh demo snapshot and notify every interested page."""

        self._apply_fixture(fixture or build_demo_fixture(), emit=True)

    def _emit_eligibility_if_changed(self, *, force: bool = False) -> None:
        eligible = self.export_eligible
        if force or eligible != self._last_export_eligibility:
            self._last_export_eligibility = eligible
            self.export_eligibility_changed.emit(eligible)
