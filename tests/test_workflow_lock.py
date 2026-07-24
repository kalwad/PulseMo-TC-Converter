"""BMS workflow lock: Review/Export steps stay disabled until Convert finishes."""

from __future__ import annotations

from PySide6.QtCore import QSettings

from hil_test_case_converter.app import create_application


def test_bms_workflow_review_export_disabled_until_conversion_completes(
    qtbot, tmp_path
) -> None:
    settings = QSettings(str(tmp_path / "workflow-lock.ini"), QSettings.Format.IniFormat)
    settings.clear()
    settings.sync()
    app, window = create_application(
        ["hil-workflow-lock"],
        settings=settings,
        enable_live_model=False,
        use_bms_workspace=True,
    )
    window.show()
    qtbot.addWidget(window)
    qtbot.wait(1)

    try:
        state = window.app_state
        assert state.workspace_mode == "bms"
        assert not state.conversion_completed

        window.navigate("conversion")
        window._refresh_workflow_guide()

        review = window._workflow_buttons["review"]
        export = window._workflow_buttons["export"]
        convert = window._workflow_buttons["conversion"]

        assert review.state == "locked"
        assert export.state == "locked"
        assert not review.isEnabled()
        assert not export.isEnabled()
        assert convert.isEnabled()

        assert not window._nav_buttons["review"].isEnabled()
        assert not window._nav_buttons["export"].isEnabled()
        assert not window.navigate("review")
        assert window.current_route == "conversion"

        state.set_conversion_completed(True)
        window._refresh_workflow_guide()
        assert review.isEnabled()
        assert review.state != "locked"
        assert window._nav_buttons["review"].isEnabled()
        assert window.navigate("review")
        assert window.current_route == "review"
    finally:
        window.workflow_service.timer.stop()
        window.close()
        settings.sync()
        assert app is not None
