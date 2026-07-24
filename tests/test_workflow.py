from __future__ import annotations

from PySide6.QtCore import Qt

from hil_test_case_converter.core import ApprovalStatus, WorkflowStage


def _select_review_source_row(page, source_row: int) -> None:
    # Primary Review UI is the gold/generated diff table.
    page.diff_table.view.selectRow(source_row)
    page.diff_table.view.setCurrentIndex(page.diff_model.index(source_row, 0))
    page._selected_step_row = source_row
    page._update_inspector(source_row)
    page._select_corresponding_source(source_row)

def test_conversion_can_cancel_restart_and_complete_without_blocking(
    application_harness,
) -> None:
    _app, window, _settings, _path = application_harness
    page = window.pages["conversion"]
    state = window.app_state
    service = window.workflow_service
    initial_runs = len(state.runs)

    page.start_button.click()
    service.timer.stop()
    assert state.is_running
    assert state.workflow_stage is WorkflowStage.EXTRACTING
    assert state.progress == 0
    assert not page.start_button.isEnabled()
    assert page.cancel_button.isEnabled()

    for _ in range(4):
        service.advance_once()
    assert state.progress == 20
    assert state.workflow_stage is WorkflowStage.EXTRACTING
    assert page.progress_bar.value() == 20

    page.cancel_button.click()
    assert not state.is_running
    assert state.workflow_stage is WorkflowStage.CANCELLED
    assert state.progress == 20
    assert page.start_button.isEnabled()
    assert not page.cancel_button.isEnabled()

    page.start_button.click()
    service.timer.stop()
    assert state.is_running
    assert state.progress == 0

    for _ in range(20):
        service.advance_once()

    assert not state.is_running
    assert state.workflow_stage is WorkflowStage.COMPLETE
    assert state.progress == 100
    assert page.progress_bar.value() == 100
    assert page.progress_value.text() == "100%"
    assert page.start_button.text() == "Restart conversion"
    assert not page.review_button.isHidden()
    assert not page.cancel_button.isEnabled()
    assert page.log_model.rowCount() >= 7
    assert len(state.runs) == initial_runs + 2


def test_review_corrections_resolve_blockers_and_unlock_simulated_export(
    application_harness,
    qtbot,
) -> None:
    _app, window, _settings, _path = application_harness
    state = window.app_state
    review = window.pages["review"]
    export = window.pages["export"]

    assert state.critical_issue_count == 1
    assert state.review_issue_count == 2
    assert not state.export_eligible
    assert not export.export_button.isEnabled()

    # Step 14 has a critical write/read mismatch. Editing the table model queues
    # the page's real 280 ms debounced revalidation path.
    critical_function = review.step_model.index(13, 1)
    assert review.step_model.data(critical_function) == "xILWrite"
    assert review.step_model.setData(
        critical_function,
        "xILReadCompare",
        Qt.ItemDataRole.EditRole,
    )
    assert state.proposed_steps[13].function == "xILWrite"
    qtbot.waitUntil(lambda: state.critical_issue_count == 0, timeout=1500)
    assert state.proposed_steps[13].function == "xILReadCompare"

    # Apply the enum suggestion for step 10 through the Issues inspector.
    _select_review_source_row(review, 9)
    qtbot.waitUntil(lambda: review._selected_issue_id() == "ISS-010-ENUM")
    assert review.apply_suggestion_button.isEnabled()
    review.apply_suggestion_button.click()
    assert state.proposed_steps[9].p2 == "INACTIVE"
    assert state.review_issue_count == 1

    # Approve the cleanup boundary for step 15 through the same UI.
    _select_review_source_row(review, 14)
    qtbot.waitUntil(lambda: review._selected_issue_id() == "ISS-015-APPROVAL")
    review.apply_suggestion_button.click()
    assert state.proposed_steps[14].approval_status is ApprovalStatus.RESOLVED
    assert state.review_issue_count == 0

    # Warnings remain visible for audit but do not block export.
    assert state.warning_issue_count == 2
    assert state.export_eligible
    assert export.export_button.isEnabled()
    assert export.readiness_badge.text() == "Ready"

    window.navigate("export")
    export.export_button.click()
    assert state.export_succeeded
    assert state.last_export_path.endswith("BMS_Pack_Validation_Converted.xlsx")
    assert export.success_card.isVisible()


def test_critical_finding_requires_correction_and_cannot_be_dismissed(
    application_harness,
    qtbot,
) -> None:
    _app, window, _settings, _path = application_harness
    state = window.app_state
    review = window.pages["review"]
    service = window.workflow_service

    _select_review_source_row(review, 13)
    qtbot.waitUntil(lambda: review._selected_issue_id() == "ISS-014-FUNCTION")

    assert not review.dismiss_issue_button.isEnabled()
    assert not service.resolve_issue("ISS-014-FUNCTION", apply_suggestion=False)
    assert state.proposed_steps[13].function == "xILWrite"
    assert state.critical_issue_count == 1

    for issue in list(state.unresolved_issues):
        if issue.issue_id != "ISS-014-FUNCTION" and issue.blocking:
            assert service.resolve_issue(issue.issue_id, apply_suggestion=True)
    assert not state.export_eligible
    assert not window.pages["export"].export_button.isEnabled()


