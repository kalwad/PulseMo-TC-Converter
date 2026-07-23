from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from PySide6.QtCore import (
    QAbstractTableModel,
    QModelIndex,
    QSortFilterProxyModel,
    Qt,
    Signal,
)
from PySide6.QtGui import QBrush, QColor, QFont
from PySide6.QtWidgets import QComboBox, QStyledItemDelegate, QWidget

STATUS_COLORS = {
    "valid": "#22C55E",
    "approved": "#22C55E",
    "user approved": "#22C55E",
    "user corrected": "#38BDF8",
    "warning": "#F59E0B",
    "review required": "#F59E0B",
    "critical": "#EF4444",
    "critical error": "#EF4444",
    "information": "#38BDF8",
    "info": "#38BDF8",
}

SortRole = Qt.ItemDataRole.UserRole + 1
StatusColorRole = Qt.ItemDataRole.UserRole + 2
SourceReferenceRole = Qt.ItemDataRole.UserRole + 3
ValidationDetailsRole = Qt.ItemDataRole.UserRole + 4
EditableRole = Qt.ItemDataRole.UserRole + 5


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
    if value is None:
        return ""
    raw = getattr(value, "value", value)
    return str(raw).replace("_", " ").title()


class SourceRowTableModel(QAbstractTableModel):
    HEADERS = [
        "Row",
        "Test Case",
        "Source Instruction",
        "Signal / Variable",
        "Value",
        "Expected",
        "Unit",
        "Role",
    ]

    def __init__(self, rows: Sequence[Any] | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._rows = list(rows or [])

    def set_rows(self, rows: Sequence[Any]) -> None:
        replacement = list(rows)
        old_count = len(self._rows)
        if old_count == len(replacement):
            self._rows = replacement
            if old_count:
                self.dataChanged.emit(
                    self.index(0, 0),
                    self.index(old_count - 1, len(self.HEADERS) - 1),
                )
            return
        if old_count:
            self.beginRemoveRows(QModelIndex(), 0, old_count - 1)
            self._rows.clear()
            self.endRemoveRows()
        if replacement:
            self.beginInsertRows(QModelIndex(), 0, len(replacement) - 1)
            self._rows = replacement
            self.endInsertRows()

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.HEADERS)

    def headerData(
        self,
        section: int,
        orientation: Qt.Orientation,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> Any:
        if role == Qt.ItemDataRole.DisplayRole:
            if orientation == Qt.Orientation.Horizontal:
                return self.HEADERS[section]
            return section + 1
        return None

    def sort(
        self,
        column: int,
        order: Qt.SortOrder = Qt.SortOrder.AscendingOrder,
    ) -> None:
        if not 0 <= column < len(self.HEADERS):
            return

        def key(row: Any) -> Any:
            if column == 0:
                value = _read(row, "excel_row", "row_number", "source_row", default=0)
                try:
                    return int(value)
                except (TypeError, ValueError):
                    return 0
            values = [
                _read(row, "test_case_id", "case_id", default=""),
                _read(row, "instruction", "raw_text", "action", default=""),
                _read(row, "variable", "signal", default=""),
                _read(row, "value", default=""),
                _read(row, "expected", "expected_value", "expected_result", default=""),
                _read(row, "unit", default=""),
                _read(row, "semantic_role", "role", "classification", default=""),
            ]
            return str(values[column - 1]).lower()

        self.layoutAboutToBeChanged.emit()
        self._rows.sort(
            key=key,
            reverse=order == Qt.SortOrder.DescendingOrder,
        )
        self.layoutChanged.emit()

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid() or index.row() >= len(self._rows):
            return None
        row = self._rows[index.row()]
        cells = _read(row, "cells", "raw_cells", default={})
        if not isinstance(cells, dict):
            cells = {}
        values = [
            _read(row, "excel_row", "row_number", "source_row", default=index.row() + 8),
            _read(row, "test_case_id", "case_id", default=cells.get("Test Case", "")),
            _read(
                row,
                "instruction",
                "raw_text",
                "action",
                default=cells.get("Instruction", cells.get("Action", "")),
            ),
            _read(
                row,
                "variable",
                "signal",
                default=cells.get("Signal", cells.get("Variable", "")),
            ),
            _read(row, "value", default=cells.get("Value", "")),
            _read(
                row,
                "expected",
                "expected_value",
                "expected_result",
                default=cells.get("Expected", ""),
            ),
            _read(row, "unit", default=cells.get("Unit", "")),
            _enum_text(
                _read(
                    row,
                    "semantic_role",
                    "role",
                    "classification",
                    default=cells.get("Role", "Instruction"),
                )
            ),
        ]
        value = values[index.column()]
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole):
            return "" if value is None else str(value)
        if role == Qt.ItemDataRole.TextAlignmentRole and index.column() in {0, 4, 5, 6}:
            return int(Qt.AlignmentFlag.AlignCenter)
        if role == Qt.ItemDataRole.UserRole:
            return row
        if role == SortRole:
            if index.column() == 0:
                try:
                    return int(values[0])
                except (TypeError, ValueError):
                    return values[0]
            return str(value).lower()
        if role == SourceReferenceRole:
            return _read(row, "source_reference", default="")
        if role == EditableRole:
            return False
        return None


