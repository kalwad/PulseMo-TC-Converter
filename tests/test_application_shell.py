from __future__ import annotations

from PySide6.QtCore import QSettings

from hil_test_case_converter import __version__
from hil_test_case_converter.app import APPLICATION_NAME, ORGANIZATION_NAME, create_application
from hil_test_case_converter.ui.theme import ThemeManager

EXPECTED_ROUTES = [
    "dashboard",
    "input",
    "configuration",
    "libraries",
    "ai_rag",
    "conversion",
    "review",
    "export",
    "settings",
]

# Shipping BMS shell omits experimental AI & Knowledge unless opted in.
SHIPPING_ROUTES = [route for route in EXPECTED_ROUTES if route != "ai_rag"]


def test_shipping_bms_shell_hides_ai_rag_by_default(qtbot, tmp_path) -> None:
    settings_path = tmp_path / "shipping-shell.ini"
    settings = QSettings(str(settings_path), QSettings.Format.IniFormat)
    settings.clear()
    settings.sync()

    app, window = create_application(
        ["hil-test-case-converter-shipping"],
        settings=settings,
        enable_live_model=False,
        use_bms_workspace=True,
    )
    window.show()
    qtbot.addWidget(window)
    qtbot.wait(1)

    try:
        assert list(window.pages) == SHIPPING_ROUTES
        assert "ai_rag" not in window._nav_buttons
        assert not window.navigate("AI & RAG")
        assert window.current_route == "dashboard"
    finally:
        window.workflow_service.timer.stop()
        window.close()
        settings.sync()
        assert app is not None


def test_application_starts_with_complete_demo_workspace(application_harness) -> None:
    app, window, _settings, _path = application_harness
    state = window.app_state

    assert app.applicationName() == APPLICATION_NAME
    assert app.organizationName() == ORGANIZATION_NAME
    assert app.applicationVersion() == __version__
    assert window.windowTitle() == APPLICATION_NAME
    assert window.minimumWidth() <= 1280
    assert window.minimumHeight() <= 720

    assert list(window.pages) == EXPECTED_ROUTES
    assert window.stack.count() == len(EXPECTED_ROUTES)
    assert window.current_route == "dashboard"
    assert window.stack.currentWidget() is window.pages["dashboard"]
    assert all(window.pages[route].accessibleName() for route in EXPECTED_ROUTES)

    assert state.row_count == 126
    assert state.selected_row_count == 126
    assert state.variable_count == 523
    assert state.function_count == 8
    assert state.document_count == 4
    assert state.step_count == 16
    assert state.critical_issue_count == 1
    assert state.review_issue_count == 2
    assert state.warning_issue_count == 2
    assert not state.export_eligible

    # Headless test runs must exercise the supported standard-table fallback.
    assert not window.pages["review"].steps_table.using_extra_widgets


def test_every_navigation_route_is_reachable_and_persisted(application_harness) -> None:
    _app, window, settings, _path = application_harness
    observed: list[str] = []
    window.route_changed.connect(observed.append)

    for route in EXPECTED_ROUTES:
        window._nav_buttons[route].click()
        assert window.current_route == route
        assert window.stack.currentWidget() is window.pages[route]
        assert window._nav_buttons[route].isChecked()

    assert observed == EXPECTED_ROUTES
    assert settings.value("window/current_route") == "settings"

    assert window.navigate("Input File")
    assert window.current_route == "input"
    assert window.navigate("AI & RAG")
    assert window.current_route == "ai_rag"

    current = window.current_route
    assert not window.navigate("not-a-real-route")
    assert window.current_route == current


def test_sidebar_collapses_without_losing_accessibility_or_setting(
    application_harness,
) -> None:
    _app, window, settings, path = application_harness

    window.set_sidebar_collapsed(True, animate=False)
    assert window.sidebar.minimumWidth() == 72
    assert window.sidebar.maximumWidth() == 72
    assert window.brand_copy.isHidden()
    assert window.nav_section_label.isHidden()
    for route, button in window._nav_buttons.items():
        assert button.text() == ""
        assert button.accessibleName()
        assert button.toolTip()
        assert route in EXPECTED_ROUTES

    settings.sync()
    persisted = QSettings(str(path), QSettings.Format.IniFormat)
    assert persisted.value("window/sidebar_collapsed", False, type=bool)

    window.set_sidebar_collapsed(False, animate=False)
    assert window.sidebar.minimumWidth() == 232
    assert window.sidebar.maximumWidth() == 232
    assert not window.brand_copy.isHidden()
    assert window._nav_buttons["dashboard"].text() == "Dashboard"


def test_theme_and_accent_apply_live_and_round_trip_through_qsettings(
    application_harness,
) -> None:
    app, window, settings, path = application_harness
    page = window.pages["settings"]

    dark_index = page.theme_combo.findData("dark")
    assert dark_index >= 0
    page.theme_combo.setCurrentIndex(dark_index)
    assert window.theme.mode == "dark"
    assert settings.value("appearance/theme") == "dark"
    assert app.styleSheet()

    page.accent_buttons[1].click()
    assert window.theme.accent == "#1E7BFF"
    settings.sync()

    persisted = QSettings(str(path), QSettings.Format.IniFormat)
    restored = ThemeManager(app, persisted)
    assert restored.mode == "dark"
    assert restored.accent == "#1E7BFF"


def test_global_status_bar_tracks_workflow_and_export_readiness(
    application_harness,
) -> None:
    _app, window, _settings, _path = application_harness
    state = window.app_state
    service = window.workflow_service

    assert "126 rows" in window.status_counts.text()
    assert "selected" in window.status_counts.text()
    assert "Review required" in window.status_message.text()

    assert service.start()
    service.timer.stop()
    assert "Extracting" in window.status_message.text()

    assert service.cancel()
    assert "Review required" in window.status_message.text()

    for issue in list(state.unresolved_issues):
        if issue.blocking:
            assert service.resolve_issue(issue.issue_id, apply_suggestion=True)
    assert state.export_eligible
    assert window.status_message.text() == "Ready for simulated export"
