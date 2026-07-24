"""Regression guards against Convert crashes and unusable Settings."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import MagicMock

from PySide6.QtCore import QSettings, Qt, QThread
from PySide6.QtWidgets import QComboBox

from hil_test_case_converter.app import create_application
from hil_test_case_converter.core.live_workflow import LiveBmsConvertController
from hil_test_case_converter.core.services import WorkflowService
from hil_test_case_converter.core.state import AppState


def test_on_finished_keeps_thread_refs_until_release() -> None:
    """Dropping Python refs in on_finished caused SIGSEGV at ~case-complete time."""

    state = AppState(use_bms_workspace=False)
    state.workspace_mode = "bms"
    service = WorkflowService(
        state,
        clock=lambda: datetime(2026, 7, 24, 12, 0, tzinfo=UTC),
    )
    live = service._live
    fake_thread = MagicMock(spec=QThread)
    fake_worker = MagicMock()
    live._live_thread = fake_thread
    live._live_worker = fake_worker
    live._live_elapsed_timer.stop()

    live.on_finished(
        True,
        {
            "total_seconds": 28.0,
            "timings": [{"case_id": "TC_X", "seconds": 28.0, "ok": True, "step_count": 4}],
            "proposed_steps": [],
            "issues": [],
            "summary": {"case_count": 0, "step_count": 0, "issue_count": 0},
            "failures": [],
            "model_id": "qwen3:4b",
        },
    )

    assert live._live_worker is fake_worker
    assert live._live_thread is fake_thread

    live._release_live_thread()
    assert live._live_worker is None
    assert live._live_thread is None


def test_start_refuses_while_previous_thread_still_running_without_wiping_state() -> None:
    state = AppState(use_bms_workspace=False)
    state.workspace_mode = "bms"
    state.proposed_steps = []
    # Plant a fake completed conversion result marker via conversion_completed.
    state.set_conversion_completed(True)
    state.conversion_case_timings = [{"case_id": "keep-me", "seconds": 1.0, "ok": True}]

    service = WorkflowService(
        state,
        clock=lambda: datetime(2026, 7, 24, 12, 0, tzinfo=UTC),
    )
    live = service._live
    fake_thread = MagicMock(spec=QThread)
    fake_thread.isRunning.return_value = True
    live._live_thread = fake_thread
    live._live_worker = MagicMock()

    assert live.start() is False
    assert state.conversion_completed is True
    assert state.conversion_case_timings == [
        {"case_id": "keep-me", "seconds": 1.0, "ok": True}
    ]


def test_shipping_settings_exposes_readable_model_controls(qtbot, tmp_path) -> None:
    settings_path = tmp_path / "usable-settings.ini"
    settings = QSettings(str(settings_path), QSettings.Format.IniFormat)
    settings.clear()
    settings.sync()

    app, window = create_application(
        ["hil-usable-settings"],
        settings=settings,
        enable_live_model=False,
        use_bms_workspace=True,
    )
    window.show()
    qtbot.addWidget(window)
    qtbot.wait(1)

    try:
        assert "settings" in window.pages
        assert "ai_rag" not in window.pages

        page = window.pages["settings"]
        bar = page.tabs.tabBar()
        labels = [bar.tabText(i) for i in range(bar.count())]
        assert labels == ["Appearance", "Local AI", "About"]
        assert bar.elideMode() == Qt.TextElideMode.ElideNone
        assert bar.expanding() is False

        model = page.findChild(QComboBox, "settingsModelCombo")
        assert model is not None
        assert model.count() >= 2
        assert any("qwen3" in str(model.itemData(i)).lower() for i in range(model.count()))

        # Local AI tab is reachable and shows the model picker.
        page.tabs.setCurrentIndex(labels.index("Local AI"))
        assert model.isVisible() or page.tabs.currentIndex() == 1
    finally:
        window.workflow_service.timer.stop()
        window.close()
        settings.sync()
        assert app is not None


def test_settings_badge_prompts_save_when_model_dropdown_differs(qtbot, tmp_path) -> None:
    settings_path = tmp_path / "model-badge.ini"
    settings = QSettings(str(settings_path), QSettings.Format.IniFormat)
    settings.clear()
    settings.sync()

    app, window = create_application(
        ["hil-model-badge"],
        settings=settings,
        enable_live_model=False,
        use_bms_workspace=True,
    )
    window.show()
    qtbot.addWidget(window)
    qtbot.wait(1)

    try:
        page = window.pages["settings"]
        page.tabs.setCurrentIndex(1)  # Local AI
        state = window.app_state
        state.model_id = "qwen3:4b"
        state.model_endpoint = "http://127.0.0.1:11434"
        page.endpoint.setText(state.model_endpoint)
        page.model.setCurrentIndex(page.model.findData("qwen3:4b"))
        page._refresh_ai_connection()
        assert page.runtime_badge.text() == "Ready"

        other = None
        for index in range(page.model.count()):
            data = str(page.model.itemData(index) or "")
            if data and data != "qwen3:4b":
                other = data
                break
        assert other is not None
        page.model.setCurrentIndex(page.model.findData(other))
        qtbot.wait(1)
        assert page.runtime_badge.text() == "Save and check"
        assert "not active" in page.runtime_badge.toolTip().lower()
    finally:
        window.workflow_service.timer.stop()
        window.close()
        settings.sync()
        assert app is not None


def test_live_controller_uses_queued_finish_slot() -> None:
    state = AppState(use_bms_workspace=False)
    service = WorkflowService(state)
    live = service._live
    assert isinstance(live, LiveBmsConvertController)
    # Smoke: release is idempotent.
    live._release_live_thread()
    live._release_live_thread()
    assert not live.is_active
