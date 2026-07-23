"""Simulated conversion run page."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QProgressBar,
    QTableView,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..components import (
    Card,
    PageHeader,
    StatusBadge,
    make_button,
    make_label,
    themed_icon,
)


def _value(value: Any) -> str:
    return str(getattr(value, "value", value)).replace("_", " ").title()


class ConversionPage(QWidget):
    """Run and observe the non-blocking prepared-sample conversion workflow."""

    STAGES = ["Extracting", "Retrieving", "Converting", "Validating"]
    STAGE_LABELS = {
        "Extracting": "1 · Read rows",
        "Retrieving": "2 · Find evidence",
        "Converting": "3 · Build TC1",
        "Validating": "4 · Check output",
    }

    def __init__(
        self,
        state: Any,
        service: Any,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.state = state
        self.service = service
        self.setProperty("role", "page")

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 16, 24, 16)
        root.setSpacing(10)

        self.header = PageHeader(
            "Conversion run",
            "Build a TC1 proposal, show every stage, and stop safely at any time.",
        )
        self.start_button = make_button(
            "Start sample conversion",
            "primary",
            icon=themed_icon("fa6s.play", "#FFFFFF"),
        )
        self.start_button.setToolTip(
            "Uses local Qwen when available, then runs deterministic checks. "
            "No customer workbook or output file is changed."
        )
        self.cancel_button = make_button(
            "Cancel run",
            "danger",
            icon=themed_icon("fa6s.stop", "#EF4444"),
        )
        self.cancel_button.setToolTip(
            "Stops the sample run and keeps the current review results."
        )
        self.cancel_button.setEnabled(False)
        self.review_button = make_button(
            "Review proposed steps",
            "primary",
            icon=themed_icon("fa6s.arrow-right", "#FFFFFF"),
        )
        self.review_button.setToolTip("Continue to Review after the demo run completes.")
        self.review_button.setVisible(False)
        self.review_button.clicked.connect(self._open_review)
        self.header.add_action(self.cancel_button)
        self.header.add_action(self.start_button)
        self.header.add_action(self.review_button)
        root.addWidget(self.header)

        root.addWidget(self._build_progress_card())
        root.addWidget(self._build_work_area(), 1)

        self.start_button.clicked.connect(self._start)
        self.cancel_button.clicked.connect(self._cancel)
        self._connect_state()
        self._load_existing_events()
        self.refresh()

    def _build_progress_card(self) -> QFrame:
        card = Card(margins=(17, 11, 17, 11), spacing=8)

        progress_top = QHBoxLayout()
        self.run_state_label = make_label("Ready to start", "sectionTitle")
        self.current_action = make_label("Demo workspace ready", "muted")
        progress_top.addWidget(self.run_state_label)
        progress_top.addWidget(self.current_action, 1)
        self.elapsed_badge = StatusBadge("00:00 elapsed", "neutral")
        progress_top.addWidget(self.elapsed_badge)
        card.layout_.addLayout(progress_top)

        progress_row = QHBoxLayout()
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setAccessibleName("Demo conversion progress")
        progress_row.addWidget(self.progress_bar, 1)
        self.progress_value = make_label("0%", "bodyStrong")
        self.progress_value.setMinimumWidth(40)
        self.progress_value.setAlignment(Qt.AlignmentFlag.AlignRight)
        progress_row.addWidget(self.progress_value)
        card.layout_.addLayout(progress_row)

        self.stage_badges: dict[str, StatusBadge] = {}
        stages = QHBoxLayout()
        stages.setSpacing(7)
        for stage in self.STAGES:
            badge = StatusBadge(self.STAGE_LABELS[stage], "neutral")
            badge.setToolTip(
                {
                    "Extracting": "Read the selected synthetic workbook rows.",
                    "Retrieving": "Find simulated supporting passages in reference documents.",
                    "Converting": "Propose standardized TC1 functions and parameters.",
                    "Validating": "Apply deterministic checks and identify review items.",
                }[stage]
            )
            self.stage_badges[stage.lower()] = badge
            stages.addWidget(badge)
        stages.addStretch(1)
        card.layout_.addLayout(stages)
        return card

    def _build_work_area(self) -> QWidget:
        area = QWidget()
        layout = QVBoxLayout(area)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        summary = Card(role="softCard", margins=(14, 9, 14, 9), horizontal=True)
        self.preflight_badge = StatusBadge("Ready", "success")
        summary.layout_.addWidget(self.preflight_badge)
        self.scope_summary = make_label(
            "126 rows · TC1 output · demo services ready",
            "muted",
        )
        summary.layout_.addWidget(self.scope_summary, 1)
        self.preflight_toggle = QToolButton()
        self.preflight_toggle.setText("Readiness details")
        self.preflight_toggle.setProperty("role", "disclosure")
        self.preflight_toggle.setCheckable(True)
        self.preflight_toggle.setArrowType(Qt.ArrowType.RightArrow)
        self.preflight_toggle.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        )
        summary.layout_.addWidget(self.preflight_toggle)
        layout.addWidget(summary)

        self.preflight_card = self._build_preflight_card()
        self.preflight_card.hide()
        layout.addWidget(self.preflight_card)
        layout.addWidget(self._build_log_card(), 1)

        def toggle_preflight(opened: bool) -> None:
            self.preflight_card.setVisible(opened)
            self.preflight_toggle.setArrowType(
                Qt.ArrowType.DownArrow if opened else Qt.ArrowType.RightArrow
            )

        self.preflight_toggle.toggled.connect(toggle_preflight)
        return area

    def _build_preflight_card(self) -> QFrame:
        card = Card(margins=(15, 10, 15, 10), spacing=6)

        card.layout_.addWidget(make_label("Readiness details", "sectionTitle"))

        checklist = [
            ("Input workbook", "126 populated rows"),
            ("Output template", "TC1.xlsx"),
            ("Domain profile", "BMS · v1.0"),
            ("Function library", "8 enabled"),
            ("Variable library", "523 available"),
            ("AI & knowledge", "Demo model ready · 4 docs"),
        ]
        self.preflight_details: dict[str, QLabel] = {}
        self.preflight_checks: dict[str, QLabel] = {}
        for label, detail in checklist:
            row = QHBoxLayout()
            row.setSpacing(8)
            check = QLabel("✓")
            check.setProperty("status", "success")
            check.setAlignment(Qt.AlignmentFlag.AlignCenter)
            row.addWidget(check)
            self.preflight_checks[label] = check

            line = QHBoxLayout()
            line.setSpacing(8)
            line.addWidget(make_label(label, "body"))
            line.addStretch(1)
            detail_label = make_label(detail, "caption")
            detail_label.setAlignment(Qt.AlignmentFlag.AlignRight)
            self.preflight_details[label] = detail_label
            line.addWidget(detail_label)
            row.addLayout(line, 1)
            card.layout_.addLayout(row)

        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setProperty("role", "divider")
        card.layout_.addWidget(divider)

        scope_header = QHBoxLayout()
        scope_header.addWidget(make_label("RUN SCOPE", "eyebrow"))
        scope_header.addStretch(1)
        scope_header.addWidget(StatusBadge("READ-ONLY SUMMARY", "neutral"))
        card.layout_.addLayout(scope_header)

        scope_grid = QGridLayout()
        scope_grid.setHorizontalSpacing(14)
        scope_grid.setVerticalSpacing(5)
        self.scope_values: dict[str, QLabel] = {}
        for index, (key, value) in enumerate(
            [
                ("Worksheet", "Test Cases"),
                ("Rows", "8–133 (126 selected)"),
                ("Output", "16 proposed steps"),
                ("Mode", "All populated rows"),
            ]
        ):
            pair = QWidget()
            pair_layout = QHBoxLayout(pair)
            pair_layout.setContentsMargins(0, 0, 0, 0)
            pair_layout.setSpacing(6)
            pair_layout.addWidget(make_label(key, "fieldLabel"))
            pair_layout.addStretch(1)
            value_label = make_label(value, "body")
            value_label.setAlignment(Qt.AlignmentFlag.AlignRight)
            pair_layout.addWidget(value_label)
            scope_grid.addWidget(pair, index // 2, index % 2)
            self.scope_values[key] = value_label
        scope_grid.setColumnStretch(0, 1)
        scope_grid.setColumnStretch(1, 1)
        card.layout_.addLayout(scope_grid)
        card.layout_.addStretch(1)
        return card

    def _build_log_card(self) -> QFrame:
        card = Card(margins=(0, 0, 0, 0), spacing=0)

        header = QWidget()
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(16, 11, 12, 9)
        header_layout.setSpacing(9)
        title = make_label("Run activity", "sectionTitle")
        title.setToolTip("A time-ordered audit view of the simulation.")
        title.setAccessibleDescription(title.toolTip())
        header_layout.addWidget(title)
        header_layout.addStretch(1)
        self.log_count = make_label("0 events", "caption")
        header_layout.addWidget(self.log_count)
        clear = make_button("Clear view", "ghost")
        clear.setProperty("role", "compact")
        clear.setToolTip("Clears this table only; shared demo activity remains unchanged.")
        clear.clicked.connect(self._clear_log)
        header_layout.addWidget(clear)
        card.layout_.addWidget(header)

        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setProperty("role", "divider")
        card.layout_.addWidget(divider)

        self.empty_log_label = make_label(
            "No activity yet. Start the sample conversion to see each stage and its result.",
            "muted",
            word_wrap=True,
        )
        self.empty_log_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_log_label.setProperty("role", "emptyState")
        card.layout_.addWidget(self.empty_log_label, 1)

        self.log_model = QStandardItemModel()
        self.log_model.setHorizontalHeaderLabels(
            ["Time", "Type", "Workflow step", "What happened", "Reference"]
        )
        self.log_view = QTableView()
        self.log_view.setProperty("role", "dataTable")
        self.log_view.setModel(self.log_model)
        self.log_view.setAlternatingRowColors(True)
        self.log_view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.log_view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.log_view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.log_view.verticalHeader().setVisible(False)
        self.log_view.verticalHeader().setDefaultSectionSize(30)
        self.log_view.setShowGrid(False)
        table_header = self.log_view.horizontalHeader()
        table_header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        table_header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        table_header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        table_header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        table_header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.log_view.setAccessibleName("Demo conversion activity log")
        self.log_view.setVisible(False)
        card.layout_.addWidget(self.log_view, 1)
        return card

    def _connect_state(self) -> None:
        if hasattr(self.state, "progress_changed"):
            self.state.progress_changed.connect(self._on_progress)
        if hasattr(self.state, "workflow_changed"):
            self.state.workflow_changed.connect(self._on_workflow)
        if hasattr(self.state, "activity_added"):
            self.state.activity_added.connect(self._append_event)
        if hasattr(self.state, "reset_completed"):
            self.state.reset_completed.connect(self._reset_view)
        if hasattr(self.state, "source_rows_changed"):
            self.state.source_rows_changed.connect(self.refresh)
        if hasattr(self.state, "documents_changed"):
            self.state.documents_changed.connect(self.refresh)
        if hasattr(self.state, "model_status_changed"):
            self.state.model_status_changed.connect(self.refresh)
        if hasattr(self.state, "state_changed"):
            self.state.state_changed.connect(self.refresh)

    def _start(self) -> None:
        if getattr(self.state, "is_running", False):
            return
        self.service.start()
        self.refresh()

    def _cancel(self) -> None:
        self.service.cancel()
        self.refresh()

    def _open_review(self) -> None:
        navigation = getattr(self.state, "navigation_requested", None)
        if navigation is not None and hasattr(navigation, "emit"):
            navigation.emit("review")

    def refresh(self, *_args: Any) -> None:
        progress = int(getattr(self.state, "progress", 0))
        action = str(
            getattr(self.state, "current_action", "Ready to start the sample conversion.")
        )
        running = bool(getattr(self.state, "is_running", False))
        elapsed = int(getattr(self.state, "elapsed_seconds", 0))
        stage = getattr(self.state, "workflow_stage", "ready")

        self._on_progress(progress, action)
        stage_text = _value(stage)
        if running:
            self.run_state_label.setText(f"{stage_text} · sample run in progress")
        elif progress >= 100:
            self.run_state_label.setText("Demo conversion complete")
        elif "cancel" in stage_text.lower():
            self.run_state_label.setText("Demo run cancelled safely")
        else:
            self.run_state_label.setText("Ready to start")

        self.start_button.setEnabled(not running)
        self.start_button.setText(
            "Restart conversion" if progress >= 100 else "Start sample conversion"
        )
        self.review_button.setVisible(progress >= 100 and not running)
        self.cancel_button.setEnabled(running)
        self.elapsed_badge.setText(f"{elapsed // 60:02d}:{elapsed % 60:02d} elapsed")
        self._update_stage_badges(stage)

        selected_rows = [
            int(getattr(row, "row_number", 0))
            for row in getattr(self.state, "source_rows", [])
            if bool(getattr(row, "selected", True))
        ]
        first_row = min(selected_rows, default=8)
        last_row = max(selected_rows, default=133)
        self.preflight_details["Input workbook"].setText(
            f"{len(selected_rows)} populated rows selected"
        )
        self.preflight_details["Output template"].setText(
            str(getattr(self.state, "output_template", "TC1.xlsx"))
        )
        self.preflight_details["Function library"].setText(
            f"{getattr(self.state, 'function_count', 8)} enabled"
        )
        self.preflight_details["Variable library"].setText(
            f"{getattr(self.state, 'enabled_variable_count', getattr(self.state, 'variable_count', 523))} enabled"
        )
        preflight = self.service.preflight()
        failed_documents = int(preflight.get("documents_with_errors", 0))
        usable_documents = int(preflight.get("usable_documents", 0))
        model_ready = bool(preflight.get("model_ready", False))
        model_status = _value(getattr(self.state, "model_status", "Unavailable"))
        self.preflight_details["AI & knowledge"].setText(
            f"Local model {model_status} · {usable_documents} usable docs"
            + (f" · {failed_documents} excluded" if failed_documents else "")
        )
        input_ready = bool(selected_rows)
        function_ready = int(getattr(self.state, "function_count", 0)) > 0
        variable_ready = int(getattr(self.state, "enabled_variable_count", 0)) > 0
        knowledge_ready = model_ready and usable_documents > 0
        readiness = {
            "Input workbook": input_ready,
            "Output template": bool(getattr(self.state, "output_template", "")),
            "Domain profile": bool(getattr(self.state, "domain_profile", "")),
            "Function library": function_ready,
            "Variable library": variable_ready,
            "AI & knowledge": knowledge_ready,
        }
        for label, ready in readiness.items():
            check = self.preflight_checks[label]
            check.setText("✓" if ready else "!")
            check.setProperty("status", "success" if ready else "danger")
            check.style().unpolish(check)
            check.style().polish(check)
        blocking_reasons: list[str] = []
        if not input_ready:
            blocking_reasons.append("select rows")
        if not function_ready:
            blocking_reasons.append("enable an action")
        if not variable_ready:
            blocking_reasons.append("enable a signal group")
        if not model_ready:
            blocking_reasons.append("check the local model")
        if usable_documents <= 0:
            blocking_reasons.append("add a usable document")
        self.preflight_badge.set_status(
            "danger"
            if blocking_reasons
            else "warning"
            if failed_documents
            else "success",
            (
                "Blocked · " + ", ".join(blocking_reasons)
                if blocking_reasons
                else f"Ready · {failed_documents} reference skipped"
                if failed_documents
                else "All checks ready"
            ),
        )
        self.preflight_badge.setToolTip(
            "Resolve every blocked item before starting the sample conversion."
            if blocking_reasons
            else "A failed reference document is an advisory in Demo Mode and does not stop the run."
            if failed_documents
            else "Every required sample input is ready."
        )

        self.scope_values["Worksheet"].setText(
            str(getattr(self.state, "worksheet_name", "Test Cases"))
        )
        self.scope_values["Rows"].setText(
            f"{first_row}–{last_row} · {len(selected_rows)} rows"
        )
        self.scope_values["Output"].setText(
            f"{getattr(self.state, 'step_count', 16)} TC1 steps"
        )
        self.scope_values["Mode"].setText(
            "All populated rows"
            if len(selected_rows) == getattr(self.state, "row_count", 126)
            else "Selected source range"
        )
        self.scope_summary.setText(
            f"{len(selected_rows)} rows · TC1 output · "
            + ("demo services ready" if not blocking_reasons else "setup needs attention")
        )
        self.start_button.setEnabled(not running and bool(preflight.get("ok", False)))

    def _on_progress(self, progress: int, action: str) -> None:
        waiting_for_qwen = (
            bool(getattr(self.state, "is_running", False))
            and "qwen" in action.casefold()
            and "suggestion" in action.casefold()
        )
        if waiting_for_qwen:
            self.progress_bar.setRange(0, 0)
            self.progress_value.setMinimumWidth(72)
            self.progress_value.setText("Working…")
            self.progress_bar.setAccessibleDescription(
                "Qwen is generating structured TC1 suggestions."
            )
        else:
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(progress)
            self.progress_value.setMinimumWidth(40)
            self.progress_value.setText(f"{progress}%")
            self.progress_bar.setAccessibleDescription(
                f"Sample conversion is {progress} percent complete."
            )
        self.current_action.setText(action)
        elapsed = int(getattr(self.state, "elapsed_seconds", 0))
        self.elapsed_badge.setText(f"{elapsed // 60:02d}:{elapsed % 60:02d} elapsed")
        self.start_button.setEnabled(not bool(getattr(self.state, "is_running", False)))
        self.cancel_button.setEnabled(bool(getattr(self.state, "is_running", False)))

    def _on_workflow(self, stage: Any) -> None:
        self._update_stage_badges(stage)
        self.refresh()

    def _update_stage_badges(self, stage: Any) -> None:
        stage_text = _value(stage).lower()
        current_index = next(
            (
                index
                for index, name in enumerate(self.STAGES)
                if name.lower() in stage_text
            ),
            -1,
        )
        progress = int(getattr(self.state, "progress", 0))
        for index, name in enumerate(self.STAGES):
            if progress >= 100 or (current_index >= 0 and index < current_index):
                status = "success"
            elif index == current_index:
                status = "info"
            else:
                status = "neutral"
            self.stage_badges[name.lower()].set_status(status, self.STAGE_LABELS[name])

    def _load_existing_events(self) -> None:
        for event in getattr(self.state, "activity_events", []):
            self._append_event(event)

    def _append_event(self, event: Any) -> None:
        timestamp = getattr(event, "timestamp", datetime.now())
        time_text = (
            timestamp.strftime("%H:%M:%S")
            if hasattr(timestamp, "strftime")
            else str(timestamp)
        )
        severity = _value(
            getattr(event, "severity", getattr(event, "level", "Info"))
        ).replace("_", " ").title()
        stage = _value(getattr(event, "stage", "System"))
        message = str(getattr(event, "message", event))
        details = getattr(event, "details", {}) or {}
        source = str(
            getattr(event, "source_reference", getattr(event, "source", ""))
            or details.get("reference", "")
            or details.get("source_row", "")
            or ""
        )
        items = [
            QStandardItem(value)
            for value in [time_text, severity, stage, message, source]
        ]
        for item in items:
            item.setEditable(False)
        if details:
            details_text = "\n".join(
                f"{str(key).replace('_', ' ').title()}: {value}"
                for key, value in details.items()
            )
            for item in items:
                item.setToolTip(details_text)
        color = {
            "Info": "#38BDF8",
            "Information": "#38BDF8",
            "Warning": "#F59E0B",
            "Critical": "#EF4444",
            "Error": "#EF4444",
            "Success": "#22C55E",
            "Ok": "#22C55E",
        }.get(severity)
        if color:
            items[1].setForeground(QBrush(QColor(color)))
        self.log_model.appendRow(items)
        self.log_count.setText(f"{self.log_model.rowCount()} events")
        self.empty_log_label.setVisible(False)
        self.log_view.setVisible(True)
        self.log_view.scrollToBottom()

    def _clear_log(self) -> None:
        self.log_model.removeRows(0, self.log_model.rowCount())
        self.log_count.setText("0 events")
        self.log_view.setVisible(False)
        self.empty_log_label.setVisible(True)

    def _reset_view(self) -> None:
        self._clear_log()
        self._load_existing_events()
        self.refresh()
