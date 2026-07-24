"""Conversion-cycle tagging and deletion for Run activity logs."""

from __future__ import annotations

from datetime import UTC, datetime

from PySide6.QtCore import Qt

from hil_test_case_converter.core.domain import ActivityEvent, WorkflowStage
from hil_test_case_converter.core.services import WorkflowService
from hil_test_case_converter.core.state import AppState


def test_demo_convert_stamps_shared_cycle_id_on_activity() -> None:
    state = AppState(use_bms_workspace=False)
    service = WorkflowService(
        state,
        clock=lambda: datetime(2026, 7, 24, 12, 0, tzinfo=UTC),
        tick_interval_ms=10,
        progress_increment=100,
    )
    before = len(state.activity_events)
    assert service.start()
    started = state.activity_events[before:]
    assert started
    cycle_id = started[0].cycle_id
    assert cycle_id == "RUN-001"
    assert all(event.cycle_id == cycle_id for event in started)

    while state.is_running:
        service.advance_once()

    cycle_events = [event for event in state.activity_events if event.cycle_id == cycle_id]
    assert len(cycle_events) >= 2
    assert service._active_cycle_id == ""
    assert all(event.cycle_id == cycle_id for event in cycle_events)


def test_remove_activity_cycle_keeps_other_cycles() -> None:
    state = AppState(use_bms_workspace=False)
    state.activity_events = [
        ActivityEvent(
            event_id="EVT-1",
            timestamp=datetime(2026, 7, 24, 12, 0, tzinfo=UTC),
            stage=WorkflowStage.CONVERTING,
            level="INFO",
            message="cycle a start",
            cycle_id="RUN-001",
        ),
        ActivityEvent(
            event_id="EVT-2",
            timestamp=datetime(2026, 7, 24, 12, 1, tzinfo=UTC),
            stage=WorkflowStage.COMPLETE,
            level="INFO",
            message="cycle a done",
            cycle_id="RUN-001",
        ),
        ActivityEvent(
            event_id="EVT-3",
            timestamp=datetime(2026, 7, 24, 12, 2, tzinfo=UTC),
            stage=WorkflowStage.CONVERTING,
            level="INFO",
            message="cycle b start",
            cycle_id="RUN-002",
        ),
        ActivityEvent(
            event_id="EVT-4",
            timestamp=datetime(2026, 7, 24, 12, 3, tzinfo=UTC),
            stage=WorkflowStage.READY,
            level="INFO",
            message="ungrouped",
            cycle_id="",
        ),
    ]
    removed = state.remove_activity_cycle("RUN-001")
    assert removed == 2
    assert [event.event_id for event in state.activity_events] == ["EVT-3", "EVT-4"]
    assert state.remove_activity_cycle("") == 0
    assert state.remove_activity_cycle("RUN-999") == 0


def test_conversion_page_selects_and_deletes_cycle(application_harness, qtbot) -> None:
    _app, window, _settings, _path = application_harness
    page = window.pages["conversion"]
    state = window.app_state
    state.activity_events = [
        ActivityEvent(
            event_id="EVT-1",
            timestamp=datetime(2026, 7, 24, 12, 0, tzinfo=UTC),
            stage=WorkflowStage.CONVERTING,
            level="INFO",
            message="run one start",
            cycle_id="RUN-001",
        ),
        ActivityEvent(
            event_id="EVT-2",
            timestamp=datetime(2026, 7, 24, 12, 1, tzinfo=UTC),
            stage=WorkflowStage.COMPLETE,
            level="SUCCESS",
            message="run one done",
            cycle_id="RUN-001",
        ),
        ActivityEvent(
            event_id="EVT-3",
            timestamp=datetime(2026, 7, 24, 12, 2, tzinfo=UTC),
            stage=WorkflowStage.CONVERTING,
            level="INFO",
            message="run two start",
            cycle_id="RUN-002",
        ),
    ]
    page._reload_activity_log()
    assert page.log_model.rowCount() == 3
    assert not page.delete_cycle_button.isEnabled()

    page.log_view.selectRow(0)
    qtbot.wait(1)
    selected = {index.row() for index in page.log_view.selectionModel().selectedRows()}
    assert selected == {0, 1}
    assert page.delete_cycle_button.isEnabled()
    assert page._selected_cycle_id() == "RUN-001"

    page.delete_cycle_button.click()
    qtbot.wait(1)
    assert page.log_model.rowCount() == 1
    assert page._row_cycle_id(0) == "RUN-002"
    assert [event.cycle_id for event in state.activity_events] == ["RUN-002"]
    assert page.log_model.item(0, 0).data(Qt.ItemDataRole.UserRole) == "RUN-002"


def test_clear_log_selection_disables_delete_cycle(application_harness, qtbot) -> None:
    _app, window, _settings, _path = application_harness
    page = window.pages["conversion"]
    state = window.app_state
    state.activity_events = [
        ActivityEvent(
            event_id="EVT-1",
            timestamp=datetime(2026, 7, 24, 12, 0, tzinfo=UTC),
            stage=WorkflowStage.CONVERTING,
            level="INFO",
            message="run one start",
            cycle_id="RUN-001",
        ),
        ActivityEvent(
            event_id="EVT-2",
            timestamp=datetime(2026, 7, 24, 12, 1, tzinfo=UTC),
            stage=WorkflowStage.COMPLETE,
            level="SUCCESS",
            message="run one done",
            cycle_id="RUN-001",
        ),
    ]
    page._reload_activity_log()
    page.log_view.selectRow(0)
    qtbot.wait(1)
    assert page.delete_cycle_button.isEnabled()
    page._clear_log_selection()
    assert not page.log_view.selectionModel().hasSelection()
    assert not page.delete_cycle_button.isEnabled()


def test_export_page_bms_labels_say_export_workbook(qtbot, tmp_path) -> None:
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QLabel

    from hil_test_case_converter.app import create_application

    settings_path = tmp_path / "export-labels.ini"
    settings = QSettings(str(settings_path), QSettings.Format.IniFormat)
    settings.clear()
    settings.sync()
    app, window = create_application(
        ["hil-export-labels"],
        settings=settings,
        enable_live_model=False,
        use_bms_workspace=True,
    )
    window.show()
    qtbot.addWidget(window)
    qtbot.wait(1)
    try:
        page = window.pages["export"]
        assert page.export_button.text() == "Export Workbook"
        titles = [
            label.text()
            for label in page.findChildren(QLabel)
            if label.property("role") == "pageTitle"
        ]
        assert "Export Workbook" in titles
    finally:
        window.workflow_service.timer.stop()
        window.close()
        settings.sync()
        assert app is not None
