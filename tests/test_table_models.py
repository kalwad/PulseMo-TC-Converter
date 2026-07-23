from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtTest import QSignalSpy

from hil_test_case_converter.ui.table_models import (
    ProposedStepTableModel,
    SourceRowTableModel,
)


def test_source_and_review_models_expose_realistic_demo_records(
    application_harness,
) -> None:
    _app, window, _settings, _path = application_harness
    input_page = window.pages["input"]
    review = window.pages["review"]

    # The filterable input grid covers the complete synthetic source fixture.
    assert input_page.source_model.rowCount() == 126
    assert input_page.source_model.columnCount() == 7
    assert input_page.preview_count.text() == "126 of 126 rows shown"

    input_page.search.setText("VCUPowerSupply")
    assert input_page.proxy.rowCount() == 16
    assert input_page.preview_count.text() == "16 of 126 rows shown"
    input_page.search.clear()

    # The typed app-owned model exposes the same complete fixture to the workflow.
    source_model = SourceRowTableModel(window.app_state.source_rows)
    assert source_model.rowCount() == 126
    assert source_model.columnCount() == 8
    assert source_model.data(source_model.index(0, 0)) == "8"
    assert source_model.data(source_model.index(0, 1)) == "BMS-TC-001"
    assert source_model.data(source_model.index(0, 3)) == "VCUPowerSupply"
    assert "12–14 V" in source_model.data(source_model.index(0, 5))

    step_model = review.step_model
    assert step_model.rowCount() == 16
    assert step_model.columnCount() == 9
    assert step_model.data(step_model.index(0, 1)) == "xILInit"
    assert step_model.data(step_model.index(13, 7)) == "Critical"
    assert step_model.data(step_model.index(13, 8)).endswith("%")
    assert step_model.flags(step_model.index(13, 1)) & Qt.ItemFlag.ItemIsEditable
    assert not step_model.flags(step_model.index(13, 7)) & Qt.ItemFlag.ItemIsEditable


def test_review_proxy_filters_searches_and_sorts(application_harness) -> None:
    _app, window, _settings, _path = application_harness
    review = window.pages["review"]
    proxy = review.proxy

    proxy.set_status_filter("critical")
    assert proxy.rowCount() == 1
    assert proxy.data(proxy.index(0, 0)) == "14"
    assert proxy.data(proxy.index(0, 2)) == "ContactorStatus"

    proxy.set_search_text("contactor")
    assert proxy.rowCount() == 1
    proxy.set_search_text("HVIL")
    assert proxy.rowCount() == 0

    proxy.set_search_text("")
    proxy.set_status_filter("all")
    proxy.sort(1, Qt.SortOrder.AscendingOrder)
    functions = [str(proxy.data(proxy.index(row, 1))) for row in range(proxy.rowCount())]
    assert functions == sorted(functions, key=str.casefold)


def test_live_result_replacement_does_not_emit_model_reset(
    application_harness,
) -> None:
    """QExtraWidgets 0.2.x recursively resets proxies on source modelReset."""

    _app, window, _settings, _path = application_harness
    state = window.app_state
    model = ProposedStepTableModel(state.proposed_steps)
    reset_spy = QSignalSpy(model.modelReset)
    removed_spy = QSignalSpy(model.rowsRemoved)
    inserted_spy = QSignalSpy(model.rowsInserted)

    model.set_steps(state.proposed_steps[:8])

    assert model.rowCount() == 8
    assert reset_spy.count() == 0
    assert removed_spy.count() == 1
    assert inserted_spy.count() == 1
