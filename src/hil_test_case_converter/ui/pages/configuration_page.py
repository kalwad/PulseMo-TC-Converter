"""Focused conversion setup page.

Row selection intentionally lives on Input only.  This page configures the
output and confirms that the shared workspace is ready to continue.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QToolButton,
    QVBoxLayout,
    QWidget,
)


def _connect_state(state: Any, callback: Callable[..., None]) -> None:
    for name in ("state_changed", "changed"):
        signal = getattr(state, name, None)
        if signal is not None and hasattr(signal, "connect"):
            try:
                signal.connect(callback)
                return
            except (RuntimeError, TypeError):
                pass


def _toast(state: Any, message: str, level: str = "info") -> None:
    signal = getattr(state, "toast_requested", None)
    if signal is not None and hasattr(signal, "emit"):
        try:
            signal.emit(message, level)
        except TypeError:
            signal.emit(message)


class _SummaryRow(QWidget):
    def __init__(self, caption: str, value: str, status: str = "success") -> None:
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 8, 0, 8)
        layout.setSpacing(12)
        layout.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        label = QLabel(caption)
        label.setProperty("role", "muted")
        label.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
        self.value_label = QLabel(value)
        self.value_label.setProperty("role", "bodyStrong")
        self.value_label.setProperty("status", status)
        self.value_label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        self.value_label.setWordWrap(False)
        layout.addWidget(label, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addStretch(1)
        layout.addWidget(self.value_label, 0, Qt.AlignmentFlag.AlignVCenter)

    def set_value(self, value: str, status: str) -> None:
        self.value_label.setText(value)
        self.value_label.setProperty("status", status)
        self.value_label.style().unpolish(self.value_label)
        self.value_label.style().polish(self.value_label)


class ConfigurationPage(QWidget):
    """Output details and a concise readiness check."""

    def __init__(self, state: Any) -> None:
        super().__init__()
        self.state = state
        self.setObjectName("configurationPage")
        self.setProperty("page", True)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        root.addWidget(scroll)

        canvas = QWidget()
        canvas.setProperty("role", "pageCanvas")
        scroll.setWidget(canvas)
        layout = QVBoxLayout(canvas)
        layout.setContentsMargins(24, 22, 24, 24)
        layout.setSpacing(16)

        layout.addLayout(self._heading())
        layout.addWidget(self._build_input_summary())

        columns = QHBoxLayout()
        columns.setSpacing(16)
        columns.addWidget(self._build_output_card(), 3)
        columns.addWidget(self._build_readiness_card(), 2)
        layout.addLayout(columns)
        layout.addWidget(self._build_advanced_options())
        layout.addStretch(1)

        _connect_state(self.state, self._refresh_from_state)
        reset_signal = getattr(self.state, "reset_completed", None)
        if reset_signal is not None:
            reset_signal.connect(self._reset_controls)
        self._refresh_from_state()

    def _heading(self) -> QHBoxLayout:
        row = QHBoxLayout()
        title = QLabel("Set up conversion")
        title.setProperty("role", "pageTitle")
        title.setToolTip("Name the standardized output, then confirm it is ready.")
        title.setAccessibleDescription(title.toolTip())
        row.addWidget(title)
        row.addStretch(1)
        return row

    @staticmethod
    def _card(title_text: str, subtitle_text: str = "") -> tuple[QFrame, QVBoxLayout]:
        card = QFrame()
        card.setProperty("role", "card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)
        title = QLabel(title_text)
        title.setProperty("role", "sectionTitle")
        if subtitle_text:
            title.setToolTip(subtitle_text)
            title.setAccessibleDescription(subtitle_text)
        layout.addWidget(title)
        return card, layout

    def _build_input_summary(self) -> QFrame:
        panel = QFrame()
        panel.setProperty("role", "heroInset")
        layout = QHBoxLayout(panel)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(12)

        indicator = QLabel("✓")
        indicator.setAlignment(Qt.AlignmentFlag.AlignCenter)
        indicator.setProperty("role", "monogram")
        indicator.setFixedSize(34, 34)
        layout.addWidget(indicator)

        title = QLabel("Input selection")
        title.setProperty("role", "bodyStrong")
        self.input_summary = QLabel()
        self.input_summary.setProperty("role", "muted")
        layout.addWidget(title)
        layout.addWidget(self.input_summary, 1)

        change = QPushButton("Change rows")
        change.setProperty("role", "secondary")
        change.setToolTip("Return to Input, the single place where row selection is changed")
        change.clicked.connect(lambda: self._navigate("input"))
        layout.addWidget(change)
        return panel

    def _build_output_card(self) -> QFrame:
        card, layout = self._card(
            "Output details",
            "These values label the TC2 workbook package after live conversion.",
        )
        form = QFormLayout()
        form.setHorizontalSpacing(16)
        form.setVerticalSpacing(12)

        self.domain = QComboBox()
        self.domain.addItems(["Battery Management System (BMS)"])
        self.domain.setEnabled(False)
        self.domain.setToolTip(
            "v1 ships BMS only. ADAS/Charging packs are not available in this release."
        )
        self.domain.setAccessibleName("Engineering domain")

        self.template = QComboBox()
        self.template.addItem("TC2 · Company standardized workbook")
        self.template.setAccessibleName("Output template")
        self.template.setToolTip("TC2.xlsx is the company output format")

        self.report_name = QLineEdit(
            str(getattr(self.state, "report_name", "BMS Customer Validation"))
        )
        self.report_name.setAccessibleName("Report title")
        self.report_name.setClearButtonEnabled(True)
        self.report_name.setCursorPosition(0)

        self.log_name = QLineEdit(
            str(getattr(self.state, "log_name", "BMS_Validation_Run"))
        )
        self.log_name.setAccessibleName("Run log name")
        self.log_name.setClearButtonEnabled(True)
        self.log_name.setCursorPosition(0)

        self.mdf_format = QComboBox()
        self.mdf_format.addItems(
            ["MDF 4.10 (.mf4)", "MDF 3.30 (.mdf)", "No measurement file"]
        )
        self.mdf_format.setAccessibleName("Measurement log format")
        self.mdf_format.setToolTip(
            "MDF is the measurement-data file referenced by the report."
        )

        form.addRow("Test system", self.domain)
        form.addRow("Output format", self.template)
        form.addRow("Report title", self.report_name)
        form.addRow("Run log name", self.log_name)
        form.addRow("Measurement log", self.mdf_format)
        layout.addLayout(form)

        self.domain.currentTextChanged.connect(self._update_summary)
        self.report_name.textChanged.connect(self._update_summary)
        self.log_name.textChanged.connect(self._update_summary)
        self.mdf_format.currentTextChanged.connect(self._update_summary)
        return card

    def _build_readiness_card(self) -> QFrame:
        card, layout = self._card(
            "Ready to continue?",
            "Current input, output, and service status.",
        )
        self.summary_rows: dict[str, _SummaryRow] = {}
        for key, caption, value in (
            ("input", "Input", "126 rows"),
            ("output", "Output", "TC2"),
            ("services", "Local Qwen", "Ready"),
        ):
            line = _SummaryRow(caption, value)
            self.summary_rows[key] = line
            layout.addWidget(line)

        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setProperty("role", "divider")
        layout.addWidget(divider)

        bms_mode = getattr(self.state, "workspace_mode", "") == "bms"
        self.preflight_result = QLabel(
            "Ready for live Qwen conversion."
            if bms_mode
            else "Ready to continue when setup is complete."
        )
        self.preflight_result.setProperty("role", "callout")
        self.preflight_result.setProperty("status", "success")
        self.preflight_result.setWordWrap(True)
        layout.addWidget(self.preflight_result)

        self.continue_button = QPushButton("Continue to conversion  →")
        self.continue_button.setProperty("role", "primary")
        self.continue_button.setAccessibleName("Confirm setup and continue to conversion")
        self.continue_button.clicked.connect(self._continue_to_conversion)
        layout.addWidget(self.continue_button)
        return card

    def _build_advanced_options(self) -> QFrame:
        card = QFrame()
        card.setProperty("role", "card")
        outer = QVBoxLayout(card)
        outer.setContentsMargins(18, 12, 18, 12)
        outer.setSpacing(10)

        self.advanced_toggle = QToolButton()
        self.advanced_toggle.setText("Advanced options")
        self.advanced_toggle.setProperty("role", "disclosure")
        self.advanced_toggle.setCheckable(True)
        self.advanced_toggle.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        )
        self.advanced_toggle.setArrowType(Qt.ArrowType.RightArrow)
        self.advanced_toggle.setAccessibleName("Show advanced conversion options")
        outer.addWidget(self.advanced_toggle, 0, Qt.AlignmentFlag.AlignLeft)

        self.advanced_panel = QWidget()
        options_layout = QVBoxLayout(self.advanced_panel)
        options_layout.setContentsMargins(0, 4, 0, 2)
        options_layout.setSpacing(8)
        self.option_checks: list[QCheckBox] = []
        options = (
            ("Use approved reference documents when a mapping is unclear", True),
            ("Keep the original Excel row number with each proposed step", True),
            ("Standardize engineering units", True),
            ("Suggest corrections for review", True),
            ("Prevent export while critical issues remain", True),
            ("Fill unused TC2 step columns with empty", True),
        )
        for label, checked in options:
            check = QCheckBox(label)
            check.setChecked(checked)
            options_layout.addWidget(check)
            self.option_checks.append(check)
        self.advanced_panel.setVisible(False)
        outer.addWidget(self.advanced_panel)

        def toggle(opened: bool) -> None:
            self.advanced_panel.setVisible(opened)
            self.advanced_toggle.setArrowType(
                Qt.ArrowType.DownArrow if opened else Qt.ArrowType.RightArrow
            )
            self.advanced_toggle.setAccessibleName(
                f"{'Hide' if opened else 'Show'} advanced conversion options"
            )

        self.advanced_toggle.toggled.connect(toggle)
        return card

    def _selected_row_numbers(self) -> list[int]:
        return [
            int(getattr(row, "row_number", 0))
            for row in getattr(self.state, "source_rows", [])
            if bool(getattr(row, "selected", False))
        ]

    def _runtime_readiness(self) -> tuple[bool, int, int]:
        status = str(
            getattr(
                getattr(self.state, "model_status", ""),
                "value",
                getattr(self.state, "model_status", ""),
            )
        ).lower()
        bms_mode = getattr(self.state, "workspace_mode", "") == "bms"
        model_ready = status in {"ready", "running"}
        documents = list(getattr(self.state, "documents", []))
        failed = sum(
            str(getattr(getattr(item, "status", ""), "value", "")).lower()
            == "failed"
            for item in documents
        )
        usable = max(0, len(documents) - failed)
        if bms_mode:
            # Live Convert does not require reference docs.
            usable = max(usable, 1)
        return model_ready, usable, failed

    def _update_summary(self, *_: Any) -> None:
        if not hasattr(self, "summary_rows"):
            return
        selected = self._selected_row_numbers()
        count = len(selected)
        first = min(selected, default=0)
        last = max(selected, default=0)
        bms_mode = getattr(self.state, "workspace_mode", "") == "bms"
        input_text = (
            f"{count} cases · Excel {first}–{last}" if count else "No cases selected"
        )
        self.input_summary.setText(
            f"{getattr(self.state, 'workbook_name', 'BMS workbook')}"
            f"  •  {input_text}"
        )
        self.summary_rows["input"].set_value(
            f"{count} cases selected" if count else "Select cases on Input",
            "success" if count else "danger",
        )

        names_valid = bool(self.report_name.text().strip()) and bool(
            self.log_name.text().strip()
        )
        template = str(getattr(self.state, "output_template", "TC2.xlsx"))
        self.summary_rows["output"].set_value(
            f"{template} · named" if names_valid else "Add required names",
            "success" if names_valid else "danger",
        )

        function_count = int(getattr(self.state, "function_count", 0))
        variable_count = int(getattr(self.state, "enabled_variable_count", 0))
        model_ready, usable_documents, failed_documents = self._runtime_readiness()
        services_valid = (
            function_count > 0
            and variable_count > 0
            and model_ready
            and (usable_documents > 0 or bms_mode)
        )
        self.summary_rows["services"].set_value(
            "Qwen ready" if services_valid else "Needs attention",
            "success" if services_valid else "danger",
        )

        valid = count > 0 and names_valid and services_valid
        if valid:
            message = "Ready for live Qwen conversion."
        elif not count:
            message = "Choose at least one BMS case on the Input screen."
        elif not names_valid:
            message = "Enter a report title and run log name."
        elif not function_count or not variable_count:
            message = "Enable an approved action and signal group in Libraries."
        elif not model_ready:
            message = "Start local Qwen on AI & Knowledge."
        else:
            message = "At least one usable reference document is required."

        self.preflight_result.setText(message)
        self.preflight_result.setProperty(
            "status",
            "warning" if valid and failed_documents else "success" if valid else "danger",
        )
        self.preflight_result.style().unpolish(self.preflight_result)
        self.preflight_result.style().polish(self.preflight_result)
        self.continue_button.setEnabled(valid)

    def _run_preflight(self) -> bool:
        self._update_summary()
        if not self.continue_button.isEnabled():
            _toast(self.state, self.preflight_result.text(), "error")
            return False
        self._apply_session_configuration()
        count = len(self._selected_row_numbers())
        bms_mode = getattr(self.state, "workspace_mode", "") == "bms"
        _toast(
            self.state,
            (
                f"Setup confirmed for {count} selected case(s)."
                if bms_mode
                else f"Setup confirmed for {count} selected row(s)."
            ),
            "success",
        )
        return True

    def _continue_to_conversion(self) -> None:
        if self._run_preflight():
            self._navigate("conversion")

    def _navigate(self, route: str) -> None:
        signal = getattr(self.state, "navigation_requested", None)
        if signal is not None and hasattr(signal, "emit"):
            signal.emit(route)

    def _apply_session_configuration(self) -> None:
        options = {
            checkbox.text(): checkbox.isChecked() for checkbox in self.option_checks
        }
        setter = getattr(self.state, "set_conversion_configuration", None)
        if callable(setter):
            setter(
                domain_profile=self.domain.currentText(),
                output_template="TC2.xlsx",
                report_name=self.report_name.text().strip(),
                log_name=self.log_name.text().strip(),
                mdf_format=self.mdf_format.currentText(),
                options=options,
            )
        else:
            self.state.domain_profile = self.domain.currentText()
            self.state.output_template = "TC2.xlsx"
            self.state.report_name = self.report_name.text().strip()
            self.state.log_name = self.log_name.text().strip()
            self.state.mdf_format = self.mdf_format.currentText()
            self.state.configuration_options = options
            self.state.state_changed.emit()

    def _save_configuration(self) -> None:
        self._apply_session_configuration()
        bms_mode = getattr(self.state, "workspace_mode", "") == "bms"
        _toast(
            self.state,
            "Setup saved for this session."
            if bms_mode
            else "Setup saved for this workspace session.",
            "success",
        )

    def _refresh_from_state(self, *_: Any) -> None:
        self._update_summary()

    def _reset_controls(self) -> None:
        domain_index = self.domain.findText(
            str(getattr(self.state, "domain_profile", self.domain.itemText(0)))
        )
        self.domain.setCurrentIndex(max(0, domain_index))
        self.report_name.setText(
            str(getattr(self.state, "report_name", "BMS Customer Validation"))
        )
        self.report_name.setCursorPosition(0)
        self.log_name.setText(
            str(getattr(self.state, "log_name", "BMS_Validation_Run"))
        )
        self.log_name.setCursorPosition(0)
        mdf_value = str(getattr(self.state, "mdf_format", "MDF 4.10"))
        mdf_index = next(
            (
                index
                for index in range(self.mdf_format.count())
                if self.mdf_format.itemText(index).startswith(mdf_value)
            ),
            0,
        )
        self.mdf_format.setCurrentIndex(mdf_index)
        defaults = (True, True, True, True, True, False)
        for checkbox, checked in zip(self.option_checks, defaults, strict=True):
            checkbox.setChecked(
                bool(
                    getattr(self.state, "configuration_options", {}).get(
                        checkbox.text(), checked
                    )
                )
            )
        self.advanced_toggle.setChecked(False)
        self._update_summary()
