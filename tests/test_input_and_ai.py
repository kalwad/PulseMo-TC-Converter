from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import Qt

from hil_test_case_converter.core import DocumentStatus, ModelStatus
from hil_test_case_converter.core.state import AppState

_REPO_ROOT = Path(__file__).resolve().parents[1]
_BMS_INPUT = _REPO_ROOT / "BMS_Test_Procedures_LB_6B_CR7.xlsx"
_TC2 = _REPO_ROOT / "TC2.xlsx"

requires_local_workbooks = pytest.mark.skipif(
    not _BMS_INPUT.exists() or not _TC2.exists(),
    reason="Local BMS/TC2 workbooks are not present (not shipped in git)",
)


@requires_local_workbooks
def test_bms_row_range_is_scoped_to_one_sheet() -> None:
    """Excel row 12 exists on every BMS sheet — selection must not cross sheets."""

    state = AppState(use_gold_workspace=True)
    assert state.workspace_mode == "bms"

    state.set_selected_rows(range(12, 14), mode="range", worksheet="Impact Response")
    selected = [row for row in state.source_rows if row.selected]
    assert len(selected) == 2
    assert {row.test_case_id for row in selected} == {
        "TC_ImpactResponse_001",
        "TC_ImpactResponse_002",
    }

    state.set_selected_rows(range(12, 13), mode="range", worksheet="Impact Response")
    selected = [row for row in state.source_rows if row.selected]
    assert len(selected) == 1
    assert selected[0].test_case_id == "TC_ImpactResponse_001"


def test_input_range_selection_updates_shared_state_and_preflight(
    application_harness,
) -> None:
    _app, window, _settings, _path = application_harness
    page = window.pages["input"]
    conversion = window.pages["conversion"]
    state = window.app_state

    assert not page.excel_table.using_extra_widgets
    page.range_radio.setChecked(True)
    page.start_spin.setValue(10)
    page.end_spin.setValue(20)
    page._apply_selection()

    assert state.selected_row_count == 11
    assert page.selection_count.text() == "11 rows selected"
    assert conversion.preflight_details["Input workbook"].text().startswith("11 ")
    assert "10–20" in conversion.scope_values["Rows"].text()

    page.all_rows_radio.setChecked(True)
    page._apply_selection()
    assert state.selected_row_count == 126


def test_ai_runtime_and_document_actions_use_shared_demo_service(
    application_harness,
) -> None:
    _app, window, _settings, _path = application_harness
    page = window.pages["ai_rag"]
    state = window.app_state

    assert {document.status for document in state.documents} == {
        DocumentStatus.READY,
        DocumentStatus.INDEXING,
        DocumentStatus.STALE,
        DocumentStatus.FAILED,
    }
    assert page.document_model.rowCount() == 4

    page._stop_model()
    assert state.model_status is ModelStatus.STOPPED
    assert not page.stop_button.isEnabled()
    assert not window.pages["configuration"].continue_button.isEnabled()
    assert not window.pages["conversion"].start_button.isEnabled()
    assert not window.workflow_service.start()
    page._start_model()
    assert state.model_status is ModelStatus.READY
    assert window.pages["configuration"].continue_button.isEnabled()
    assert window.pages["conversion"].start_button.isEnabled()

    page._add_demo_document()
    assert state.document_count == 5
    assert page.document_model.rowCount() == 5
    added = next(
        document
        for document in state.documents
        if document.name == "Customer_Diagnostics_Guide.pdf"
    )

    added_row = next(
        row
        for row in range(page.document_model.rowCount())
        if page.document_model.item(row, 0).data(Qt.ItemDataRole.UserRole + 3) == added.document_id
    )
    page.document_table.selectRow(added_row)
    page._remove_document()
    assert state.document_count == 4
    assert all(document.document_id != added.document_id for document in state.documents)


def test_model_connection_check_preserves_stopped_runtime_state(
    application_harness,
    qtbot,
) -> None:
    _app, window, _settings, _path = application_harness
    page = window.pages["ai_rag"]
    state = window.app_state

    page._stop_model()
    page._test_connection()
    qtbot.waitUntil(page.test_button.isEnabled, timeout=1500)

    assert state.model_status is ModelStatus.STOPPED
    assert "STOPPED" in page.model_badge.text()
    assert "CHECK OK" in page.model_badge.text()
    assert page.start_button.isEnabled()
    assert not page.stop_button.isEnabled()
    assert not window.pages["conversion"].start_button.isEnabled()


def test_document_reindex_tracks_the_started_record_and_updates_timestamp(
    application_harness,
    qtbot,
) -> None:
    _app, window, _settings, _path = application_harness
    page = window.pages["ai_rag"]
    state = window.app_state
    document = state.documents[0]
    document_id = document.document_id
    indexed_before = document.indexed_at

    page.document_table.selectRow(0)
    page._reindex_document()
    assert document.status is DocumentStatus.INDEXING
    assert page._index_timer.isActive()

    # Changing table selection must not redirect the active cancel operation.
    page.document_table.selectRow(2)
    page._cancel_index()
    assert document.status is DocumentStatus.STALE
    assert not page._index_timer.isActive()
    assert page._active_index_key == ""

    active_row = page._row_for_index_key(document_id)
    page.document_table.selectRow(active_row)
    page._reindex_document()
    qtbot.waitUntil(
        lambda: document.status is DocumentStatus.READY,
        timeout=2000,
    )

    assert document.indexed_at is not None
    assert indexed_before is not None
    assert document.indexed_at > indexed_before
    active_row = page._row_for_index_key(document_id)
    assert page.document_model.item(active_row, 4).text() == document.indexed_at.strftime(
        "%Y-%m-%d %H:%M"
    )


def test_zero_document_state_is_consistent_across_dashboard_and_preflight(
    application_harness,
) -> None:
    _app, window, _settings, _path = application_harness
    state = window.app_state
    service = window.workflow_service

    for document in list(state.documents):
        assert service.remove_document(document.document_id)

    assert state.document_count == 0
    assert window.pages["ai_rag"].document_model.rowCount() == 0
    assert window.pages["dashboard"].metrics["documents"].value_label.text() == "0"
    assert not window.pages["conversion"].start_button.isEnabled()


def test_configuration_saves_complete_in_memory_setup(application_harness) -> None:
    _app, window, _settings, _path = application_harness
    page = window.pages["configuration"]
    state = window.app_state

    assert page.domain.count() == 1
    assert page.domain.currentText() == "Battery Management System (BMS)"
    assert not page.domain.isEnabled()
    page.report_name.setText("BMS Customer Validation")
    page.log_name.setText("BMS_Run_001")
    page.mdf_format.setCurrentIndex(1)
    page.option_checks[2].setChecked(False)
    page._save_configuration()

    assert state.domain_profile == "Battery Management System (BMS)"
    assert state.output_template == "TC2.xlsx"
    assert state.report_name == "BMS Customer Validation"
    assert state.log_name == "BMS_Run_001"
    assert state.mdf_format == "MDF 3.30 (.mdf)"
    assert not state.configuration_options["Standardize engineering units"]
