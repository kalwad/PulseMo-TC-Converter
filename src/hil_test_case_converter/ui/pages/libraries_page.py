"""Approved function and signal-library browser."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QSortFilterProxyModel, Qt
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QSplitter,
    QTableView,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..components import Card, PageHeader, StatusBadge, make_button, make_label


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


class LibrariesPage(QWidget):
    """Choose the controlled vocabulary available to the converter."""

    FUNCTIONS = [
        {
            "name": "xILInit",
            "purpose": "Prepare the HIL bench before the test starts.",
            "permission": "System",
            "aliases": "initialize, setup, begin",
            "type": "Lifecycle",
            "units": "Not applicable",
            "range": "No parameters",
            "compatibility": "All benches · TC1",
            "source": "xIL Core Library v1.0",
            "signature": "xILInit()",
        },
        {
            "name": "xILRevertAll",
            "purpose": "Release every signal override at the end of a test.",
            "permission": "Write",
            "aliases": "restore all, reset all, cleanup",
            "type": "Lifecycle",
            "units": "Not applicable",
            "range": "No parameters",
            "compatibility": "All benches · TC1",
            "source": "xIL Core Library v1.0",
            "signature": "xILRevertAll()",
        },
        {
            "name": "xILRead",
            "purpose": "Read the current value of a measurement signal.",
            "permission": "Read",
            "aliases": "measure, sample, acquire",
            "type": "Measurement",
            "units": "Depends on the signal",
            "range": "Defined by the selected signal",
            "compatibility": "BMS · VCU · Generic xIL",
            "source": "xIL Signal Library v2.4",
            "signature": "xILRead(P1=signal)",
        },
        {
            "name": "xILReadCompare",
            "purpose": "Read a signal and check it against the expected result.",
            "permission": "Read",
            "aliases": "verify, expect, assert, compare",
            "type": "Validation",
            "units": "Depends on the signal",
            "range": "P2 operator · P3 target · P4 tolerance",
            "compatibility": "BMS · VCU · Generic xIL",
            "source": "xIL Signal Library v2.4",
            "signature": "xILReadCompare(P1, P2, P3, P4, P5)",
        },
        {
            "name": "xILWrite",
            "purpose": "Temporarily set a writable stimulation signal.",
            "permission": "Write",
            "aliases": "set, force, stimulate, command",
            "type": "Stimulation",
            "units": "Depends on the signal",
            "range": "Signal minimum to maximum",
            "compatibility": "BMS · VCU · Generic xIL",
            "source": "xIL Signal Library v2.4",
            "signature": "xILWrite(P1=signal, P2=value)",
        },
        {
            "name": "xILRevert",
            "purpose": "Release one overridden signal and restore its normal value.",
            "permission": "Write",
            "aliases": "release, restore, clear override",
            "type": "Stimulation",
            "units": "Not applicable",
            "range": "P1 must be a writable signal",
            "compatibility": "BMS · VCU · Generic xIL",
            "source": "xIL Signal Library v2.4",
            "signature": "xILRevert(P1=signal)",
        },
        {
            "name": "wait",
            "purpose": "Pause the test for a specific number of milliseconds.",
            "permission": "System",
            "aliases": "delay, pause, settle",
            "type": "Timing",
            "units": "ms",
            "range": "0 to 3,600,000 ms",
            "compatibility": "All benches · TC1",
            "source": "TC1 Standard Functions",
            "signature": "wait(P1=milliseconds)",
        },
        {
            "name": "empty",
            "purpose": "Keep an intentionally unused row in the TC1 template.",
            "permission": "System",
            "aliases": "blank, no-op, unused",
            "type": "Template",
            "units": "Not applicable",
            "range": "No parameters",
            "compatibility": "TC1 only",
            "source": "TC1 Standard Functions",
            "signature": "empty()",
        },
    ]

    VARIABLE_CATEGORIES = [
        ("Power supply & wake-up", 46),
        ("Pack measurements", 118),
        ("Cell voltage & temperature", 164),
        ("Contactors & precharge", 52),
        ("HV interlock (HVIL)", 28),
        ("Isolation monitoring (LOI)", 21),
        ("Crash & safety", 18),
        ("Thermal management", 32),
        ("Diagnostics & DTC", 29),
        ("CAN / network state", 15),
    ]

    def __init__(self, state: Any) -> None:
        super().__init__()
        self.state = state
        self._updating_functions = False
        self.setObjectName("librariesPage")
        self.setProperty("role", "page")

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(12)

        self.header = PageHeader(
            "Libraries",
            "Choose the approved actions and signal groups available to conversion.",
        )
        root.addWidget(self.header)

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.setAccessibleName("Library type")
        self.tabs.addTab(self._build_functions_tab(), "Step functions · 8")
        self.tabs.addTab(self._build_variables_tab(), "BMS signal groups · 523")
        root.addWidget(self.tabs, 1)

        _connect_state(self.state, self._refresh_from_state)
        reset_signal = getattr(self.state, "reset_completed", None)
        if reset_signal is not None:
            reset_signal.connect(self._reset_library_controls)
        self.function_table.selectRow(0)
        self._show_function(0)
        self._update_category_summary()

    def _build_functions_tab(self) -> QWidget:
        tab = QWidget()
        layout = QHBoxLayout(tab)
        layout.setContentsMargins(0, 10, 0, 0)
        layout.setSpacing(0)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.setProperty("role", "contentSplitter")
        splitter.addWidget(self._build_function_card())
        splitter.addWidget(self._build_inspector_card())
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([620, 390])
        layout.addWidget(splitter)
        return tab

    def _build_function_card(self) -> QFrame:
        card = Card(margins=(16, 14, 16, 14), spacing=10)

        bms_mode = getattr(self.state, "workspace_mode", "") == "bms"
        heading = QHBoxLayout()
        title = make_label(
            "Approved TC2 step functions" if bms_mode else "Approved TC1 step functions",
            "sectionTitle",
        )
        title.setToolTip(
            "Select a row to see when the function is appropriate."
        )
        title.setAccessibleDescription(title.toolTip())
        heading.addWidget(title, 1)
        function_list_badge = StatusBadge(
            "TC2 FUNCTION LIST" if bms_mode else "TC1 FUNCTION LIST",
            "neutral",
        )
        function_list_badge.setToolTip(
            "Company-approved xIL functions used by live BMS → TC2 conversion."
            if bms_mode
            else "The supplied template keeps its protected function list in cells O7:O16."
        )
        heading.addWidget(function_list_badge)
        card.layout_.addLayout(heading)

        self.global_search = QLineEdit()
        self.global_search.setPlaceholderText("Search by function, purpose, or access…")
        self.global_search.setClearButtonEnabled(True)
        self.global_search.setProperty("role", "search")
        self.global_search.setAccessibleName("Search approved step functions")
        self.global_search.textChanged.connect(self._filter_functions)
        card.layout_.addWidget(self.global_search)

        controls = QHBoxLayout()
        controls.setSpacing(8)
        self.function_enabled_badge = StatusBadge("8 OF 8 ENABLED", "success")
        controls.addWidget(self.function_enabled_badge)
        controls.addStretch(1)
        enable_all = make_button("Enable all", "secondary")
        enable_all.setProperty("role", "compact")
        enable_all.setToolTip(
            "Allow all approved TC2 functions for conversion."
            if getattr(self.state, "workspace_mode", "") == "bms"
            else "Allow all eight TC1 functions for the demo conversion."
        )
        enable_all.clicked.connect(lambda: self._set_all_functions(True))
        clear_all = make_button("Clear", "ghost")
        clear_all.setProperty("role", "compact")
        clear_all.setToolTip("Disable every function so the empty-scope warning can be reviewed.")
        clear_all.clicked.connect(lambda: self._set_all_functions(False))
        controls.addWidget(enable_all)
        controls.addWidget(clear_all)
        card.layout_.addLayout(controls)

        self.function_model = QStandardItemModel(0, 4, self)
        self.function_model.setHorizontalHeaderLabels(
            ["Enabled", "Function", "Use", "Access"]
        )
        self._function_definitions = self._state_function_definitions()
        self._populate_function_model()
        self.function_model.itemChanged.connect(self._function_check_changed)

        self.function_proxy = QSortFilterProxyModel(self)
        self.function_proxy.setSourceModel(self.function_model)
        self.function_proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.function_proxy.setFilterKeyColumn(-1)

        self.function_table = QTableView()
        self.function_table.setProperty("role", "dataTable")
        self.function_table.setModel(self.function_proxy)
        self.function_table.setAlternatingRowColors(True)
        self.function_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.function_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.function_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.function_table.verticalHeader().hide()
        self.function_table.verticalHeader().setDefaultSectionSize(32)
        self.function_table.horizontalHeader().setHighlightSections(False)
        self.function_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Fixed
        )
        self.function_table.setColumnWidth(0, 106)
        self.function_table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch
        )
        self.function_table.setColumnHidden(2, True)
        self.function_table.horizontalHeader().setSectionResizeMode(
            3, QHeaderView.ResizeMode.ResizeToContents
        )
        self.function_table.setAccessibleName(
            "Approved TC2 function library"
            if getattr(self.state, "workspace_mode", "") == "bms"
            else "Approved TC1 function library"
        )
        self.function_table.selectionModel().currentRowChanged.connect(
            lambda current, _previous: self._show_function(
                self.function_proxy.mapToSource(current).row()
            )
        )
        card.layout_.addWidget(self.function_table, 1)

        footer = QHBoxLayout()
        self.function_count_label = make_label(
            f"{len(self._function_definitions)} approved functions", "caption"
        )
        footer.addWidget(self.function_count_label)
        footer.addStretch(1)
        card.layout_.addLayout(footer)
        return card

    def _build_inspector_card(self) -> QFrame:
        card = Card(role="softCard", margins=(17, 14, 17, 14), spacing=9)

        top = QHBoxLayout()
        label_box = QVBoxLayout()
        label_box.setSpacing(2)
        label_box.addWidget(make_label("FUNCTION DETAILS", "eyebrow"))
        self.inspector_name = make_label("xILInit", "title")
        label_box.addWidget(self.inspector_name)
        top.addLayout(label_box, 1)
        self.access_badge = StatusBadge("SYSTEM", "neutral")
        top.addWidget(self.access_badge)
        card.layout_.addLayout(top)

        self.inspector_purpose = make_label("", "body", word_wrap=True)
        card.layout_.addWidget(self.inspector_purpose)

        signature_label = make_label(
            "TC2 FORMAT"
            if getattr(self.state, "workspace_mode", "") == "bms"
            else "TC1 FORMAT",
            "fieldLabel",
        )
        self.signature = make_label("", "codeBlock", word_wrap=True)
        self.signature.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        card.layout_.addWidget(signature_label)
        card.layout_.addWidget(self.signature)

        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setProperty("role", "divider")
        card.layout_.addWidget(divider)

        self.function_details_toggle = QToolButton()
        self.function_details_toggle.setText("More details")
        self.function_details_toggle.setProperty("role", "disclosure")
        self.function_details_toggle.setCheckable(True)
        self.function_details_toggle.setArrowType(Qt.ArrowType.RightArrow)
        self.function_details_toggle.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        )
        card.layout_.addWidget(
            self.function_details_toggle, 0, Qt.AlignmentFlag.AlignLeft
        )

        self.function_details_panel = QWidget()
        details_grid = QGridLayout(self.function_details_panel)
        details_grid.setContentsMargins(0, 0, 0, 0)
        details_grid.setHorizontalSpacing(14)
        details_grid.setVerticalSpacing(8)
        self.details: dict[str, QLabel] = {}
        definitions = (
            ("aliases", "Source words it recognizes"),
            ("type", "Step type"),
            ("units", "Units"),
            ("range", "Allowed values"),
            ("permission", "Signal access"),
            ("compatibility", "Compatible with"),
            ("source", "Definition source"),
        )
        for row, (key, caption) in enumerate(definitions):
            label = make_label(caption, "fieldLabel")
            value = make_label("", "body", word_wrap=True)
            value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            details_grid.addWidget(label, row, 0, Qt.AlignmentFlag.AlignTop)
            details_grid.addWidget(value, row, 1)
            self.details[key] = value
        details_grid.setColumnStretch(1, 1)
        self.function_details_panel.hide()
        card.layout_.addWidget(self.function_details_panel)

        def toggle_details(opened: bool) -> None:
            self.function_details_panel.setVisible(opened)
            self.function_details_toggle.setArrowType(
                Qt.ArrowType.DownArrow if opened else Qt.ArrowType.RightArrow
            )

        self.function_details_toggle.toggled.connect(toggle_details)
        card.layout_.addStretch(1)
        return card

    def _build_variables_tab(self) -> QWidget:
        tab = QWidget()
        layout = QHBoxLayout(tab)
        layout.setContentsMargins(0, 10, 0, 0)
        layout.setSpacing(0)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.setProperty("role", "contentSplitter")
        splitter.addWidget(self._build_category_card())
        splitter.addWidget(self._build_selection_card())
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([620, 390])
        layout.addWidget(splitter)
        return tab

    def _build_category_card(self) -> QFrame:
        card = Card(margins=(16, 14, 16, 14), spacing=10)

        heading = QHBoxLayout()
        title = make_label("Available signal groups", "sectionTitle")
        title.setToolTip(
            "Uncheck a group to keep its signals out of conversion suggestions."
        )
        title.setAccessibleDescription(title.toolTip())
        heading.addWidget(title, 1)
        card.layout_.addLayout(heading)

        search_row = QHBoxLayout()
        self.category_search = QLineEdit()
        self.category_search.setPlaceholderText("Filter signal groups…")
        self.category_search.setClearButtonEnabled(True)
        self.category_search.setProperty("role", "search")
        self.category_search.textChanged.connect(self._filter_categories)
        search_row.addWidget(self.category_search, 1)
        select_all = make_button("Select all", "secondary")
        select_all.setProperty("role", "compact")
        select_all.clicked.connect(lambda: self._set_all_categories(Qt.CheckState.Checked))
        clear = make_button("Clear", "ghost")
        clear.setProperty("role", "compact")
        clear.clicked.connect(lambda: self._set_all_categories(Qt.CheckState.Unchecked))
        search_row.addWidget(select_all)
        search_row.addWidget(clear)
        card.layout_.addLayout(search_row)

        self.category_list = QListWidget()
        self.category_list.setProperty("role", "checkList")
        self.category_list.setAlternatingRowColors(True)
        self.category_list.setAccessibleName("Selectable BMS signal groups")
        for caption, count in self.VARIABLE_CATEGORIES:
            item = QListWidgetItem(f"{caption}   ·   {count} signals")
            item.setData(Qt.ItemDataRole.UserRole, caption)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked)
            self.category_list.addItem(item)
        self.category_list.itemChanged.connect(self._update_category_summary)
        card.layout_.addWidget(self.category_list, 1)
        return card

    def _build_selection_card(self) -> QFrame:
        card = Card(role="softCard", margins=(17, 14, 17, 14), spacing=11)
        title = make_label("Conversion signal scope", "sectionTitle")
        title.setToolTip(
            "Presets change only the checked signal groups for this conversion session."
        )
        title.setAccessibleDescription(title.toolTip())
        card.layout_.addWidget(title)

        preset_label = make_label("QUICK PRESET", "fieldLabel")
        self.preset = QComboBox()
        self.preset.addItems(
            ["BMS Full Library", "BMS Safety Validation", "Measurement Only"]
        )
        self.preset.currentTextChanged.connect(self._apply_preset)
        card.layout_.addWidget(preset_label)
        card.layout_.addWidget(self.preset)

        summary_panel = QFrame()
        summary_panel.setProperty("role", "accentPanel")
        summary_layout = QVBoxLayout(summary_panel)
        summary_layout.setContentsMargins(14, 12, 14, 12)
        summary_layout.setSpacing(3)
        self.category_metric = make_label("523", "metricValue")
        summary_layout.addWidget(self.category_metric)
        summary_layout.addWidget(make_label("signals available to conversion", "metricLabel"))
        self.category_summary = make_label("10 of 10 groups enabled", "caption")
        summary_layout.addWidget(self.category_summary)
        card.layout_.addWidget(summary_panel)

        self.selection_explanation = make_label(
            "The converter may propose power, pack, cell, contactor, safety, thermal, "
            "diagnostic, and network signals.",
            "body",
            word_wrap=True,
        )
        self.selection_explanation.hide()
        card.layout_.addStretch(1)

        save = make_button("Use this selection", "primary")
        save.clicked.connect(
            lambda: _toast(
                self.state,
                (
                    "Signal-group selection saved for this session."
                    if getattr(self.state, "workspace_mode", "") == "bms"
                    else "Signal-group selection saved for this workspace session."
                ),
                "success",
            )
        )
        card.layout_.addWidget(save)
        return card

    def _state_function_definitions(self) -> list[dict[str, Any]]:
        definitions = getattr(self.state, "library_definitions", None)
        if not definitions:
            return [{**item, "enabled": True} for item in self.FUNCTIONS]

        result: list[dict[str, Any]] = []
        for definition in definitions:
            parameters = tuple(getattr(definition, "parameters", ()) or ())
            name = str(getattr(definition, "name", "Function"))
            signature = f"{name}({', '.join(parameters)})" if parameters else f"{name}()"
            permissions = tuple(getattr(definition, "permissions", ()) or ())
            compatibility = tuple(getattr(definition, "compatibility", ()) or ())
            aliases = tuple(getattr(definition, "aliases", ()) or ())
            result.append(
                {
                    "name": name,
                    "purpose": str(getattr(definition, "description", "Approved function")),
                    "permission": ", ".join(permissions) or "Use",
                    "aliases": ", ".join(aliases) or "No aliases",
                    "type": str(getattr(definition, "data_type", "Command")),
                    "units": str(getattr(definition, "units", "Not applicable")),
                    "range": str(
                        getattr(definition, "range_label", "Defined by the selected signal")
                    ),
                    "compatibility": " · ".join(compatibility) or "HIL",
                    "source": str(
                        getattr(definition, "source", "Standard Function Library v1.0")
                    ),
                    "signature": signature,
                    "enabled": bool(getattr(definition, "enabled", True)),
                }
            )
        return result

    def _populate_function_model(self) -> None:
        self._updating_functions = True
        self.function_model.blockSignals(True)
        self.function_model.removeRows(0, self.function_model.rowCount())
        for entry in self._function_definitions:
            enabled = QStandardItem("Allowed" if entry["enabled"] else "Off")
            enabled.setCheckable(True)
            enabled.setCheckState(
                Qt.CheckState.Checked
                if entry["enabled"]
                else Qt.CheckState.Unchecked
            )
            enabled.setData(entry["name"], Qt.ItemDataRole.UserRole)
            row = [
                enabled,
                QStandardItem(entry["name"]),
                QStandardItem(entry["type"]),
                QStandardItem(entry["permission"]),
            ]
            for item in row:
                item.setEditable(False)
            self.function_model.appendRow(row)
        self.function_model.blockSignals(False)
        self._updating_functions = False
        self._update_function_summary()

    def _function_check_changed(self, item: QStandardItem) -> None:
        if self._updating_functions or item.column() != 0:
            return
        name = str(item.data(Qt.ItemDataRole.UserRole) or "")
        enabled = item.checkState() == Qt.CheckState.Checked
        item.setText("Allowed" if enabled else "Off")
        setter = getattr(self.state, "set_function_enabled", None)
        if callable(setter):
            setter(name, enabled)
        else:
            for definition in getattr(self.state, "library_definitions", []):
                if getattr(definition, "name", "") == name:
                    definition.enabled = enabled
        self._update_function_summary()

    def _set_all_functions(self, enabled: bool) -> None:
        setter = getattr(self.state, "set_all_functions_enabled", None)
        if callable(setter):
            setter(enabled)
        else:
            for definition in getattr(self.state, "library_definitions", []):
                definition.enabled = enabled
        self._function_definitions = self._state_function_definitions()
        self._populate_function_model()
        if self.function_proxy.rowCount():
            self.function_table.selectRow(0)
        _toast(
            self.state,
            (
                "All approved functions enabled for conversion."
                if getattr(self.state, "workspace_mode", "") == "bms"
                else "All TC1 functions enabled for the demo preflight."
                if enabled
                else "All functions disabled. Conversion will remain blocked until one is enabled."
            ),
            "success" if enabled else "warning",
        )

    def _update_function_summary(self) -> None:
        if not hasattr(self, "function_enabled_badge"):
            return
        total = len(self._function_definitions)
        enabled = sum(bool(item.get("enabled", True)) for item in self._function_definitions)
        self.function_enabled_badge.set_status(
            "success" if enabled == total else "warning" if enabled else "danger",
            f"{enabled} OF {total} ENABLED",
        )
        shown = self.function_proxy.rowCount() if hasattr(self, "function_proxy") else total
        if hasattr(self, "function_count_label"):
            self.function_count_label.setText(
                f"{enabled} enabled · {shown} of {total} shown"
            )
        if self.tabs.count():
            self.tabs.setTabText(0, f"Step functions · {enabled}/{total}")

    def _filter_functions(self, text: str) -> None:
        self.function_proxy.setFilterFixedString(text)
        self._update_function_summary()
        if self.function_proxy.rowCount():
            self.function_table.selectRow(0)

    def _filter_categories(self, text: str) -> None:
        needle = text.casefold().strip()
        for index in range(self.category_list.count()):
            item = self.category_list.item(index)
            item.setHidden(needle not in item.text().casefold())

    def _set_all_categories(self, state: Qt.CheckState) -> None:
        self.category_list.blockSignals(True)
        for index in range(self.category_list.count()):
            self.category_list.item(index).setCheckState(state)
        self.category_list.blockSignals(False)
        self._update_category_summary()

    def _apply_preset(self, preset: str) -> None:
        if not hasattr(self, "category_list"):
            return
        if preset == "Measurement Only":
            enabled = {
                "Pack measurements",
                "Cell voltage & temperature",
                "Isolation monitoring (LOI)",
                "Thermal management",
            }
        elif preset == "BMS Safety Validation":
            enabled = {
                "Power supply & wake-up",
                "Pack measurements",
                "Contactors & precharge",
                "HV interlock (HVIL)",
                "Isolation monitoring (LOI)",
                "Crash & safety",
                "Diagnostics & DTC",
            }
        else:
            enabled = {caption for caption, _ in self.VARIABLE_CATEGORIES}

        self.category_list.blockSignals(True)
        for index in range(self.category_list.count()):
            item = self.category_list.item(index)
            item.setCheckState(
                Qt.CheckState.Checked
                if item.data(Qt.ItemDataRole.UserRole) in enabled
                else Qt.CheckState.Unchecked
            )
        self.category_list.blockSignals(False)
        self._update_category_summary()
        _toast(self.state, f"{preset} preset applied.", "success")

    def _update_category_summary(self, *_: Any) -> None:
        if not hasattr(self, "category_list"):
            return
        checked_names = [
            self.category_list.item(index).data(Qt.ItemDataRole.UserRole)
            for index in range(self.category_list.count())
            if self.category_list.item(index).checkState() == Qt.CheckState.Checked
        ]
        count_lookup = dict(self.VARIABLE_CATEGORIES)
        signal_count = sum(count_lookup.get(str(name), 0) for name in checked_names)
        self.category_metric.setText(str(signal_count))
        self.category_summary.setText(
            f"{len(checked_names)} of {self.category_list.count()} groups enabled"
        )
        if checked_names:
            visible_names = ", ".join(str(name) for name in checked_names[:4])
            suffix = (
                f", and {len(checked_names) - 4} more"
                if len(checked_names) > 4
                else ""
            )
            self.selection_explanation.setText(
                f"The converter may propose signals from {visible_names}{suffix}."
            )
        else:
            self.selection_explanation.setText(
                "No signal groups are enabled. Conversion suggestions would not have a "
                "valid signal vocabulary."
            )
        setter = getattr(self.state, "set_variable_selection", None)
        if callable(setter):
            setter((str(name) for name in checked_names), signal_count)
        self.tabs.setTabText(
            1,
            f"BMS signal groups · {signal_count}/{sum(count_lookup.values())}",
        )

    def _show_function(self, source_row: int) -> None:
        if not 0 <= source_row < len(self._function_definitions):
            return
        definition = self._function_definitions[source_row]
        self.inspector_name.setText(definition["name"])
        self.inspector_purpose.setText(definition["purpose"])
        self.signature.setText(definition["signature"])
        permission = definition["permission"]
        if not definition.get("enabled", True):
            self.access_badge.set_status("danger", "DISABLED")
        else:
            self.access_badge.set_status(
                "warning"
                if "Write" in permission
                else "info"
                if "Read" in permission
                else "neutral",
                permission.upper(),
            )
        for key, label in self.details.items():
            label.setText(definition[key])

    def _refresh_from_state(self, *_: Any) -> None:
        if not hasattr(self, "function_model"):
            return
        selected_name = self.inspector_name.text()
        self._function_definitions = self._state_function_definitions()
        self._populate_function_model()
        selected_row = next(
            (
                index
                for index, item in enumerate(self._function_definitions)
                if item["name"] == selected_name
            ),
            0,
        )
        self.function_count_label.setText(
            f"{len(self._function_definitions)} approved functions"
        )
        self._update_function_summary()
        if self._function_definitions:
            proxy_index = self.function_proxy.mapFromSource(
                self.function_model.index(selected_row, 0)
            )
            if proxy_index.isValid():
                self.function_table.selectRow(proxy_index.row())
            self._show_function(selected_row)
        enabled_categories = set(
            getattr(self.state, "enabled_variable_categories", ())
        )
        if enabled_categories and hasattr(self, "category_list"):
            self.category_list.blockSignals(True)
            for index in range(self.category_list.count()):
                item = self.category_list.item(index)
                item.setCheckState(
                    Qt.CheckState.Checked
                    if item.data(Qt.ItemDataRole.UserRole) in enabled_categories
                    else Qt.CheckState.Unchecked
                )
            self.category_list.blockSignals(False)
            self._update_category_summary()

    def _reset_library_controls(self) -> None:
        self.global_search.clear()
        self.category_search.clear()
        self.preset.setCurrentIndex(0)
        self.category_list.blockSignals(True)
        for index in range(self.category_list.count()):
            self.category_list.item(index).setCheckState(Qt.CheckState.Checked)
        self.category_list.blockSignals(False)
        self._function_definitions = self._state_function_definitions()
        self._populate_function_model()
        self._update_category_summary()
