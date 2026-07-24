from __future__ import annotations

from pathlib import Path, PureWindowsPath
from typing import Any

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QTableView,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..components import (
    Card,
    PageHeader,
    ScrollPage,
    StatusBadge,
    make_button,
    make_label,
    themed_icon,
)


def _read(obj: Any, *names: str, default: Any = "") -> Any:
    if isinstance(obj, dict):
        for name in names:
            if name in obj:
                return obj[name]
        return default
    for name in names:
        if hasattr(obj, name):
            return getattr(obj, name)
    return default


def _enum_text(value: Any) -> str:
    return str(getattr(value, "value", value)).replace("_", " ").title()


class ExportPage(ScrollPage):
    DEFAULT_OUTPUT_NAME = "BMS_Pack_Validation_Converted.xlsx"
    DEFAULT_OUTPUT_PATH = r"Demo preview — Documents\HIL Exports"

    def __init__(self, state: Any, service: Any, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.state = state
        self.service = service
        self._bms_mode = getattr(self.state, "workspace_mode", "") == "bms"
        default_folder = (
            str(Path.home() / "Documents" / "HIL Exports")
            if self._bms_mode
            else self.DEFAULT_OUTPUT_PATH
        )

        self.header = PageHeader(
            "Export the TC2 workbook" if self._bms_mode else "Prepare the TC1 output",
            (
                "Choose a folder and write the standardized TC2 Excel file."
                if self._bms_mode
                else "Confirm the file name and complete any required review."
            ),
        )
        self.readiness_badge = StatusBadge("Blocked", "danger")
        self.header.add_action(self.readiness_badge)
        self.content_layout.addWidget(self.header)

        top = QHBoxLayout()
        top.setSpacing(16)
        self.content_layout.addLayout(top)

        destination = Card(margins=(18, 16, 18, 16), spacing=13)
        destination_title = make_label("Output file details", "sectionTitle")
        destination_title.setToolTip(
            "Choose where the TC2 workbook will be written."
            if self._bms_mode
            else "These values preview the future exported file."
        )
        destination_title.setAccessibleDescription(destination_title.toolTip())
        destination.layout_.addWidget(destination_title)
        form = QFormLayout()
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        self.output_name = QLineEdit(self.DEFAULT_OUTPUT_NAME)
        self.output_path = QLineEdit(default_folder)
        self.output_name.setCursorPosition(0)
        self.output_path.setCursorPosition(0)
        self.output_name.setAccessibleName("Output file name")
        self.output_path.setAccessibleName("Output folder")
        self.output_name.setToolTip(self.DEFAULT_OUTPUT_NAME)
        self.output_path.setToolTip(default_folder)
        self.output_path.setAccessibleDescription(
            "Folder for the exported TC2 workbook."
            if self._bms_mode
            else "Fixed demonstration path; no folder is accessed."
        )
        self.output_path.setReadOnly(True)
        self.browse_button = make_button(
            "Browse",
            "secondary",
            icon=themed_icon("fa6s.folder-open"),
        )
        self.browse_button.setEnabled(self._bms_mode)
        self.browse_button.setToolTip(
            "Choose the folder for the TC2 workbook."
            if self._bms_mode
            else "Unavailable in Demo Mode because no output file is written."
        )
        self.browse_button.clicked.connect(self._browse_folder)
        path_row = QHBoxLayout()
        path_row.addWidget(self.output_path, 1)
        path_row.addWidget(self.browse_button)
        form.addRow("File name", self.output_name)
        form.addRow("Folder", path_row)
        destination.layout_.addLayout(form)

        self.output_options_toggle = QToolButton()
        self.output_options_toggle.setText("Optional reports")
        self.output_options_toggle.setProperty("role", "disclosure")
        self.output_options_toggle.setCheckable(True)
        self.output_options_toggle.setArrowType(Qt.ArrowType.RightArrow)
        self.output_options_toggle.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        )
        destination.layout_.addWidget(
            self.output_options_toggle, 0, Qt.AlignmentFlag.AlignLeft
        )
        self.output_options_panel = QWidget()
        options_layout = QVBoxLayout(self.output_options_panel)
        options_layout.setContentsMargins(0, 0, 0, 0)
        options_layout.setSpacing(7)

        self.validation_report = QCheckBox("Include compliance report (.json)")
        self.validation_report.setChecked(True)
        self.validation_report.setToolTip(
            "Writes a sidecar .compliance.json next to the TC2 workbook."
        )
        # Honest options only — mapping CSV / diagnostic summary are not implemented yet.
        self.mapping_audit = QCheckBox("Source-to-output mapping audit (.csv) — not available yet")
        self.mapping_audit.setChecked(False)
        self.mapping_audit.setEnabled(False)
        self.diagnostic_summary = QCheckBox("Diagnostic summary — not available yet")
        self.diagnostic_summary.setChecked(False)
        self.diagnostic_summary.setEnabled(False)
        self.output_name.textChanged.connect(self._output_options_changed)
        self.validation_report.toggled.connect(self._output_options_changed)
        options_layout.addWidget(self.validation_report)
        options_layout.addWidget(self.mapping_audit)
        options_layout.addWidget(self.diagnostic_summary)
        self.output_options_panel.hide()
        destination.layout_.addWidget(self.output_options_panel)

        def toggle_output_options(opened: bool) -> None:
            self.output_options_panel.setVisible(opened)
            self.output_options_toggle.setArrowType(
                Qt.ArrowType.DownArrow if opened else Qt.ArrowType.RightArrow
            )

        self.output_options_toggle.toggled.connect(toggle_output_options)

        action_row = QHBoxLayout()
        action_row.addStretch()
        self.export_button = make_button(
            "Export TC2 workbook" if self._bms_mode else "Run export simulation",
            "primary",
            icon=themed_icon("fa6s.file-export", "#FFFFFF"),
            tooltip=(
                "Write a real TC2-layout Excel workbook to the chosen folder."
                if self._bms_mode
                else "Show the successful export state without writing a file"
            ),
        )
        self.export_button.clicked.connect(self._run_export)
        action_row.addWidget(self.export_button)
        destination.layout_.addLayout(action_row)
        top.addWidget(destination, 3)

        readiness = Card(margins=(18, 16, 18, 16), spacing=12)
        self.readiness_title = make_label("Resolve blocking findings", "sectionTitle")
        readiness.layout_.addWidget(self.readiness_title)
        self.readiness_text = make_label("", "muted", word_wrap=True)
        self.readiness_text.hide()
        self.issue_list = QListWidget()
        self.issue_list.setMaximumHeight(154)
        self.issue_list.setWordWrap(False)
        self.issue_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        readiness.layout_.addWidget(self.issue_list)
        self.review_button = make_button(
            "Resolve findings in Review",
            "secondary",
            icon=themed_icon("fa6s.magnifying-glass"),
        )
        self.review_button.setObjectName("openReviewFromExport")
        self.review_button.setAccessibleName("Open Review to resolve blocking findings")
        readiness.layout_.addWidget(self.review_button)
        top.addWidget(readiness, 2)

        details_header = Card(
            role="softCard",
            horizontal=True,
            margins=(14, 10, 14, 10),
            spacing=10,
        )
        self.template_badge = StatusBadge(
            "TC2 template" if self._bms_mode else "TC1 template",
            "info",
        )
        details_header.layout_.addWidget(self.template_badge)
        details_header.layout_.addWidget(
            make_label(
                (
                    "Steps as columns · Function + Parameter 1–5 rows"
                    if self._bms_mode
                    else "16 proposed steps · report details and P1–P5 parameters"
                ),
                "muted",
            ),
            1,
        )
        self.export_details_toggle = QToolButton()
        self.export_details_toggle.setText("Layout details")
        self.export_details_toggle.setProperty("role", "disclosure")
        self.export_details_toggle.setCheckable(True)
        self.export_details_toggle.setArrowType(Qt.ArrowType.RightArrow)
        self.export_details_toggle.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        )
        details_header.layout_.addWidget(self.export_details_toggle)
        self.content_layout.addWidget(details_header)

        self.export_details = QWidget()
        lower = QHBoxLayout(self.export_details)
        lower.setContentsMargins(0, 0, 0, 0)
        lower.setSpacing(16)
        self.export_details.hide()
        self.content_layout.addWidget(self.export_details)

        def toggle_export_details(opened: bool) -> None:
            self.export_details.setVisible(opened)
            self.export_details_toggle.setArrowType(
                Qt.ArrowType.DownArrow if opened else Qt.ArrowType.RightArrow
            )

        self.export_details_toggle.toggled.connect(toggle_export_details)

        mapping = Card(margins=(0, 0, 0, 0), spacing=0)
        mapping_header = QWidget()
        mapping_header_layout = QVBoxLayout(mapping_header)
        mapping_header_layout.setContentsMargins(16, 13, 16, 11)
        mapping_header_layout.setSpacing(0)
        mapping_title = make_label(
            "TC2 output layout" if self._bms_mode else "TC1 output layout",
            "sectionTitle",
        )
        mapping_title.setToolTip(
            "Company TC2 layout: each test case is a block with steps as columns."
            if self._bms_mode
            else "The output template defines these destinations; the company input format remains unknown."
        )
        mapping_title.setAccessibleDescription(mapping_title.toolTip())
        mapping_header_layout.addWidget(mapping_title)
        mapping.layout_.addWidget(mapping_header)
        self.mapping_table = QTableView()
        self.mapping_model = QStandardItemModel()
        self.mapping_model.setHorizontalHeaderLabels(
            ["TC2 cells", "Information", "Current value"]
            if self._bms_mode
            else ["TC1 cells", "Information", "Current demo value"]
        )
        rows = (
            [
                ("E4", "Test case id", "TC1, TC2, …"),
                ("E5", "Row label", "Function"),
                ("E6:E10", "Parameter labels", "Parameter 1–5"),
                ("F4…", "Step headers", "Step1, Step2, …"),
                ("F5…", "Function per step", "xILWrite, wait, xILReadCompare…"),
                ("F6:F10…", "Parameters P1–P5", "Variable, value, unit…"),
                ("Unused cols", "Padding", "Filled with empty"),
            ]
            if self._bms_mode
            else [
                ("B5", "Report name", ""),
                ("B6", "Log file name", ""),
                ("B7", "Log file format", ""),
                ("D7:D106", "Step numbers", "1 through 100"),
                ("E7:E106", "Function for each step", "xILWrite, wait, xILReadCompare…"),
                ("F7:J106", "Parameters P1 through P5", "Variable, value, tolerance, unit…"),
                ("O7:O16", "Functions allowed by TC1", "Kept unchanged"),
                ("Rows 107–108", "Template leftovers", "Preserved; never used as numbered steps"),
            ]
        )
        for row in rows:
            self.mapping_model.appendRow([QStandardItem(value) for value in row])
        self.mapping_table.setModel(self.mapping_model)
        self.mapping_table.verticalHeader().setVisible(False)
        self.mapping_table.verticalHeader().setDefaultSectionSize(31)
        self.mapping_table.setAlternatingRowColors(True)
        self.mapping_table.setShowGrid(False)
        self.mapping_table.setEditTriggers(QTableView.EditTrigger.NoEditTriggers)
        self.mapping_table.setColumnWidth(0, 110)
        self.mapping_table.setColumnWidth(1, 150)
        self.mapping_table.horizontalHeader().setStretchLastSection(True)
        self.mapping_table.setAccessibleName(
            "Verified TC2 output cell mapping"
            if self._bms_mode
            else "Verified TC1 output cell mapping"
        )
        mapping.layout_.addWidget(self.mapping_table)
        lower.addWidget(mapping, 3)

        preview = Card(margins=(18, 16, 18, 16), spacing=11)
        preview.layout_.addWidget(
            make_label(
                "Export package summary" if self._bms_mode else "Demo package summary",
                "sectionTitle",
            )
        )
        self.summary_rows: dict[str, QLabel] = {}
        unused_key = "Unused TC2 columns" if self._bms_mode else "Unused TC1 rows"
        confidence_key = (
            "Average step confidence" if self._bms_mode else "Average demo confidence"
        )
        for key, value in [
            ("Proposed steps", "—"),
            (unused_key, "—"),
            ("Unused-row policy", "empty in the Function column"),
            ("Rows 107–108", "Preserved"),
            (confidence_key, "—"),
            ("Optional reports", "compliance.json" if self._bms_mode else "2 selected"),
            ("Original template", "Kept unchanged"),
        ]:
            row = QHBoxLayout()
            row.addWidget(make_label(key, "muted"))
            row.addStretch()
            label = make_label(value, "body")
            label.setAlignment(Qt.AlignmentFlag.AlignRight)
            self.summary_rows[key] = label
            row.addWidget(label)
            preview.layout_.addLayout(row)
        preview.layout_.addStretch()
        lower.addWidget(preview, 2)

        self.success_card = Card(role="accentPanel", horizontal=True, margins=(17, 14, 17, 14))
        success_icon = QLabel()
        success_icon.setPixmap(themed_icon("fa6s.circle-check", "#22C55E").pixmap(24, 24))
        self.success_card.layout_.addWidget(success_icon)
        success_text = QVBoxLayout()
        success_text.setSpacing(3)
        self.success_title = make_label(
            "TC2 workbook written" if self._bms_mode else "Export simulation complete",
            "sectionTitle",
        )
        self.success_title.setToolTip(
            "The standardized TC2 Excel file was written to disk."
            if self._bms_mode
            else "The workflow reached its success state, but no Excel file was created."
        )
        self.success_title.setAccessibleDescription(self.success_title.toolTip())
        success_text.addWidget(self.success_title)
        self.success_card.layout_.addLayout(success_text, 1)
        self.open_file_button = make_button("Open file", "secondary")
        self.open_folder_button = make_button("Open folder", "secondary")
        self.open_file_button.clicked.connect(self._open_exported_file)
        self.open_folder_button.clicked.connect(self._open_exported_folder)
        for button in (self.open_file_button, self.open_folder_button):
            button.setEnabled(False)
            button.setToolTip(
                "Open the written workbook."
                if self._bms_mode
                else "Unavailable because this prototype does not create a file."
            )
            self.success_card.layout_.addWidget(button)
        self.success_card.setVisible(False)
        self.content_layout.addWidget(self.success_card)
        self.content_layout.addStretch()

        self._connect_state()
        self.refresh()

    def _connect_state(self) -> None:
        for name in ("issues_changed", "steps_changed"):
            signal = getattr(self.state, name, None)
            if signal is not None:
                signal.connect(self.refresh)
        state_changed = getattr(self.state, "state_changed", None)
        if state_changed is not None:
            state_changed.connect(self.refresh)
        reset = getattr(self.state, "reset_completed", None)
        if reset is not None:
            reset.connect(self._reset_demo_controls)
        eligibility = getattr(self.state, "export_eligibility_changed", None)
        if eligibility is not None:
            eligibility.connect(lambda _value: self.refresh())
        completed = getattr(self.state, "export_completed", None)
        if completed is not None:
            completed.connect(self._export_completed)

    def _browse_folder(self) -> None:
        if not self._bms_mode:
            self._emit_toast(
                "Folder browsing is not connected in this prototype.",
                "info",
            )
            return
        chosen = QFileDialog.getExistingDirectory(
            self,
            "Choose export folder",
            self.output_path.text().strip()
            or str(Path.home() / "Documents" / "HIL Exports"),
        )
        if chosen:
            self.output_path.setText(chosen)
            self.output_path.setToolTip(chosen)
            self._output_options_changed()

    def _run_export(self) -> None:
        self._simulate_export()

    def _simulate_export(self) -> None:
        if not bool(getattr(self.state, "export_eligible", False)):
            self._emit_toast("Resolve the listed review or setup blockers first.", "warning")
            return
        output_name = self.output_name.text().strip()
        if not output_name:
            self._emit_toast("Enter an output file name before continuing.", "warning")
            return
        folder = self.output_path.text().strip()
        if self._bms_mode:
            destination = str(Path(folder) / output_name)
        else:
            destination = str(PureWindowsPath(folder) / output_name)
        if self.service.simulate_export(
            destination,
            include_compliance_report=bool(self.validation_report.isChecked()),
        ):
            if self._bms_mode:
                self._emit_toast(
                    f"TC2 workbook written to {destination}",
                    "success",
                )
            else:
                self._emit_toast(
                    "Export simulation complete; no file was written.",
                    "success",
                )

    def _export_completed(self, success: bool, _path: str) -> None:
        self.success_card.setVisible(success)
        self.refresh()

    def _open_exported_file(self) -> None:
        path = str(getattr(self.state, "last_export_path", "") or "")
        if path and Path(path).exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def _open_exported_folder(self) -> None:
        path = str(getattr(self.state, "last_export_path", "") or "")
        folder = str(Path(path).parent) if path else self.output_path.text().strip()
        if folder and Path(folder).exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    def refresh(self) -> None:
        self._bms_mode = getattr(self.state, "workspace_mode", "") == "bms"
        state_eligible = bool(getattr(self.state, "export_eligible", False))
        output_name_valid = bool(self.output_name.text().strip())
        eligible = state_eligible and output_name_valid
        critical = int(getattr(self.state, "critical_issue_count", 0))
        review = int(getattr(self.state, "review_issue_count", 0))
        setup_blockers = list(
            getattr(self.state, "export_configuration_blockers", ())
        )
        self.export_button.setEnabled(eligible)
        if self._bms_mode:
            self.export_button.setToolTip(
                "Write the TC2 workbook to the chosen folder."
                if eligible
                else "Enter a non-empty output file name."
                if state_eligible and not output_name_valid
                else "Resolve all critical and review-required findings before export."
            )
        else:
            self.export_button.setToolTip(
                "Preview the successful export state; no file will be written."
                if eligible
                else "Enter a non-empty output file name."
                if state_eligible and not output_name_valid
                else "Resolve all critical and review-required findings before export."
            )
        self.readiness_badge.set_status(
            "success" if eligible else "danger",
            "Ready" if eligible else "Blocked",
        )
        self.readiness_title.setText(
            "Review complete"
            if eligible
            else "Enter an output file name"
            if state_eligible and not output_name_valid
            else "Current setup needs attention"
            if setup_blockers and not (critical or review)
            else "Resolve blocking findings"
        )
        self.review_button.setVisible(bool(critical or review))
        self.readiness_text.setText(
            "All required review decisions are complete. Remaining warnings will stay visible "
            "in the future audit report."
            if eligible
            else "Enter a proposed .xlsx file name to run the success-state simulation."
            if state_eligible and not output_name_valid
            else (
                f"{critical + review + len(setup_blockers)} item"
                f"{'s' if critical + review + len(setup_blockers) != 1 else ''} "
                "must be resolved before export."
            )
        )
        self.readiness_title.setToolTip(self.readiness_text.text())
        self.readiness_title.setAccessibleDescription(self.readiness_text.text())
        self.issue_list.clear()
        blocking = [
            issue
            for issue in getattr(self.state, "issues", [])
            if not bool(_read(issue, "resolved", default=False))
            and any(
                word in _enum_text(_read(issue, "severity", default="")).lower()
                for word in ("critical", "review")
            )
        ]
        if not blocking and not setup_blockers and output_name_valid:
            item = QListWidgetItem("✓ No required review decisions remain")
            item.setForeground(Qt.GlobalColor.darkGreen)
            self.issue_list.addItem(item)
        for issue in blocking[:4]:
            severity = _enum_text(_read(issue, "severity", default="Warning"))
            message = str(_read(issue, "message", "description", default=issue))
            title = str(_read(issue, "title", default=message))
            step = _read(issue, "step_number", "step", default="—")
            item = QListWidgetItem(f"{severity} · Step {step} · {title}")
            item.setToolTip(message)
            self.issue_list.addItem(item)
        for reason in setup_blockers:
            self.issue_list.addItem(f"Setup · {reason}")
        if not output_name_valid:
            self.issue_list.addItem("Output · Enter a non-empty file name")

        step_count = int(
            getattr(self.state, "step_count", len(getattr(self.state, "proposed_steps", [])))
        )
        unused_key = "Unused TC2 columns" if self._bms_mode else "Unused TC1 rows"
        confidence_key = (
            "Average step confidence" if self._bms_mode else "Average demo confidence"
        )
        self.summary_rows["Proposed steps"].setText(str(step_count))
        if unused_key in self.summary_rows:
            self.summary_rows[unused_key].setText(str(max(0, 100 - step_count)))
        self.summary_rows["Unused-row policy"].setText(
            f"empty in E{7 + step_count}:E106"
            if step_count < 100
            else "No unused numbered rows"
        )
        self.summary_rows["Rows 107–108"].setText("Preserved · not numbered")
        scores = [
            float(_read(step, "validation_score", "score", "confidence", default=0))
            for step in getattr(self.state, "proposed_steps", [])
        ]
        scores = [score * 100 if 0 <= score <= 1 else score for score in scores]
        average = sum(scores) / len(scores) if scores else 0
        if confidence_key in self.summary_rows:
            self.summary_rows[confidence_key].setText(f"{average:.0f}%")
        artifacts = 1 if self.validation_report.isChecked() else 0
        self.summary_rows["Optional reports"].setText(
            "compliance.json" if artifacts else "workbook only"
        )
        self.summary_rows["Original template"].setText(
            "Formatting + O7:O16 preserved"
        )
        current_values = (
            str(getattr(self.state, "report_name", "") or "—"),
            str(getattr(self.state, "log_name", "") or "—"),
            str(getattr(self.state, "mdf_format", "") or "—"),
        )
        for row, value in enumerate(current_values):
            item = self.mapping_model.item(row, 2)
            if item is not None:
                item.setText(value)
        exported = bool(getattr(self.state, "export_succeeded", False))
        self.success_card.setVisible(exported)
        export_path = str(getattr(self.state, "last_export_path", "") or "")
        file_exists = bool(export_path) and Path(export_path).exists()
        if self._bms_mode:
            self.open_file_button.setEnabled(exported and file_exists)
            self.open_folder_button.setEnabled(
                exported and (file_exists or Path(self.output_path.text()).exists())
            )
        else:
            self.open_file_button.setEnabled(False)
            self.open_folder_button.setEnabled(False)

    def _output_options_changed(self, *_args: Any) -> None:
        """Refresh the package preview and invalidate an older success state."""

        if bool(getattr(self.state, "export_succeeded", False)):
            self.state.export_succeeded = False
            self.state.last_export_path = ""
            self.state.state_changed.emit()
        self.refresh()

    def _reset_demo_controls(self) -> None:
        self.output_name.setText(self.DEFAULT_OUTPUT_NAME)
        self.output_path.setText(
            str(Path.home() / "Documents" / "HIL Exports")
            if getattr(self.state, "workspace_mode", "") == "bms"
            else self.DEFAULT_OUTPUT_PATH
        )
        self.output_name.setCursorPosition(0)
        self.output_path.setCursorPosition(0)
        self.validation_report.setChecked(True)
        self.mapping_audit.setChecked(False)
        self.diagnostic_summary.setChecked(False)
        self.refresh()

    def _emit_toast(self, message: str, level: str) -> None:
        signal = getattr(self.state, "toast_requested", None)
        if signal is not None:
            signal.emit(message, level)
