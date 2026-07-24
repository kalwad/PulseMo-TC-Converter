"""Plain-language product guide for Conversion Studio."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .components import Card, StatusBadge, make_button, make_label, themed_icon


class ProductGuideDialog(QDialog):
    """Reopenable guide that explains the workflow and product boundaries."""

    navigate_requested = Signal(str)

    WORKFLOW_DEMO = (
        (
            "input",
            "1",
            "Choose input",
            "See the prepared sample workbook and choose which rows would be converted.",
            "fa6s.file-excel",
        ),
        (
            "configuration",
            "2",
            "Set up conversion",
            "Confirm the Input selection, name the output, and check readiness.",
            "fa6s.sliders",
        ),
        (
            "conversion",
            "3",
            "Run conversion",
            "Use local Qwen on the prepared rows, then review the app's rule checks.",
            "fa6s.play",
        ),
        (
            "review",
            "4",
            "Review results",
            "Compare sample source instructions with proposed steps and resolve findings.",
            "fa6s.magnifying-glass",
        ),
        (
            "export",
            "5",
            "Export",
            "Confirm output readiness in the simulated export path.",
            "fa6s.file-export",
        ),
    )

    WORKFLOW_BMS = (
        (
            "input",
            "1",
            "Choose cases",
            "Select BMS procedure cases from the loaded company workbook.",
            "fa6s.file-excel",
        ),
        (
            "configuration",
            "2",
            "Set up conversion",
            "Confirm selection, TC2 output naming, and local Qwen readiness.",
            "fa6s.sliders",
        ),
        (
            "conversion",
            "3",
            "Run live Qwen",
            "Convert each selected case to company-standard TC2 steps locally.",
            "fa6s.play",
        ),
        (
            "review",
            "4",
            "Review compliance",
            "Check approved function/signal naming before export.",
            "fa6s.magnifying-glass",
        ),
        (
            "export",
            "5",
            "Export TC2",
            "Write a real TC2-layout Excel workbook (optional compliance JSON).",
            "fa6s.file-export",
        ),
    )

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        workspace_mode: str = "demo",
    ) -> None:
        super().__init__(parent)
        self.workspace_mode = workspace_mode
        self.WORKFLOW = (
            self.WORKFLOW_BMS if workspace_mode == "bms" else self.WORKFLOW_DEMO
        )
        self.setObjectName("productGuideDialog")
        self.setWindowTitle("Conversion Studio — Product Guide")
        self.setModal(False)
        self.setMinimumSize(760, 570)
        self.resize(860, 650)
        self.setAccessibleName("Conversion Studio product guide")

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 18)
        root.setSpacing(14)

        heading = QHBoxLayout()
        heading.setSpacing(12)
        mark = make_label("?", "guideMark")
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark.setFixedSize(42, 42)
        heading.addWidget(mark)

        guide_title = make_label("How to use Conversion Studio", "dialogTitle")
        guide_title.setToolTip(
            "A plain-language guide to the conversion workflow and product scope."
        )
        guide_title.setAccessibleDescription(guide_title.toolTip())
        heading.addWidget(guide_title, 1)
        if workspace_mode == "bms":
            heading.addWidget(StatusBadge("BMS WORKSPACE", "success"))
        else:
            heading.addWidget(StatusBadge("DEMO WORKSPACE", "warning"))
        root.addLayout(heading)

        tabs = QTabWidget()
        tabs.setObjectName("guideTabs")
        tabs.setAccessibleName("Product guide sections")
        tabs.addTab(self._build_start_page(), "Start here")
        tabs.addTab(self._build_terms_page(), "Terms explained")
        tabs.addTab(self._build_boundaries_page(), "What works")
        root.addWidget(tabs, 1)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        buttons.button(QDialogButtonBox.StandardButton.Close).setAccessibleName(
            "Close product guide"
        )
        open_input = make_button(
            "Open BMS input" if workspace_mode == "bms" else "Open sample input",
            "primary",
            icon=themed_icon("fa6s.arrow-right", "#FFFFFF"),
            tooltip="Close this guide and open the first workflow step",
        )
        open_input.clicked.connect(lambda: self._open_route("input"))
        buttons.addButton(open_input, QDialogButtonBox.ButtonRole.AcceptRole)
        root.addWidget(buttons)

    def _scroll_page(self) -> tuple[QScrollArea, QVBoxLayout]:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        canvas = QWidget()
        canvas.setProperty("role", "guideCanvas")
        layout = QVBoxLayout(canvas)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(12)
        scroll.setWidget(canvas)
        return scroll, layout

    def _build_start_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)

        scroll, content = self._scroll_page()
        notice = Card(
            role="demoNotice",
            margins=(16, 13, 16, 13),
            spacing=10,
            horizontal=True,
        )
        notice_icon = QLabel()
        notice_icon.setPixmap(
            themed_icon("fa6s.flask", "#F59E0B").pixmap(20, 20)
        )
        notice.layout_.addWidget(notice_icon)
        notice_copy = QVBoxLayout()
        notice_copy.setSpacing(2)
        if self.workspace_mode == "bms":
            notice_copy.addWidget(
                make_label("This build converts real BMS procedures", "sectionTitle")
            )
            notice_copy.addWidget(
                make_label(
                    "The company BMS workbook is loaded for case selection. Convert runs local "
                    "Qwen to rewrite each selected case into TC2 steps, then Export writes a real "
                    "Excel workbook. Review checks company-standard naming before export.",
                    "muted",
                    word_wrap=True,
                )
            )
        else:
            notice_copy.addWidget(make_label("This build uses sample data", "sectionTitle"))
            notice_copy.addWidget(
                make_label(
                    "A sample input and a prepared review proposal are already loaded so every "
                    "screen can be evaluated immediately. Local Qwen can analyze those normalized "
                    "sample rows. Demo Mode does not read a company workbook or create an Excel file.",
                    "muted",
                    word_wrap=True,
                )
            )
        notice.layout_.addLayout(notice_copy, 1)
        content.addWidget(notice)

        content.addWidget(make_label("Five steps from source to output", "sectionTitle"))
        for route, number, title, description, icon_name in self.WORKFLOW:
            button = make_button(
                "",
                "guideRoute",
                tooltip=f"Open {title}",
            )
            button.setAccessibleName(f"Step {number}: {title}")
            button.clicked.connect(
                lambda _checked=False, destination=route: self._open_route(destination)
            )
            row = QHBoxLayout(button)
            row.setContentsMargins(14, 10, 14, 10)
            row.setSpacing(12)
            number_label = make_label(number, "stepNumber")
            number_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            number_label.setFixedSize(30, 30)
            number_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            row.addWidget(number_label)
            icon = QLabel()
            icon.setPixmap(themed_icon(icon_name, "#2F6FED").pixmap(17, 17))
            icon.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            row.addWidget(icon)
            copy = QVBoxLayout()
            copy.setSpacing(1)
            title_label = make_label(title, "bodyStrong")
            detail_label = make_label(description, "muted", word_wrap=True)
            title_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            detail_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            copy.addWidget(title_label)
            copy.addWidget(detail_label)
            row.addLayout(copy, 1)
            arrow = QLabel()
            arrow.setPixmap(themed_icon("fa6s.chevron-right").pixmap(12, 12))
            arrow.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            row.addWidget(arrow)
            content.addWidget(button)

        content.addStretch(1)
        layout.addWidget(scroll)
        return page

    def _build_terms_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        scroll, content = self._scroll_page()
        content.addWidget(
            make_label(
                "The interface uses plain labels first. These definitions explain the "
                "engineering terms you may still encounter.",
                "muted",
                word_wrap=True,
            )
        )

        terms = (
            (
                "Conversion readiness",
                "Previously called “preflight.” A checklist that asks whether the input, "
                "settings, template, and supporting services are ready before conversion.",
                "fa6s.clipboard-check",
            ),
            (
                "TC1 output layout",
                "Previously called the “mapping contract.” It is simply the fixed set of "
                "Excel cells and columns where report details, functions, and P1–P5 values belong.",
                "fa6s.table-cells",
            ),
            (
                "RAG / supporting documents",
                "A future AI feature that would search approved engineering documents and give "
                "the relevant passages to the model before it proposes a mapping.",
                "fa6s.book-open",
            ),
            (
                "Mapping confidence",
                "How certain a future converter may be about one proposal. It is not measured "
                "accuracy and does not replace rules or engineering review.",
                "fa6s.gauge",
            ),
            (
                "Finding",
                "A warning or problem detected in a proposed step. Findings that need review "
                "must be resolved before export is allowed.",
                "fa6s.triangle-exclamation",
            ),
        )
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(12)
        for index, (title, description, icon_name) in enumerate(terms):
            card = Card(role="softCard", margins=(15, 14, 15, 14), spacing=8)
            top = QHBoxLayout()
            icon = QLabel()
            icon.setPixmap(themed_icon(icon_name, "#2F6FED").pixmap(17, 17))
            top.addWidget(icon)
            top.addWidget(make_label(title, "sectionTitle"))
            top.addStretch()
            card.layout_.addLayout(top)
            card.layout_.addWidget(make_label(description, "muted", word_wrap=True))
            grid.addWidget(card, index // 2, index % 2)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        content.addLayout(grid)
        content.addStretch(1)
        layout.addWidget(scroll)
        return page

    def _build_boundaries_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        scroll, content = self._scroll_page()

        columns = QGridLayout()
        columns.setHorizontalSpacing(12)
        columns.setVerticalSpacing(12)
        if self.workspace_mode == "bms":
            working = self._capability_card(
                "Available now",
                "success",
                (
                    "Load all BMS procedure sheets from the company workbook",
                    "Select cases and run live local Qwen conversion",
                    "Cancel mid-stream and restart cleanly",
                    "Review company-standard compliance findings",
                    "Export a real TC2 Excel workbook + optional compliance JSON",
                    "Switch approved local models (4B / 8B / 14B / 27B)",
                ),
            )
            planned = self._capability_card(
                "Not in this release",
                "warning",
                (
                    "Arbitrary non-BMS workbook schemas",
                    "ADAS / Charging domain conversion packs",
                    "Document search / RAG indexing",
                    "Guaranteed unattended accuracy without human review",
                ),
            )
            safety_copy = (
                "Qwen stays on the local loopback Ollama endpoint. Convert rewrites selected "
                "BMS cases; Export writes TC2 output you choose. Always review before releasing "
                "converted procedures."
            )
        else:
            working = self._capability_card(
                "Available to try now",
                "success",
                (
                    "Navigate every product screen",
                    "Change theme and UI preferences",
                    "Sort, filter, select, and edit sample tables",
                    "Analyze normalized sample rows with local Qwen",
                    "Run, cancel, and restart the sample conversion",
                    "Resolve sample findings and unlock simulated export",
                    "Reset the complete sample workspace",
                ),
            )
            planned = self._capability_card(
                "Demonstrated, not connected yet",
                "warning",
                (
                    "Importing an unknown company workbook",
                    "Detecting arbitrary source column formats",
                    "Searching or indexing supporting documents",
                    "Measuring real conversion accuracy",
                    "Creating or opening an output Excel file",
                ),
            )
            safety_copy = (
                "The source rows and supporting documents are prepared demonstration data. "
                "Qwen requests stay on the configured loopback Ollama endpoint. The demo "
                "workflow does not modify a company workbook or write an output file."
            )
        columns.addWidget(working, 0, 0)
        columns.addWidget(planned, 0, 1)
        columns.setColumnStretch(0, 1)
        columns.setColumnStretch(1, 1)
        content.addLayout(columns)

        safety = Card(role="accentPanel", margins=(16, 14, 16, 14), spacing=6)
        safety.layout_.addWidget(make_label("Safe to explore", "sectionTitle"))
        safety.layout_.addWidget(
            make_label(
                safety_copy,
                "muted",
                word_wrap=True,
            )
        )
        content.addWidget(safety)
        content.addStretch(1)
        layout.addWidget(scroll)
        return page

    @staticmethod
    def _capability_card(
        title: str,
        status: str,
        capabilities: tuple[str, ...],
    ) -> Card:
        card = Card(margins=(16, 15, 16, 15), spacing=10)
        header = QHBoxLayout()
        header.addWidget(StatusBadge("●", status))
        header.addWidget(make_label(title, "sectionTitle"))
        header.addStretch()
        card.layout_.addLayout(header)
        for capability in capabilities:
            row = QHBoxLayout()
            marker = make_label("✓" if status == "success" else "—", "capabilityMarker")
            marker.setProperty("status", status)
            marker.setFixedWidth(16)
            row.addWidget(marker)
            row.addWidget(make_label(capability, "muted", word_wrap=True), 1)
            card.layout_.addLayout(row)
        card.layout_.addStretch(1)
        return card

    def _open_route(self, route: str) -> None:
        self.navigate_requested.emit(route)
        self.accept()
