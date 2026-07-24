from __future__ import annotations

import os
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import qtawesome as qta
from PySide6.QtCore import QEvent, QObject, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QIcon,
    QPainter,
    QPainterPath,
    QPixmap,
    QStandardItem,
    QStandardItemModel,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTableView,
    QVBoxLayout,
    QWidget,
)


def set_role(widget: QWidget, role: str) -> QWidget:
    widget.setProperty("role", role)
    return widget


def repolish(widget: QWidget) -> None:
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


def make_label(text: str, role: str = "body", *, word_wrap: bool = False) -> QLabel:
    label = QLabel(text)
    label.setProperty("role", role)
    label.setWordWrap(word_wrap)
    return label


def make_button(
    text: str,
    role: str = "secondary",
    *,
    icon: QIcon | None = None,
    tooltip: str | None = None,
) -> QPushButton:
    button = QPushButton(text)
    button.setProperty("role", role)
    if icon is not None:
        button.setIcon(icon)
        button.setIconSize(QSize(15, 15))
    if tooltip:
        button.setToolTip(tooltip)
        button.setAccessibleDescription(tooltip)
    if text:
        button.setAccessibleName(text.replace("&", ""))
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    return button


def themed_icon(name: str, color: str = "#8FA1B7", active: str | None = None) -> QIcon:
    options: dict[str, Any] = {"color": color}
    if active:
        options["color_active"] = active
    try:
        return qta.icon(name, **options)
    except Exception:
        return QIcon()


def _asset_candidates(*relative_parts: str) -> list[Path]:
    from hil_test_case_converter.ui.assets import asset_roots

    return [root.joinpath(*relative_parts) for root in asset_roots()]


def pulsemo_logo_path() -> Path | None:
    from hil_test_case_converter.ui.assets import resolve_asset

    return resolve_asset("assets", "pulsemo_logo.png")


