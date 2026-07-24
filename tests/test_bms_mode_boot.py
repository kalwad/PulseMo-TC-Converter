"""BMS-mode application boot and export-gate smoke tests."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import QSettings
from pytestqt.qtbot import QtBot

from hil_test_case_converter.app import create_application
from hil_test_case_converter.core.domain import ProposedStep
from hil_test_case_converter.core.state import AppState

REPO_ROOT = Path(__file__).resolve().parents[1]
BMS_INPUT = REPO_ROOT / "BMS_Test_Procedures_LB_6B_CR7.xlsx"
TC2 = REPO_ROOT / "TC2.xlsx"

requires_local_workbooks = pytest.mark.skipif(
    not BMS_INPUT.exists() or not TC2.exists(),
    reason="Local BMS/TC2 workbooks are not present (not shipped in git)",
)


@requires_local_workbooks
def test_bms_mode_boots_with_one_default_impact_case(
    qtbot: QtBot, tmp_path: Path
) -> None:
    settings = QSettings(
        str(tmp_path / "bms-boot.ini"), QSettings.Format.IniFormat
    )
    app, window = create_application(
        [],
        settings=settings,
        enable_live_model=False,
        use_gold_workspace=True,
    )
    qtbot.addWidget(window)
    state = window.app_state

    assert state.workspace_mode == "bms"
    assert not str(getattr(state, "workspace_load_error", "") or "")
    selected = [row for row in state.source_rows if row.selected]
    assert len(selected) == 1
    assert selected[0].test_case_id == "TC_ImpactResponse_001"
    assert state.selected_row_count == 1


def test_bms_export_blocked_without_successful_conversion() -> None:
    """BMS mode must not unlock Export until Convert has produced steps."""

    state = AppState(use_gold_workspace=False)
    state.workspace_mode = "bms"
    state.conversion_completed = False
    state.conversion_failure_count = 0
    state.proposed_steps = []
    state.issues = []
    for row in state.source_rows:
        row.selected = True

    blockers = state.export_configuration_blockers
    assert any("Run Convert" in reason for reason in blockers)
    assert not state.export_eligible

    state.conversion_completed = True
    state.proposed_steps = [
        ProposedStep(step_number=1, function="Wait", p1="1000", active=True)
    ]
    state.conversion_failure_count = 0
    assert not any("Run Convert" in reason for reason in state.export_configuration_blockers)
    assert not any(
        "failed during Convert" in reason for reason in state.export_configuration_blockers
    )
