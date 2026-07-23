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
    ComboBoxDelegate,
    ProposedStepTableModel,
    SearchProxyModel,
    SourceRowTableModel,
)

FUNCTIONS = [
    "xILInit",
    "xILRevertAll",
    "xILRead",
    "xILReadCompare",
    "xILWrite",
    "xILRevert",
    "wait",
    "empty",
]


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
        root.setContentsMargins(24, 18, 24, 20)
        root.setSpacing(12)

        self.header = PageHeader(
            "Review proposed output",
            "Compare the source with the proposed TC1 steps and resolve flagged items.",
        )
        self.eligibility_badge = StatusBadge("Export blocked", "danger")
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
                "SAMPLE WORKSPACE",
                "eyebrow",
            )
        )
        self.guidance.layout_.addWidget(
            make_label(
                "A prepared proposal is already loaded for review. Select a step → read its "
                "source instruction → inspect the finding → apply or approve the fix.",
                "body",
                word_wrap=True,
            ),
            1,
        )
        demo_note = StatusBadge("No measured accuracy", "neutral")
        demo_note.setToolTip(
            "Percentages are mapping-confidence values from Qwen or the prepared sample, "
            "not measured conversion accuracy."
        )
        self.guidance.layout_.addWidget(demo_note)
        root.addWidget(self.guidance)
        self.guidance.hide()

        toolbar = Card(role="softCard", horizontal=True, margins=(12, 9, 12, 9), spacing=9)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Find a step, function, or variable…")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(250)
        self.search.setAccessibleName("Search proposed TC1 steps")
        toolbar.layout_.addWidget(self.search, 1)

        self.status_filter = QComboBox()
        self.status_filter.addItems(["All steps", "Valid", "Warning", "Review required", "Critical"])
        self.status_filter.setMinimumWidth(145)
        self.status_filter.setAccessibleName("Filter proposed steps by review status")
        toolbar.layout_.addWidget(self.status_filter)

        self.valid_badge = StatusBadge("0 valid", "success")
        self.warning_badge = StatusBadge("0 warnings", "warning")
        self.critical_badge = StatusBadge("0 need attention", "danger")
        toolbar.layout_.addWidget(self.critical_badge)

        self.approve_button = make_button(
            "Approve step",
            "secondary",
            icon=themed_icon("fa6s.check", "#22C55E"),
            tooltip="Confirm that the selected proposed step is acceptable",
        )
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
        self.source_title = make_label("1  Source context", "sectionTitle")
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
        proposal_header_layout.addWidget(make_label("2  Proposed TC1 steps", "sectionTitle"))
        proposal_header_layout.addStretch()
        qextra = StatusBadge("Editable", "info")
        qextra.setToolTip("Function and parameter cells can be edited in this sample workspace.")
        proposal_header_layout.addWidget(qextra)
        proposal_card.layout_.addWidget(proposal_header)

        self.step_model = ProposedStepTableModel(getattr(self.state, "proposed_steps", []))
        self.proxy = SearchProxyModel(self)
        self.proxy.setSourceModel(self.step_model)
        self.steps_table = ExcelTableView(editable=True)
        self.steps_table.set_model(self.proxy)
        self.steps_table.view.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        self.steps_table.view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.steps_table.view.setItemDelegateForColumn(1, ComboBoxDelegate(FUNCTIONS, self))
        self.steps_table.view.horizontalHeader().setMinimumSectionSize(40)
        self.steps_table.set_column_widths([50, 135, 72, 48, 42, 42, 42, 78, 94])
        self.steps_table.view.horizontalHeader().setStretchLastSection(False)
        self.steps_table.view.setAccessibleName("Editable proposed TC1 output steps")
        proposal_card.layout_.addWidget(self.steps_table, 1)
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
        confidence_label = make_label("Mapping confidence · not accuracy", "muted")
        confidence_label.setToolTip(
            "The model's mapping confidence, or a prepared sample value. "
            "This is not measured accuracy."
        )
        score_top.addWidget(confidence_label)
        score_top.addStretch()
        self.score_label = make_label("100%", "body")
        score_top.addWidget(self.score_label)
        score_layout.addLayout(score_top)
        self.score_bar = QProgressBar()
        self.score_bar.setRange(0, 100)
        self.score_bar.setTextVisible(False)
        self.score_bar.setValue(100)
        self.score_bar.setToolTip(
            "Sample confidence for this proposed mapping; not a comparison with a known-correct output."
        )
        score_layout.addWidget(self.score_bar)
        self.score_breakdown = make_label(
            "Scripted factors: structure · source trace · function · parameters · values · sequence",
            "caption",
            word_wrap=True,
        )
        self.score_breakdown.setToolTip(
            "The SRS proposes weighted validation components. These demo percentages are illustrative only."
        )
        score_layout.addWidget(self.score_breakdown)
        inspector.layout_.addWidget(score_panel)
        splitter.addWidget(inspector)
        splitter.setSizes([215, 710, 285])
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 0)

        self.search.textChanged.connect(self.proxy.set_search_text)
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
        self.score_breakdown.hide()

    def resizeEvent(self, event: QResizeEvent) -> None:
        self._update_responsive_state(event.size().height())
        super().resizeEvent(event)

    def _connect_selection(self) -> None:
        selection = self.steps_table.view.selectionModel()
        if selection is not None:
            selection.currentRowChanged.connect(self._selection_changed)

    def _connect_state(self) -> None:
        for name in ("steps_changed", "issues_changed"):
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

    def _status_changed(self, text: str) -> None:
        self.proxy.set_status_filter("all" if text.startswith("All") else text)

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
        indexes = self.steps_table.view.selectionModel().selectedRows()
        return self._map_to_base_row(indexes[0]) if indexes else self._selected_step_row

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
            expected = _read(
                source,
                "expected",
                "expected_result",
                default="",
            )
            precondition = _read(source, "precondition", default="")
            self.source_location.setText(
                f"{sheet} · Row {row_number} · {test_case_id}"
            )
            self.source_title.setToolTip(self.source_location.text())
            self.source_title.setAccessibleDescription(self.source_location.text())
            self.source_detail.setText(
                "Request · "
                f"{instruction or 'Source instruction context for this step.'}\n"
                f"Expected · {expected or 'Not specified in the sample'}"
            )
            self.source_detail.setToolTip(
                f"Workbook: {getattr(self.state, 'workbook_name', 'Demo workbook')}\n"
                f"Worksheet: {sheet}\n"
                f"Excel row: {row_number}\n"
                f"Test case: {test_case_id}\n"
                f"Precondition: {precondition or 'None stated'}\n"
                f"Instruction: {instruction or 'Not stated'}\n"
                f"Expected result: {expected or 'Not stated'}"
            )

    def _update_inspector(self, row: int) -> None:
        step = self.step_model.step_at(row)
        if step is None:
            return
        status = _enum_text(_read(step, "status", "severity", default="Valid"))
        status_key = (
            "danger"
            if "critical" in status.lower()
            else "warning"
            if "warning" in status.lower() or "review" in status.lower()
            else "success"
        )
        self.selected_status.set_status(status_key, status)
        score = _read(step, "validation_score", "score", "confidence", default=100)
        try:
            score_number = float(score)
            if 0 <= score_number <= 1:
                score_number *= 100
            score_value = int(round(score_number))
        except (TypeError, ValueError):
            score_value = 0
        self.score_label.setText(f"{score_value}%")
        self.score_bar.setValue(score_value)

        self.issues_list.clear()
        issues = self._issues_for_step(step, row)
        if not issues:
            item = QListWidgetItem(
                "✓ Ready\nThis step has no unresolved findings in the demo rule set."
            )
            item.setForeground(QColor("#22C55E"))
            self.issues_list.addItem(item)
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

        evidence = self._evidence_for_step(step, row)
        if evidence:
            first = evidence[0]
            self.evidence_title.setText(
                str(_read(first, "title", "document_name", default="Retrieved evidence"))
            )
            self.evidence_text.setText(
                str(_read(first, "snippet", "text", "content", "excerpt", default=""))
            )
            source = _read(first, "source", "source_reference", default="BMS knowledge collection")
            score_text = _read(first, "score", "relevance", "relevance_score", default="")
            try:
                relevance = float(score_text)
                score_text = f"{relevance * 100:.0f}%" if relevance <= 1 else f"{relevance:.0f}%"
            except (TypeError, ValueError):
                pass
            self.evidence_source.setText(
                f"{source}" + (f" · Relevance {score_text}" if score_text != "" else "")
            )
        else:
            self.evidence_title.setText("Sample reference explanation")
            self.evidence_text.setText(
                "A production version would show the exact approved rule or document passage "
                "used for this mapping. No documents are searched in this prototype."
            )
            self.evidence_source.setText("Demo Mode · no knowledge search performed")

        self.candidates_list.clear()
        candidates = _read(step, "candidates", "alternatives", default=[])
        if not candidates:
            function_name = str(_read(step, "function", "function_name", default="xILRead"))
            candidates = [
                f"{function_name} · proposed demo choice",
                "xILReadCompare · sample alternative",
                "Leave unresolved · safest fallback",
            ]
        for candidate in candidates:
            self.candidates_list.addItem(str(candidate))
        if self.issues_list.count():
            self.issues_list.setCurrentRow(0)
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
        steps = getattr(self.state, "proposed_steps", [])
        valid = 0
        for step in steps:
            status = _enum_text(_read(step, "status", "severity", default="")).lower()
            if any(word in status for word in ("valid", "approved", "corrected")):
                valid += 1
        warning = int(
            getattr(
                self.state,
                "warning_issue_count",
                sum(
                    1
                    for issue in getattr(self.state, "issues", [])
                    if "warning" in _enum_text(_read(issue, "severity", default="")).lower()
                ),
            )
        )
        critical = int(getattr(self.state, "critical_issue_count", 0))
        self.valid_badge.setText(f"{valid} ready")
        self.warning_badge.setText(f"{warning} warning{'s' if warning != 1 else ''}")
        review = int(getattr(self.state, "review_issue_count", 0))
        setup_blockers = len(
            tuple(getattr(self.state, "export_configuration_blockers", ()))
        )
        blockers = critical + review + setup_blockers
        self.critical_badge.setText(
            f"{blockers} blocking"
            + (f" · {setup_blockers} setup" if setup_blockers else "")
        )
        self.critical_badge.set_status("danger" if blockers else "success")
        eligible = bool(getattr(self.state, "export_eligible", False))
        self.eligibility_badge.set_status(
            "success" if eligible else "danger",
            "Demo export ready" if eligible else "Demo export blocked",
        )

    def refresh(self) -> None:
        self.source_model.set_rows(getattr(self.state, "source_rows", []))
        self.step_model.set_steps(getattr(self.state, "proposed_steps", []))
        self._connect_selection()
        self._update_counts()
        if self.step_model.rowCount() > 0:
            row = min(self._selected_step_row, self.step_model.rowCount() - 1)
            self._update_inspector(row)
            self._select_corresponding_source(row)
        self.move_up_button.setEnabled(self._selected_step_row > 0)
        self.move_down_button.setEnabled(self._selected_step_row < self.step_model.rowCount() - 1)

    def _emit_toast(self, message: str, level: str) -> None:
        signal = getattr(self.state, "toast_requested", None)
        if signal is not None:
            signal.emit(message, level)