def pulsemo_logo_pixmap(size: int = 40, *, radius: float | None = None) -> QPixmap:
    """Return the Pulsemo mark scaled and clipped to professional rounded corners."""

    path = pulsemo_logo_path()
    if path is None:
        return QPixmap()
    source = QPixmap(str(path))
    if source.isNull():
        return QPixmap()
    scaled = source.scaled(
        size,
        size,
        Qt.AspectRatioMode.KeepAspectRatioByExpanding,
        Qt.TransformationMode.SmoothTransformation,
    )
    # Center-crop if aspect left extra pixels after KeepAspectRatioByExpanding.
    if scaled.width() != size or scaled.height() != size:
        x = max(0, (scaled.width() - size) // 2)
        y = max(0, (scaled.height() - size) // 2)
        scaled = scaled.copy(x, y, size, size)

    corner = float(size * 0.22 if radius is None else radius)
    rounded = QPixmap(size, size)
    rounded.fill(Qt.GlobalColor.transparent)
    painter = QPainter(rounded)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    clip = QPainterPath()
    clip.addRoundedRect(0.5, 0.5, size - 1.0, size - 1.0, corner, corner)
    # Match the rail so the mark never sits in a mismatched grey tile.
    painter.fillPath(clip, QColor("#070809"))
    painter.setClipPath(clip)
    painter.drawPixmap(0, 0, scaled)
    painter.end()
    return rounded


def build_app_icon(size: int = 128) -> QIcon:
    logo = pulsemo_logo_pixmap(size)
    if not logo.isNull():
        return QIcon(logo)

    for candidate in _asset_candidates("assets", "app_icon.svg"):
        if candidate.is_file():
            icon = QIcon(str(candidate))
            if not icon.isNull():
                return icon

    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    outer = QPainterPath()
    outer.addRoundedRect(QRect(4, 4, size - 8, size - 8), size * 0.23, size * 0.23)
    painter.fillPath(outer, QColor("#000000"))
    painter.setPen(QColor("#00D6D8"))
    font = QFont()
    font.setFamilies(["IBM Plex Sans", "Segoe UI", "Arial"])
    font.setPixelSize(int(size * 0.22))
    font.setWeight(QFont.Weight.Bold)
    painter.setFont(font)
    painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "P")
    painter.end()
    return QIcon(pixmap)


class Card(QFrame):
    def __init__(
        self,
        *,
        role: str = "card",
        margins: tuple[int, int, int, int] = (16, 16, 16, 16),
        spacing: int = 12,
        horizontal: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setProperty("role", role)
        self.layout_ = QHBoxLayout(self) if horizontal else QVBoxLayout(self)
        self.layout_.setContentsMargins(*margins)
        self.layout_.setSpacing(spacing)


class WorkflowStepButton(QPushButton):
    """Compact, keyboard-accessible step in the global workflow rail."""

    STATE_LABELS = {
        "complete": "Complete",
        "current": "In progress",
        "attention": "Needs review",
        "ready": "Ready",
        "locked": "Locked",
        "idle": "Not started",
    }

    STATE_ICONS = {
        "complete": ("fa6s.check", "#22C55E"),
        "current": ("fa6s.circle-notch", "#00D6D8"),
        "attention": ("fa6s.triangle-exclamation", "#B7791F"),
        "ready": ("fa6s.arrow-right", "#00D6D8"),
        "locked": ("fa6s.lock", "#6E7C8E"),
        "idle": ("fa6s.circle", "#6E7C8E"),
    }

    def __init__(
        self,
        number: int,
        title: str,
        description: str,
        route: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.number = number
        self.title = title
        self.description = description
        self.route = route
        self.state = "idle"
        self._compact = False
        self._spin: Any | None = None
        self.setProperty("role", "workflowStep")
        self.setProperty("state", self.state)
        self.setCheckable(True)
        self.setAutoExclusive(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumWidth(118)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName(f"Step {number}: {title}")
        self._refresh_copy()

    def set_state(self, state: str) -> None:
        normalized = state if state in self.STATE_LABELS else "idle"
        if normalized != self.state:
            self.state = normalized
            self.setProperty("state", normalized)
            self._apply_state_icon()
            self._refresh_copy()
            repolish(self)

    def _stop_spin(self) -> None:
        spin = self._spin
        self._spin = None
        if spin is not None:
            spin.stop()

    def _apply_state_icon(self) -> None:
        icon_name, color = self.STATE_ICONS[self.state]
        if self.state == "current":
            self._stop_spin()
            # Smooth, continuous spinner while Convert (or any step) is active.
            spin = qta.Spin(self, interval=18, step=12)
            self._spin = spin
            self.setIcon(qta.icon(icon_name, color=color, animation=spin))
        else:
            self._stop_spin()
            self.setIcon(themed_icon(icon_name, color))
        self.setIconSize(QSize(13, 13))

    def set_compact(self, compact: bool) -> None:
        compact = bool(compact)
        if compact == self._compact:
            return
        self._compact = compact
        self.setProperty("compact", "true" if compact else "false")
        self._refresh_copy()
        repolish(self)

    def _refresh_copy(self) -> None:
        self.setText(
            f"{self.number}  {self.title}"
            if self._compact
            else f"{self.number}  {self.title}\n{self.description}"
        )
        state_label = self.STATE_LABELS[self.state]
        self.setToolTip(
            f"Step {self.number}: {self.title}\n{self.description}\nStatus: {state_label}"
        )
        self.setAccessibleDescription(
            f"{self.description}. Current status: {state_label}."
        )


class PageHeader(QWidget):
    action_area: QHBoxLayout

    def __init__(
        self,
        title: str,
        subtitle: str,
        *,
        badge: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 6)
        layout.setSpacing(18)

        title_row = QHBoxLayout()
        title_row.setSpacing(12)
        title_label = make_label(title, "pageTitle")
        title_label.setAccessibleDescription(subtitle)
        title_label.setToolTip(subtitle)
        title_row.addWidget(title_label)
        if badge:
            title_row.addWidget(StatusBadge(badge, "info"))
        title_row.addStretch()
        layout.addLayout(title_row, 1)

        self.action_area = QHBoxLayout()
        self.action_area.setSpacing(8)
        self.action_area.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(self.action_area)

    def add_action(self, widget: QWidget) -> None:
        self.action_area.addWidget(widget)


class StatusBadge(QLabel):
    def __init__(
        self,
        text: str,
        status: str = "neutral",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(text, parent)
        self.setProperty("role", "badge")
        self.set_status(status)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)

    def set_status(self, status: str, text: str | None = None) -> None:
        if text is not None:
            self.setText(text)
        self.setProperty("status", status)
        repolish(self)


class MetricCard(Card):
    def __init__(
        self,
        title: str,
        value: str,
        *,
        detail: str = "",
        icon_name: str = "fa6s.chart-simple",
        accent: str = "#00D6D8",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(role="metric", margins=(16, 15, 16, 15), spacing=8, parent=parent)
        top = QHBoxLayout()
        top.setSpacing(8)
        icon = QLabel()
        icon.setPixmap(themed_icon(icon_name, accent).pixmap(17, 17))
        top.addWidget(icon)
        top.addWidget(make_label(title, "metricLabel"))
        top.addStretch()
        self.layout_.addLayout(top)

        self.value_label = make_label(value, "metricValue")
        self.layout_.addWidget(self.value_label)
        self.detail_label = make_label(detail, "caption")
        self.layout_.addWidget(self.detail_label)

    def set_value(self, value: str, detail: str | None = None) -> None:
        self.value_label.setText(value)
        if detail is not None:
            self.detail_label.setText(detail)


class ScrollPage(QWidget):
    """A page wrapper with consistent content margins and vertical scrolling."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("role", "page")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.content = QWidget()
        self.content.setProperty("role", "page")
        self.content_layout = QVBoxLayout(self.content)
        self.content_layout.setContentsMargins(28, 24, 28, 28)
        self.content_layout.setSpacing(18)
        self.scroll.setWidget(self.content)
        outer.addWidget(self.scroll)

    def resizeEvent(self, event: QEvent) -> None:
        compact = event.size().width() < 980
        self.content_layout.setContentsMargins(
            18 if compact else 24,
            18 if compact else 22,
            18 if compact else 24,
            20 if compact else 24,
        )
        super().resizeEvent(event)


class ExcelTableView(QWidget):
    """QExtraWidgets table with an app-owned QTableView fallback."""

    activated_row = Signal(int)

    def __init__(
        self,
        *,
        selection_behavior: QAbstractItemView.SelectionBehavior = (
            QAbstractItemView.SelectionBehavior.SelectRows
        ),
        editable: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.using_extra_widgets = False
        try:
            if os.environ.get("QT_QPA_PLATFORM", "").lower() in {"offscreen", "minimal"}:
                raise RuntimeError("Use the stable QTableView fallback for headless rendering.")
            from qextrawidgets.widgets.views import QFilterableTableView

            self.view: QTableView = QFilterableTableView()
            self.using_extra_widgets = True
        except Exception:
            self.view = QTableView()
        self.view.setAlternatingRowColors(True)
        self.view.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.view.setTabKeyNavigation(True)
        self.view.setSelectionBehavior(selection_behavior)
        self.view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.view.setSortingEnabled(True)
        self.view.setShowGrid(False)
        self.view.verticalHeader().setVisible(False)
        self.view.verticalHeader().setDefaultSectionSize(32)
        self.view.horizontalHeader().setMinimumSectionSize(58)
        self.view.horizontalHeader().setDefaultAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        self.view.horizontalHeader().setHighlightSections(False)
        self.view.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked
            | QAbstractItemView.EditTrigger.SelectedClicked
            if editable
            else QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.view.doubleClicked.connect(lambda index: self.activated_row.emit(index.row()))
        layout.addWidget(self.view)

    def set_model(self, model: Any, *, stretch_last: bool = True) -> None:
        self.view.setSortingEnabled(False)
        self.view.setModel(model)
        if self.using_extra_widgets:
            # QExtraWidgets adds its own proxy layer. Mirror the app model's
            # numeric/custom sort role so row 10 does not sort before row 2.
            internal_proxy = getattr(self.view, "_filter_proxy", None)
            if internal_proxy is not None:
                candidate_role = int(Qt.ItemDataRole.UserRole) + 1
                first = model.index(0, 0) if model.rowCount() else None
                if first is not None and model.data(first, candidate_role) is not None:
                    internal_proxy.setSortRole(candidate_role)
                elif hasattr(model, "sortRole"):
                    internal_proxy.setSortRole(model.sortRole())
        self.view.setSortingEnabled(True)
        if self.using_extra_widgets:
            # QExtraWidgets 0.2.x sizes its popup actions narrowly on high-DPI
            # displays. Scale minimum widths with devicePixelRatio so Windows
            # 125–150% and Retina keep complete action labels visible.
            ratio = max(1.0, float(self.view.devicePixelRatioF()))
            popup_width = int(300 * max(1.0, min(ratio, 2.0)))
            button_width = int(88 * max(1.0, min(ratio, 2.0)))
            button_height = int(34 * max(1.0, min(ratio, 2.0)))
            for popup in getattr(self.view, "_popups", {}).values():
                popup.setMinimumWidth(popup_width)
                for name in ("_apply_button", "_cancel_button"):
                    button = getattr(popup, name, None)
                    if button is not None:
                        button.setMinimumWidth(button_width)
                        button.setMinimumHeight(button_height)
        if stretch_last:
            self.view.horizontalHeader().setStretchLastSection(True)

    def model(self) -> Any:
        return self.view.model()

    def source_model(self) -> Any:
        current = self.view.model()
        if hasattr(current, "sourceModel"):
            source = current.sourceModel()
            if source is not None:
                return source
        return current

    def set_column_widths(self, widths: Iterable[int]) -> None:
        for column, width in enumerate(widths):
            self.view.setColumnWidth(column, width)

    def selected_source_row(self) -> int:
        indexes = self.view.selectionModel().selectedRows()
        if not indexes:
            return -1
        index = indexes[0]
        model = self.view.model()
        if hasattr(model, "mapToSource"):
            try:
                index = model.mapToSource(index)
            except Exception:
                pass
        return index.row()


def standard_model(
    headers: list[str],
    rows: Iterable[Iterable[Any]],
    *,
    status_column: int | None = None,
) -> QStandardItemModel:
    model = QStandardItemModel()
    model.setHorizontalHeaderLabels(headers)
    for row in rows:
        items: list[QStandardItem] = []
        for column, value in enumerate(row):
            item = QStandardItem("" if value is None else str(value))
            if column == status_column:
                normalized = str(value).lower()
                color = {
                    "valid": "#22C55E",
                    "ready": "#22C55E",
                    "warning": "#F59E0B",
                    "review required": "#F59E0B",
                    "critical": "#EF4444",
                    "failed": "#EF4444",
                }.get(normalized)
                if color:
                    item.setForeground(QBrush(QColor(color)))
                    font = item.font()
                    font.setBold(True)
                    item.setFont(font)
            items.append(item)
        model.appendRow(items)
    return model


class ToastOverlay(QFrame):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setProperty("role", "toast")
        self.setVisible(False)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(13, 10, 16, 10)
        layout.setSpacing(10)
        self.icon_label = QLabel()
        self.icon_label.setFixedSize(18, 18)
        layout.addWidget(self.icon_label)
        self.text_label = make_label("", "body", word_wrap=True)
        layout.addWidget(self.text_label, 1)
        self.setMinimumWidth(330)
        self.setMaximumWidth(480)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)
        parent.installEventFilter(self)

    def show_message(self, message: str, level: str = "info", duration_ms: int = 3200) -> None:
        icon_name, color = {
            "success": ("fa6s.circle-check", "#22C55E"),
            "warning": ("fa6s.triangle-exclamation", "#F59E0B"),
            "danger": ("fa6s.circle-exclamation", "#EF4444"),
            "error": ("fa6s.circle-exclamation", "#EF4444"),
            "info": ("fa6s.circle-info", "#38BDF8"),
        }.get(level, ("fa6s.circle-info", "#38BDF8"))
        self.icon_label.setPixmap(themed_icon(icon_name, color).pixmap(17, 17))
        self.text_label.setText(message)
        self.adjustSize()
        self._reposition()
        self.show()
        self.raise_()
        self._timer.start(duration_ms)

    def _reposition(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        # Bottom-right, above the status bar — keeps page-header actions
        # (Start conversion / Cancel run) clickable and unobscured.
        margin_x = 22
        margin_bottom = 52
        x = max(margin_x, parent.width() - self.width() - margin_x)
        y = max(margin_x, parent.height() - self.height() - margin_bottom)
        self.move(x, y)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self.parentWidget() and event.type() == QEvent.Type.Resize:
            self._reposition()
        return super().eventFilter(watched, event)