class ProposedStepTableModel(QAbstractTableModel):
    HEADERS = [
        "Step",
        "Function",
        "P1",
        "P2",
        "P3",
        "P4",
        "P5",
        "Status",
        "Confidence",
    ]
    step_edited = Signal(int, str, object)

    def __init__(self, steps: Sequence[Any] | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._steps = list(steps or [])

    def set_steps(self, steps: Sequence[Any]) -> None:
        replacement = list(steps)
        old_count = len(self._steps)
        if old_count == len(replacement):
            self._steps = replacement
            if old_count:
                self.dataChanged.emit(
                    self.index(0, 0),
                    self.index(old_count - 1, len(self.HEADERS) - 1),
                )
            return
        if old_count:
            self.beginRemoveRows(QModelIndex(), 0, old_count - 1)
            self._steps.clear()
            self.endRemoveRows()
        if replacement:
            self.beginInsertRows(QModelIndex(), 0, len(replacement) - 1)
            self._steps = replacement
            self.endInsertRows()

    def step_at(self, row: int) -> Any | None:
        return self._steps[row] if 0 <= row < len(self._steps) else None

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._steps)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.HEADERS)

    def headerData(
        self,
        section: int,
        orientation: Qt.Orientation,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> Any:
        if role == Qt.ItemDataRole.DisplayRole:
            if orientation == Qt.Orientation.Horizontal:
                return self.HEADERS[section]
            return section + 1
        return None

    def _values(self, step: Any) -> list[Any]:
        params = _read(step, "parameters", "params", default=None)
        if params is None:
            params = [
                _read(step, "p1", default=""),
                _read(step, "p2", default=""),
                _read(step, "p3", default=""),
                _read(step, "p4", default=""),
                _read(step, "p5", default=""),
            ]
        params = list(params)[:5] + [""] * max(0, 5 - len(params))
        status = _enum_text(_read(step, "status", "severity", "validation_status", default="Valid"))
        score = _read(step, "validation_score", "score", "confidence", default=100)
        try:
            score_value = float(score)
            if 0 <= score_value <= 1:
                score_value *= 100
            score_text = f"{score_value:.0f}%"
        except (TypeError, ValueError):
            score_text = str(score)
        return [
            _read(step, "step_number", "number", "step", default=""),
            _read(step, "function", "function_name", default=""),
            *params,
            status,
            score_text,
        ]

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid() or index.row() >= len(self._steps):
            return None
        step = self._steps[index.row()]
        values = self._values(step)
        value = values[index.column()]
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole):
            return "" if value is None else str(value)
        if role == Qt.ItemDataRole.TextAlignmentRole and index.column() in {0, 7, 8}:
            return int(Qt.AlignmentFlag.AlignCenter)
        if role == Qt.ItemDataRole.ForegroundRole and index.column() == 7:
            color = STATUS_COLORS.get(str(value).lower())
            return QBrush(QColor(color)) if color else None
        if role == Qt.ItemDataRole.FontRole and index.column() in {1, 7, 8}:
            font = QFont()
            font.setWeight(QFont.Weight.DemiBold)
            return font
        if role == Qt.ItemDataRole.ToolTipRole:
            if index.column() == 7:
                reason = _read(step, "status_reason", "explanation", "reason", default="")
                return str(reason) if reason else f"Validation status: {value}"
            if index.column() in {1, 2, 3, 4, 5, 6}:
                field = self.HEADERS[index.column()]
                shown_value = str(value) if str(value) else "Blank"
                return (
                    f"{field}: {shown_value}\n"
                    "Double-click to edit; changes trigger simulated revalidation."
                )
            if index.column() == 8:
                return (
                    f"Demo mapping confidence: {value}\n"
                    "This is a scripted example, not measured accuracy."
                )
        if role == Qt.ItemDataRole.UserRole:
            return step
        if role == SortRole:
            if index.column() == 0:
                try:
                    return int(values[0])
                except (TypeError, ValueError):
                    return values[0]
            if index.column() == 8:
                try:
                    return float(str(value).rstrip("%"))
                except (TypeError, ValueError):
                    return 0.0
            return str(value).lower()
        if role == StatusColorRole:
            return STATUS_COLORS.get(str(values[7]).lower(), "")
        if role == SourceReferenceRole:
            return _read(step, "source_reference", default="")
        if role == ValidationDetailsRole:
            return {
                "status": values[7],
                "score": values[8],
                "reason": _read(step, "notes", "status_reason", default=""),
            }
        if role == EditableRole:
            return 1 <= index.column() <= 6
        return None

    def flags(self, index: QModelIndex) -> Qt.ItemFlag:
        flags = super().flags(index)
        if index.isValid() and 1 <= index.column() <= 6:
            flags |= Qt.ItemFlag.ItemIsEditable
        return flags

    def setData(
        self,
        index: QModelIndex,
        value: Any,
        role: int = Qt.ItemDataRole.EditRole,
    ) -> bool:
        if role != Qt.ItemDataRole.EditRole or not index.isValid() or not 1 <= index.column() <= 6:
            return False
        field = ["step", "function", "p1", "p2", "p3", "p4", "p5"][index.column()]
        self.step_edited.emit(index.row(), field, value)
        self.dataChanged.emit(index, index, [Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole])
        return True


