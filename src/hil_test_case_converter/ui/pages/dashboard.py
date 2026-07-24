"""Dashboard page for the HIL Test Case Converter demo application."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTableView,
    QVBoxLayout,
    QWidget,
)


def _set_role(widget: QWidget, role: str) -> QWidget:
    widget.setProperty("role", role)
    return widget


def _enum_text(value: Any) -> str:
    if value is None:
        return ""
    return str(getattr(value, "value", value)).replace("_", " ").title()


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
            return
        except TypeError:
            try:
                signal.emit(message)
                return
            except TypeError:
                pass


class _MetricTile(QFrame):
    def __init__(self, caption: str, value: str, detail: str, status: str = "info") -> None:
        super().__init__()
        self.setProperty("role", "metric")
        self.setProperty("status", status)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.setMinimumHeight(102)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 13, 15, 13)
        layout.setSpacing(5)

        top = QHBoxLayout()
        self.caption_label = QLabel(caption.upper())
        self.caption_label.setProperty("role", "eyebrow")
        self.dot = QLabel("●")
        self.dot.setProperty("status", status)
        top.addWidget(self.caption_label)
        top.addStretch(1)
        top.addWidget(self.dot)
        layout.addLayout(top)

        self.value_label = QLabel(value)
        self.value_label.setProperty("role", "metricValue")
        layout.addWidget(self.value_label)

        self.detail_label = QLabel(detail)
        self.detail_label.setProperty("role", "muted")
        self.detail_label.setWordWrap(True)
        layout.addWidget(self.detail_label)

    def set_value(self, value: Any, detail: str | None = None) -> None:
        self.value_label.setText(str(value))
        if detail is not None:
            self.detail_label.setText(detail)


class _HealthRow(QWidget):
    def __init__(self, title: str, detail: str, status_text: str, status: str) -> None:
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 8, 0, 8)
        layout.setSpacing(12)

        self.dot = QLabel("●")
        self.dot.setProperty("status", status)
        layout.addWidget(self.dot)

        text = QVBoxLayout()
        text.setSpacing(2)
        name = QLabel(title)
        name.setProperty("role", "bodyStrong")
        self.detail_label = QLabel(detail)
        self.detail_label.setProperty("role", "muted")
        self.detail_label.setWordWrap(True)
        text.addWidget(name)
        text.addWidget(self.detail_label)
        layout.addLayout(text, 1)

        self.badge = QLabel(status_text)
        self.badge.setProperty("role", "statusBadge")
        self.badge.setProperty("status", status)
        layout.addWidget(self.badge)

    def set_status(self, text: str, status: str, detail: str | None = None) -> None:
        self.badge.setText(text)
        self.badge.setProperty("status", status)
        self.dot.setProperty("status", status)
        if detail is not None:
            self.detail_label.setText(detail)
        for widget in (self.badge, self.dot):
            widget.style().unpolish(widget)
            widget.style().polish(widget)


class DashboardPage(QWidget):
    """Workspace overview and workflow launchpad."""

    NAVIGATION_TARGETS = {
        "Import workbook": "input",
        "Configure run": "configuration",
        "Review mappings": "review",
    }

    def __init__(self, state: Any) -> None:
        super().__init__()
        self.state = state
        self.setObjectName("dashboardPage")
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

        layout.addLayout(self._build_heading())
        layout.addWidget(self._build_get_started_hero())

        self.metrics: dict[str, _MetricTile] = {}
        metric_grid = QGridLayout()
        metric_grid.setHorizontalSpacing(10)
        metric_grid.setVerticalSpacing(10)
        specs = (
            ("rows", "Selected rows", "126", "From the sample input", "info"),
            ("steps", "Proposed steps", "16", "Prepared for review", "success"),
            ("documents", "References", "4", "Supporting documents", "success"),
            ("issues", "Needs attention", "3", "1 critical · 2 to review", "warning"),
        )
        for index, (key, caption, value, detail, status) in enumerate(specs):
            tile = _MetricTile(caption, value, detail, status)
            self.metrics[key] = tile
            metric_grid.addWidget(tile, 0, index)
        for column in range(4):
            metric_grid.setColumnStretch(column, 1)
        layout.addLayout(metric_grid)

        layout.addWidget(self._build_recent_runs())
        layout.addStretch(1)

        _connect_state(self.state, self._refresh_from_state)
        self._refresh_from_state()

    def _build_heading(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(12)
        title = QLabel("Workspace overview")
        title.setProperty("role", "pageTitle")
        title.setToolTip(
            "Convert selected BMS procedures to company-standard TC2 with local Qwen."
        )
        title.setAccessibleDescription(title.toolTip())
        row.addWidget(title)
        row.addStretch(1)
        return row

    def _build_get_started_hero(self) -> QFrame:
        card = QFrame()
        card.setProperty("role", "hero")
        layout = QHBoxLayout(card)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(22)

        from hil_test_case_converter.ui.components import pulsemo_logo_pixmap

        mark = QLabel()
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark.setProperty("role", "monogram")
        mark.setFixedSize(56, 56)
        mark.setPixmap(pulsemo_logo_pixmap(56))
        layout.addWidget(mark)

        copy = QVBoxLayout()
        copy.setSpacing(5)
        eyebrow = QLabel("START HERE")
        eyebrow.setProperty("role", "eyebrow")
        bms_mode = getattr(self.state, "workspace_mode", "") == "bms"
        name = QLabel(
            "Open the BMS workbook"
            if bms_mode
            else "Review the prepared sample"
        )
        name.setProperty("role", "sectionTitle")
        name.setToolTip(
            "Select BMS cases, run live Qwen Convert, review company-standard TC2, then export."
            if bms_mode
            else "A BMS example is ready. Choose the rows to include, then follow the workflow."
        )
        name.setAccessibleDescription(name.toolTip())
        self.workspace_detail = QLabel(
            "Customer_BMS_Validation.xlsx  •  Test Cases  •  126 sample rows"
        )
        self.workspace_detail.setProperty("role", "muted")
        self.workspace_detail.hide()
        copy.addWidget(eyebrow)
        copy.addWidget(name)
        layout.addLayout(copy, 1)

        action_box = QVBoxLayout()
        action_box.setSpacing(8)
        action_box.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        self.stage_badge = QLabel("READY" if bms_mode else "READY TO EXPLORE")
        self.stage_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.stage_badge.setProperty("role", "statusBadge")
        self.stage_badge.setProperty("status", "success")
        self.stage_detail = QLabel(
            "BMS workspace ready for conversion"
            if bms_mode
            else "Sample workspace is ready"
        )
        self.stage_detail.setProperty("role", "muted")
        self.stage_detail.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.stage_detail.hide()
        start_button = QPushButton(
            "Open BMS workbook  →" if bms_mode else "Open sample workbook  →"
        )
        start_button.setProperty("role", "primary")
        start_button.setAccessibleName("Import workbook")
        start_button.setCursor(Qt.CursorShape.PointingHandCursor)
        start_button.clicked.connect(lambda: self._request_navigation("Import workbook"))
        action_box.addWidget(self.stage_badge)
        action_box.addWidget(self.stage_detail)
        action_box.addSpacing(2)
        action_box.addWidget(start_button)
        layout.addLayout(action_box)
        return card

    def _build_recent_runs(self) -> QFrame:
        card = QFrame()
        card.setProperty("role", "card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        heading = QHBoxLayout()
        title = QLabel(
            "Recent conversion activity"
            if getattr(self.state, "workspace_mode", "") == "bms"
            else "Recent demo activity"
        )
        title.setProperty("role", "sectionTitle")
        heading.addWidget(title)
        heading.addStretch(1)
        layout.addLayout(heading)

        self.recent_model = QStandardItemModel(0, 5, self)
        self.recent_model.setHorizontalHeaderLabels(
            ["Report", "Rows", "Started", "Result", "Duration"]
        )

        table = QTableView()
        table.setProperty("role", "dataTable")
        table.setModel(self.recent_model)
        table.setAlternatingRowColors(True)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.verticalHeader().hide()
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        table.setMinimumHeight(170)
        table.setAccessibleName(
            "Recent conversion runs"
            if getattr(self.state, "workspace_mode", "") == "bms"
            else "Recent simulated conversion runs"
        )
        layout.addWidget(table, 1)
        self._refresh_runs()
        return card

    def _refresh_runs(self) -> None:
        if not hasattr(self, "recent_model"):
            return
        self.recent_model.removeRows(0, self.recent_model.rowCount())
        for record in list(getattr(self.state, "runs", []))[:4]:
            started = getattr(record, "started_at", None)
            if hasattr(started, "strftime"):
                try:
                    local = (
                        started.astimezone()
                        if getattr(started, "tzinfo", None) is not None
                        else started
                    )
                    started_text = local.strftime("%b %d · %H:%M")
                except (OSError, TypeError, ValueError):
                    started_text = started.strftime("%b %d · %H:%M")
            else:
                started_text = "Demo session"
            status = _enum_text(getattr(record, "status", "Ready"))
            duration = int(getattr(record, "duration_seconds", 0))
            row = (
                str(getattr(record, "output_name", "Demo conversion")).removesuffix(".xlsx"),
                str(getattr(record, "row_count", 0)),
                started_text,
                status,
                f"{duration // 60:02d}:{duration % 60:02d}",
            )
            items = [QStandardItem(value) for value in row]
            items[3].setData(
                {
                    "Complete": "success",
                    "Cancelled": "muted",
                    "Failed": "danger",
                }.get(status, "warning"),
                Qt.ItemDataRole.UserRole,
            )
            for item in items:
                item.setEditable(False)
            self.recent_model.appendRow(items)

    def _build_health_card(self) -> QFrame:
        card = QFrame()
        card.setProperty("role", "card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(4)

        bms_mode = getattr(self.state, "workspace_mode", "") == "bms"
        heading = QHBoxLayout()
        title = QLabel("Local services" if bms_mode else "Demo services")
        title.setProperty("role", "sectionTitle")
        simulated = QLabel("LIVE" if bms_mode else "SIMULATED")
        simulated.setProperty("role", "statusBadge")
        simulated.setProperty("status", "success" if bms_mode else "info")
        heading.addWidget(title)
        heading.addStretch(1)
        heading.addWidget(simulated)
        layout.addLayout(heading)

        subtitle = QLabel(
            "Desktop app plus local Ollama / Qwen used for live BMS → TC2 conversion."
            if bms_mode
            else "These statuses demonstrate the planned product. No live AI service is contacted."
        )
        subtitle.setProperty("role", "muted")
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)
        layout.addSpacing(6)

        layout.addWidget(
            _HealthRow(
                "Desktop app",
                "Conversion Studio workspace" if bms_mode else "Local demonstration workspace",
                "Ready",
                "success",
            )
        )
        self.connection_health = _HealthRow(
            "AI connection",
            "Local Ollama loopback endpoint" if bms_mode else "Ollama endpoint shown for design review",
            "Local" if bms_mode else "Demo",
            "success" if bms_mode else "info",
        )
        layout.addWidget(self.connection_health)
        self.model_health = _HealthRow(
            "Mapping assistant",
            "Approved local Qwen model" if bms_mode else "Qwen model identity is illustrative",
            "Local" if bms_mode else "Demo",
            "success" if bms_mode else "info",
        )
        layout.addWidget(self.model_health)
        self.document_health = _HealthRow(
            "Reference documents",
            "4 example files · one needs attention",
            "1 notice",
            "warning",
        )
        layout.addWidget(self.document_health)
        return card

    def _build_quick_actions(self) -> QFrame:
        card = QFrame()
        card.setProperty("role", "card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        title = QLabel("Common next actions")
        title.setProperty("role", "sectionTitle")
        layout.addWidget(title)

        bms_mode = getattr(self.state, "workspace_mode", "") == "bms"
        actions = (
            (
                "Import workbook",
                "Select BMS cases from the loaded workbook"
                if bms_mode
                else "Review the prepared sample input",
            ),
            ("Configure run", "Choose cases and output details"),
            ("Review mappings", "Check suggestions and resolve issues"),
        )
        for label, detail in actions:
            visible_label = {
                "Import workbook": "Open BMS input" if bms_mode else "Open sample input",
                "Configure run": "Set up conversion",
                "Review mappings": "Review proposed steps",
            }[label]
            button = QPushButton(f"{detail}\n{visible_label}  →")
            button.setProperty("role", "actionTile")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setAccessibleName(label)
            button.clicked.connect(lambda _=False, text=label: self._request_navigation(text))
            layout.addWidget(button)
        return card

    def _request_navigation(self, label: str) -> None:
        target = self.NAVIGATION_TARGETS[label]
        for signal_name in ("navigation_requested", "navigate_requested"):
            signal = getattr(self.state, signal_name, None)
            if signal is not None and hasattr(signal, "emit"):
                try:
                    signal.emit(target)
                    return
                except TypeError:
                    pass
        bms_mode = getattr(self.state, "workspace_mode", "") == "bms"
        _toast(
            self.state,
            f"{label} is ready." if bms_mode else f"{label} is ready in Demo Mode.",
            "info",
        )

    @staticmethod
    def _length(value: Any, fallback: int) -> int:
        try:
            return len(value)
        except (TypeError, AttributeError):
            return fallback

    def _refresh_from_state(self, *_: Any) -> None:
        rows = self._length(getattr(self.state, "source_rows", None), 126)
        documents = self._length(getattr(self.state, "documents", None), 4)

        issues = [
            issue
            for issue in getattr(self.state, "issues", [])
            if not bool(getattr(issue, "resolved", False))
        ]
        issue_total = len(issues)
        critical = sum(
            1
            for issue in issues
            if "critical" in _enum_text(getattr(issue, "severity", "")).lower()
        )
        review = sum(
            1 for issue in issues if "review" in _enum_text(getattr(issue, "severity", "")).lower()
        )
        warnings = sum(
            1 for issue in issues if "warning" in _enum_text(getattr(issue, "severity", "")).lower()
        )

        bms_mode = getattr(self.state, "workspace_mode", "") == "bms"
        selected = int(getattr(self.state, "selected_row_count", rows))
        self.metrics["rows"].set_value(
            selected,
            "Selected for Convert" if bms_mode else "From the sample input",
        )
        step_count = int(getattr(self.state, "step_count", 0 if bms_mode else 16))
        self.metrics["steps"].set_value(
            step_count,
            (
                "After live Convert"
                if bms_mode and not getattr(self.state, "conversion_completed", False)
                else "Ready for review"
                if bms_mode
                else "Prepared for review"
            ),
        )
        self.metrics["documents"].set_value(
            documents,
            "Reference documents" if bms_mode else "Example reference files",
        )
        detail = f"{critical} critical · {review} to review · {warnings} notices"
        self.metrics["issues"].set_value(issue_total, detail)

        source_rows = list(getattr(self.state, "source_rows", []))
        row_numbers = [int(getattr(row, "row_number", 0)) for row in source_rows]
        first_row = min(row_numbers, default=8)
        last_row = max(row_numbers, default=133)
        case_total = len(source_rows)
        self.workspace_detail.setText(
            f"{getattr(self.state, 'workbook_name', 'Customer_BMS_Validation.xlsx')}"
            f"  •  {getattr(self.state, 'worksheet_name', 'Test Cases')}"
            + (
                f"  •  {case_total} cases"
                if bms_mode
                else f"  •  Sample rows {first_row}–{last_row}"
            )
        )
        self._refresh_runs()

        stage = _enum_text(getattr(self.state, "workflow_stage", None))
        if stage:
            self.stage_badge.setText(stage.upper())
            stage_key = stage.lower()
            self.stage_badge.setProperty(
                "status",
                "danger"
                if stage_key == "failed"
                else "warning"
                if stage_key == "cancelled"
                else "info"
                if stage_key not in {"ready", "complete"}
                else "success",
            )
            self.stage_badge.style().unpolish(self.stage_badge)
            self.stage_badge.style().polish(self.stage_badge)
            self.stage_detail.setText(
                str(getattr(self.state, "current_action", "") or "Sample workspace is ready")
            )
