"""Typed domain objects shared by the HIL Test Case Converter UI.

The prototype deliberately keeps these records free of widget concerns.  Table
models and pages can therefore consume them directly today, while future
workbook, validation, RAG, and export implementations can retain the same
public contracts.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, ClassVar


class LabelledEnum(str, Enum):
    """String enum whose string representation is its customer-facing label."""

    def __str__(self) -> str:
        return self.value


class WorkflowStage(LabelledEnum):
    """Lifecycle of a conversion run."""

    READY = "Ready"
    EXTRACTING = "Extracting"
    RETRIEVING = "Retrieving"
    CONVERTING = "Converting"
    VALIDATING = "Validating"
    COMPLETE = "Complete"
    CANCELLED = "Cancelled"
    FAILED = "Failed"

    @property
    def is_active(self) -> bool:
        return self in {
            WorkflowStage.EXTRACTING,
            WorkflowStage.RETRIEVING,
            WorkflowStage.CONVERTING,
            WorkflowStage.VALIDATING,
        }

    @property
    def is_terminal(self) -> bool:
        return self in {
            WorkflowStage.COMPLETE,
            WorkflowStage.CANCELLED,
            WorkflowStage.FAILED,
        }


class ValidationSeverity(LabelledEnum):
    """Validation result ordered from healthy to export-blocking."""

    VALID = "Valid"
    WARNING = "Warning"
    REVIEW_REQUIRED = "Review required"
    CRITICAL = "Critical"

    @property
    def rank(self) -> int:
        return {
            ValidationSeverity.VALID: 0,
            ValidationSeverity.WARNING: 1,
            ValidationSeverity.REVIEW_REQUIRED: 2,
            ValidationSeverity.CRITICAL: 3,
        }[self]

    @property
    def blocks_export(self) -> bool:
        return self in {
            ValidationSeverity.REVIEW_REQUIRED,
            ValidationSeverity.CRITICAL,
        }


class ModelStatus(LabelledEnum):
    """State of the locally managed model runtime."""

    CHECKING = "Checking"
    READY = "Ready"
    RUNNING = "Running"
    STOPPED = "Stopped"
    UPDATING = "Updating"
    UNAVAILABLE = "Unavailable"
    ERROR = "Error"


class DocumentStatus(LabelledEnum):
    """Indexing status for a RAG source document."""

    READY = "Ready"
    INDEXING = "Indexing"
    STALE = "Stale"
    FAILED = "Failed"


class ApprovalStatus(LabelledEnum):
    """Human review state for a proposed standardized step."""

    PENDING = "Pending"
    APPROVED = "Approved"
    RESOLVED = "Resolved"
    REJECTED = "Rejected"


@dataclass(slots=True)
class SourceRow:
    """A normalized row from the synthetic customer workbook."""

    row_number: int
    worksheet: str
    test_case_id: str
    requirement_id: str
    description: str
    precondition: str
    action: str
    expected_result: str
    variable: str
    value: str
    unit: str = ""
    selected: bool = True

    @property
    def source_reference(self) -> str:
        return f"{self.worksheet}!{self.row_number}"

    @property
    def excel_row(self) -> int:
        return self.row_number

    @property
    def sheet_name(self) -> str:
        return self.worksheet

    @property
    def instruction(self) -> str:
        return self.action

    @property
    def expected(self) -> str:
        return self.expected_result


@dataclass(slots=True)
class ProposedStep:
    """One TC1-compatible function row (columns D through J)."""

    step_number: int
    function: str
    p1: str = ""
    p2: str = ""
    p3: str = ""
    p4: str = ""
    p5: str = ""
    source_row: int | None = None
    description: str = ""
    validation_severity: ValidationSeverity = ValidationSeverity.VALID
    approval_status: ApprovalStatus = ApprovalStatus.APPROVED
    confidence: float = 1.0
    active: bool = True
    notes: str = ""

    EDITABLE_FIELDS: ClassVar[tuple[str, ...]] = (
        "function",
        "p1",
        "p2",
        "p3",
        "p4",
        "p5",
    )

    @property
    def parameters(self) -> tuple[str, str, str, str, str]:
        return self.p1, self.p2, self.p3, self.p4, self.p5

    @property
    def severity(self) -> ValidationSeverity:
        """Short alias useful in views and filters."""

        return self.validation_severity

    @severity.setter
    def severity(self, value: ValidationSeverity) -> None:
        self.validation_severity = value

    @property
    def source_reference(self) -> str:
        return f"Test Cases!{self.source_row}" if self.source_row else "Generated"

    @property
    def source_refs(self) -> tuple[str, ...]:
        return (self.source_reference,)

    @property
    def status(self) -> ValidationSeverity:
        return self.validation_severity

    @property
    def validation_score(self) -> int:
        return round(max(0.0, min(1.0, self.confidence)) * 100)

    @property
    def score(self) -> int:
        return self.validation_score

    def value_for(self, field_name: str) -> str:
        normalized = field_name.strip().lower()
        if normalized not in self.EDITABLE_FIELDS:
            raise ValueError(f"Unsupported step field: {field_name!r}")
        return str(getattr(self, normalized))

    def set_value(self, field_name: str, value: str) -> None:
        normalized = field_name.strip().lower()
        if normalized not in self.EDITABLE_FIELDS:
            raise ValueError(f"Unsupported step field: {field_name!r}")
        setattr(self, normalized, str(value).strip())


@dataclass(slots=True)
class AgentRunResult:
    """Structured output returned by the local mapping agent."""

    request_id: str
    model_id: str
    input_row_count: int
    input_source_rows: tuple[int, ...]
    proposed_steps: list[ProposedStep]
    elapsed_seconds: float
    used_sample_data: bool = True
    raw_excerpt: str = ""

    @property
    def step_count(self) -> int:
        return len(self.proposed_steps)


@dataclass(slots=True)
class ValidationIssue:
    """A deterministic validation finding tied to one proposed step."""

    issue_id: str
    step_number: int
    severity: ValidationSeverity
    title: str
    message: str
    field: str = ""
    suggested_value: str = ""
    source_reference: str = ""
    confidence: float = 0.0
    resolved: bool = False
    resolution: str = ""

    @property
    def blocking(self) -> bool:
        return not self.resolved and self.severity.blocks_export

    @property
    def suggestion(self) -> str:
        return self.suggested_value


@dataclass(slots=True)
class EvidenceItem:
    """A source excerpt supporting a proposed mapping."""

    evidence_id: str
    step_number: int
    document_id: str
    title: str
    excerpt: str
    source: str
    relevance_score: float
    page: int | None = None
    section: str = ""

    @property
    def snippet(self) -> str:
        return self.excerpt

    @property
    def relevance(self) -> str:
        return f"{self.relevance_score:.0%}"


@dataclass(slots=True)
class LibraryDefinition:
    """Inspectable function-library definition."""

    name: str
    description: str
    aliases: tuple[str, ...] = ()
    data_type: str = "Command"
    units: str = "—"
    minimum: float | None = None
    maximum: float | None = None
    permissions: tuple[str, ...] = ("Use",)
    compatibility: tuple[str, ...] = ("HIL", "SIL")
    source: str = "Standard Function Library v1.0"
    category: str = "Core"
    parameters: tuple[str, ...] = ()
    enabled: bool = True

    @property
    def range_label(self) -> str:
        if self.minimum is None and self.maximum is None:
            return "Not applicable"
        lower = "−∞" if self.minimum is None else f"{self.minimum:g}"
        upper = "+∞" if self.maximum is None else f"{self.maximum:g}"
        return f"{lower} – {upper}"


@dataclass(slots=True)
class DocumentRecord:
    """Document metadata displayed by the RAG library manager."""

    document_id: str
    name: str
    status: DocumentStatus
    category: str
    file_type: str
    chunk_count: int
    size_kb: int
    indexed_at: datetime | None = None
    modified_at: datetime | None = None
    error: str = ""
    selected: bool = True


@dataclass(slots=True)
class RunRecord:
    """Summary of a recent or current demo conversion run."""

    run_id: str
    started_at: datetime
    finished_at: datetime | None
    status: WorkflowStage
    row_count: int
    step_count: int
    warning_count: int
    critical_count: int
    duration_seconds: int
    output_name: str

    @property
    def successful(self) -> bool:
        return self.status is WorkflowStage.COMPLETE


@dataclass(slots=True)
class ActivityEvent:
    """Structured activity-log event emitted by the workflow service."""

    event_id: str
    timestamp: datetime
    stage: WorkflowStage
    level: str
    message: str
    progress: int | None = None
    details: dict[str, Any] = field(default_factory=dict)
    cycle_id: str = ""


@dataclass(slots=True)
class DemoFixture:
    """Complete resettable snapshot for the populated demo workspace."""

    workspace_name: str
    workbook_name: str
    worksheet_name: str
    output_template: str
    report_name: str
    log_name: str
    mdf_format: str
    variable_count: int
    variable_categories: tuple[str, ...]
    source_rows: list[SourceRow]
    proposed_steps: list[ProposedStep]
    issues: list[ValidationIssue]
    evidence_items: list[EvidenceItem]
    library_definitions: list[LibraryDefinition]
    documents: list[DocumentRecord]
    runs: list[RunRecord]
