from __future__ import annotations

from pathlib import PureWindowsPath
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QCheckBox,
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

        self.header = PageHeader(
            "Prepare the TC1 output",
            "Confirm the file name and complete any required review.",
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
            "These values preview the future exported file."
        )
        destination_title.setAccessibleDescription(destination_title.toolTip())
        destination.layout_.addWidget(destination_title)
        form = QFormLayout()
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        self.output_name = QLineEdit(self.DEFAULT_OUTPUT_NAME)
        self.output_path = QLineEdit(self.DEFAULT_OUTPUT_PATH)
        self.output_name.setCursorPosition(0)
        self.output_path.setCursorPosition(0)
        self.output_name.setAccessibleName("Preview output file name")
        self.output_path.setAccessibleName("Preview output folder")
        self.output_name.setToolTip(self.DEFAULT_OUTPUT_NAME)
        self.output_path.setToolTip(self.DEFAULT_OUTPUT_PATH)
        self.output_path.setAccessibleDescription(
            "Fixed demonstration path; no folder is accessed."
        )
        self.output_path.setReadOnly(True)
        self.browse_button = make_button(
            "Browse",
            "secondary",
            icon=themed_icon("fa6s.folder-open"),
        )
        self.browse_button.setEnabled(False)
        self.browse_button.setToolTip(
            "Unavailable in Demo Mode because no output file is written."
        )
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

        self.validation_report = QCheckBox("Include validation report (.json)")
        self.validation_report.setChecked(True)
        self.mapping_audit = QCheckBox("Include source-to-output mapping audit (.csv)")
        self.mapping_audit.setChecked(True)
        self.diagnostic_summary = QCheckBox("Include diagnostic summary")
        self.output_name.textChanged.connect(self._output_options_changed)
        for checkbox in (
            self.validation_report,
            self.mapping_audit,
            self.diagnostic_summary,
        ):
            checkbox.toggled.connect(self._output_options_changed)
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
            "Run export simulation",
            "primary",
            icon=themed_icon("fa6s.file-export", "#FFFFFF"),
            tooltip="Show the successful export state without writing a file",
        )
        self.export_button.clicked.connect(self._simulate_export)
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
        details_header.layout_.addWidget(StatusBadge("TC1 template", "info"))
        details_header.layout_.addWidget(
            make_label(
                "16 proposed steps · report details and P1–P5 parameters",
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
        mapping_title = make_label("TC1 output layout", "sectionTitle")
        mapping_title.setToolTip(
            "The output template defines these destinations; the company input format remains unknown."
        )
        mapping_title.setAccessibleDescription(mapping_title.toolTip())
        mapping_header_layout.addWidget(mapping_title)
        mapping.layout_.addWidget(mapping_header)
        self.mapping_table = QTableView()
        self.mapping_model = QStandardItemModel()
        self.mapping_model.setHorizontalHeaderLabels(
            ["TC1 cells", "Information", "Current demo value"]
        )
        rows = [
            ("B5", "Report name", ""),
            ("B6", "Log file name", ""),
            ("B7", "Log file format", ""),
            ("D7:D106", "Step numbers", "1 through 100"),
            ("E7:E106", "Function for each step", "xILWrite, wait, xILReadCompare…"),
            ("F7:J106", "Parameters P1 through P5", "Variable, value, tolerance, unit…"),
            ("O7:O16", "Functions allowed by TC1", "Kept unchanged"),
            ("Rows 107–108", "Template leftovers", "Preserved; never used as numbered steps"),
        ]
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
        self.mapping_table.setAccessibleName("Verified TC1 output cell mapping")
        mapping.layout_.addWidget(self.mapping_table)
        lower.addWidget(mapping, 3)

        preview = Card(margins=(18, 16, 18, 16), spacing=11)
        preview.layout_.addWidget(make_label("Demo package summary", "sectionTitle"))
        self.summary_rows: dict[str, QLabel] = {}
        for key, value in [
            ("Proposed steps", "—"),
            ("Unused TC1 rows", "—"),
            ("Unused-row policy", "empty in the Function column"),
            ("Rows 107–108", "Preserved"),
            ("Average demo confidence", "—"),
            ("Optional reports", "2 selected"),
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
        success_title = make_label("Export simulation complete", "sectionTitle")
        success_title.setToolTip(
            "The workflow reached its success state, but no Excel file was created."
        )
        success_title.setAccessibleDescription(success_title.toolTip())
        success_text.addWidget(success_title)
        self.success_card.layout_.addLayout(success_text, 1)
        open_file = make_button("Open file", "secondary")
        open_folder = make_button("Open folder", "secondary")
        for button in (open_file, open_folder):
            button.setEnabled(False)
            button.setToolTip("Unavailable because this prototype does not create a file.")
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

    def _browse_demo(self) -> None:
        self._emit_toast(
            "Folder browsing is not connected in this prototype.",
            "info",
        )

    def _simulate_export(self) -> None:
        if not bool(getattr(self.state, "export_eligible", False)):
            self._emit_toast("Resolve the listed review or setup blockers first.", "warning")
            return
        output_name = self.output_name.text().strip()
        if not output_name:
            self._emit_toast("Enter an output file name before continuing.", "warning")
            return
        destination = str(PureWindowsPath(self.output_path.text()) / output_name)
        if self.service.simulate_export(destination):
            self._emit_toast("Export simulation complete; no file was written.", "success")

    def _export_completed(self, success: bool, _path: str) -> None:
        self.success_card.setVisible(success)
        self.refresh()

    def refresh(self) -> None:
        state_eligible = bool(getattr(self.state, "export_eligible", False))
        output_name_valid = bool(self.output_name.text().strip())
        eligible = state_eligible and output_name_valid
        critical = int(getattr(self.state, "critical_issue_count", 0))
        review = int(getattr(self.state, "review_issue_count", 0))
        setup_blockers = list(
            getattr(self.state, "export_configuration_blockers", ())
        )
        self.export_button.setEnabled(eligible)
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
        self.summary_rows["Proposed steps"].setText(str(step_count))
        self.summary_rows["Unused TC1 rows"].setText(str(max(0, 100 - step_count)))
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
        self.summary_rows["Average demo confidence"].setText(f"{average:.0f}%")
        artifacts = sum(
            checkbox.isChecked()
            for checkbox in (self.validation_report, self.mapping_audit, self.diagnostic_summary)
        )
        self.summary_rows["Optional reports"].setText(f"{artifacts} selected")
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
        self.success_card.setVisible(bool(getattr(self.state, "export_succeeded", False)))

    def _output_options_changed(self, *_args: Any) -> None:
        """Refresh the package preview and invalidate an older success state."""

        if bool(getattr(self.state, "export_succeeded", False)):
            self.state.export_succeeded = False
            self.state.last_export_path = ""
            self.state.state_changed.emit()
        self.refresh()

    def _reset_demo_controls(self) -> None:
        self.output_name.setText(self.DEFAULT_OUTPUT_NAME)
        self.output_path.setText(self.DEFAULT_OUTPUT_PATH)
        self.output_name.setCursorPosition(0)
        self.output_path.setCursorPosition(0)
        self.validation_report.setChecked(True)
        self.mapping_audit.setChecked(True)
        self.diagnostic_summary.setChecked(False)
        self.refresh()

    def _emit_toast(self, message: str, level: str) -> None:
        signal = getattr(self.state, "toast_requested", None)
        if signal is not None:
            signal.emit(message, level)