class SearchProxyModel(QSortFilterProxyModel):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._needle = ""
        self._status = "all"
        self.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.setSortCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.setSortRole(SortRole)

    def set_search_text(self, text: str) -> None:
        self.beginFilterChange()
        self._needle = text.strip().lower()
        self.endFilterChange(QSortFilterProxyModel.Direction.Rows)

    def set_status_filter(self, status: str) -> None:
        self.beginFilterChange()
        self._status = status.strip().lower()
        self.endFilterChange(QSortFilterProxyModel.Direction.Rows)

    def filterAcceptsRow(self, source_row: int, source_parent: QModelIndex) -> bool:
        model = self.sourceModel()
        if model is None:
            return True
        row_values = [
            str(
                model.data(model.index(source_row, col, source_parent), Qt.ItemDataRole.DisplayRole)
                or ""
            )
            for col in range(model.columnCount())
        ]
        if self._needle and not any(self._needle in value.lower() for value in row_values):
            return False
        if self._status != "all":
            status_value = next(
                (
                    row_values[col].lower()
                    for col in range(model.columnCount())
                    if str(model.headerData(col, Qt.Orientation.Horizontal)).lower() == "status"
                ),
                "",
            )
            if self._status not in status_value:
                return False
        return True


class ComboBoxDelegate(QStyledItemDelegate):
    def __init__(self, choices: Sequence[str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.choices = list(choices)

    def createEditor(self, parent: QWidget, option: Any, index: QModelIndex) -> QWidget:
        editor = QComboBox(parent)
        editor.setEditable(True)
        editor.addItems(self.choices)
        return editor

    def setEditorData(self, editor: QWidget, index: QModelIndex) -> None:
        if isinstance(editor, QComboBox):
            text = str(index.model().data(index, Qt.ItemDataRole.EditRole) or "")
            found = editor.findText(text)
            if found >= 0:
                editor.setCurrentIndex(found)
            else:
                editor.setEditText(text)

    def setModelData(self, editor: QWidget, model: Any, index: QModelIndex) -> None:
        if isinstance(editor, QComboBox):
            model.setData(index, editor.currentText(), Qt.ItemDataRole.EditRole)


class StandardizationTableModel(QAbstractTableModel):
    """Company-standard proof: function, params, source cue, Standard/Needs review."""

    HEADERS = ["Step", "Company function", "Standardized params", "Source cue", "Status"]
    OK_BG = QColor("#14532D")
    OK_FG = QColor("#86EFAC")
    BAD_BG = QColor("#7F1D1D")
    BAD_FG = QColor("#FECACA")

    def __init__(
        self,
        generated: Sequence[Any] | None = None,
        gold: Sequence[Any] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._rows: list[dict[str, Any]] = []
        # ``gold`` kept for call-site compatibility; unused (format example is separate).
        del gold
        self.set_steps(generated or [])

    @staticmethod
    def _params(step: Any | None) -> str:
        if step is None:
            return "—"
        params = [
            str(_read(step, "p1", default="")).strip(),
            str(_read(step, "p2", default="")).strip(),
            str(_read(step, "p3", default="")).strip(),
            str(_read(step, "p4", default="")).strip(),
            str(_read(step, "p5", default="")).strip(),
        ]
        while params and not params[-1]:
            params.pop()
        return ", ".join(params) if params else "—"

    def set_steps(
        self,
        generated: Sequence[Any],
        gold: Sequence[Any] | None = None,
    ) -> None:
        del gold
        rows: list[dict[str, Any]] = []
        for index, gen in enumerate(generated):
            severity = str(
                getattr(
                    getattr(gen, "validation_severity", None),
                    "value",
                    getattr(gen, "validation_severity", "Valid"),
                )
            )
            matched = severity.lower() in {"valid", "ok", "success"}
            description = str(_read(gen, "description", default=f"Step {index + 1}"))
            cue = description
            if " · " in description:
                cue = description.split(" · ", 1)[1]
            rows.append(
                {
                    "label": str(_read(gen, "step_number", default=index + 1)),
                    "function": str(_read(gen, "function", default="—")),
                    "params": self._params(gen),
                    "cue": cue,
                    "matched": matched,
                    "generated_step": gen,
                    "status": "Standard" if matched else "Needs review",
                }
            )
        old_count = len(self._rows)
        if old_count:
            self.beginRemoveRows(QModelIndex(), 0, old_count - 1)
            self._rows.clear()
            self.endRemoveRows()
        if rows:
            self.beginInsertRows(QModelIndex(), 0, len(rows) - 1)
            self._rows = rows
            self.endInsertRows()

    def row_at(self, row: int) -> dict[str, Any] | None:
        return self._rows[row] if 0 <= row < len(self._rows) else None

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.HEADERS)

    def headerData(
        self,
        section: int,
        orientation: Qt.Orientation,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> Any:
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal:
            return self.HEADERS[section]
        return None

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid():
            return None
        row = self._rows[index.row()]
        matched = bool(row["matched"])
        if role == Qt.ItemDataRole.DisplayRole:
            values = (
                row["label"],
                row["function"],
                row["params"],
                row["cue"],
                row["status"],
            )
            return values[index.column()]
        if role == Qt.ItemDataRole.BackgroundRole:
            return QBrush(self.OK_BG if matched else self.BAD_BG)
        if role == Qt.ItemDataRole.ForegroundRole:
            return QBrush(self.OK_FG if matched else self.BAD_FG)
        if role == Qt.ItemDataRole.FontRole:
            font = QFont()
            font.setBold(True)
            if index.column() == 4:
                font.setPointSize(font.pointSize() + 1)
            return font
        if role == Qt.ItemDataRole.ToolTipRole:
            return (
                f"Step {row['label']}\n"
                f"{row['function']}({row['params']})\n"
                f"{row['cue']}\n"
                f"{row['status']}"
            )
        if role == SortRole:
            return index.row()
        return None

    def flags(self, index: QModelIndex) -> Qt.ItemFlag:
        if not index.isValid():
            return Qt.ItemFlag.NoItemFlags
        return Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable


# Backward-compatible name used by older Review wiring.
SideBySideDiffTableModel = StandardizationTableModel
