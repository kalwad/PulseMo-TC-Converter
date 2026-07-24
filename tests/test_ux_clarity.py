from __future__ import annotations

from PySide6.QtWidgets import QFrame, QLabel, QPushButton, QRadioButton, QTabWidget


def _visible_copy(widget) -> set[str]:
    return {
        label.text()
        for label in widget.findChildren(QLabel)
        if label.text().strip()
    }


def test_plain_language_and_demo_boundaries_are_visible_on_key_pages(
    application_harness,
) -> None:
    _app, window, _settings, _path = application_harness

    expected_copy = {
        "dashboard": "START HERE",
        "input": "Prepared sample workbook is ready",
        "configuration": "Ready to continue?",
        "ai_rag": "AI & Knowledge",
        "review": "Company-standard check",
        "export": "TC1 template",
        "settings": "Appearance",
    }
    for route, text in expected_copy.items():
        assert text in _visible_copy(window.pages[route])

    assert window._nav_buttons["ai_rag"].text() == "AI && Knowledge"
    assert "no company workbook" in window.demo_banner_copy.text().lower()


def test_product_guide_explains_workflow_terms_and_capability_boundaries(
    application_harness,
    qtbot,
) -> None:
    _app, window, _settings, _path = application_harness

    window.help_button.click()
    guide = window._guide_dialog
    assert guide is not None
    qtbot.waitUntil(guide.isVisible)

    tabs = guide.findChild(QTabWidget, "guideTabs")
    assert tabs is not None
    assert [tabs.tabText(index) for index in range(tabs.count())] == [
        "Start here",
        "Terms explained",
        "What works",
    ]
    guide_copy = _visible_copy(guide)
    assert "Conversion readiness" in guide_copy
    assert "TC1 output layout" in guide_copy
    assert "RAG / supporting documents" in guide_copy
    assert "Mapping confidence" in guide_copy
    assert "Available to try now" in guide_copy
    assert "Demonstrated, not connected yet" in guide_copy
    guide.close()


def test_compact_window_preserves_demo_disclosure_without_taking_page_space(
    application_harness,
    qtbot,
) -> None:
    _app, window, _settings, _path = application_harness
    banner = window.findChild(QFrame, "demoModeBanner")
    assert banner is not None
    assert not banner.isVisible()

    window.resize(1280, 720)
    qtbot.waitUntil(lambda: not banner.isVisible())
    window.navigate("review")
    qtbot.waitUntil(lambda: not window.pages["review"].guidance.isVisible())

    assert window.mode_badge.isVisible()
    assert window.mode_badge.text() == "DEMO MODE"
    assert "SAMPLE DATA" in window.status_mode.text()


def test_row_selection_has_one_owner_and_advanced_details_start_collapsed(
    application_harness,
) -> None:
    _app, window, _settings, _path = application_harness
    input_page = window.pages["input"]
    configuration = window.pages["configuration"]

    assert len(input_page.findChildren(QRadioButton)) == 3
    assert configuration.findChildren(QRadioButton) == []
    assert not hasattr(configuration, "start_row")
    assert not hasattr(configuration, "end_row")
    assert configuration.advanced_panel.isHidden()

    assert window.pages["ai_rag"].generation_card.isHidden()
    assert window.pages["ai_rag"].model_controls_panel.isHidden()
    assert window.pages["conversion"].preflight_card.isHidden()
    assert window.pages["review"].guidance.isHidden()
    assert window.pages["export"].output_options_panel.isHidden()
    assert window.pages["export"].export_details.isHidden()


def test_page_and_shell_headings_do_not_render_explanatory_captions(
    application_harness,
) -> None:
    _app, window, _settings, _path = application_harness

    assert window.breadcrumb_label.isHidden()
    assert not [
        label
        for label in window.findChildren(QLabel)
        if label.property("role") == "pageSubtitle"
    ]

    rendered_copy = _visible_copy(window)
    removed_caption_copy = {
        "Follow the guided demo from sample source rows to a reviewed TC1 output.",
        "Review the prepared example and choose which rows to include in the demo conversion.",
        "Use every populated row, or enter an inclusive range using the Excel row numbers.",
        "Name the standardized output, then confirm it is ready.",
        "Choose the approved actions and signal groups available to conversion.",
        "Check the demo suggestion engine and its supporting documents.",
        # superseded AI subtitle — keep asserting the old demo line stays gone

        "Build a TC1 proposal, show every stage, and stop safely at any time.",
        "Compare the source with the proposed TC1 steps and resolve flagged items.",
        "Confirm the file name and complete any required review.",
    }
    assert removed_caption_copy.isdisjoint(rendered_copy)


def test_workflow_steps_fit_inside_the_fixed_rail(application_harness) -> None:
    _app, window, _settings, _path = application_harness
    guide = window.findChild(QFrame, "workflowGuide")
    assert guide is not None
    buttons = [
        button
        for button in guide.findChildren(QPushButton)
        if button.property("role") == "workflowStep"
    ]
    assert len(buttons) == 5

    margins = guide.layout().contentsMargins()
    available_height = guide.height() - margins.top() - margins.bottom()
    assert all(button.maximumHeight() <= available_height for button in buttons)
