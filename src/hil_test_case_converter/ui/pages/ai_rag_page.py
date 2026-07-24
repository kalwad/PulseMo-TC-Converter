"""Local suggestion model and reference-document management page."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QProgressBar,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QTableView,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ...core.domain import DocumentStatus
from ...core.model_profiles import (
    APPROVED_MODEL_DISPLAY_NAMES,
    MODEL_ID_BY_DISPLAY_NAME,
    resolve_model_id,
)
from ..components import (
    Card,
    PageHeader,
    StatusBadge,
    make_button,
    make_label,
    repolish,
    themed_icon,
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


class AiRagPage(QWidget):
    """Operate local Qwen suggestions and simulate reference-document management."""

    DOCUMENTS = [
        (
            "BMS_Test_Engineering_Guide.pdf",
            "Ready",
            "428",
            "2.8 MB",
            "2026-07-16 09:18",
            "BMS domain rules and mapping examples",
            "—",
        ),
        (
            "TC1_Function_Definitions.docx",
            "Indexing",
            "216",
            "860 KB",
            "2026-07-15 14:42",
            "Approved function signatures and constraints",
            "—",
        ),
        (
            "Signal_Library_BMS.xlsx",
            "Stale",
            "512",
            "1.7 MB",
            "2026-07-12 10:05",
            "Variable aliases, units, ranges, and permissions",
            "Source changed since indexing",
        ),
        (
            "Customer_Validation_Notes.pdf",
            "Failed",
            "0",
            "640 KB",
            "2026-07-17 08:31",
            "Customer terminology and expected behavior",
            "Embedded font prevented text extraction",
        ),
    ]

    def __init__(self, state: Any, service: Any | None = None) -> None:
        super().__init__()
        self.state = state
        self.service = service
        self.model_service = getattr(service, "model_service", None)
        self._active_model_operation = ""
        self._active_index_key = ""
        self._active_index_previous_chunks = 0
        self._index_timer = QTimer(self)
        self._index_timer.setSingleShot(True)
        self._index_timer.setInterval(900)
        self._index_timer.timeout.connect(self._finish_active_index)
        self._model_running = (
            str(getattr(getattr(state, "model_status", "Ready"), "value", "Ready"))
            != "Stopped"
        )
        self.setObjectName("aiRagPage")
        self.setProperty("role", "page")

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        root.addWidget(scroll)

        canvas = QWidget()
        canvas.setProperty("role", "page")
        scroll.setWidget(canvas)
        layout = QVBoxLayout(canvas)
        layout.setContentsMargins(24, 20, 24, 22)
        layout.setSpacing(12)

        self.header = PageHeader(
            "AI & Knowledge",
            "Connect local Qwen and manage reference documents for conversion.",
        )
        layout.addWidget(self.header)
        layout.addWidget(self._build_model_card())

        self.generation_toggle = QToolButton()
        self.generation_toggle.setText("Advanced suggestion settings")
        self.generation_toggle.setProperty("role", "disclosure")
        self.generation_toggle.setCheckable(True)
        self.generation_toggle.setArrowType(Qt.ArrowType.RightArrow)
        self.generation_toggle.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        )
        layout.addWidget(self.generation_toggle, 0, Qt.AlignmentFlag.AlignLeft)
        self.generation_card = self._build_generation_card()
        self.generation_card.hide()
        layout.addWidget(self.generation_card)

        def toggle_generation(opened: bool) -> None:
            self.generation_card.setVisible(opened)
            self.generation_toggle.setArrowType(
                Qt.ArrowType.DownArrow if opened else Qt.ArrowType.RightArrow
            )

        self.generation_toggle.toggled.connect(toggle_generation)
        layout.addWidget(self._build_document_card(), 1)

        _connect_state(self.state, self._refresh_from_state)
        documents_changed = getattr(self.state, "documents_changed", None)
        if documents_changed is not None and hasattr(documents_changed, "connect"):
            documents_changed.connect(self._reload_documents)
        reset_completed = getattr(self.state, "reset_completed", None)
        if reset_completed is not None and hasattr(reset_completed, "connect"):
            reset_completed.connect(self._reset_transient_operations)
        self.document_table.selectRow(0)
        self._show_document(0)
        self._update_document_summary()
        self._refresh_from_state()
        if self.model_service is not None:
            self.model_service.operation_succeeded.connect(
                self._model_operation_succeeded
            )
            self.model_service.operation_failed.connect(self._model_operation_failed)

    def _build_demo_notice(self) -> QFrame:
        notice = Card(role="accentPanel", margins=(14, 10, 14, 10), horizontal=True)
        notice.layout_.setSpacing(10)
        notice.layout_.addWidget(StatusBadge("LOCAL AI", "success"))
        bms_mode = getattr(self.state, "workspace_mode", "demo") == "bms"
        notice.layout_.addWidget(
            make_label(
                (
                    "Use Convert for live BMS → TC2 rewriting. This page checks the local "
                    "Ollama connection and approved model. Document search is not productized yet."
                    if bms_mode
                    else "Qwen analyzes only the prepared sample rows in this build. "
                    "Reference-document search remains simulated."
                ),
                "muted",
                word_wrap=True,
            ),
            1,
        )
        return notice

    def _build_model_card(self) -> QFrame:
        card = Card(margins=(17, 14, 17, 14), spacing=10)
        bms_mode = getattr(self.state, "workspace_mode", "demo") == "bms"

        top = QHBoxLayout()
        mark = QLabel("Q")
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark.setProperty("role", "monogram")
        mark.setMinimumSize(44, 44)
        top.addWidget(mark)

        identity = QHBoxLayout()
        identity.setSpacing(9)
        model_title = make_label("Local suggestion model", "sectionTitle")
        model_title.setToolTip(
            "Proposes functions and parameters; deterministic checks control export."
        )
        model_title.setAccessibleDescription(model_title.toolTip())
        identity.addWidget(model_title)
        self.model_identity = make_label(
            f"{getattr(self.state, 'model_name', 'Qwen3 4B')} · local Ollama",
            "muted",
        )
        identity.addWidget(self.model_identity)
        identity.addStretch(1)
        top.addLayout(identity, 1)
        self.model_badge = StatusBadge("READY", "success")
        top.addWidget(self.model_badge)
        self.test_button = make_button(
            "Check connection",
            "primary",
            icon=themed_icon("fa6s.plug-circle-check", "#FFFFFF"),
        )
        self.test_button.setToolTip(
            "Checks the local Ollama service and verifies that this model is installed."
        )
        self.test_button.clicked.connect(self._test_connection)
        top.addWidget(self.test_button)
        card.layout_.addLayout(top)

        sample_row = QHBoxLayout()
        sample_row.setSpacing(10)
        sample_row.addWidget(
            StatusBadge("SELECTED CASES" if bms_mode else "PREPARED SAMPLE", "info")
        )
        self.agent_result = make_label(
            (
                "Optional probe · Convert is the primary rewrite path"
                if bms_mode
                else "Not analyzed yet · up to 8 selected rows"
            ),
            "muted",
        )
        sample_row.addWidget(self.agent_result, 1)
        self.analyze_button = make_button(
            "Analyze selected cases" if bms_mode else "Analyze prepared sample",
            "secondary",
            icon=themed_icon("fa6s.wand-magic-sparkles"),
        )
        self.analyze_button.setToolTip(
            (
                "Optional local probe on selected BMS cases. Prefer Convert for full TC2 rewriting."
                if bms_mode
                else "Sends the selected normalized demo rows to the local Qwen model. "
                "Uses up to 8 rows per run; no customer file is opened."
            )
        )
        self.analyze_button.clicked.connect(self._analyze_sample)
        sample_row.addWidget(self.analyze_button)
        card.layout_.addLayout(sample_row)

        self.model_controls_toggle = QToolButton()
        self.model_controls_toggle.setText("Model controls")
        self.model_controls_toggle.setProperty("role", "disclosure")
        self.model_controls_toggle.setCheckable(True)
        self.model_controls_toggle.setArrowType(Qt.ArrowType.RightArrow)
        self.model_controls_toggle.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        )
        card.layout_.addWidget(
            self.model_controls_toggle, 0, Qt.AlignmentFlag.AlignLeft
        )

        self.model_controls_panel = QWidget()
        advanced = QVBoxLayout(self.model_controls_panel)
        advanced.setContentsMargins(0, 2, 0, 0)
        advanced.setSpacing(10)

        facts = QFrame(self.model_controls_panel)
        facts.setProperty("role", "softCard")
        facts_layout = QGridLayout(facts)
        facts_layout.setContentsMargins(12, 8, 12, 8)
        facts_layout.setHorizontalSpacing(14)
        facts_layout.setVerticalSpacing(4)
        facts_layout.addWidget(make_label("APPROVED PROFILE", "fieldLabel"), 0, 0)
        self.model_selector = QComboBox()
        self.model_selector.addItems(
            list(
                getattr(
                    self.state,
                    "approved_models",
                    APPROVED_MODEL_DISPLAY_NAMES,
                )
            )
        )
        self.model_selector.setCurrentText(
            str(getattr(self.state, "model_name", "Qwen3 4B"))
        )
        self.model_selector.setAccessibleName("Approved local model profile")
        self.model_selector.setAccessibleDescription(
            "Selects the local Ollama model used for live conversion and suggestions."
        )
        self.model_selector.currentTextChanged.connect(self._select_model)
        facts_layout.addWidget(self.model_selector, 0, 1)
        facts_layout.addWidget(make_label("LOCAL ENDPOINT", "fieldLabel"), 1, 0)
        self.endpoint_label = make_label(
            str(getattr(self.state, "model_endpoint", "http://127.0.0.1:11434")),
            "mono",
        )
        self.endpoint_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        facts_layout.addWidget(self.endpoint_label, 1, 1)
        facts_layout.addWidget(make_label("CONTEXT", "fieldLabel"), 2, 0)
        facts_layout.addWidget(make_label("32,768 tokens", "body"), 2, 1)
        facts_layout.setColumnStretch(1, 1)
        advanced.addWidget(facts)

        buttons = QHBoxLayout()
        self.start_button = make_button("Load model", "secondary")
        self.stop_button = make_button("Unload model", "secondary")
        self.update_button = make_button("Refresh status", "secondary")
        self.start_button.setToolTip("Loads the selected model into local Ollama memory.")
        self.stop_button.setToolTip("Unloads the selected model from local Ollama memory.")
        self.update_button.setToolTip(
            "Rechecks the local runtime and installed model list."
        )
        self.start_button.clicked.connect(self._start_model)
        self.stop_button.clicked.connect(self._stop_model)
        self.update_button.clicked.connect(self._update_model)
        buttons.addWidget(self.start_button)
        buttons.addWidget(self.stop_button)
        buttons.addStretch(1)
        buttons.addWidget(self.update_button)
        advanced.addLayout(buttons)
        self.model_controls_panel.hide()
        card.layout_.addWidget(self.model_controls_panel)

        def toggle_controls(opened: bool) -> None:
            self.model_controls_panel.setVisible(opened)
            self.model_controls_toggle.setArrowType(
                Qt.ArrowType.DownArrow if opened else Qt.ArrowType.RightArrow
            )

        self.model_controls_toggle.toggled.connect(toggle_controls)
        self._sync_model_buttons()
        return card

    def _build_generation_card(self) -> QFrame:
        card = Card(role="softCard", margins=(17, 14, 17, 14), spacing=9)
        title = make_label("Suggestion settings", "sectionTitle")
        title.setToolTip(
            "Conservative defaults keep engineering suggestions repeatable."
        )
        title.setAccessibleDescription(title.toolTip())
        card.layout_.addWidget(title)

        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(7)
        self.temperature = self._double_spin(0.0, 1.0, 0.10, 0.05)
        self.top_p = self._double_spin(0.1, 1.0, 0.90, 0.05)
        self.context_size = self._int_spin(4096, 131072, 32768, 4096)
        self.response_limit = self._int_spin(256, 8192, 2048, 256)
        controls = (
            (
                "Variation",
                "Lower values make suggestions more repeatable.",
                self.temperature,
            ),
            (
                "Candidate breadth",
                "Controls how widely the model samples.",
                self.top_p,
            ),
            (
                "Context",
                "Normalized source text available for one request.",
                self.context_size,
            ),
            ("Response limit", "Maximum generated tokens.", self.response_limit),
        )
        for row, (name, explanation, control) in enumerate(controls):
            label = make_label(name, "bodyStrong")
            label.setToolTip(explanation)
            control.setToolTip(explanation)
            control.setAccessibleName(f"{name} generation setting")
            control.setAccessibleDescription(explanation)
            grid.addWidget(label, row, 0)
            grid.addWidget(control, row, 1)
        grid.setColumnStretch(0, 1)
        card.layout_.addLayout(grid)

        search_row = QHBoxLayout()
        search_label = make_label("Evidence search", "bodyStrong")
        search_label.setToolTip("How matching reference passages are found.")
        search_row.addWidget(search_label, 1)
        self.strategy = QComboBox()
        self.strategy.addItems(
            ["Balanced", "Meaning only", "Exact words only"]
        )
        self.strategy.setToolTip("Balanced combines meaning-based search with exact terms.")
        self.strategy.setMaximumWidth(150)
        search_row.addWidget(self.strategy)
        card.layout_.addLayout(search_row)
        return card

    @staticmethod
    def _double_spin(
        minimum: float,
        maximum: float,
        value: float,
        step: float,
    ) -> QDoubleSpinBox:
        spin = QDoubleSpinBox()
        spin.setRange(minimum, maximum)
        spin.setSingleStep(step)
        spin.setDecimals(2)
        spin.setValue(value)
        spin.setMaximumWidth(112)
        return spin

    @staticmethod
    def _int_spin(minimum: int, maximum: int, value: int, step: int) -> QSpinBox:
        spin = QSpinBox()
        spin.setRange(minimum, maximum)
        spin.setSingleStep(step)
        spin.setValue(value)
        spin.setGroupSeparatorShown(True)
        spin.setMaximumWidth(112)
        return spin

    def _build_document_card(self) -> QFrame:
        card = Card(margins=(16, 14, 16, 14), spacing=10)
        bms_mode = getattr(self.state, "workspace_mode", "demo") == "bms"

        heading = QHBoxLayout()
        title = make_label("Reference documents", "sectionTitle")
        title.setToolTip(
            (
                "Document search / RAG is not productized for BMS conversion yet."
                if bms_mode
                else "These files provide terminology and rules for suggestions."
            )
        )
        title.setAccessibleDescription(title.toolTip())
        heading.addWidget(title)
        self.document_summary = make_label(
            (
                "Not required for live Convert · RAG not productized yet"
                if bms_mode
                else "4 documents · status and ready-passage summary"
            ),
            "caption",
        )
        heading.addWidget(self.document_summary)
        heading.addStretch(1)
        add = make_button("Add demo", "secondary")
        remove = make_button("Remove demo", "ghost")
        self.reindex_button = make_button(
            "Rebuild demo index",
            "primary",
            icon=themed_icon("fa6s.arrows-rotate", "#FFFFFF"),
        )
        add.setToolTip("Adds a synthetic document record; no file picker is opened.")
        remove.setToolTip("Removes only the selected demo record.")
        self.reindex_button.setToolTip(
            "Simulates rebuilding the selected document index."
        )
        add.clicked.connect(self._add_demo_document)
        remove.clicked.connect(self._remove_document)
        self.reindex_button.clicked.connect(self._reindex_document)
        if not bms_mode:
            heading.addWidget(add)
            heading.addWidget(remove)
            heading.addWidget(self.reindex_button)
        card.layout_.addLayout(heading)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.setProperty("role", "contentSplitter")

        self.document_model = QStandardItemModel(0, 5, self)
        self.document_model.setHorizontalHeaderLabels(
            ["Reference file", "Search status", "Passages", "Size", "Last indexed"]
        )
        documents = list(getattr(self.state, "documents", []))
        bms_mode = getattr(self.state, "workspace_mode", "demo") == "bms"
        if documents:
            for document in documents:
                self._append_document(
                    self._document_tuple(document),
                    str(getattr(document, "document_id", "")),
                )
        elif not bms_mode:
            # Demo harness only — BMS mode must not invent fake reference docs.
            for document in self.DOCUMENTS:
                self._append_document(document)

        self.document_table = QTableView()
        self.document_table.setProperty("role", "dataTable")
        self.document_table.setModel(self.document_model)
        self.document_table.setAlternatingRowColors(True)
        self.document_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.document_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.document_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.document_table.verticalHeader().hide()
        self.document_table.verticalHeader().setDefaultSectionSize(32)
        header = self.document_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.document_table.setColumnHidden(2, True)
        self.document_table.setColumnHidden(3, True)
        self.document_table.setAccessibleName(
            "Reference documents"
            if bms_mode
            else "Reference documents used by the demo workspace"
        )
        self.document_table.selectionModel().currentRowChanged.connect(
            lambda current, _previous: self._show_document(current.row())
        )
        splitter.addWidget(self.document_table)

        inspector = Card(role="softCard", margins=(14, 12, 14, 12), spacing=7)
        inspector.layout_.addWidget(make_label("SELECTED DOCUMENT", "eyebrow"))
        self.doc_name = make_label("—", "bodyStrong", word_wrap=True)
        inspector.layout_.addWidget(self.doc_name)
        self.doc_status = StatusBadge("—", "neutral")
        inspector.layout_.addWidget(self.doc_status, 0, Qt.AlignmentFlag.AlignLeft)
        self.doc_status_explanation = make_label("", "caption", word_wrap=True)
        self.doc_status_explanation.hide()

        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setProperty("role", "divider")
        inspector.layout_.addWidget(divider)

        inspector.layout_.addWidget(make_label("Used for", "fieldLabel"))
        self.doc_purpose = make_label("—", "body", word_wrap=True)
        inspector.layout_.addWidget(self.doc_purpose)
        inspector.layout_.addWidget(make_label("Indexed passages", "fieldLabel"))
        self.doc_chunks = make_label("—", "body")
        inspector.layout_.addWidget(self.doc_chunks)
        inspector.layout_.addWidget(make_label("Last issue", "fieldLabel"))
        self.doc_error = make_label("—", "body", word_wrap=True)
        inspector.layout_.addWidget(self.doc_error)
        inspector.layout_.addStretch(1)

        self.index_progress = QProgressBar()
        self.index_progress.setRange(0, 100)
        self.index_progress.setValue(100)
        self.index_progress.setFormat("Building demo index · %p%")
        self.index_progress.setVisible(False)
        inspector.layout_.addWidget(self.index_progress)
        self.cancel_index_button = make_button("Cancel demo indexing", "secondary")
        self.cancel_index_button.setToolTip(
            "Stops the in-app indexing animation without reading or changing a file."
        )
        self.cancel_index_button.setVisible(False)
        self.cancel_index_button.clicked.connect(self._cancel_index)
        inspector.layout_.addWidget(self.cancel_index_button)
        splitter.addWidget(inspector)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([760, 260])
        card.layout_.addWidget(splitter, 1)
        return card

    @staticmethod
    def _document_tuple(document: Any) -> tuple[str, str, str, str, str, str, str]:
        status = str(getattr(getattr(document, "status", ""), "value", ""))
        size_kb = int(getattr(document, "size_kb", 0))
        size = f"{size_kb / 1024:.1f} MB" if size_kb >= 1024 else f"{size_kb} KB"
        indexed_at = getattr(document, "indexed_at", None)
        indexed = (
            indexed_at.strftime("%Y-%m-%d %H:%M")
            if hasattr(indexed_at, "strftime")
            else "Not yet"
        )
        return (
            str(getattr(document, "name", "Untitled document")),
            status or "Ready",
            str(getattr(document, "chunk_count", 0)),
            size,
            indexed,
            str(getattr(document, "category", "Knowledge source")),
            str(getattr(document, "error", "") or "—"),
        )

    def _append_document(
        self,
        document: tuple[str, str, str, str, str, str, str],
        document_id: str = "",
    ) -> None:
        row = [QStandardItem(value) for value in document[:5]]
        for item in row:
            item.setEditable(False)
        status = document[1].lower()
        row[1].setData(
            "success"
            if status == "ready"
            else "warning"
            if status in {"stale", "indexing"}
            else "danger",
            Qt.ItemDataRole.UserRole,
        )
        row[0].setData(document[5], Qt.ItemDataRole.UserRole + 1)
        row[0].setData(document[6], Qt.ItemDataRole.UserRole + 2)
        row[0].setData(document_id, Qt.ItemDataRole.UserRole + 3)
        self.document_model.appendRow(row)

    def _show_document(self, row: int) -> None:
        if not 0 <= row < self.document_model.rowCount():
            return
        name_item = self.document_model.item(row, 0)
        status = self.document_model.item(row, 1).text()
        chunks = self.document_model.item(row, 2).text()
        status_key = status.lower()
        status_style = (
            "success"
            if status_key == "ready"
            else "warning"
            if status_key in {"stale", "indexing"}
            else "danger"
        )
        explanation = {
            "ready": "Available to the simulated evidence search.",
            "indexing": "Demo index build is in progress.",
            "stale": "Searchable, but the source is newer than this demo index.",
            "failed": "Not searched until the extraction issue is resolved.",
        }.get(status_key, "Status supplied by the demo workspace.")

        self.doc_name.setText(name_item.text())
        self.doc_status.set_status(status_style, status.upper())
        self.doc_status_explanation.setText(explanation)
        self.doc_status.setToolTip(explanation)
        self.doc_status.setAccessibleDescription(explanation)
        self.doc_purpose.setText(str(name_item.data(Qt.ItemDataRole.UserRole + 1) or "—"))
        self.doc_chunks.setText(f"{chunks} passages")
        self.doc_error.setText(str(name_item.data(Qt.ItemDataRole.UserRole + 2) or "—"))

    def _test_connection(self) -> None:
        self.test_button.setEnabled(False)
        self.test_button.setText("Checking…")
        self.model_badge.set_status("info", "LOCAL · CHECKING")
        if self.model_service is not None:
            self.service.test_model()
        else:
            QTimer.singleShot(550, self._finish_test)

    def _finish_test(self) -> None:
        success = self.service.test_model() if self.service is not None else True
        self.test_button.setEnabled(True)
        self.test_button.setText("Check connection")
        model_status = getattr(self.state, "model_status", "Ready")
        status_text = str(getattr(model_status, "value", model_status)).upper()
        self._model_running = status_text in {"READY", "RUNNING", "UPDATING"}
        self.model_badge.set_status(
            (
                "success"
                if success and self._model_running
                else "warning"
                if success
                else "danger"
            ),
            (
                f"DEMO · {status_text} · CHECK OK"
                if success
                else f"DEMO · {status_text} · CHECK FAILED"
            ),
        )
        self._sync_model_buttons()
        _toast(
            self.state,
            (
                "Demo connection check completed in 42 ms."
                if success
                else "The simulated connection check failed."
            ),
            "success" if success else "error",
        )

    def _start_model(self) -> None:
        if self.service is not None:
            self.service.start_model()
        if self.model_service is not None:
            self.model_badge.set_status("info", "LOCAL · LOADING")
            _toast(self.state, "Loading the local Qwen model…", "info")
            return
        self._model_running = True
        self.model_badge.set_status("success", "DEMO · READY")
        self._sync_model_buttons()
        _toast(self.state, "Demo model status changed to Ready.", "success")

    def _stop_model(self) -> None:
        if self.service is not None:
            self.service.stop_model()
        if self.model_service is not None:
            self.model_badge.set_status("info", "LOCAL · UNLOADING")
            _toast(self.state, "Unloading the local Qwen model…", "info")
            return
        self._model_running = False
        self.model_badge.set_status("warning", "DEMO · STOPPED")
        self._sync_model_buttons()
        _toast(self.state, "Demo model status changed to Stopped.", "warning")

    def _sync_model_buttons(self) -> None:
        if self.model_service is not None:
            status = str(
                getattr(
                    getattr(self.state, "model_status", ""),
                    "value",
                    getattr(self.state, "model_status", ""),
                )
            ).upper()
            busy = bool(getattr(self.model_service, "is_busy", False))
            self.start_button.setEnabled(status in {"READY", "STOPPED"} and not busy)
            self.stop_button.setEnabled(status == "RUNNING" and not busy)
            self.update_button.setEnabled(not busy)
            self.analyze_button.setEnabled(status in {"READY", "RUNNING"} and not busy)
        else:
            self.start_button.setEnabled(not self._model_running)
            self.stop_button.setEnabled(self._model_running)
        repolish(self.model_badge)

    def _update_model(self) -> None:
        if self.service is not None:
            self.service.update_model()
        if self.model_service is not None:
            _toast(self.state, "Refreshing the local Ollama status…", "info")
            return
        _toast(
            self.state,
            "Demo update check complete; no model was downloaded or changed.",
            "info",
        )

    def _select_model(self, name: str) -> None:
        display = str(name or "").strip()
        if not display:
            return
        try:
            model_id = resolve_model_id(
                MODEL_ID_BY_DISPLAY_NAME.get(display, display)
            )
        except ValueError as exc:
            _toast(self.state, str(exc), "error")
            return

        setter = getattr(self.state, "set_model_name", None)
        if callable(setter):
            setter(display)

        if self.model_service is not None and self.service is not None:
            try:
                self.service.set_model_configuration(model_id=model_id)
            except ValueError as exc:
                _toast(self.state, str(exc), "error")
                return
            window = self.window()
            settings = getattr(window, "settings", None)
            if settings is not None:
                settings.setValue("model/id", model_id)
                settings.sync()
            self.model_identity.setText(f"{display} · local Ollama")
            _toast(
                self.state,
                f"Checking whether {display} ({model_id}) is installed in local Ollama…",
                "info",
            )
            return

        self.model_identity.setText(f"{display} · managed by Ollama")
        _toast(
            self.state,
            f"Selected {display} as the demo model profile; no model was loaded.",
            "info",
        )

    def _analyze_sample(self) -> None:
        if self.model_service is None:
            _toast(
                self.state,
                "Live Qwen analysis is disabled in the automated-test session.",
                "info",
            )
            return
        if self._active_model_operation:
            return
        try:
            self._active_model_operation = self.service.analyze_prepared_sample(
                temperature=self.temperature.value(),
                top_p=self.top_p.value(),
                context_size=self.context_size.value(),
                response_limit=self.response_limit.value(),
            )
        except (RuntimeError, ValueError) as exc:
            self.agent_result.setText(f"Could not start · {exc}")
            _toast(self.state, str(exc), "error")
            return
        bms_mode = getattr(self.state, "workspace_mode", "demo") == "bms"
        self.agent_result.setText(
            "Analyzing selected cases locally…"
            if bms_mode
            else "Analyzing normalized sample rows locally…"
        )
        self.analyze_button.setEnabled(False)
        _toast(
            self.state,
            (
                "Qwen is analyzing selected cases. The app remains responsive."
                if bms_mode
                else "Qwen is analyzing the prepared sample. The app remains responsive."
            ),
            "info",
        )

    def _model_operation_succeeded(
        self,
        operation_id: str,
        kind: str,
        result: object,
    ) -> None:
        if kind == "health":
            self.test_button.setEnabled(True)
            self.test_button.setText("Check connection")
            installed = bool(getattr(self.state, "model_installed", False))
            version = str(getattr(self.state, "model_runtime_version", ""))
            _toast(
                self.state,
                (
                    f"Local Ollama {version} is ready."
                    if installed
                    else f"{self.state.model_id} is not installed in local Ollama."
                ),
                "success" if installed else "error",
            )
        elif kind == "warm":
            _toast(self.state, f"{self.state.model_name} is loaded and ready.", "success")
        elif kind == "unload":
            _toast(self.state, f"{self.state.model_name} was unloaded.", "info")
        if kind == "analysis" and operation_id == self._active_model_operation:
            self._active_model_operation = ""
            count = int(getattr(result, "step_count", 0))
            elapsed = float(getattr(result, "elapsed_seconds", 0.0))
            self.agent_result.setText(
                f"Live result · {count} TC1 suggestions · {elapsed:.1f} s"
            )
            _toast(
                self.state,
                f"Qwen returned {count} structured suggestions from the prepared sample.",
                "success",
            )
        self._sync_model_buttons()

    def _model_operation_failed(
        self,
        operation_id: str,
        kind: str,
        message: str,
    ) -> None:
        if kind == "health":
            self.test_button.setEnabled(True)
            self.test_button.setText("Check connection")
        if kind == "analysis" and operation_id == self._active_model_operation:
            self._active_model_operation = ""
            self.agent_result.setText(f"Analysis failed · {message}")
        _toast(self.state, message, "error")
        self._sync_model_buttons()

    def _add_demo_document(self) -> None:
        if self.service is not None:
            if any(
                getattr(document, "name", "") == "Customer_Diagnostics_Guide.pdf"
                for document in getattr(self.state, "documents", [])
            ):
                _toast(self.state, "The demo diagnostics guide is already listed.", "info")
                return
            self.service.add_demo_document("Customer_Diagnostics_Guide.pdf")
            _toast(
                self.state,
                "Synthetic document record added; no file was opened or read.",
                "success",
            )
            return

        for row in range(self.document_model.rowCount()):
            if self.document_model.item(row, 0).text() == "Customer_Diagnostics_Guide.pdf":
                self.document_table.selectRow(row)
                _toast(self.state, "The demo diagnostics guide is already listed.", "info")
                return
        document = (
            "Customer_Diagnostics_Guide.pdf",
            "Indexing",
            "0",
            "1.1 MB",
            "Not yet",
            "Customer diagnostic terminology and confirmation criteria",
            "—",
        )
        self._append_document(document)
        row = self.document_model.rowCount() - 1
        self.document_table.selectRow(row)
        self._active_index_key = f"row:{row}"
        self._active_index_previous_chunks = 0
        self.index_progress.setValue(15)
        self.index_progress.setVisible(True)
        self.cancel_index_button.setVisible(True)
        self.reindex_button.setEnabled(False)
        self._update_document_summary()
        _toast(self.state, "Synthetic document added; demo indexing started.", "info")
        self._index_timer.start()

    def _remove_document(self) -> None:
        row = self.document_table.currentIndex().row()
        if row < 0:
            _toast(self.state, "Select a document first.", "warning")
            return
        document_id = str(
            self.document_model.item(row, 0).data(Qt.ItemDataRole.UserRole + 3) or ""
        )
        name = self.document_model.item(row, 0).text()
        key = document_id or f"row:{row}"
        if key == self._active_index_key:
            self._clear_index_animation()
        if self.service is not None and document_id:
            self.service.remove_document(document_id)
            _toast(self.state, f"{name} removed from the demo list.", "success")
            return
        self.document_model.removeRow(row)
        self._update_document_summary()
        if self.document_model.rowCount():
            self.document_table.selectRow(min(row, self.document_model.rowCount() - 1))
        else:
            self.doc_name.setText("No document selected")
        _toast(self.state, f"{name} removed from the demo list.", "success")

    def _reindex_document(self) -> None:
        row = self.document_table.currentIndex().row()
        if row < 0:
            _toast(self.state, "Select a document first.", "warning")
            return
        if self._active_index_key:
            _toast(self.state, "Finish or cancel the current demo index rebuild first.", "warning")
            return
        document_id = str(
            self.document_model.item(row, 0).data(Qt.ItemDataRole.UserRole + 3) or ""
        )
        self._active_index_key = document_id or f"row:{row}"
        self._active_index_previous_chunks = int(
            self.document_model.item(row, 2).text()
            if self.document_model.item(row, 2).text().isdigit()
            else 0
        )

        document = self._document_by_id(document_id)
        if document is not None:
            document.status = DocumentStatus.INDEXING
            document.error = ""
            document.chunk_count = 0
            notifier = getattr(self.state, "notify_documents_changed", None)
            if callable(notifier):
                notifier()
            row = self._row_for_index_key(self._active_index_key)
            if row < 0:
                self._clear_index_animation()
                return
        self.document_model.item(row, 1).setText("Indexing")
        self.document_model.item(row, 2).setText("0")
        self.document_model.item(row, 4).setText("In progress")
        self.index_progress.setValue(12)
        self.index_progress.setVisible(True)
        self.cancel_index_button.setVisible(True)
        self.reindex_button.setEnabled(False)
        self._show_document(row)
        _toast(self.state, "Demo index rebuild started.", "info")
        self._index_timer.start()

    def _finish_active_index(self) -> None:
        key = self._active_index_key
        if not key:
            return
        row = self._row_for_index_key(key)
        document = self._document_for_index_key(key)
        if document is not None:
            document.status = DocumentStatus.READY
            document.chunk_count = 184
            document.error = ""
            document.indexed_at = datetime.now(UTC)
        elif row >= 0:
            self.document_model.item(row, 1).setText("Ready")
            self.document_model.item(row, 2).setText("184")
            self.document_model.item(row, 4).setText("Just now")
            self.document_model.item(row, 0).setData("—", Qt.ItemDataRole.UserRole + 2)
        else:
            self._clear_index_animation()
            return

        self._active_index_key = ""
        self.index_progress.setValue(100)
        self.index_progress.setVisible(False)
        self.cancel_index_button.setVisible(False)
        self.reindex_button.setEnabled(True)
        notifier = getattr(self.state, "notify_documents_changed", None)
        if document is not None and callable(notifier):
            notifier()
            row = self._row_for_index_key(key)
        if row >= 0:
            self.document_table.selectRow(row)
            self._show_document(row)
        self._update_document_summary()
        _toast(self.state, "Demo index is ready with 184 passages.", "success")

    def _cancel_index(self) -> None:
        key = self._active_index_key
        if not key:
            return
        self._index_timer.stop()
        row = self._row_for_index_key(key)
        document = self._document_for_index_key(key)
        if document is not None:
            document.status = DocumentStatus.STALE
            document.chunk_count = self._active_index_previous_chunks
            document.error = "Index rebuild cancelled in Demo Mode"
        elif row >= 0:
            self.document_model.item(row, 1).setText("Stale")
            self.document_model.item(row, 2).setText(
                str(self._active_index_previous_chunks)
            )
            self.document_model.item(row, 4).setText("Cancelled")
            self.document_model.item(row, 0).setData(
                "Index rebuild cancelled in Demo Mode",
                Qt.ItemDataRole.UserRole + 2,
            )
        self._active_index_key = ""
        self.index_progress.setVisible(False)
        self.cancel_index_button.setVisible(False)
        self.reindex_button.setEnabled(True)
        notifier = getattr(self.state, "notify_documents_changed", None)
        if document is not None and callable(notifier):
            notifier()
            row = self._row_for_index_key(key)
        if row >= 0:
            self.document_table.selectRow(row)
            self._show_document(row)
        _toast(
            self.state,
            "Demo indexing cancelled safely; the document remains listed as stale.",
            "warning",
        )

    def _row_for_index_key(self, key: str) -> int:
        if key.startswith("row:"):
            try:
                row = int(key.partition(":")[2])
            except ValueError:
                return -1
            return row if 0 <= row < self.document_model.rowCount() else -1
        for row in range(self.document_model.rowCount()):
            item_key = str(
                self.document_model.item(row, 0).data(
                    Qt.ItemDataRole.UserRole + 3
                )
                or ""
            )
            if item_key == key:
                return row
        return -1

    def _document_by_id(self, document_id: str) -> Any | None:
        if not document_id:
            return None
        return next(
            (
                document
                for document in getattr(self.state, "documents", [])
                if str(getattr(document, "document_id", "")) == document_id
            ),
            None,
        )

    def _document_for_index_key(self, key: str) -> Any | None:
        return None if key.startswith("row:") else self._document_by_id(key)

    def _clear_index_animation(self) -> None:
        self._index_timer.stop()
        self._active_index_key = ""
        self.index_progress.setVisible(False)
        self.cancel_index_button.setVisible(False)
        self.reindex_button.setEnabled(True)

    def _reset_transient_operations(self) -> None:
        self._clear_index_animation()
        self._active_model_operation = ""
        self.test_button.setEnabled(True)
        self.test_button.setText("Check connection")
        if hasattr(self, "agent_result"):
            self.agent_result.setText("Not analyzed yet · up to 8 selected rows")

    def _update_document_summary(self) -> None:
        statuses: dict[str, int] = {
            "Ready": 0,
            "Indexing": 0,
            "Stale": 0,
            "Failed": 0,
        }
        for row in range(self.document_model.rowCount()):
            status = self.document_model.item(row, 1).text()
            statuses[status] = statuses.get(status, 0) + 1
        needs_attention = (
            statuses["Indexing"] + statuses["Stale"] + statuses["Failed"]
        )
        self.document_summary.setText(
            f"{self.document_model.rowCount()} documents · "
            f"{statuses['Ready']} ready · {needs_attention} need attention"
        )

    def _reload_documents(self) -> None:
        if not hasattr(self, "document_model"):
            return
        current_row = self.document_table.currentIndex().row()
        current_id = ""
        if current_row >= 0:
            current_id = str(
                self.document_model.item(current_row, 0).data(
                    Qt.ItemDataRole.UserRole + 3
                )
                or ""
            )

        self.document_model.removeRows(0, self.document_model.rowCount())
        selected_row = 0
        for row, document in enumerate(getattr(self.state, "documents", [])):
            document_id = str(getattr(document, "document_id", ""))
            self._append_document(self._document_tuple(document), document_id)
            if document_id == current_id:
                selected_row = row
        self._update_document_summary()
        if self.document_model.rowCount():
            selected_row = min(selected_row, self.document_model.rowCount() - 1)
            self.document_table.selectRow(selected_row)
            self._show_document(selected_row)

    def _refresh_from_state(self, *_: Any) -> None:
        if not hasattr(self, "model_badge"):
            return
        model_status = getattr(self.state, "model_status", None)
        if model_status is not None:
            text = str(getattr(model_status, "value", model_status)).replace("_", " ").upper()
            if text:
                self._model_running = text in {"READY", "RUNNING", "UPDATING"}
                style = (
                    "success"
                    if text in {"READY", "RUNNING"}
                    else "info"
                    if text == "CHECKING"
                    else "warning"
                    if text in {"STOPPED", "UPDATING"}
                    else "danger"
                )
                prefix = "LOCAL" if self.model_service is not None else "DEMO"
                self.model_badge.set_status(style, f"{prefix} · {text}")
                self._sync_model_buttons()
        model_name = str(getattr(self.state, "model_name", "Qwen3 4B"))
        if hasattr(self, "model_identity"):
            self.model_identity.setText(f"{model_name} · local Ollama")
        if hasattr(self, "model_selector") and self.model_selector.currentText() != model_name:
            self.model_selector.blockSignals(True)
            self.model_selector.setCurrentText(model_name)
            self.model_selector.blockSignals(False)
        if hasattr(self, "endpoint_label"):
            self.endpoint_label.setText(str(getattr(self.state, "model_endpoint", "")))
        result = getattr(self.state, "agent_last_result", None)
        if result is not None and hasattr(self, "agent_result"):
            self.agent_result.setText(
                f"Live result · {getattr(result, 'step_count', 0)} TC1 suggestions · "
                f"{float(getattr(result, 'elapsed_seconds', 0.0)):.1f} s"
            )
