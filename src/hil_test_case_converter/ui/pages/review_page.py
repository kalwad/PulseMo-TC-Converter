from __future__ import annotations

from typing import Any

from PySide6.QtCore import QModelIndex, Qt, QTimer
from PySide6.QtGui import QColor, QResizeEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QProgressBar,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..components import (
    Card,
    ExcelTableView,
    PageHeader,
    StatusBadge,
    make_button,
    make_label,
    themed_icon,
)
from ..table_models import (
    ProposedStepTableModel,
    SearchProxyModel,
    SideBySideDiffTableModel,
    SourceRowTableModel,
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


class ReviewPage(QWidget):
    """Source-to-standardized comparison and simulated quality-control workspace."""

    def __init__(self, state: Any, service: Any, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.state = state
        self.service = service
        self._selected_step_row = 0
        self._pending_edit: tuple[int, str, Any] | None = None
        self._edit_timer = QTimer(self)
        self._edit_timer.setSingleShot(True)
        self._edit_timer.setInterval(280)
        self._edit_timer.timeout.connect(self._commit_pending_edit)

        self.setProperty("role", "page")
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 22, 28, 22)
        root.setSpacing(14)

        self.header = PageHeader(
            "Review standardized output",
            "Confirm each converted step uses company TC2 functions and variable names.",
        )
        self.eligibility_badge = StatusBadge("Export locked", "danger")
        self.header.add_action(self.eligibility_badge)
        root.addWidget(self.header)

        self.guidance = Card(
            role="accentPanel",
            horizontal=True,
            margins=(14, 9, 14, 9),
            spacing=10,
        )
        self.guidance.layout_.addWidget(
            make_label(
                "COMPANY STANDARD",
                "eyebrow",
            )
        )
        self.guidance.layout_.addWidget(
            make_label(
                "Green means the step matches approved TC2 naming. "
                "Red means a function or signal still needs a fix.",
                "body",
                word_wrap=True,
            ),
            1,
        )
        demo_note = StatusBadge("Format check", "neutral")
        demo_note.setToolTip(
            "TC2.xlsx is the company format example. Review checks approved names — "
            "it does not claim exact answers for each BMS case."
        )
        self.guidance.layout_.addWidget(demo_note)
        root.addWidget(self.guidance)

        toolbar = Card(role="softCard", horizontal=True, margins=(12, 9, 12, 9), spacing=9)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Find a step, function, or variable…")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(250)
        self.search.setAccessibleName("Search standardized TC2 steps")
        toolbar.layout_.addWidget(self.search, 1)

        self.status_filter = QComboBox()
        self.status_filter.addItems(["All steps", "Valid", "Warning", "Review required", "Critical"])
        self.status_filter.setMinimumWidth(145)
        self.status_filter.setAccessibleName("Filter proposed steps by review status")
        toolbar.layout_.addWidget(self.status_filter)

        self.valid_badge = StatusBadge("0 standard", "success")
        self.warning_badge = StatusBadge("0 need review", "warning")
        self.critical_badge = StatusBadge("0 blocking", "danger")
        toolbar.layout_.addWidget(self.critical_badge)

        self.approve_button = make_button(
            "Approve step",
            "secondary",
            icon=themed_icon("fa6s.check", "#22C55E"),
            tooltip="Confirm that the selected proposed step is acceptable",
        )
        self.approve_button.hide()
        toolbar.layout_.addWidget(self.approve_button)
        self.move_up_button = make_button(
            "",
            "secondary",
            icon=themed_icon("fa6s.arrow-up"),
            tooltip="Move the selected step up",
        )
        self.move_up_button.setAccessibleName("Move selected step up")
        self.move_down_button = make_button(
            "",
            "secondary",
            icon=themed_icon("fa6s.arrow-down"),
            tooltip="Move the selected step down",
        )
        self.move_down_button.setAccessibleName("Move selected step down")
        toolbar.layout_.addWidget(self.move_up_button)
        toolbar.layout_.addWidget(self.move_down_button)
        root.addWidget(toolbar)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        root.addWidget(splitter, 1)

        source_card = Card(margins=(0, 0, 0, 0), spacing=0)
        source_card.setMinimumWidth(205)
        source_header = QWidget()
        source_header_layout = QHBoxLayout(source_header)
        source_header_layout.setContentsMargins(15, 13, 15, 11)
        source_header_layout.setSpacing(8)
        self.source_title = make_label("1  Source case", "sectionTitle")
        source_header_layout.addWidget(self.source_title)
        self.source_location = make_label("BMS Functional · Row 8", "caption")
        self.source_location.hide()
        source_header_layout.addStretch(1)
        source_header_layout.addWidget(self.source_location)
        source_card.layout_.addWidget(source_header)

        self.source_model = SourceRowTableModel(getattr(self.state, "source_rows", []))
        self.source_table = ExcelTableView()
        self.source_table.set_model(self.source_model)
        self.source_table.view.horizontalHeader().setStretchLastSection(False)
        self.source_table.view.setColumnHidden(1, True)
        self.source_table.view.setColumnHidden(2, True)
        self.source_table.view.setColumnHidden(4, True)
        self.source_table.view.setColumnHidden(5, True)
        self.source_table.view.setColumnHidden(6, True)
        self.source_table.view.setColumnHidden(7, True)
        self.source_table.view.setColumnWidth(0, 52)
        self.source_table.view.setColumnWidth(3, 150)
        self.source_table.view.horizontalHeader().setStretchLastSection(True)
        self.source_table.view.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        self.source_table.view.setAccessibleName(
            "Sample source rows; select a proposed step to follow its source"
        )
        source_card.layout_.addWidget(self.source_table, 1)
        self.source_table.hide()

        self.source_detail = make_label("", "muted", word_wrap=True)
        self.source_detail.setContentsMargins(15, 10, 15, 13)
        self.source_detail.setMinimumHeight(64)
        self.source_detail.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
        )
        source_card.layout_.addWidget(self.source_detail, 1)
        splitter.addWidget(source_card)

        proposal_card = Card(margins=(0, 0, 0, 0), spacing=0)
        proposal_header = QWidget()
        proposal_header_layout = QHBoxLayout(proposal_header)
        proposal_header_layout.setContentsMargins(15, 12, 15, 10)
        proposal_header_layout.addWidget(
            make_label("2  Standardized TC2 steps", "sectionTitle")
        )
        proposal_header_layout.addStretch()
        self.diff_legend = StatusBadge("Green = standard · Red = needs review", "info")
        self.diff_legend.setToolTip(
            "Status is based on approved TC2 functions and company variable names."
        )
        proposal_header_layout.addWidget(self.diff_legend)
        proposal_card.layout_.addWidget(proposal_header)

        self.diff_model = SideBySideDiffTableModel(
            getattr(self.state, "proposed_steps", []),
            getattr(self.state, "gold_steps", []),
        )
        self.diff_table = ExcelTableView()
        self.diff_table.set_model(self.diff_model)
        self.diff_table.view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.diff_table.view.setSortingEnabled(False)
        self.diff_table.set_column_widths([70, 140, 220, 220, 110])
        self.diff_table.view.horizontalHeader().setStretchLastSection(True)
        self.diff_table.view.setAccessibleName(
            "Company-standard TC2 steps produced by live Qwen conversion"
        )
        proposal_card.layout_.addWidget(self.diff_table, 1)

        # Keep the editable model for approve/move actions, but hide the old editor table.
        self.step_model = ProposedStepTableModel(getattr(self.state, "proposed_steps", []))
        self.proxy = SearchProxyModel(self)
        self.proxy.setSourceModel(self.step_model)
        self.steps_table = ExcelTableView(editable=True)
        self.steps_table.set_model(self.proxy)
        self.steps_table.hide()
        proposal_card.layout_.addWidget(self.steps_table)
        splitter.addWidget(proposal_card)

        inspector = Card(margins=(0, 0, 0, 0), spacing=0)
        inspector.setMinimumWidth(270)
        inspector_header = QWidget()
        inspector_header_layout = QHBoxLayout(inspector_header)
        inspector_header_layout.setContentsMargins(15, 12, 15, 10)
        inspector_header_layout.addWidget(make_label("3  Check & resolve", "sectionTitle"))
        inspector_header_layout.addStretch()
        self.selected_status = StatusBadge("Valid", "success")
        inspector_header_layout.addWidget(self.selected_status)
        inspector.layout_.addWidget(inspector_header)

        self.inspector_tabs = QTabWidget()
        self.inspector_tabs.setAccessibleName(
            "Findings, mapping evidence, and alternative candidates"
        )
        self.issues_list = QListWidget()
        self.issues_list.setWordWrap(True)
        self.issues_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.issues_list.setAccessibleName("Findings for the selected proposed step")
        self.inspector_tabs.addTab(self.issues_list, "Issues")

        evidence_widget = QWidget()
        evidence_layout = QVBoxLayout(evidence_widget)
        evidence_layout.setContentsMargins(12, 12, 12, 12)
        evidence_layout.setSpacing(10)
        self.evidence_title = make_label("No evidence selected", "sectionTitle")
        self.evidence_text = make_label("", "muted", word_wrap=True)
        self.evidence_source = make_label("", "caption", word_wrap=True)
        evidence_layout.addWidget(self.evidence_title)
        evidence_layout.addWidget(self.evidence_text)
        evidence_layout.addWidget(self.evidence_source)
        evidence_layout.addStretch()
        self.inspector_tabs.addTab(evidence_widget, "Evidence")

        candidates_widget = QWidget()
        candidates_layout = QVBoxLayout(candidates_widget)
        candidates_layout.setContentsMargins(12, 12, 12, 12)
        candidates_layout.setSpacing(10)
        self.candidates_list = QListWidget()
        self.candidates_list.setToolTip(
            "Sample alternatives showing how a future converter could explain its choice."
        )
        candidates_layout.addWidget(self.candidates_list, 1)
        self.inspector_tabs.addTab(candidates_widget, "Candidates")

        gold_widget = QWidget()
        gold_layout = QVBoxLayout(gold_widget)
        gold_layout.setContentsMargins(12, 12, 12, 12)
        gold_layout.setSpacing(8)
        self.gold_summary = make_label(
            "TC2.xlsx format example only — not expected answers for this case",
            "sectionTitle",
        )
        self.gold_diff_list = QListWidget()
        self.gold_diff_list.setWordWrap(True)
        self.gold_diff_list.setAccessibleName("Company TC2 format example")
        gold_layout.addWidget(self.gold_summary)
        gold_layout.addWidget(self.gold_diff_list, 1)
        self.inspector_tabs.addTab(gold_widget, "Format example")

        inspector.layout_.addWidget(self.inspector_tabs, 1)

        issue_actions = QVBoxLayout()
        issue_actions.setContentsMargins(15, 8, 15, 0)
        self.apply_suggestion_button = make_button(
            "Apply recommended fix",
            "primary",
            icon=themed_icon("fa6s.wand-magic-sparkles", "#FFFFFF"),
            tooltip="Apply the rule-based correction shown for this finding",
        )
        self.dismiss_issue_button = make_button(
            "Mark as reviewed",
            "secondary",
            tooltip="Confirm that you reviewed this finding without changing its values",
        )
        issue_actions.addWidget(self.apply_suggestion_button)
        issue_actions.addWidget(self.dismiss_issue_button)
        inspector.layout_.addLayout(issue_actions)

        score_panel = QWidget()
        score_layout = QVBoxLayout(score_panel)
        score_layout.setContentsMargins(15, 10, 15, 14)
        score_layout.setSpacing(6)
        score_top = QHBoxLayout()
        self.confidence_label = make_label("Company-standard check", "muted")
        self.confidence_label.setToolTip(
            "Counts how many converted steps use approved TC2 functions and variable names."
        )
        score_top.addWidget(self.confidence_label)
        score_top.addStretch()
        self.score_label = make_label("—", "body")
        score_top.addWidget(self.score_label)
        score_layout.addLayout(score_top)
        self.score_bar = QProgressBar()
        self.score_bar.setRange(0, 100)
        self.score_bar.setTextVisible(False)
        self.score_bar.setValue(0)
        self.score_bar.setToolTip(
            "Share of converted steps that use approved TC2 functions and naming."
        )
        score_layout.addWidget(self.score_bar)
        self.score_breakdown = make_label(
            "Run Convert to build TC2 steps with live Qwen.",
            "caption",
            word_wrap=True,
        )
        self.score_breakdown.setToolTip(
            "Company-standard compliance: approved functions, required parameters, and signal names."
        )
        score_layout.addWidget(self.score_breakdown)
        inspector.layout_.addWidget(score_panel)
        splitter.addWidget(inspector)
        splitter.setSizes([215, 710, 285])
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 0)

        self.search.textChanged.connect(self._filter_diff)
        self.status_filter.currentTextChanged.connect(self._status_changed)
        self.step_model.step_edited.connect(self._queue_edit)
        self.approve_button.clicked.connect(self._approve_selected)
        self.move_up_button.clicked.connect(lambda: self._move_selected(-1))
        self.move_down_button.clicked.connect(lambda: self._move_selected(1))
        self.apply_suggestion_button.clicked.connect(
            lambda: self._resolve_selected_issue(apply_suggestion=True)
        )
        self.dismiss_issue_button.clicked.connect(
            lambda: self._resolve_selected_issue(apply_suggestion=False)
        )
        self.issues_list.currentItemChanged.connect(
            lambda _current, _previous: self._update_issue_actions()
        )
        self._connect_selection()
        self._connect_state()
        self.refresh()
        self._update_responsive_state()

    def _update_responsive_state(self, height: int | None = None) -> None:
        """Keep the quality workspace useful in a 1280×720 application window."""

        compact_height = (self.height() if height is None else height) < 570
        self.guidance.hide()
        self.source_detail.setMinimumHeight(48 if compact_height else 64)
        # Show compliance breakdown for BMS and demo review workspaces.
        mode = getattr(self.state, "workspace_mode", "")
        if mode in {"bms", "demo", "gold"}:
            self.score_breakdown.show()
        else:
            self.score_breakdown.hide()

    def resizeEvent(self, event: QResizeEvent) -> None:
        self._update_responsive_state(event.size().height())
        super().resizeEvent(event)

    def _connect_selection(self) -> None:
        selection = self.diff_table.view.selectionModel()
        if selection is not None:
            selection.currentRowChanged.connect(self._diff_selection_changed)

    def _diff_selection_changed(self, current: QModelIndex, _previous: QModelIndex) -> None:
        row = current.row() if current.isValid() else -1
        if row < 0:
            return
        self._selected_step_row = row
        self._update_inspector(row)
        self._select_corresponding_source(row)

    def _filter_diff(self, text: str) -> None:
        needle = text.strip().casefold()
        view = self.diff_table.view
        for row in range(self.diff_model.rowCount()):
            row_data = self.diff_model.row_at(row) or {}
            blob = " ".join(
                str(row_data.get(key, ""))
                for key in ("label", "expected", "generated", "matched")
            ).casefold()
            hide = bool(needle) and needle not in blob
            status = self.status_filter.currentText()
            if not hide and not status.startswith("All"):
                matched = bool(row_data.get("matched"))
                if status == "Valid" and not matched:
                    hide = True
                elif status in {"Warning", "Review required", "Critical"} and matched:
                    hide = True
            view.setRowHidden(row, hide)

    def _connect_state(self) -> None:
        for name in ("steps_changed", "issues_changed", "accuracy_changed"):
            signal = getattr(self.state, name, None)
            if signal is not None:
                signal.connect(self.refresh)
        reset = getattr(self.state, "reset_completed", None)
        if reset is not None:
            reset.connect(self._reset_demo_view)
        signal = getattr(self.state, "export_eligibility_changed", None)
        if signal is not None:
            signal.connect(lambda _eligible: self._update_counts())

    def _reset_demo_view(self) -> None:
        """Discard transient edits and restore the initial review presentation."""

        self._edit_timer.stop()
        self._pending_edit = None
        self._selected_step_row = 0
        self.search.clear()
        self.status_filter.setCurrentIndex(0)
        self.refresh()

    def _status_changed(self, _text: str) -> None:
        self._filter_diff(self.search.text())

    def _queue_edit(self, row: int, field: str, value: Any) -> None:
        self._pending_edit = (row, field, value)
        self._edit_timer.start()

    def _commit_pending_edit(self) -> None:
        if self._pending_edit is None:
            return
        row, field, value = self._pending_edit
        self._pending_edit = None
        step = self.step_model.step_at(row)
        if step is None:
            return
        step_number = int(_read(step, "step_number", "number", default=row + 1))
        if not self.service.edit_step(step_number, field, value):
            return
        self.refresh()
        self._emit_toast("Sample checks updated after your edit.", "success")

    def _approve_selected(self) -> None:
        row = self._current_source_row()
        if row < 0:
            self._emit_toast("Select a proposed step to approve.", "warning")
            return
        step = self.step_model.step_at(row)
        if step is None:
            return
        step_number = int(_read(step, "step_number", "number", default=row + 1))
        self.service.approve_step(step_number)
        self.refresh()
        self._emit_toast("Step marked as reviewed; sample checks updated.", "success")

    def _move_selected(self, offset: int) -> None:
        row = self._current_source_row()
        step = self.step_model.step_at(row)
        if step is None:
            return
        step_number = int(_read(step, "step_number", "number", default=row + 1))
        new_position = max(1, min(self.step_model.rowCount(), row + 1 + offset))
        if new_position == row + 1:
            return
        if self.service.move_step(step_number, new_position):
            self._selected_step_row = new_position - 1
            self.refresh()
            proxy_index = self.proxy.mapFromSource(
                self.step_model.index(self._selected_step_row, 0)
            )
            if proxy_index.isValid():
                self.steps_table.view.setCurrentIndex(proxy_index)
            self._emit_toast(
                f"Step moved to position {new_position}; references were preserved.",
                "success",
            )

    def _selected_issue_id(self) -> str:
        item = self.issues_list.currentItem()
        return str(item.data(Qt.ItemDataRole.UserRole) or "") if item is not None else ""

    def _resolve_selected_issue(self, *, apply_suggestion: bool) -> None:
        issue_id = self._selected_issue_id()
        if not issue_id:
            self._emit_toast("Select an unresolved finding first.", "warning")
            return
        if self.service.resolve_issue(issue_id, apply_suggestion=apply_suggestion):
            self.refresh()
            self._emit_toast(
                "Recommended demo fix applied."
                if apply_suggestion
                else "Finding accepted as reviewed.",
                "success",
            )

    def _update_issue_actions(self) -> None:
        issue_id = self._selected_issue_id()
        issue = next(
            (
                item
                for item in getattr(self.state, "issues", [])
                if str(_read(item, "issue_id", default="")) == issue_id
            ),
            None,
        )
        has_issue = issue is not None
        has_suggestion = bool(_read(issue, "suggested_value", "suggestion", default=""))
        severity = _enum_text(_read(issue, "severity", default=""))
        is_critical = "critical" in severity.lower()
        self.dismiss_issue_button.setEnabled(has_issue and not is_critical)
        self.dismiss_issue_button.setToolTip(
            "Critical findings require a correction and cannot be accepted unchanged."
            if is_critical
            else "Confirm that you reviewed this finding without changing its values"
        )
        self.apply_suggestion_button.setEnabled(has_issue and has_suggestion)

    def _selection_changed(self, current: QModelIndex, _previous: QModelIndex) -> None:
        if not current.isValid():
            return
        self._selected_step_row = self._map_to_base_row(current)
        self._update_inspector(self._selected_step_row)
        self._select_corresponding_source(self._selected_step_row)

    def _map_to_base_row(self, index: QModelIndex) -> int:
        model = index.model()
        current = index
        visited = 0
        while hasattr(model, "mapToSource") and visited < 4:
            try:
                current = model.mapToSource(current)
                model = model.sourceModel()
                visited += 1
            except Exception:
                break
        return current.row()

    def _current_source_row(self) -> int:
        index = self.diff_table.view.currentIndex()
        if index.isValid():
            return index.row()
        return self._selected_step_row

    def _select_corresponding_source(self, step_row: int) -> None:
        step = self.step_model.step_at(step_row)
        if step is None:
            return
        refs = _read(
            step,
            "source_refs",
            "source_references",
            "provenance",
            "source_reference",
            default=[],
        )
        source_row = _read(step, "source_row", default=None)
        if not refs and source_row is not None:
            refs = [str(source_row)]
        if isinstance(refs, str):
            refs = [refs]
        excel_row = None
        for ref in refs:
            digits = "".join(character for character in str(ref) if character.isdigit())
            if digits:
                excel_row = int(digits)
                break
        source_rows = getattr(self.state, "source_rows", [])
        model_row = step_row
        if excel_row is not None:
            for index, source in enumerate(source_rows):
                if int(_read(source, "excel_row", "row_number", default=-1)) == excel_row:
                    model_row = index
                    break
        if 0 <= model_row < self.source_model.rowCount():
            index = self.source_model.index(model_row, 0)
            self.source_table.view.selectRow(model_row)
            self.source_table.view.scrollTo(index, QAbstractItemView.ScrollHint.PositionAtCenter)
            source = source_rows[model_row]
            row_number = _read(source, "excel_row", "row_number", default=model_row + 8)
            sheet = _read(
                source,
                "sheet_name",
                "sheet",
                "worksheet",
                default="BMS Functional",
            )
            instruction = _read(source, "instruction", "raw_text", "action", default="")
            test_case_id = _read(
                source,
                "test_case_id",
                "test_case",
                default="Sample test case",
            )
            self.source_location.setText(
                f"{sheet} · Row {row_number} · {test_case_id}"
            )
            self.source_title.setToolTip(self.source_location.text())
            self.source_title.setAccessibleDescription(self.source_location.text())
            objective = " ".join(str(instruction or "").split())
            if len(objective) > 160:
                objective = objective[:159].rstrip() + "…"
            self.source_detail.setText(
                f"{test_case_id}\n{objective or 'No short objective available.'}"
            )
            self.source_detail.setToolTip(
                f"{test_case_id}\n"
                f"Sheet: {sheet} · Excel row {row_number}\n\n"
                f"Full procedure:\n{instruction or 'Not stated'}"
            )

    def _update_inspector(self, row: int) -> None:
        diff_row = self.diff_model.row_at(row) if hasattr(self, "diff_model") else None
        step = self.step_model.step_at(row)
        if step is None and diff_row is not None:
            step = diff_row.get("generated_step")
        if step is None:
            return
        matched = True if diff_row is None else bool(diff_row.get("matched"))
        self.selected_status.set_status(
            "success" if matched else "danger",
            "Standard" if matched else "Needs review",
        )
        self._update_accuracy_panel(step)

        self.issues_list.clear()
        issues = self._issues_for_step(step, row)
        for issue in issues:
            severity = _enum_text(_read(issue, "severity", default="Warning"))
            message = str(_read(issue, "message", "description", default=issue))
            suggestion = str(
                _read(
                    issue,
                    "suggested_value",
                    "suggestion",
                    "recovery_action",
                    default="",
                )
            )
            text = f"{severity}\n{message}"
            if suggestion:
                text += f"\nSuggested: {suggestion}"
            item = QListWidgetItem(text)
            item.setForeground(QColor("#EF4444" if "critical" in severity.lower() else "#F59E0B"))
            item.setData(
                Qt.ItemDataRole.UserRole,
                str(_read(issue, "issue_id", default="")),
            )
            self.issues_list.addItem(item)
        if self.issues_list.count() == 0:
            item = QListWidgetItem("✓ Standard\nThis step uses approved TC2 naming.")
            item.setForeground(QColor("#22C55E"))
            self.issues_list.addItem(item)

        self.evidence_title.setText("Company function")
        if diff_row is not None:
            params = f"{diff_row.get('function', '')}({diff_row.get('params', '')})"
        else:
            params = f"{step.function}({step.p1},{step.p2})"
        self.evidence_text.setText(params)
        self.evidence_source.setText("Live Qwen output · company TC2 format")

        self.candidates_list.clear()
        if diff_row is not None:
            self.candidates_list.addItem(f"Status · {diff_row.get('status', '')}")
            self.candidates_list.addItem(f"Cue · {diff_row.get('cue', '')}")
        else:
            candidates = _read(step, "candidates", "alternatives", default=[])
            if not candidates:
                function_name = str(
                    _read(step, "function", "function_name", default="xILRead")
                )
                candidates = [
                    f"{function_name} · proposed choice",
                    "xILReadCompare · sample alternative",
                ]
            for candidate in candidates:
                self.candidates_list.addItem(str(candidate))
        selected_issue_row = 0
        for index in range(self.issues_list.count()):
            if self.issues_list.item(index).data(Qt.ItemDataRole.UserRole):
                selected_issue_row = index
                break
        if self.issues_list.count():
            self.issues_list.setCurrentRow(selected_issue_row)
        self._update_issue_actions()
    def _issues_for_step(self, step: Any, row: int) -> list[Any]:
        step_number = _read(step, "step_number", "number", default=row + 1)
        found = []
        for issue in getattr(self.state, "issues", []):
            issue_step = _read(issue, "step_number", "step", "step_id", default=None)
            if issue_step in {step_number, str(step_number), row, row + 1}:
                if not bool(_read(issue, "resolved", default=False)):
                    found.append(issue)
        embedded = _read(step, "issues", default=[])
        return found or list(embedded or [])

    def _evidence_for_step(self, step: Any, row: int) -> list[Any]:
        step_number = _read(step, "step_number", "number", default=row + 1)
        evidence = []
        for item in getattr(self.state, "evidence_items", []):
            item_step = _read(item, "step_number", "step", "step_id", default=None)
            if item_step in {step_number, str(step_number), row, row + 1}:
                evidence.append(item)
        embedded = _read(step, "evidence", default=[])
        return evidence or list(embedded or [])

    def _update_counts(self) -> None:
        diff_rows = self.diff_model.rowCount() if hasattr(self, "diff_model") else 0
        matched = 0
        if hasattr(self, "diff_model"):
            for row in range(diff_rows):
                data = self.diff_model.row_at(row) or {}
                if data.get("matched"):
                    matched += 1
        mismatched = max(0, diff_rows - matched)
        self.valid_badge.setText(f"{matched} standard")
        self.warning_badge.setText(
            f"{mismatched} need review" if mismatched != 1 else "1 needs review"
        )
        self.warning_badge.set_status("danger" if mismatched else "success")
        critical = int(getattr(self.state, "critical_issue_count", 0))
        review = int(getattr(self.state, "review_issue_count", 0))
        setup_blockers = len(
            tuple(getattr(self.state, "export_configuration_blockers", ()))
        )
        blockers = critical + review + setup_blockers
        self.critical_badge.setText(f"{blockers} blocking" if blockers else "0 blocking")
        self.critical_badge.set_status("danger" if blockers else "success")
        eligible = bool(getattr(self.state, "export_eligible", False))
        completed = bool(getattr(self.state, "conversion_completed", True))
        summary = getattr(self.state, "compliance_summary", {}) or {}
        if not completed and getattr(self.state, "workspace_mode", "") == "bms":
            self.eligibility_badge.set_status("danger", "Run Convert first")
        elif eligible:
            cases = int(summary.get("case_count") or 0)
            issues = int(summary.get("issue_count") or 0)
            self.eligibility_badge.set_status(
                "success",
                f"Ready · {cases} cases · {issues} issues" if cases else "Export ready",
            )
        else:
            self.eligibility_badge.set_status("danger", "Fix naming issues")

    def refresh(self) -> None:
        self.source_model.set_rows(getattr(self.state, "source_rows", []))
        generated = getattr(self.state, "proposed_steps", [])
        gold = getattr(self.state, "gold_steps", [])
        self.step_model.set_steps(generated)
        if hasattr(self, "diff_model"):
            self.diff_model.set_steps(generated, gold)
        self._connect_selection()
        self._update_counts()
        self._refresh_gold_diff()
        self._update_accuracy_panel()
        self._filter_diff(self.search.text())
        if self.diff_model.rowCount() > 0:
            row = min(self._selected_step_row, self.diff_model.rowCount() - 1)
            self.diff_table.view.selectRow(row)
            self._update_inspector(row)
            self._select_corresponding_source(row)
        self.move_up_button.setEnabled(self._selected_step_row > 0)
        self.move_down_button.setEnabled(
            self._selected_step_row < max(0, self.diff_model.rowCount() - 1)
        )

    def _update_accuracy_panel(self, step: Any | None = None) -> None:
        if hasattr(self, "confidence_label"):
            self.confidence_label.setText("Company-standard check")
        summary = getattr(self.state, "compliance_summary", {}) or {}
        cases = int(summary.get("case_count") or 0)
        steps = int(summary.get("step_count") or 0)
        issues = int(summary.get("issue_count") or 0)
        compliant = int(summary.get("compliant_steps") or 0)
        if steps <= 0:
            self.score_label.setText("—")
            self.score_bar.setValue(0)
            self.score_breakdown.setText(
                "Run Convert to build TC2 steps with live Qwen."
            )
            return
        ratio = int(round(100 * compliant / max(1, steps)))
        self.score_label.setText(f"{ratio}%")
        self.score_bar.setValue(max(0, min(100, ratio)))
        self.score_breakdown.setText(
            f"{cases} cases · {steps} steps · {issues} naming/format issue(s)"
        )
        if step is not None:
            self.score_breakdown.setText(
                self.score_breakdown.text()
                + f"\nSelected · {step.function}({step.p1},{step.p2})"
            )

    def _gold_step_for(self, step: Any) -> Any | None:
        description = str(_read(step, "description", default=""))
        for gold in getattr(self.state, "gold_steps", []):
            if str(_read(gold, "description", default="")) == description:
                return gold
        step_number = int(_read(step, "step_number", "number", default=0) or 0)
        gold_steps = getattr(self.state, "gold_steps", [])
        if 1 <= step_number <= len(gold_steps):
            return gold_steps[step_number - 1]
        return None

    def _refresh_gold_diff(self) -> None:
        self.gold_diff_list.clear()
        refs = list(
            getattr(self.state, "format_reference_steps", None)
            or getattr(self.state, "gold_steps", [])
            or []
        )
        if not refs:
            self.gold_diff_list.addItem(
                "TC2.xlsx format example is unavailable in this workspace."
            )
            return
        self.gold_diff_list.addItem(
            "Format example from TC2.xlsx (not expected answers for your cases):"
        )
        for step in refs[:12]:
            params = ", ".join(
                p for p in [step.p1, step.p2, step.p3, step.p4, step.p5] if p
            )
            self.gold_diff_list.addItem(
                f"{step.function}({params})" if params else step.function
            )
        self.gold_diff_list.addItem(
            "Layout: Function + P1–P5 as rows · steps as columns · empty padding to 50."
        )


    def _emit_toast(self, message: str, level: str) -> None:
        signal = getattr(self.state, "toast_requested", None)
        if signal is not None:
            signal.emit(message, level)