def test_reset_discards_pending_review_edit_and_local_review_filters(
    application_harness,
    qtbot,
) -> None:
    _app, window, _settings, _path = application_harness
    state = window.app_state
    review = window.pages["review"]
    service = window.workflow_service

    review.search.setText("HVIL")
    review.status_filter.setCurrentText("Warning")
    critical_function = review.step_model.index(13, 1)
    assert review.step_model.setData(
        critical_function,
        "xILReadCompare",
        Qt.ItemDataRole.EditRole,
    )
    assert review._pending_edit is not None

    service.reset()
    qtbot.wait(400)

    assert review._pending_edit is None
    assert not review._edit_timer.isActive()
    assert review.search.text() == ""
    assert review.status_filter.currentText() == "All steps"
    assert state.proposed_steps[13].function == "xILWrite"
    assert state.critical_issue_count == 1


def test_current_library_scope_blocks_stale_review_output(
    application_harness,
) -> None:
    _app, window, _settings, _path = application_harness
    state = window.app_state
    service = window.workflow_service
    libraries = window.pages["libraries"]
    export = window.pages["export"]

    for issue in list(state.unresolved_issues):
        if issue.blocking:
            assert service.resolve_issue(issue.issue_id, apply_suggestion=True)
    assert state.export_eligible

    libraries._set_all_functions(False)
    assert state.function_count == 0
    assert not state.export_eligible
    assert not export.export_button.isEnabled()
    assert "Enable the approved TC2 functions" in state.export_configuration_blockers[0]
    assert window.status_message.text() == "Export blocked · current setup changed"

    libraries._set_all_functions(True)
    assert state.export_eligible
    assert export.export_button.isEnabled()


def test_export_filename_and_optional_report_controls_update_live_and_reset(
    application_harness,
) -> None:
    _app, window, _settings, _path = application_harness
    state = window.app_state
    service = window.workflow_service
    export = window.pages["export"]

    for issue in list(state.unresolved_issues):
        if issue.blocking:
            assert service.resolve_issue(issue.issue_id, apply_suggestion=True)
    assert export.summary_rows["Optional reports"].text() == "compliance.json"
    assert not export.mapping_audit.isEnabled()
    assert not export.diagnostic_summary.isEnabled()

    export.validation_report.setChecked(False)
    assert export.summary_rows["Optional reports"].text() == "workbook only"
    export.validation_report.setChecked(True)
    assert export.summary_rows["Optional reports"].text() == "compliance.json"

    export.output_name.clear()
    assert state.export_eligible
    assert not export.export_button.isEnabled()
    export._simulate_export()
    assert not state.export_succeeded
    assert state.last_export_path == ""

    export.output_name.setText("Manager_Review.xlsx")
    assert export.export_button.isEnabled()
    export._simulate_export()
    assert state.export_succeeded
    assert state.last_export_path.endswith("Manager_Review.xlsx")

    service.reset()
    assert export.output_name.text() == export.DEFAULT_OUTPUT_NAME
    assert export.validation_report.isChecked()
    assert not export.mapping_audit.isChecked()
    assert not export.diagnostic_summary.isChecked()
    assert export.summary_rows["Optional reports"].text() == "compliance.json"


def test_saved_configuration_values_flow_into_tc1_export_preview(
    application_harness,
) -> None:
    _app, window, _settings, _path = application_harness
    configuration = window.pages["configuration"]
    export = window.pages["export"]

    configuration.report_name.setText("Manager Review Validation")
    configuration.log_name.setText("Manager_Review_Run")
    configuration.mdf_format.setCurrentText("MDF 3.30 (.mdf)")
    configuration._save_configuration()

    assert export.mapping_model.item(0, 2).text() == "Manager Review Validation"
    assert export.mapping_model.item(1, 2).text() == "Manager_Review_Run"
    assert export.mapping_model.item(2, 2).text() == "MDF 3.30 (.mdf)"


def test_review_reorders_steps_without_losing_reference_integrity(
    application_harness,
) -> None:
    _app, window, _settings, _path = application_harness
    review = window.pages["review"]
    state = window.app_state

    # Move the ignition write from step 5 to step 4 through the page control.
    _select_review_source_row(review, 4)
    assert state.proposed_steps[4].p1 == "IgnitionStatus"
    review._move_selected(-1)

    assert state.proposed_steps[3].p1 == "IgnitionStatus"
    assert [step.step_number for step in state.proposed_steps] == list(range(1, 17))
    assert all(1 <= issue.step_number <= 16 for issue in state.issues)
    assert all(1 <= evidence.step_number <= 16 for evidence in state.evidence_items)


def test_reset_demo_workspace_restores_fixture_and_page_state(
    application_harness,
) -> None:
    _app, window, _settings, _path = application_harness
    state = window.app_state
    service = window.workflow_service
    settings_page = window.pages["settings"]
    conversion = window.pages["conversion"]
    initial_run_count = len(state.runs)

    state.set_all_rows_selected(False)
    assert state.selected_row_count == 0
    assert not service.start()
    assert state.workflow_stage is WorkflowStage.READY
    assert len(state.runs) == initial_run_count

    reset_button = next(
        button
        for button in settings_page.findChildren(type(conversion.start_button))
        if button.text() == "Reset demo workspace"
    )
    reset_button.click()

    assert state.row_count == 126
    assert state.selected_row_count == 126
    assert state.step_count == 16
    assert state.critical_issue_count == 1
    assert state.review_issue_count == 2
    assert state.warning_issue_count == 2
    assert state.workflow_stage is WorkflowStage.READY
    assert state.progress == 0
    assert not state.is_running
    assert not state.export_succeeded
    assert state.last_export_path == ""
    assert len(state.runs) == initial_run_count
    assert conversion.progress_bar.value() == 0
    assert window.pages["export"].export_button.isEnabled() is False
