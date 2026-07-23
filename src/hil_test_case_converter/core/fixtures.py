"""Deterministic, showcase-ready data for Demo Mode."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from itertools import cycle

from .domain import (
    ApprovalStatus,
    DemoFixture,
    DocumentRecord,
    DocumentStatus,
    EvidenceItem,
    LibraryDefinition,
    ProposedStep,
    RunRecord,
    SourceRow,
    ValidationIssue,
    ValidationSeverity,
    WorkflowStage,
)

DEMO_NOW = datetime(2026, 7, 17, 14, 30, tzinfo=UTC)
DEMO_VARIABLE_COUNT = 523
DEMO_WORKBOOK_NAME = "Customer_BMS_Validation.xlsx"
DEMO_WORKSHEET_NAME = "Test Cases"
DEMO_OUTPUT_TEMPLATE = "TC1.xlsx"

TC1_VARIABLES = (
    "VCUPowerSupply",
    "IgnitionStatus",
    "CrashDetection",
    "HVIL",
    "LOI",
    "PackVoltage",
    "BusVoltage",
    "ContactorStatus",
)

VARIABLE_CATEGORIES = (
    "Power supply & wake-up",
    "Pack measurements",
    "Cell voltage & temperature",
    "Contactors & precharge",
    "HV interlock (HVIL)",
    "Isolation monitoring (LOI)",
    "Crash & safety",
    "Thermal management",
    "Diagnostics & DTC",
    "CAN / network state",
)


def _source_rows() -> list[SourceRow]:
    scenarios = {
        "VCUPowerSupply": (
            "Apply nominal VCU supply voltage",
            "VCU supply reports within the 12–14 V operating window",
            "13.5",
            "V",
        ),
        "IgnitionStatus": (
            "Set the ignition input to RUN",
            "The ignition state transitions to RUN",
            "RUN",
            "",
        ),
        "CrashDetection": (
            "Assert the simulated crash-detection input",
            "Crash detection becomes ACTIVE and high-voltage shutdown begins",
            "ACTIVE",
            "",
        ),
        "HVIL": (
            "Close the high-voltage interlock loop",
            "HVIL reports CLOSED without a debounce fault",
            "CLOSED",
            "",
        ),
        "LOI": (
            "Clear the loss-of-isolation stimulus",
            "Loss-of-isolation state reports INACTIVE",
            "INACTIVE",
            "",
        ),
        "PackVoltage": (
            "Ramp the battery-pack simulator to its nominal voltage",
            "Pack voltage stabilizes at 400 V",
            "400",
            "V",
        ),
        "BusVoltage": (
            "Energize the high-voltage bus through the precharge path",
            "Bus voltage reaches at least 95% of pack voltage",
            "398",
            "V",
        ),
        "ContactorStatus": (
            "Command the positive and negative main contactors closed",
            "Contactor status reports CLOSED",
            "CLOSED",
            "",
        ),
    }
    preconditions = (
        "HIL bench initialized; emergency stop released",
        "BMS awake; no active diagnostic faults",
        "CAN communication established at 500 kbit/s",
        "Battery simulator connected and output disabled",
    )

    rows: list[SourceRow] = []
    variable_cycle = cycle(TC1_VARIABLES)
    for index in range(126):
        variable = next(variable_cycle)
        action, result, value, unit = scenarios[variable]
        case_number = index + 1
        worksheet_row = index + 8
        variant = (index // len(TC1_VARIABLES)) + 1
        rows.append(
            SourceRow(
                row_number=worksheet_row,
                worksheet=DEMO_WORKSHEET_NAME,
                test_case_id=f"BMS-TC-{case_number:03d}",
                requirement_id=f"BMS-REQ-{1000 + case_number:04d}",
                description=(
                    f"{variable} validation scenario {variant:02d} for the customer BMS controller"
                ),
                precondition=preconditions[index % len(preconditions)],
                action=action,
                expected_result=result,
                variable=variable,
                value=value,
                unit=unit,
                selected=True,
            )
        )
    return rows


def _proposed_steps() -> list[ProposedStep]:
    return [
        ProposedStep(
            1,
            "xILInit",
            "BMS",
            description="Initialize the BMS HIL experiment",
            source_row=8,
        ),
        ProposedStep(
            2,
            "xILWrite",
            "VCUPowerSupply",
            "13.5",
            "V",
            source_row=8,
            description="Apply nominal controller supply",
        ),
        ProposedStep(
            3,
            "wait",
            "500",
            "ms",
            source_row=8,
            description="Allow the supply rail to stabilize",
        ),
        ProposedStep(
            4,
            "xILReadCompare",
            "VCUPowerSupply",
            "13.5",
            "±0.5",
            "V",
            source_row=8,
            description="Verify the VCU supply rail",
        ),
        ProposedStep(
            5,
            "xILWrite",
            "IgnitionStatus",
            "RUN",
            source_row=9,
            description="Set ignition to RUN",
        ),
        ProposedStep(
            6,
            "xILReadCompare",
            "IgnitionStatus",
            "RUN",
            source_row=9,
            description="Confirm the ignition state",
        ),
        ProposedStep(
            7,
            "xILWrite",
            "CrashDetection",
            "ACTIVE",
            source_row=10,
            description="Apply crash input stimulus",
            validation_severity=ValidationSeverity.WARNING,
            confidence=0.82,
            notes="Safety stimulus requires operator awareness.",
        ),
        ProposedStep(
            8,
            "xILReadCompare",
            "CrashDetection",
            "ACTIVE",
            source_row=10,
            description="Verify crash signal propagation",
        ),
        ProposedStep(
            9,
            "xILReadCompare",
            "HVIL",
            "CLOSED",
            source_row=11,
            description="Verify the high-voltage interlock",
        ),
        ProposedStep(
            10,
            "xILReadCompare",
            "LOI",
            "TBD",
            source_row=12,
            description="Verify loss-of-isolation state",
            validation_severity=ValidationSeverity.REVIEW_REQUIRED,
            approval_status=ApprovalStatus.PENDING,
            confidence=0.61,
            notes="Source wording must be normalized to a library enumeration.",
        ),
        ProposedStep(
            11,
            "xILReadCompare",
            "PackVoltage",
            "400",
            "±5",
            "V",
            source_row=13,
            description="Verify the nominal pack voltage",
        ),
        ProposedStep(
            12,
            "xILReadCompare",
            "BusVoltage",
            "398",
            "",
            "V",
            source_row=14,
            description="Verify high-voltage bus precharge",
            validation_severity=ValidationSeverity.WARNING,
            confidence=0.79,
            notes="No explicit comparison tolerance was found.",
        ),
        ProposedStep(
            13,
            "xILWrite",
            "ContactorStatus",
            "CLOSE",
            source_row=15,
            description="Command the contactors closed",
        ),
        ProposedStep(
            14,
            "xILWrite",
            "ContactorStatus",
            "CLOSED",
            source_row=15,
            description="Verify the contactor feedback state",
            validation_severity=ValidationSeverity.CRITICAL,
            approval_status=ApprovalStatus.PENDING,
            confidence=0.42,
            notes="The generated function writes instead of reading feedback.",
        ),
        ProposedStep(
            15,
            "xILRevert",
            "VCUPowerSupply",
            source_row=16,
            description="Restore the VCU power-supply channel",
            validation_severity=ValidationSeverity.REVIEW_REQUIRED,
            approval_status=ApprovalStatus.PENDING,
            confidence=0.74,
            notes="A reviewer must approve the cleanup boundary.",
        ),
        ProposedStep(
            16,
            "xILRevertAll",
            description="Restore all remaining HIL channels",
            source_row=16,
        ),
    ]


def _issues() -> list[ValidationIssue]:
    return [
        ValidationIssue(
            issue_id="ISS-007-SAFETY",
            step_number=7,
            severity=ValidationSeverity.WARNING,
            title="Safety stimulus requires awareness",
            message=(
                "CrashDetection is a safety-relevant stimulus. Confirm the bench "
                "is in a safe state before running this step."
            ),
            field="P1",
            source_reference="BMS-TC-003 · Test Cases!10",
            confidence=0.82,
        ),
        ValidationIssue(
            issue_id="ISS-010-ENUM",
            step_number=10,
            severity=ValidationSeverity.REVIEW_REQUIRED,
            title="Ambiguous expected state",
            message=(
                "The source text describes a cleared loss-of-isolation state; "
                "the TC1 library expects the explicit INACTIVE enumeration."
            ),
            field="P2",
            suggested_value="INACTIVE",
            source_reference="BMS-TC-005 · Test Cases!12",
            confidence=0.89,
        ),
        ValidationIssue(
            issue_id="ISS-012-TOLERANCE",
            step_number=12,
            severity=ValidationSeverity.WARNING,
            title="Comparison tolerance not specified",
            message=(
                "BusVoltage has a target value but no tolerance. The proposed "
                "step preserves the source rather than inventing one."
            ),
            field="P3",
            suggested_value="±5",
            source_reference="BMS-TC-007 · Test Cases!14",
            confidence=0.79,
        ),
        ValidationIssue(
            issue_id="ISS-014-FUNCTION",
            step_number=14,
            severity=ValidationSeverity.CRITICAL,
            title="Write function used for feedback verification",
            message=(
                "The source row verifies ContactorStatus. Use xILReadCompare so "
                "the step observes feedback instead of writing to it."
            ),
            field="Function",
            suggested_value="xILReadCompare",
            source_reference="BMS-TC-008 · Test Cases!15",
            confidence=0.97,
        ),
        ValidationIssue(
            issue_id="ISS-015-APPROVAL",
            step_number=15,
            severity=ValidationSeverity.REVIEW_REQUIRED,
            title="Cleanup boundary needs approval",
            message=(
                "This targeted revert occurs before the final Revert All step. "
                "Confirm that the earlier cleanup is intentional."
            ),
            field="Approval",
            suggested_value="Approved",
            source_reference="BMS-TC-009 · Test Cases!16",
            confidence=0.74,
        ),
    ]


def _evidence_items() -> list[EvidenceItem]:
    return [
        EvidenceItem(
            evidence_id="EVD-010-01",
            step_number=10,
            document_id="DOC-002",
            title="Loss-of-isolation enumeration",
            excerpt=(
                "When the isolation monitor is healthy and no loss is detected, "
                "the logical LOI state shall be INACTIVE."
            ),
            source="BMS Signal Dictionary v3.4",
            page=87,
            section="6.12.4",
            relevance_score=0.94,
        ),
        EvidenceItem(
            evidence_id="EVD-012-01",
            step_number=12,
            document_id="DOC-003",
            title="Precharge completion criteria",
            excerpt=(
                "Precharge is complete when bus voltage is at least 95 percent "
                "of measured pack voltage."
            ),
            source="High Voltage Validation Guide",
            page=31,
            section="4.2",
            relevance_score=0.91,
        ),
        EvidenceItem(
            evidence_id="EVD-014-01",
            step_number=14,
            document_id="DOC-001",
            title="ReadCompare function semantics",
            excerpt=(
                "Use xILReadCompare for expected-value assertions against a "
                "measurement or state-feedback channel."
            ),
            source="HIL Function Library Reference",
            page=18,
            section="xILReadCompare",
            relevance_score=0.98,
        ),
        EvidenceItem(
            evidence_id="EVD-015-01",
            step_number=15,
            document_id="DOC-004",
            title="Test cleanup convention",
            excerpt=(
                "Targeted channel reverts are permitted before the final global "
                "cleanup when the restored state is required by later checks."
            ),
            source="BMS Test Authoring Standard",
            page=44,
            section="9.3",
            relevance_score=0.86,
        ),
    ]


def _library_definitions() -> list[LibraryDefinition]:
    return [
        LibraryDefinition(
            name="xILInit",
            aliases=("initialize", "setup", "start experiment"),
            description="Initialize the xIL experiment and establish bench state.",
            category="Lifecycle",
            parameters=("Configuration",),
            permissions=("Execute",),
        ),
        LibraryDefinition(
            name="xILRevertAll",
            aliases=("revert all", "cleanup", "restore bench"),
            description="Restore every written channel to its pre-test value.",
            category="Lifecycle",
            parameters=(),
            permissions=("Execute", "Safety reviewed"),
        ),
        LibraryDefinition(
            name="xILRead",
            aliases=("read", "measure", "sample"),
            description="Read the current value of one signal or measurement.",
            category="Measurement",
            parameters=("Variable", "Destination"),
            permissions=("Read",),
        ),
        LibraryDefinition(
            name="xILReadCompare",
            aliases=("verify", "assert", "expect"),
            description="Read a channel and compare it with an expected value.",
            category="Validation",
            parameters=("Variable", "Expected", "Tolerance", "Unit"),
            permissions=("Read", "Validate"),
        ),
        LibraryDefinition(
            name="xILWrite",
            aliases=("set", "command", "stimulate"),
            description="Write a value to a controllable HIL input channel.",
            category="Stimulation",
            parameters=("Variable", "Value", "Unit", "Ramp"),
            permissions=("Write", "Safety reviewed"),
        ),
        LibraryDefinition(
            name="xILRevert",
            aliases=("restore", "undo write", "reset channel"),
            description="Restore one channel to its value before the test.",
            category="Lifecycle",
            parameters=("Variable",),
            permissions=("Write", "Safety reviewed"),
        ),
        LibraryDefinition(
            name="wait",
            aliases=("delay", "pause", "settle"),
            description="Pause execution for a deterministic interval.",
            category="Timing",
            data_type="Duration",
            units="ms",
            minimum=0,
            maximum=3_600_000,
            parameters=("Duration", "Unit"),
            permissions=("Execute",),
        ),
        LibraryDefinition(
            name="empty",
            aliases=("blank", "no operation", "separator"),
            description="Reserve an intentionally blank step in the TC1 template.",
            category="Template",
            data_type="No operation",
            parameters=(),
            permissions=("Use",),
        ),
    ]


def _documents() -> list[DocumentRecord]:
    return [
        DocumentRecord(
            document_id="DOC-001",
            name="HIL_Function_Library_Reference.pdf",
            status=DocumentStatus.READY,
            category="Function library",
            file_type="PDF",
            chunk_count=184,
            size_kb=2410,
            indexed_at=DEMO_NOW - timedelta(hours=2),
            modified_at=DEMO_NOW - timedelta(days=12),
        ),
        DocumentRecord(
            document_id="DOC-002",
            name="BMS_Signal_Dictionary_v3.4.xlsx",
            status=DocumentStatus.INDEXING,
            category="Signal dictionary",
            file_type="XLSX",
            chunk_count=523,
            size_kb=1840,
            indexed_at=DEMO_NOW - timedelta(hours=3),
            modified_at=DEMO_NOW - timedelta(days=3),
        ),
        DocumentRecord(
            document_id="DOC-003",
            name="High_Voltage_Validation_Guide.pdf",
            status=DocumentStatus.STALE,
            category="Validation guide",
            file_type="PDF",
            chunk_count=96,
            size_kb=3920,
            indexed_at=DEMO_NOW - timedelta(days=8),
            modified_at=DEMO_NOW - timedelta(days=1),
        ),
        DocumentRecord(
            document_id="DOC-004",
            name="BMS_Test_Authoring_Standard.docx",
            status=DocumentStatus.FAILED,
            category="Authoring standard",
            file_type="DOCX",
            chunk_count=0,
            size_kb=780,
            indexed_at=None,
            modified_at=DEMO_NOW - timedelta(days=2),
            error="Two embedded diagrams could not be parsed. Text remains available.",
        ),
    ]


def _runs() -> list[RunRecord]:
    return [
        RunRecord(
            run_id="RUN-DEMO-003",
            started_at=DEMO_NOW - timedelta(hours=4, minutes=12),
            finished_at=DEMO_NOW - timedelta(hours=4, minutes=11, seconds=41),
            status=WorkflowStage.COMPLETE,
            row_count=126,
            step_count=16,
            warning_count=2,
            critical_count=1,
            duration_seconds=19,
            output_name="BMS_Cold_Start_Standardized.xlsx",
        ),
        RunRecord(
            run_id="RUN-DEMO-002",
            started_at=DEMO_NOW - timedelta(days=1, hours=1),
            finished_at=DEMO_NOW - timedelta(days=1, hours=1) + timedelta(seconds=23),
            status=WorkflowStage.COMPLETE,
            row_count=94,
            step_count=38,
            warning_count=1,
            critical_count=0,
            duration_seconds=23,
            output_name="BMS_Precharge_Standardized.xlsx",
        ),
        RunRecord(
            run_id="RUN-DEMO-001",
            started_at=DEMO_NOW - timedelta(days=2, hours=2),
            finished_at=DEMO_NOW - timedelta(days=2, hours=2) + timedelta(seconds=8),
            status=WorkflowStage.CANCELLED,
            row_count=126,
            step_count=0,
            warning_count=0,
            critical_count=0,
            duration_seconds=8,
            output_name="BMS_Validation_Standardized.xlsx",
        ),
    ]


def build_demo_fixture() -> DemoFixture:
    """Return a fresh, mutation-safe Demo Mode fixture."""

    return DemoFixture(
        workspace_name="BMS Validation Workspace",
        workbook_name=DEMO_WORKBOOK_NAME,
        worksheet_name=DEMO_WORKSHEET_NAME,
        output_template=DEMO_OUTPUT_TEMPLATE,
        report_name="BMS Customer Validation",
        log_name="BMS_Validation_Run",
        mdf_format="MDF 4.10",
        variable_count=DEMO_VARIABLE_COUNT,
        variable_categories=VARIABLE_CATEGORIES,
        source_rows=_source_rows(),
        proposed_steps=_proposed_steps(),
        issues=_issues(),
        evidence_items=_evidence_items(),
        library_definitions=_library_definitions(),
        documents=_documents(),
        runs=_runs(),
    )
