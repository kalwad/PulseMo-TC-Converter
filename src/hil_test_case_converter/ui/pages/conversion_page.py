"""Simulated conversion run page."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from PySide6.QtCore import QEvent, QItemSelection, QItemSelectionModel, QObject, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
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
    """Run and observe live Qwen conversion of selected BMS cases to TC2."""

    STAGES = ["Extracting", "Retrieving", "Converting", "Validating"]
    STAGE_LABELS = {
        "Extracting": "1 · Read cases",
        "Retrieving": "2 · Load libraries",
        "Converting": "3 · Live Qwen → TC2",
        "Validating": "4 · Check format",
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
        root.setContentsMargins(28, 22, 28, 22)
        root.setSpacing(14)

        self.header = PageHeader(
            "Conversion",
            "Run live local Qwen on the selected BMS cases and standardize them to TC2 format.",
        )
        self.start_button = make_button(
            "Start conversion",
            "primary",
            icon=themed_icon("fa6s.play", "#FFFFFF"),
        )
        self.start_button.setToolTip(
            "Calls local Qwen for each selected BMS case, then applies light format repair. "
            "Progress and per-case timing update live."
        )
        self.cancel_button = make_button(
            "Cancel run",
            "danger",
            icon=themed_icon("fa6s.stop", "#EF4444"),
        )
        self.cancel_button.setToolTip(
            "Stops live Qwen immediately and discards the in-progress run."
        )
        self.cancel_button.setEnabled(False)
        self.review_button = make_button(
            "Open Review",
            "primary",
            icon=themed_icon("fa6s.arrow-right", "#FFFFFF"),
        )
        self.review_button.setToolTip("Review company-standard TC2 steps after conversion finishes.")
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
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)

    def _build_progress_card(self) -> QFrame:
        card = Card(margins=(17, 11, 17, 11), spacing=8)

        progress_top = QHBoxLayout()
        self.run_state_label = make_label("Ready to start", "sectionTitle")
        self.current_action = make_label("Select BMS cases, then start live Qwen conversion.", "muted")
        progress_top.addWidget(self.run_state_label)
        progress_top.addWidget(self.current_action, 1)
        self.case_timing_badge = StatusBadge("Case —", "neutral")
        self.elapsed_badge = StatusBadge("Overall 00:00", "neutral")
        progress_top.addWidget(self.case_timing_badge)
        progress_top.addWidget(self.elapsed_badge)
        card.layout_.addLayout(progress_top)

        progress_row = QHBoxLayout()
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setAccessibleName("Live conversion progress")
        # Smooth visual progress: lerp displayed value toward logical target.
        self._progress_target = 0.0
        self._progress_display = 0.0
        self._progress_anim_timer = QTimer(self)
        self._progress_anim_timer.setInterval(33)
        self._progress_anim_timer.timeout.connect(self._tick_progress_animation)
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
                    "Extracting": "Load the selected BMS cases from the workbook.",
                    "Retrieving": "Use approved TC2 functions and company variable names.",
                    "Converting": "Live local Qwen rewrites each case into TC2 steps.",
                    "Validating": "Check functions, arity, and standardized signal names.",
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
            "Select cases · TC2 output · live Qwen",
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

        bms_mode = getattr(self.state, "workspace_mode", "") == "bms"
        checklist = [
            ("Input workbook", "cases selected"),
            ("Output template", "TC2.xlsx" if bms_mode else "TC1.xlsx"),
            ("Domain profile", "BMS · v1.0"),
            ("Function library", "8 enabled"),
            ("Variable library", "signals enabled"),
            (
                "AI & knowledge",
                "Local Qwen · live conversion" if bms_mode else "Demo model ready",
            ),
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
        title.setToolTip("A time-ordered audit view of this conversion run.")
        title.setAccessibleDescription(title.toolTip())
        header_layout.addWidget(title)
        header_layout.addStretch(1)
        self.log_count = make_label("0 events", "caption")
        header_layout.addWidget(self.log_count)
        self.delete_cycle_button = make_button("Delete cycle", "ghost")
        self.delete_cycle_button.setProperty("role", "compact")
        self.delete_cycle_button.setObjectName("deleteActivityCycle")
        self.delete_cycle_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.delete_cycle_button.setEnabled(False)
        self.delete_cycle_button.setToolTip(
            "Remove all Run activity lines from the selected Convert cycle."
        )
        self.delete_cycle_button.clicked.connect(self._delete_selected_cycle)
        header_layout.addWidget(self.delete_cycle_button)
        clear = make_button("Clear view", "ghost")
        clear.setProperty("role", "compact")
        clear.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        clear.setToolTip("Clears this table view only; the shared activity history is unchanged.")
        clear.clicked.connect(self._clear_log)
        header_layout.addWidget(clear)
        card.layout_.addWidget(header)

        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setProperty("role", "divider")
        card.layout_.addWidget(divider)

        bms_mode = getattr(self.state, "workspace_mode", "") == "bms"
        self.empty_log_label = make_label(
            (
                "No activity yet. Start Convert to see each selected case and its result."
                if bms_mode
                else "No activity yet. Start conversion to see each stage and its result."
            ),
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
        self.log_view.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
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
        self.log_view.setAccessibleName("Conversion activity log")
        self.log_view.setVisible(False)
        self._selecting_cycle = False
        selection = self.log_view.selectionModel()
        if selection is not None:
            selection.selectionChanged.connect(self._on_log_selection_changed)
        card.layout_.addWidget(self.log_view, 1)
        return card

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.MouseButtonPress and isinstance(
            watched, QWidget
        ):
            if not self._is_log_interaction_target(watched):
                self._clear_log_selection()
        return super().eventFilter(watched, event)

    def _is_log_interaction_target(self, widget: QWidget) -> bool:
        current: QWidget | None = widget
        while current is not None:
            if current is self.log_view or current is getattr(
                self, "delete_cycle_button", None
            ):
                return True
            # Viewport / headers belong to the table.
            parent = current.parentWidget()
            if parent is self.log_view:
                return True
            current = parent
        return False

    def _clear_log_selection(self) -> None:
        selection = self.log_view.selectionModel()
        if selection is None or not selection.hasSelection():
            self._update_delete_cycle_enabled()
            return
        self._selecting_cycle = True
        try:
            selection.clearSelection()
        finally:
            self._selecting_cycle = False
        self._update_delete_cycle_enabled()

    def _connect_state(self) -> None:
        if hasattr(self.state, "progress_changed"):
            self.state.progress_changed.connect(self._on_progress)
        if hasattr(self.state, "workflow_changed"):
            self.state.workflow_changed.connect(self._on_workflow)
        if hasattr(self.state, "activity_added"):
            self.state.activity_added.connect(self._append_event)
        if hasattr(self.state, "activities_changed"):
            self.state.activities_changed.connect(self._reload_activity_log)
        if hasattr(self.state, "reset_completed"):
            self.state.reset_completed.connect(self._reset_view)
        if hasattr(self.state, "source_rows_changed"):
            self.state.source_rows_changed.connect(self.refresh)
        if hasattr(self.state, "documents_changed"):
            self.state.documents_changed.connect(self.refresh)
        if hasattr(self.state, "model_status_changed"):
            self.state.model_status_changed.connect(self.refresh)
        # Intentionally not connected to state_changed — progress/workflow/model
        # signals already cover Convert UI updates without full-page refresh storms.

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
            getattr(self.state, "current_action", "Ready to convert selected BMS cases.")
        )
        running = bool(getattr(self.state, "is_running", False))
        elapsed = int(getattr(self.state, "elapsed_seconds", 0))
        stage = getattr(self.state, "workflow_stage", "ready")
        bms_mode = getattr(self.state, "workspace_mode", "") == "bms"
        completed = bool(getattr(self.state, "conversion_completed", False))

        self._on_progress(progress, action)
        stage_text = _value(stage)
        if running:
            case_id = str(getattr(self.state, "conversion_current_case", "") or "")
            case_index = int(getattr(self.state, "conversion_case_index", 0) or 0)
            case_total = int(getattr(self.state, "conversion_case_total", 0) or 0)
            if case_total:
                self.run_state_label.setText(
                    f"Live Qwen · case {case_index}/{case_total}"
                    + (f" · {case_id}" if case_id else "")
                )
            else:
                self.run_state_label.setText(f"{stage_text} · converting")
        elif completed or progress >= 100:
            total = float(getattr(self.state, "conversion_total_seconds", elapsed) or elapsed)
            failed = int(getattr(self.state, "conversion_failure_count", 0) or 0)
            succeeded = int(
                (getattr(self.state, "compliance_summary", {}) or {}).get("case_count", 0)
                or 0
            )
            if failed:
                self.run_state_label.setText(
                    f"Finished · {succeeded} succeeded · {failed} failed · {total:.1f}s"
                )
            else:
                self.run_state_label.setText(f"Complete · {succeeded} succeeded · {total:.1f}s")
        elif "cancel" in stage_text.lower():
            self.run_state_label.setText("Cancelled")
        else:
            self.run_state_label.setText("Ready to start")

        self.start_button.setText(
            "Restart conversion" if (completed or progress >= 100) else "Start conversion"
        )
        # Review stays available after a finished run so operators can inspect
        # partial output; Export still blocks when failures remain.
        self.review_button.setVisible((completed or progress >= 100) and not running)
        self.cancel_button.setEnabled(running)
        self._update_timing_badges()
        self._update_stage_badges(stage)

        selected_rows = [
            int(getattr(row, "row_number", 0))
            for row in getattr(self.state, "source_rows", [])
            if bool(getattr(row, "selected", True))
        ]
        first_row = min(selected_rows, default=0)
        last_row = max(selected_rows, default=0)
        self.preflight_details["Input workbook"].setText(
            f"{len(selected_rows)} cases selected"
        )
        self.preflight_details["Output template"].setText(
            str(getattr(self.state, "output_template", "TC2.xlsx"))
        )
        self.preflight_details["Function library"].setText(
            f"{getattr(self.state, 'function_count', 8)} enabled"
        )
        self.preflight_details["Variable library"].setText(
            f"{getattr(self.state, 'enabled_variable_count', getattr(self.state, 'variable_count', 523))} enabled"
        )
        preflight = self.service.preflight()
        usable_documents = int(preflight.get("usable_documents", 0))
        model_ready = bool(preflight.get("model_ready", False))
        model_status = _value(getattr(self.state, "model_status", "Unavailable"))
        self.preflight_details["AI & knowledge"].setText(
            f"Local Qwen {model_status}"
            + (f" · {usable_documents} docs" if not bms_mode else " · live conversion")
        )
        input_ready = bool(selected_rows)
        function_ready = int(getattr(self.state, "function_count", 0)) > 0
        variable_ready = int(getattr(self.state, "enabled_variable_count", 0)) > 0
        knowledge_ready = model_ready if bms_mode else (model_ready and usable_documents > 0)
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
        load_error = str(
            preflight.get("workspace_load_error")
            or getattr(self.state, "workspace_load_error", "")
            or ""
        )
        if load_error:
            blocking_reasons.append("fix BMS workbook load")
        if not input_ready:
            blocking_reasons.append("select cases")
        if not function_ready:
            blocking_reasons.append("enable an action")
        if not variable_ready:
            blocking_reasons.append("enable a signal group")
        if not model_ready:
            blocking_reasons.append("start local Qwen")
        if usable_documents <= 0 and not bms_mode:
            blocking_reasons.append("add a usable document")

        if running:
            case_index = int(getattr(self.state, "conversion_case_index", 0) or 0)
            case_total = int(getattr(self.state, "conversion_case_total", 0) or 0)
            badge_text = (
                f"Converting {case_index}/{case_total}"
                if case_total
                else "Converting…"
            )
            self.preflight_badge.set_status("info", badge_text)
        elif completed and not blocking_reasons:
            summary = getattr(self.state, "compliance_summary", {}) or {}
            total = float(getattr(self.state, "conversion_total_seconds", 0.0) or 0.0)
            succeeded = int(summary.get("case_count", 0) or 0)
            failed = int(getattr(self.state, "conversion_failure_count", 0) or 0)
            if failed:
                self.preflight_badge.set_status(
                    "danger" if succeeded == 0 else "warning",
                    f"{succeeded} succeeded · {failed} failed · {total:.1f}s",
                )
                self.preflight_badge.setToolTip(
                    "One or more cases failed. Open Review for any succeeded steps; "
                    "Export stays blocked until failures are cleared by a clean Convert."
                )
            else:
                self.preflight_badge.set_status(
                    "success",
                    f"Complete · {succeeded} succeeded · {total:.1f}s",
                )
                self.preflight_badge.setToolTip(
                    "Live Qwen finished. Open Review to verify company-standard TC2 steps."
                )
        elif blocking_reasons:
            self.preflight_badge.set_status(
                "danger",
                "Blocked · " + ", ".join(blocking_reasons),
            )
            self.preflight_badge.setToolTip(
                "Resolve every blocked item before starting live conversion."
            )
        else:
            self.preflight_badge.set_status(
                "success",
                f"Ready to convert · {len(selected_rows)} cases selected",
            )
            self.preflight_badge.setToolTip(
                "Local Qwen will convert each selected BMS case into TC2 format."
            )

        self.scope_values["Worksheet"].setText(
            str(getattr(self.state, "worksheet_name", "BMS"))
        )
        self.scope_values["Rows"].setText(
            f"{first_row}–{last_row} · {len(selected_rows)} cases"
            if selected_rows
            else "No cases selected"
        )
        template = str(getattr(self.state, "output_template", "TC2.xlsx"))
        self.scope_values["Output"].setText(f"{template} · company format")
        self.scope_values["Mode"].setText(
            "Live Qwen · selected BMS cases" if bms_mode else "Demo conversion"
        )
        self.scope_summary.setText(
            f"{len(selected_rows)} cases · {template} · "
            + (
                "live Qwen ready"
                if not blocking_reasons and not running
                else "converting…"
                if running
                else "setup needs attention"
            )
        )
        self.start_button.setEnabled(not running and bool(preflight.get("ok", False)))

    def _format_seconds(self, seconds: float) -> str:
        total = max(0, int(seconds))
        return f"{total // 60:02d}:{total % 60:02d}"

    def _update_timing_badges(self) -> None:
        case_elapsed = float(
            getattr(self.state, "conversion_case_elapsed_seconds", 0.0) or 0.0
        )
        overall = float(
            getattr(self.state, "conversion_total_seconds", 0.0)
            or getattr(self.state, "elapsed_seconds", 0)
            or 0.0
        )
        case_id = str(getattr(self.state, "conversion_current_case", "") or "")
        running = bool(getattr(self.state, "is_running", False))
        timings = list(getattr(self.state, "conversion_case_timings", []) or [])
        if running and case_id:
            self.case_timing_badge.set_status(
                "info",
                f"Current Case {self._format_seconds(case_elapsed)}",
            )
        elif timings:
            last = timings[-1]
            last_sec = float(last.get("seconds") or 0.0)
            last_id = str(last.get("case_id") or "case")
            self.case_timing_badge.set_status(
                "success" if last.get("ok", True) else "danger",
                f"Last {last_id}: {last_sec:.1f}s",
            )
        else:
            self.case_timing_badge.set_status("neutral", "Case —")
        self.elapsed_badge.setText(f"Overall {self._format_seconds(overall)}")

    def _on_progress(self, progress: int, action: str) -> None:
        running = bool(getattr(self.state, "is_running", False))
        bms_mode = getattr(self.state, "workspace_mode", "") == "bms"
        target = max(0, min(100, int(progress)))
        self._progress_target = float(target)
        # Smooth animation for live BMS runs; snap elsewhere (demo timer / idle).
        if running and bms_mode:
            if not self._progress_anim_timer.isActive():
                self._progress_anim_timer.start()
        else:
            self._progress_display = float(target)
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(target)
            self._progress_anim_timer.stop()

        if running and bms_mode:
            case_index = int(getattr(self.state, "conversion_case_index", 0) or 0)
            case_total = int(getattr(self.state, "conversion_case_total", 0) or 0)
            self.progress_value.setMinimumWidth(72)
            self.progress_value.setText(
                f"{case_index}/{case_total}" if case_total else f"{target}%"
            )
            self.progress_bar.setAccessibleDescription(action)
        else:
            self.progress_value.setMinimumWidth(40)
            self.progress_value.setText(f"{target}%")
            self.progress_bar.setAccessibleDescription(
                f"Conversion is {target} percent complete."
            )
        self.current_action.setText(action)
        self._update_timing_badges()
        self.start_button.setEnabled(not running)
        self.cancel_button.setEnabled(running)

    def _tick_progress_animation(self) -> None:
        """Ease the visible bar toward the logical target (avoids hard jumps)."""

        delta = self._progress_target - self._progress_display
        if abs(delta) < 0.15:
            self._progress_display = self._progress_target
            self.progress_bar.setValue(int(round(self._progress_display)))
            if not bool(getattr(self.state, "is_running", False)):
                self._progress_anim_timer.stop()
            return
        # Faster catch-up when jumping a full case band; gentle creep otherwise.
        step = max(0.35, abs(delta) * 0.18)
        if delta > 0:
            self._progress_display = min(self._progress_target, self._progress_display + step)
        else:
            self._progress_display = max(self._progress_target, self._progress_display - step)
        self.progress_bar.setValue(int(round(self._progress_display)))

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

    def _reload_activity_log(self) -> None:
        self._clear_log()
        self._load_existing_events()
        self._update_delete_cycle_enabled()

    def _row_cycle_id(self, row: int) -> str:
        item = self.log_model.item(row, 0)
        if item is None:
            return ""
        return str(item.data(Qt.ItemDataRole.UserRole) or "")

    def _selected_cycle_id(self) -> str:
        indexes = self.log_view.selectionModel().selectedRows()
        if not indexes:
            return ""
        return self._row_cycle_id(indexes[0].row())

    def _on_log_selection_changed(self, *_args: Any) -> None:
        if self._selecting_cycle:
            self._update_delete_cycle_enabled()
            return
        cycle_id = self._selected_cycle_id()
        if not cycle_id:
            self._update_delete_cycle_enabled()
            return
        rows = [
            row
            for row in range(self.log_model.rowCount())
            if self._row_cycle_id(row) == cycle_id
        ]
        selection = self.log_view.selectionModel()
        if selection is None or not rows:
            self._update_delete_cycle_enabled()
            return
        selected_rows = {index.row() for index in selection.selectedRows()}
        if selected_rows == set(rows):
            self._update_delete_cycle_enabled()
            return
        self._selecting_cycle = True
        try:
            selection.clearSelection()
            flags = (
                QItemSelectionModel.SelectionFlag.Select
                | QItemSelectionModel.SelectionFlag.Rows
            )
            batch = QItemSelection()
            for row in rows:
                top_left = self.log_model.index(row, 0)
                bottom_right = self.log_model.index(row, self.log_model.columnCount() - 1)
                batch.select(top_left, bottom_right)
            selection.select(batch, flags)
        finally:
            self._selecting_cycle = False
        self._update_delete_cycle_enabled()

    def _update_delete_cycle_enabled(self) -> None:
        enabled = bool(self._selected_cycle_id())
        if hasattr(self, "delete_cycle_button"):
            self.delete_cycle_button.setEnabled(enabled)

    def _delete_selected_cycle(self) -> None:
        cycle_id = self._selected_cycle_id()
        if not cycle_id:
            return
        remover = getattr(self.state, "remove_activity_cycle", None)
        if not callable(remover):
            return
        removed = int(remover(cycle_id) or 0)
        if removed:
            toast = getattr(self.state, "toast_requested", None)
            if toast is not None:
                toast.emit(
                    f"Removed {removed} activity line(s) from {cycle_id}.",
                    "info",
                )
        self._update_delete_cycle_enabled()

    @staticmethod
    def _format_local_time(timestamp: Any) -> str:
        """Show the operator's local wall clock (not UTC, not elapsed duration)."""

        if not hasattr(timestamp, "strftime"):
            return str(timestamp)
        try:
            # Aware UTC → local; naive values are treated as local already.
            local = timestamp.astimezone() if timestamp.tzinfo is not None else timestamp
            return local.strftime("%H:%M:%S")
        except (OSError, TypeError, ValueError):
            return timestamp.strftime("%H:%M:%S")

    def _append_event(self, event: Any) -> None:
        timestamp = getattr(event, "timestamp", datetime.now().astimezone())
        time_text = self._format_local_time(timestamp)
        severity = _value(
            getattr(event, "severity", getattr(event, "level", "Info"))
        ).replace("_", " ").title()
        stage = _value(getattr(event, "stage", "System"))
        message = str(getattr(event, "message", event))
        details = getattr(event, "details", {}) or {}
        cycle_id = str(getattr(event, "cycle_id", "") or "")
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
            if cycle_id:
                item.setData(cycle_id, Qt.ItemDataRole.UserRole)
        if details:
            details_text = "\n".join(
                f"{str(key).replace('_', ' ').title()}: {value}"
                for key, value in details.items()
            )
            if cycle_id:
                details_text = f"Cycle: {cycle_id}\n{details_text}"
            for item in items:
                item.setToolTip(details_text)
        elif cycle_id:
            for item in items:
                item.setToolTip(f"Cycle: {cycle_id}")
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
        self._update_delete_cycle_enabled()

    def _reset_view(self) -> None:
        self._progress_target = 0.0
        self._progress_display = 0.0
        self._progress_anim_timer.stop()
        self.progress_bar.setValue(0)
        self._clear_log()
        self._load_existing_events()
        self.refresh()
