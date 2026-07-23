"""Production BMS-mode workflow coverage (no live Ollama required)."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import QSettings

from hil_test_case_converter.app import create_application
from hil_test_case_converter.core.domain import (
    ApprovalStatus,
    ProposedStep,
    ValidationIssue,
    ValidationSeverity,
)
from hil_test_case_converter.pipeline.export_blocks import proposed_steps_to_tc2_blocks
from hil_test_case_converter.pipeline.tc2_io import read_tc2_workbook, write_tc2_workbook


@pytest.fixture
def bms_harness(qtbot, tmp_path: Path):
    settings = QSettings(str(tmp_path / "bms.ini"), QSettings.Format.IniFormat)
    settings.clear()
    app, window = create_application(
        ["hil-bms-test"],
        settings=settings,
        enable_live_model=False,
        use_gold_workspace=True,
    )
    window.show()
    qtbot.addWidget(window)
    qtbot.wait(1)
    yield app, window
    window.workflow_service.timer.stop()
    window.close()


def test_bms_workspace_locks_review_and_export_until_conversion(bms_harness) -> None:
    _app, window = bms_harness
    state = window.app_state
    assert state.workspace_mode == "bms"
    assert state.conversion_completed is False
    assert window.navigate("review") is False
    assert window.navigate("export") is False
    assert window.navigate("conversion") is True


def test_bms_export_writes_real_tc2_workbook(bms_harness, tmp_path: Path) -> None:
    _app, window = bms_harness
    state = window.app_state
    service = window.workflow_service

    state.proposed_steps = [
        ProposedStep(
            step_number=1,
            function="xILInit",
            p1="BPCM",
            notes="TC1",
            validation_severity=ValidationSeverity.VALID,
            approval_status=ApprovalStatus.APPROVED,
        ),
        ProposedStep(
            step_number=2,
            function="xILWrite",
            p1="PackVoltage",
            p2="400",
            notes="TC1",
            validation_severity=ValidationSeverity.VALID,
            approval_status=ApprovalStatus.APPROVED,
        ),
        ProposedStep(
            step_number=3,
            function="xILRevertAll",
            notes="TC2",
            validation_severity=ValidationSeverity.VALID,
            approval_status=ApprovalStatus.APPROVED,
        ),
    ]
    state.issues = []
    state.set_conversion_completed(True)
    state.steps_changed.emit()
    state.issues_changed.emit()

    assert state.export_eligible
    out = tmp_path / "out" / "Converted.xlsx"
    assert service.export_tc2_workbook(str(out))
    assert out.exists()
    assert out.with_suffix(".compliance.json").exists()
    blocks = read_tc2_workbook(out)
    assert [block.tc_id for block in blocks] == ["TC1", "TC2"]
    assert blocks[0].steps[0].function == "xILInit"
    assert blocks[0].steps[1].p1 == "PackVoltage"


def test_bms_export_blocked_by_review_findings(bms_harness, tmp_path: Path) -> None:
    _app, window = bms_harness
    state = window.app_state
    state.proposed_steps = [
        ProposedStep(
            step_number=1,
            function="xILWrite",
            p1="PackVoltage",
            p2="1",
            notes="TC1",
            validation_severity=ValidationSeverity.REVIEW_REQUIRED,
            approval_status=ApprovalStatus.PENDING,
        )
    ]
    state.issues = [
        ValidationIssue(
            issue_id="CMP-0001",
            step_number=1,
            severity=ValidationSeverity.REVIEW_REQUIRED,
            title="Needs review",
            message="Needs review",
        )
    ]
    state.set_conversion_completed(True)
    assert not state.export_eligible
    assert not window.workflow_service.export_tc2_workbook(str(tmp_path / "blocked.xlsx"))
    assert not (tmp_path / "blocked.xlsx").exists()


def test_proposed_steps_group_into_tc2_blocks(tmp_path: Path) -> None:
    steps = [
        ProposedStep(step_number=1, function="wait", p1="1", notes="TC1"),
        ProposedStep(step_number=2, function="xILRevertAll", notes="TC1"),
        ProposedStep(step_number=3, function="xILInit", p1="BPCM", notes="TC9"),
    ]
    blocks = proposed_steps_to_tc2_blocks(steps)
    path = write_tc2_workbook(blocks, tmp_path / "grouped.xlsx")
    loaded = read_tc2_workbook(path)
    assert [block.tc_id for block in loaded] == ["TC1", "TC9"]
    assert len([s for s in loaded[0].steps if s.function != "empty"]) == 2


def test_export_page_bms_button_labels(bms_harness) -> None:
    _app, window = bms_harness
    export = window.pages["export"]
    assert "TC2" in export.export_button.text()
    assert export.browse_button.isEnabled()
    assert export.template_badge.text() == "TC2 template"
