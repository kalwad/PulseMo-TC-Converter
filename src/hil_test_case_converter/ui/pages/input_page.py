"""Source workbook selection and preview page."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, is_dataclass
from typing import Any

from PySide6.QtCore import QSortFilterProxyModel, Qt, Signal
from PySide6.QtGui import QResizeEvent, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ..components import ExcelTableView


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


class _DemoDropZone(QFrame):
    activated = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setProperty("role", "dropZone")
        self.setAcceptDrops(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(82)
        self.setMaximumHeight(96)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("Workbook area")
        self.setAccessibleDescription(
            "Press Enter or Space for workbook details."
        )
        self.setToolTip("Loaded workbook details for this workspace.")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 12, 18, 12)
        layout.setSpacing(12)

        self.icon = QLabel("✓")
        self.icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon.setProperty("role", "dropIcon")
        self.title = QLabel("Prepared sample workbook is ready")
        self.title.setProperty("role", "sectionTitle")
        self.detail = QLabel(
            "Demo_TestCases.xlsx · Test Cases sheet · 126 populated rows"
        )
        self.detail.setWordWrap(True)
        self.detail.setProperty("role", "muted")
        self.detail.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.title.setToolTip(self.detail.text())
        self.title.setAccessibleDescription(self.detail.text())
        self.detail.hide()
        self.browse = QPushButton("Why sample data?")
        self.browse.setProperty("role", "secondary")
        self.browse.setProperty("compact", True)
        self.browse.setAccessibleName("Workbook details")
        self.browse.clicked.connect(self.activated.emit)
        layout.addWidget(self.icon)
        layout.addWidget(self.title, 1)
        layout.addWidget(self.browse, 0, Qt.AlignmentFlag.AlignVCenter)

    def set_workspace_copy(self, *, live: bool, detail: str) -> None:
        self.title.setText(
            "BMS workbook loaded" if live else "Prepared sample workbook is ready"
        )
        self.browse.setText("Workbook details" if live else "Why sample data?")
        self.setAccessibleName(
            "BMS workbook area" if live else "Prepared sample workbook area"
        )
        self.setAccessibleDescription(
            "Press Enter or Space for workbook details."
            if live
            else "Press Enter or Space to learn why customer file browsing is disabled in Demo Mode."
        )
        self.detail.setText(detail)
        self.title.setToolTip(detail)
        self.title.setAccessibleDescription(detail)

    def set_compact(self, compact: bool) -> None:
        self.icon.setVisible(not compact)
        self.setMinimumHeight(64 if compact else 72)
        self.setMaximumHeight(72 if compact else 82)

    def mouseReleaseEvent(self, event: Any) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.activated.emit()
        super().mouseReleaseEvent(event)

    def dragEnterEvent(self, event: Any) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self.setProperty("dragActive", True)
            self.style().unpolish(self)
            self.style().polish(self)

    def dragLeaveEvent(self, event: Any) -> None:
        self.setProperty("dragActive", False)
        self.style().unpolish(self)
        self.style().polish(self)
        super().dragLeaveEvent(event)

    def dropEvent(self, event: Any) -> None:
        self.setProperty("dragActive", False)
        self.style().unpolish(self)
        self.style().polish(self)
        event.acceptProposedAction()
        self.activated.emit()

    def keyPressEvent(self, event: Any) -> None:
        if event.key() in {
            Qt.Key.Key_Return,
            Qt.Key.Key_Enter,
            Qt.Key.Key_Space,
        }:
            self.activated.emit()
            event.accept()
            return
        super().keyPressEvent(event)


class InputPage(QWidget):
    """Synthetic workbook metadata, row controls, and source preview."""

    DEMO_HEADERS = [
        "Source row",
        "Test case",
        "Action",
        "Signal / variable",
        "Expected value",
        "Unit",
        "Notes",
    ]
    DEMO_ROWS = [
        (
            7,
            "TC_BMS_001",
            "Initialize HIL environment",
            "VCUPowerSupply",
            "13.5",
            "V",
            "Nominal supply",
        ),
        (
            8,
            "TC_BMS_001",
            "Set ignition active",
            "IgnitionStatus",
            "ON",
            "state",
            "KL15 transition",
        ),
        (9, "TC_BMS_001", "Wait for network settle", "wait", "500", "ms", "CAN wake-up"),
        (10, "TC_BMS_001", "Verify pack voltage", "PackVoltage", "350…410", "V", "Operating range"),
        (
            11,
            "TC_BMS_002",
            "Inject crash event",
            "CrashDetection",
            "ACTIVE",
            "state",
            "Safety trigger",
        ),
        (
            12,
            "TC_BMS_002",
            "Verify contactors open",
            "ContactorStatus",
            "OPEN",
            "state",
            "Within 100 ms",
        ),
        (13, "TC_BMS_003", "Open interlock loop", "HVIL", "OPEN", "state", "Connector X112"),
        (14, "TC_BMS_003", "Read isolation value", "LOI", "< 100", "kΩ", "Diagnostic threshold"),
        (
            15,
            "TC_BMS_004",
            "Command precharge",
            "ContactorStatus",
            "PRECHARGE",
            "state",
            "Start sequence",
        ),
        (
            16,
            "TC_BMS_004",
            "Compare bus voltage",
            "BusVoltage",
            "≥ 0.9 × Pack",
            "V",
            "Precharge complete",
        ),
        (
            17,
            "TC_BMS_004",
            "Close main contactors",
            "ContactorStatus",
            "CLOSED",
            "state",
            "Positive then negative",
        ),
        (18, "TC_BMS_004", "Restore environment", "VCUPowerSupply", "OFF", "state", "Test cleanup"),
    ]

    def __init__(self, state: Any) -> None:
        super().__init__()
        self.state = state
        self.setObjectName("inputPage")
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
        layout.setContentsMargins(28, 24, 28, 28)
        layout.setSpacing(18)

        layout.addLayout(self._heading())

        layout.addWidget(self._build_source_card())

        layout.addWidget(self._build_selection_card())
        layout.addWidget(self._build_preview_card(), 1)

        # Rebuild the 685-row preview only when source rows change — not on every
        # model/status state_changed tick (that made the UI feel frozen).
        reset_signal = getattr(self.state, "reset_completed", None)
        if reset_signal is not None:
            reset_signal.connect(self._reset_controls)
        source_signal = getattr(self.state, "source_rows_changed", None)
        if source_signal is not None:
            source_signal.connect(self._refresh_from_state)
        else:
            _connect_state(self.state, self._refresh_from_state)
        self._refresh_from_state()
        self._prime_bms_range_selection()
        self._update_responsive_state()
        self._range_mode_changed(self.range_radio.isChecked())

    def _prime_bms_range_selection(self) -> None:
        """Align the range controls with the preselected Impact Response case."""

        if not self._is_live_bms():
            return
        selected = [row for row in getattr(self.state, "source_rows", []) if row.selected]
        if not selected:
            return
        self.range_radio.setChecked(True)
        sheet = str(getattr(selected[0], "worksheet", "") or "")
        if sheet and self.sheet_combo.findText(sheet) >= 0:
            self.sheet_combo.setCurrentText(sheet)
        numbers = [int(getattr(row, "row_number", 0)) for row in selected]
        if numbers:
            self._sync_range_bounds(reset_range=False)
            self.start_spin.setValue(min(numbers))
            self.end_spin.setValue(max(numbers))
        self._update_selection_summary()

    def _update_responsive_state(self, height: int | None = None) -> None:
        compact = (self.height() if height is None else height) < 650
        required = (
            "sample_drop",
            "start_label",
            "end_label",
            "selection_layout",
        )
        if not all(hasattr(self, name) for name in required):
            return
        self.sample_drop.set_compact(compact)
        self.selection_layout.setContentsMargins(
            18,
            10 if compact else 16,
            18,
            10 if compact else 16,
        )

    def resizeEvent(self, event: QResizeEvent) -> None:
        self._update_responsive_state(event.size().height())
        super().resizeEvent(event)

    def _heading(self) -> QHBoxLayout:
        row = QHBoxLayout()
        live_mode = getattr(self.state, "workspace_mode", "demo") in {"bms", "gold"}
        title = QLabel("Source data")
        title.setProperty("role", "pageTitle")
        title.setToolTip(
            "Review the loaded BMS workbook and choose which cases to convert."
            if live_mode
            else "Review the prepared example and choose which rows to include."
        )
        title.setAccessibleDescription(title.toolTip())
        row.addWidget(title)
        row.addStretch(1)
        return row

    def _build_source_card(self) -> QFrame:
        card = QFrame()
        card.setProperty("role", "card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        self.sample_drop = _DemoDropZone()
        self.sample_drop.activated.connect(self._browse_demo)
        layout.addWidget(self.sample_drop)
        return card

    def _build_metadata_card(self) -> QFrame:
        card = QFrame()
        card.setProperty("role", "card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(7)

        live_mode = getattr(self.state, "workspace_mode", "demo") in {"bms", "gold"}
        title = QLabel("About this workbook" if live_mode else "About this sample")
        title.setProperty("role", "sectionTitle")
        layout.addWidget(title)

        self.meta_labels: dict[str, QLabel] = {}
        values = (
            ("File", "Customer_BMS_Validation.xlsx"),
            ("Type", "Excel workbook · XLSX"),
            ("Sheets", "2 total · 0 hidden"),
            ("Selected sheet", "Test Cases"),
            ("Used cells", "A1:K133"),
            ("Populated rows", "126 synthetic rows"),
            ("Structure", "Header 7 · rows 8–133"),
        )
        metadata_grid = QGridLayout()
        metadata_grid.setContentsMargins(0, 0, 0, 0)
        metadata_grid.setHorizontalSpacing(20)
        metadata_grid.setVerticalSpacing(4)
        self.metadata_pairs: list[QWidget] = []
        for index, (caption, value) in enumerate(values):
            pair = QWidget()
            self.metadata_pairs.append(pair)
            line = QHBoxLayout(pair)
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(8)
            left = QLabel(caption)
            left.setProperty("role", "muted")
            right = QLabel(value)
            right.setProperty("role", "bodyStrong")
            right.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            right.setWordWrap(True)
            line.addWidget(left)
            line.addStretch(1)
            line.addWidget(right)
            metadata_grid.addWidget(pair, index // 2, index % 2)
            self.meta_labels[caption] = right
        metadata_grid.setColumnStretch(0, 1)
        metadata_grid.setColumnStretch(1, 1)
        layout.addLayout(metadata_grid)

        self.sheet_title = QLabel("SHEETS IN THIS EXAMPLE")
        self.sheet_title.setProperty("role", "eyebrow")
        layout.addWidget(self.sheet_title)
        self.sheet_list = QListWidget()
        self.sheet_list.setProperty("role", "compactList")
        self.sheet_list.setMaximumHeight(56)
        active = QListWidgetItem("Test Cases           ·    A1:K133")
        secondary = QListWidgetItem("ReadMe               ·    A1:F18")
        self.sheet_list.addItems([active.text(), secondary.text()])
        self.sheet_list.setCurrentRow(0)
        self.sheet_list.setAccessibleName("Workbook worksheets")
        layout.addWidget(self.sheet_list)
        return card

    def _build_selection_card(self) -> QFrame:
        card = QFrame()
        card.setProperty("role", "card")
        layout = QGridLayout(card)
        self.selection_layout = layout
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setHorizontalSpacing(16)
        layout.setVerticalSpacing(10)

        title = QLabel("Choose rows to convert")
        title.setProperty("role", "sectionTitle")
        title.setToolTip(
            "Use every populated row, an inclusive Excel row range, or highlighted preview rows."
        )
        title.setAccessibleDescription(title.toolTip())
        layout.addWidget(title, 0, 0, 1, 4)

        self.all_rows_radio = QRadioButton("Use all populated rows")
        self.range_radio = QRadioButton("Use a specific row range")
        self.preview_rows_radio = QRadioButton("Use highlighted preview rows")
        self.all_rows_radio.setToolTip(
            "Warning: on BMS this selects every case on every sheet (hundreds). "
            "Live Convert would take many hours — use a row range for demos."
        )
        self.range_radio.setToolTip(
            "Inclusive Excel row numbers on the selected procedure sheet. "
            "BMS reuses the same row numbers on every sheet, so the sheet must be chosen first."
        )
        self.preview_rows_radio.setToolTip(
            "Select rows in the preview table, then choose this option."
        )
        # BMS demos default to a sheet row range (not "all 685").
        if getattr(self.state, "workspace_mode", "demo") in {"bms", "gold"}:
            self.range_radio.setChecked(True)
        else:
            self.all_rows_radio.setChecked(True)
        group = QButtonGroup(self)
        group.addButton(self.all_rows_radio)
        group.addButton(self.range_radio)
        group.addButton(self.preview_rows_radio)
        layout.addWidget(self.all_rows_radio, 1, 0)
        layout.addWidget(self.range_radio, 1, 1)
        layout.addWidget(self.preview_rows_radio, 1, 2)

        self.sheet_label = QLabel("Procedure sheet")
        self.sheet_label.setProperty("role", "fieldLabel")
        self.sheet_combo = QComboBox()
        self.sheet_combo.setObjectName("inputSheetCombo")
        self.sheet_combo.setAccessibleName("Procedure sheet for row range")
        self.sheet_combo.setToolTip(
            "Row numbers repeat on every BMS sheet — pick the procedure sheet first, "
            "then the Excel row range (e.g. Impact Response · 12–12 = one case)."
        )
        layout.addWidget(self.sheet_label, 2, 0)
        layout.addWidget(self.sheet_combo, 3, 0)

        self.start_label = QLabel("Start row")
        self.start_label.setProperty("role", "fieldLabel")
        self.start_spin = QSpinBox()
        self.start_spin.setRange(8, 133)
        self.start_spin.setValue(8)
        self.start_spin.setEnabled(False)
        self.end_label = QLabel("End row")
        self.end_label.setProperty("role", "fieldLabel")
        self.end_spin = QSpinBox()
        self.end_spin.setRange(8, 133)
        self.end_spin.setValue(133)
        self.end_spin.setEnabled(False)
        layout.addWidget(self.start_label, 2, 1)
        layout.addWidget(self.start_spin, 3, 1)
        layout.addWidget(self.end_label, 2, 2)
        layout.addWidget(self.end_spin, 3, 2)

        summary_box = QFrame()
        summary_box.setProperty("role", "inset")
        summary_layout = QVBoxLayout(summary_box)
        summary_layout.setContentsMargins(14, 10, 14, 10)
        summary_layout.setSpacing(2)
        self.selection_count = QLabel("126 rows selected")
        self.selection_count.setProperty("role", "bodyStrong")
        self.selection_detail = QLabel("Test Cases sheet · Excel rows 8–133")
        self.selection_detail.setProperty("role", "muted")
        summary_layout.addWidget(self.selection_count)
        summary_layout.addWidget(self.selection_detail)
        layout.addWidget(summary_box, 4, 0, 1, 3)

        self.apply_button = QPushButton("Use all 126 rows  →")
        self.apply_button.setProperty("role", "primary")
        self.apply_button.setAccessibleName("Confirm source rows and continue")
        self.apply_button.setToolTip("Save this row selection and open Configuration")
        self.apply_button.clicked.connect(self._confirm_and_continue)
        layout.addWidget(self.apply_button, 1, 3, 4, 1)

        layout.setColumnStretch(0, 1)
        layout.setColumnStretch(1, 1)
        layout.setColumnStretch(2, 1)
        self.range_radio.toggled.connect(self._range_mode_changed)
        self.preview_rows_radio.toggled.connect(self._preview_mode_changed)
        self.sheet_combo.currentIndexChanged.connect(self._sheet_selection_changed)
        self.start_spin.valueChanged.connect(self._update_selection_summary)
        self.end_spin.valueChanged.connect(self._update_selection_summary)
        return card

    def _build_preview_card(self) -> QFrame:
        card = QFrame()
        card.setProperty("role", "card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        top = QHBoxLayout()
        live_mode = getattr(self.state, "workspace_mode", "demo") in {"bms", "gold"}
        title = QLabel("Source cases" if live_mode else "Sample source rows")
        title.setProperty("role", "sectionTitle")
        title.setToolTip(
            "Read-only preview of cases loaded from the BMS workbook."
            if live_mode
            else "Read-only preview of the prepared sample rows."
        )
        self.preview_detail = QLabel(
            "Read-only preview · BMS cases"
            if live_mode
            else "Read-only preview · all 126 prepared sample rows"
        )
        self.preview_detail.setProperty("role", "muted")
        self.preview_detail.hide()
        top.addWidget(title, 1)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Filter preview…")
        self.search.setClearButtonEnabled(True)
        self.search.setProperty("role", "search")
        self.search.setAccessibleName("Filter source preview")
        self.search.setMinimumWidth(210)
        top.addWidget(self.search)
        read_only = QLabel("READ ONLY")
        read_only.setProperty("role", "statusBadge")
        read_only.setProperty("status", "neutral")
        top.addWidget(read_only)
        layout.addLayout(top)

        self.source_model = QStandardItemModel(0, len(self.DEMO_HEADERS), self)
        self.source_model.setHorizontalHeaderLabels(self.DEMO_HEADERS)
        self.proxy = QSortFilterProxyModel(self)
        self.proxy.setSourceModel(self.source_model)
        self.proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.proxy.setFilterKeyColumn(-1)
        self.search.textChanged.connect(self._filter_preview)

        self.excel_table = ExcelTableView(
            selection_behavior=QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.table = self.excel_table.view
        self.table.setProperty("role", "dataTable")
        self.excel_table.set_model(self.proxy)
        self.table.setAlternatingRowColors(True)
        self.table.setSortingEnabled(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setMinimumHeight(250)
        self.table.setAccessibleName("Source workbook row preview")
        live_mode = getattr(self.state, "workspace_mode", "demo") in {"bms", "gold"}
        self.table.setAccessibleDescription(
            "Select one or more cases to use the highlighted-row scope option."
            if live_mode
            else "Select one or more sample rows to use the highlighted-row scope option."
        )
        self.table.setToolTip(
            "Select one or more rows, then choose “Use highlighted preview rows” above."
        )
        layout.addWidget(self.excel_table, 1)
        state_rows = list(getattr(self.state, "source_rows", []))
        self._populate_rows(state_rows or self.DEMO_ROWS)
        self.table.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        self.table.resizeColumnsToContents()
        self.table.selectionModel().selectionChanged.connect(
            self._preview_selection_changed
        )

        footer = QHBoxLayout()
        self.preview_count = QLabel("126 of 126 rows shown")
        self.preview_count.setProperty("role", "muted")
        footer.addWidget(self.preview_count)
        footer.addStretch(1)
        layout.addLayout(footer)
        self._update_preview_count()
        return card

    def _populate_rows(self, rows: Any) -> None:
        self.source_model.setRowCount(0)
        self.source_model.blockSignals(True)
        try:
            for row in rows:
                if is_dataclass(row):
                    row = asdict(row)
                if isinstance(row, dict):
                    source = (
                        row.get("row_number", row.get("source_row", "")),
                        row.get("test_case", row.get("test_case_id", "")),
                        row.get("action", row.get("description", "")),
                        row.get("variable", row.get("signal", "")),
                        row.get(
                            "expected_value",
                            row.get("expected", row.get("expected_result", "")),
                        ),
                        row.get("unit", ""),
                        row.get("notes", row.get("description", "")),
                    )
                elif isinstance(row, (list, tuple)):
                    source = tuple(row)[: len(self.DEMO_HEADERS)]
                else:
                    source = (
                        getattr(row, "row_number", getattr(row, "source_row", "")),
                        getattr(row, "test_case", getattr(row, "test_case_id", "")),
                        getattr(row, "action", getattr(row, "description", "")),
                        getattr(row, "variable", getattr(row, "signal", "")),
                        getattr(row, "expected_value", getattr(row, "expected", "")),
                        getattr(row, "unit", ""),
                        getattr(row, "notes", ""),
                    )
                padded = list(source) + [""] * (len(self.DEMO_HEADERS) - len(source))
                items = [
                    QStandardItem(str(value)) for value in padded[: len(self.DEMO_HEADERS)]
                ]
                try:
                    items[0].setData(int(padded[0]), Qt.ItemDataRole.DisplayRole)
                except (TypeError, ValueError):
                    pass
                case_id = ""
                worksheet = ""
                if isinstance(row, dict):
                    case_id = str(row.get("test_case_id", row.get("test_case", "")) or "")
                    worksheet = str(row.get("worksheet", row.get("variable", "")) or "")
                else:
                    case_id = str(
                        getattr(row, "test_case_id", getattr(row, "test_case", "")) or ""
                    )
                    worksheet = str(
                        getattr(row, "worksheet", getattr(row, "variable", "")) or ""
                    )
                items[0].setData(case_id, Qt.ItemDataRole.UserRole)
                items[0].setData(worksheet, Qt.ItemDataRole.UserRole + 1)
                for item in items:
                    item.setEditable(False)
                self.source_model.appendRow(items)
        finally:
            self.source_model.blockSignals(False)
            self.source_model.layoutChanged.emit()

    def _browse_demo(self) -> None:
        workbook = getattr(self.state, "workbook_name", "BMS_Test_Procedures_LB_6B_CR7.xlsx")
        accuracy = getattr(self.state, "accuracy_percent", None)
        message = (
            f"Loaded real customer input: {workbook}. "
            "Default selection: Impact Response cases TC_ImpactResponse_001–010 for live Qwen → TC2."
        )
        if accuracy is not None:
            message += f" Measured accuracy vs TC2.xlsx: {float(accuracy):.2f}%."
        _toast(self.state, message, "info")

    def _filter_preview(self, text: str) -> None:
        self.proxy.setFilterFixedString(text)
        self._update_preview_count()

    def _update_preview_count(self) -> None:
        if not hasattr(self, "proxy") or not hasattr(self, "preview_count"):
            return
        visible = self.proxy.rowCount()
        total = self.source_model.rowCount()
        self.preview_count.setText(f"{visible} of {total} rows shown")

    def _is_live_bms(self) -> bool:
        return getattr(self.state, "workspace_mode", "demo") in {"bms", "gold"}

    def _selected_sheet_name(self) -> str | None:
        if not hasattr(self, "sheet_combo") or self.sheet_combo.count() == 0:
            return None
        if not self._is_live_bms():
            return None
        text = str(self.sheet_combo.currentText() or "").strip()
        return text or None

    def _range_mode_changed(self, enabled: bool) -> None:
        self.start_spin.setEnabled(enabled)
        self.end_spin.setEnabled(enabled)
        sheet_visible = enabled and self._is_live_bms()
        self.sheet_combo.setEnabled(sheet_visible)
        for widget in (
            self.sheet_label,
            self.sheet_combo,
            self.start_label,
            self.start_spin,
            self.end_label,
            self.end_spin,
        ):
            if widget in {self.sheet_label, self.sheet_combo}:
                widget.setVisible(sheet_visible)
            else:
                widget.setVisible(enabled)
        self._update_selection_summary()

    def _sync_sheet_combo(self) -> None:
        rows = list(getattr(self.state, "source_rows", []))
        sheets = sorted(
            {
                str(getattr(row, "worksheet", "") or "").strip()
                for row in rows
                if str(getattr(row, "worksheet", "") or "").strip()
            }
        )
        live = self._is_live_bms()
        previous = self.sheet_combo.currentText() if self.sheet_combo.count() else ""
        self.sheet_combo.blockSignals(True)
        self.sheet_combo.clear()
        if live and sheets:
            self.sheet_combo.addItems(sheets)
            preferred = "Impact Response"
            if previous in sheets:
                self.sheet_combo.setCurrentText(previous)
            elif preferred in sheets:
                self.sheet_combo.setCurrentText(preferred)
            else:
                self.sheet_combo.setCurrentIndex(0)
        self.sheet_combo.blockSignals(False)
        sheet_visible = live and self.range_radio.isChecked()
        self.sheet_label.setVisible(sheet_visible)
        self.sheet_combo.setVisible(sheet_visible)
        self.sheet_combo.setEnabled(sheet_visible)

    def _sheet_selection_changed(self, *_: Any) -> None:
        self._sync_range_bounds(reset_range=False)
        self._update_selection_summary()

    def _rows_for_range_scope(self) -> list[Any]:
        rows = list(getattr(self.state, "source_rows", []))
        sheet = self._selected_sheet_name()
        if sheet is None:
            return rows
        return [
            row
            for row in rows
            if str(getattr(row, "worksheet", "") or "").strip() == sheet
        ]

    def _sync_range_bounds(self, *, reset_range: bool = False) -> None:
        rows = self._rows_for_range_scope()
        if not rows:
            return
        numbers = [
            int(getattr(row, "row_number", index + 1)) for index, row in enumerate(rows)
        ]
        low, high = min(numbers), max(numbers)
        self.start_spin.setRange(low, high)
        self.end_spin.setRange(low, high)
        if reset_range:
            self.start_spin.setValue(low)
            self.end_spin.setValue(high)
        else:
            self.start_spin.setValue(min(max(self.start_spin.value(), low), high))
            self.end_spin.setValue(min(max(self.end_spin.value(), low), high))

    def _sync_row_controls(self, *, reset_range: bool = False) -> None:
        rows = list(getattr(self.state, "source_rows", []))
        count = len(rows)
        if not rows:
            return
        self._sync_sheet_combo()
        self._sync_range_bounds(reset_range=reset_range)
        live_mode = self._is_live_bms()
        workbook = str(getattr(self.state, "workbook_name", "workbook"))
        worksheet = self._selected_sheet_name() or str(
            getattr(self.state, "worksheet_name", "sheet")
        )
        if live_mode:
            detail = f"{workbook} · {worksheet} · {count} BMS cases"
            self.preview_detail.setText(
                f"Read-only preview · {count} BMS cases from {workbook}"
            )
        else:
            detail = f"{workbook} · {worksheet} · {count} populated rows"
            self.preview_detail.setText(
                f"Read-only preview · {count} populated rows from {workbook}"
            )
        self.sample_drop.set_workspace_copy(live=live_mode, detail=detail)
        accuracy = getattr(self.state, "accuracy_percent", None)
        if "File" in getattr(self, "meta_labels", {}):
            self.meta_labels["File"].setText(workbook)
            if "Selected sheet" in self.meta_labels:
                self.meta_labels["Selected sheet"].setText(worksheet)
            if "Populated rows" in self.meta_labels:
                self.meta_labels["Populated rows"].setText(
                    f"{count} BMS cases" if live_mode else f"{count} populated rows"
                )
            if "Structure" in self.meta_labels and live_mode and accuracy is not None:
                self.meta_labels["Structure"].setText(
                    f"Accuracy vs TC2.xlsx · {float(accuracy):.2f}%"
                )

    def _refresh_from_state(self, *_: Any) -> None:
        rows = getattr(self.state, "source_rows", None)
        if rows:
            self._populate_rows(list(rows))
            # Keep the operator's range/highlight selection; only refresh bounds + copy.
            self._sync_row_controls(reset_range=False)
            self._update_selection_summary()
            self._update_preview_count()

    def _reset_controls(self) -> None:
        if self._is_live_bms():
            self.range_radio.setChecked(True)
        else:
            self.all_rows_radio.setChecked(True)
        self._populate_rows(list(getattr(self.state, "source_rows", [])))
        self._sync_row_controls(reset_range=True)
        self._prime_bms_range_selection()
        self.search.clear()
        self._update_preview_count()
        self.table.clearSelection()
        self.table.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        self._update_selection_summary()

    def _preview_mode_changed(self, enabled: bool) -> None:
        if enabled:
            self.start_spin.setEnabled(False)
            self.end_spin.setEnabled(False)
        self._update_selection_summary()

    def _preview_selection_changed(self, *_: Any) -> None:
        self._update_selection_summary()

    def _selected_preview_rows(self) -> list[int]:
        if not hasattr(self, "table") or self.table.selectionModel() is None:
            return []
        rows: list[int] = []
        for proxy_index in self.table.selectionModel().selectedRows(0):
            source_index = self.proxy.mapToSource(proxy_index)
            value = self.source_model.data(source_index, Qt.ItemDataRole.DisplayRole)
            try:
                rows.append(int(value))
            except (TypeError, ValueError):
                continue
        return sorted(set(rows))

    def _selected_preview_case_ids(self) -> list[str]:
        if not hasattr(self, "table") or self.table.selectionModel() is None:
            return []
        case_ids: list[str] = []
        for proxy_index in self.table.selectionModel().selectedRows(0):
            source_index = self.proxy.mapToSource(proxy_index)
            item = self.source_model.itemFromIndex(source_index)
            if item is None:
                continue
            case_id = str(item.data(Qt.ItemDataRole.UserRole) or "").strip()
            if case_id:
                case_ids.append(case_id)
        # Preserve highlight order while dropping duplicates.
        return list(dict.fromkeys(case_ids))

    def _update_selection_summary(self, *_: Any) -> None:
        live = self._is_live_bms()
        if self.preview_rows_radio.isChecked():
            if live:
                selected_preview = self._selected_preview_case_ids()
                count = len(selected_preview)
                label = "case" if count == 1 else "cases"
                detail = (
                    f"Highlighted preview · {', '.join(selected_preview[:4])}"
                    + (f" +{count - 4} more" if count > 4 else "")
                    if count
                    else "No preview rows selected"
                )
            else:
                selected_preview = self._selected_preview_rows()
                count = len(selected_preview)
                label = "row" if count == 1 else "rows"
                if count <= 5:
                    row_text = ", ".join(str(row) for row in selected_preview)
                else:
                    row_text = (
                        ", ".join(str(row) for row in selected_preview[:4])
                        + f" +{count - 4} more"
                    )
                detail = (
                    f"Test Cases sheet · Excel rows {row_text}"
                    if count
                    else "No preview rows selected"
                )
            valid = count > 0
            self.selection_count.setText(
                f"{count} highlighted {label}" if valid else "Highlight at least one preview row"
            )
            self.selection_detail.setText(detail)
            self.selection_count.setProperty("status", "success" if valid else "danger")
            self.apply_button.setText(
                f"Use {count} highlighted {label}  →" if valid else "Select preview rows"
            )
            self.apply_button.setEnabled(valid)
            return

        scoped_rows = self._rows_for_range_scope()
        sheet = self._selected_sheet_name() or str(
            getattr(self.state, "worksheet_name", "Test Cases")
        )
        if not self.range_radio.isChecked():
            count = len(getattr(self.state, "source_rows", []) or [])
            self.selection_count.setText(
                f"{count} {'cases' if live else 'rows'} selected"
            )
            self.selection_count.setProperty("status", "success")
            self.selection_detail.setText(
                f"{sheet} · all populated {'cases' if live else 'rows'}"
                if not live
                else f"All procedure sheets · {count} BMS cases"
            )
            self.apply_button.setText(
                f"Use all {count} {'cases' if live else 'rows'}  →"
            )
            self.apply_button.setEnabled(count > 0)
            return

        start, end = self.start_spin.value(), self.end_spin.value()
        valid = end >= start
        matching = [
            row
            for row in scoped_rows
            if valid
            and start <= int(getattr(row, "row_number", -1)) <= end
        ]
        count = len(matching)
        unit = "case" if live and count == 1 else ("cases" if live else ("row" if count == 1 else "rows"))
        self.selection_count.setText(
            f"{count} {unit} selected" if valid else "Choose a valid row range"
        )
        self.selection_count.setProperty("status", "success" if valid and count else "danger")
        self.selection_detail.setText(
            f"{sheet} · Excel rows {start}–{end}"
            if valid
            else "Choose a valid row range"
        )
        if hasattr(self, "apply_button"):
            self.apply_button.setText(
                f"Use {count} {unit}  →" if valid and count else "Fix row range"
            )
            self.apply_button.setEnabled(valid and count > 0)

    def _apply_selection(self) -> None:
        if self.range_radio.isChecked() and self.end_spin.value() < self.start_spin.value():
            _toast(self.state, "End row must be greater than or equal to start row.", "error")
            return
        if self.range_radio.isChecked():
            worksheet = self._selected_sheet_name()
            if self._is_live_bms() and not worksheet:
                _toast(self.state, "Choose a procedure sheet for the row range.", "error")
                return
            self.state.set_selected_rows(
                range(self.start_spin.value(), self.end_spin.value() + 1),
                mode="range",
                worksheet=worksheet,
            )
        elif self.preview_rows_radio.isChecked():
            if self._is_live_bms():
                selected = self._selected_preview_case_ids()
                if not selected:
                    _toast(self.state, "Highlight at least one source preview row.", "error")
                    return
                self.state.set_selected_case_ids(selected, mode="highlighted")
            else:
                selected = self._selected_preview_rows()
                if not selected:
                    _toast(self.state, "Highlight at least one source preview row.", "error")
                    return
                self.state.set_selected_rows(selected, mode="highlighted")
        else:
            total = len(getattr(self.state, "source_rows", []) or [])
            if self._is_live_bms() and total > 5:
                answer = QMessageBox.question(
                    self,
                    "Convert all BMS cases?",
                    (
                        f"This selects all {total} cases across every procedure sheet.\n\n"
                        "A live Qwen Convert of that many cases can take many hours.\n"
                        "For demos, use a Procedure sheet row range (e.g. Impact Response 12–12).\n\n"
                        "Select all cases anyway?"
                    ),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if answer != QMessageBox.StandardButton.Yes:
                    return
            self.state.set_all_rows_selected(True)
        live_mode = self._is_live_bms()
        _toast(
            self.state,
            (
                f"{self.selection_count.text()} ready for Convert."
                if live_mode
                else f"{self.selection_count.text()} ready for the guided workflow."
            ),
            "success",
        )

    def _confirm_and_continue(self) -> None:
        """Apply the selection and advance through the guided workflow."""
        if self.range_radio.isChecked() and self.end_spin.value() < self.start_spin.value():
            self._apply_selection()
            return
        self._apply_selection()
        navigation = getattr(self.state, "navigation_requested", None)
        if navigation is not None and hasattr(navigation, "emit"):
            navigation.emit("configuration")
