from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import (
    QEasingCurve,
    QPropertyAnimation,
    QSettings,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import QAction, QCloseEvent, QKeySequence, QResizeEvent, QShowEvent
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .components import (
    StatusBadge,
    ToastOverlay,
    WorkflowStepButton,
    make_button,
    make_label,
    pulsemo_logo_pixmap,
    repolish,
    themed_icon,
)
from .onboarding import ProductGuideDialog
from .pages.ai_rag_page import AiRagPage
from .pages.configuration_page import ConfigurationPage
from .pages.conversion_page import ConversionPage
from .pages.dashboard import DashboardPage
from .pages.export_page import ExportPage
from .pages.input_page import InputPage
from .pages.libraries_page import LibrariesPage
from .pages.review_page import ReviewPage
from .pages.settings_page import SettingsPage


class MainWindow(QMainWindow):
    """Customer-facing application shell and page router."""

    route_changed = Signal(str)

    PAGE_SPECS = (
        ("dashboard", "Dashboard", "fa6s.gauge-high"),
        ("input", "Input File", "fa6s.file-excel"),
        ("configuration", "Configuration", "fa6s.sliders"),
        ("libraries", "Libraries", "fa6s.book"),
        ("ai_rag", "AI & Knowledge", "fa6s.brain"),
        ("conversion", "Conversion", "fa6s.arrows-rotate"),
        ("review", "Review", "fa6s.magnifying-glass-chart"),
        ("export", "Export", "fa6s.file-export"),
        ("settings", "Settings", "fa6s.gear"),
    )

    NAV_LABELS = {
        "dashboard": "Dashboard",
        "input": "Input workbook",
        "configuration": "Set up conversion",
        "libraries": "Rules & libraries",
        "ai_rag": "AI & Knowledge",
        "conversion": "Run conversion",
        "review": "Review results",
        "export": "Export",
        "settings": "Settings",
    }

    NAV_DESCRIPTIONS = {
        "dashboard": "See workspace status and recommended next actions",
        "input": "Preview the workbook and choose source cases",
        "configuration": "Choose output details and conversion options",
        "libraries": "Inspect approved TC2 functions and BMS variables",
        "ai_rag": "Check the local Qwen model and supporting documents",
        "conversion": "Run or cancel the live conversion",
        "review": "Compare proposed output and resolve findings",
        "export": "Check readiness and write the TC2 workbook",
        "settings": "Change appearance, paths, and local AI connection",
    }

    ROUTE_CONTEXT = {
        "dashboard": "Workspace overview and recommended next actions",
        "input": "Choose the source cases to include",
        "configuration": "Set the report, template, and conversion options",
        "libraries": "Approved functions, variables, and engineering rules",
        "ai_rag": "Local Qwen connection and supporting-document status",
        "conversion": "Run live conversion and monitor each stage",
        "review": "Compare, correct, and approve the proposed output",
        "export": "Confirm readiness and write the output package",
        "settings": "Appearance, paths, runtime, and product information",
    }

    WORKFLOW_SPECS = (
        ("input", 1, "Input", "Choose cases"),
        ("configuration", 2, "Configure", "Set options"),
        ("conversion", 3, "Convert", "Run live Qwen"),
        ("review", 4, "Review", "Check findings"),
        ("export", 5, "Export", "Write TC2"),
    )

    ROUTE_ALIASES = {
        "input file": "input",
        "configure": "configuration",
        "ai": "ai_rag",
        "ai & rag": "ai_rag",
        "review & validation": "review",
    }

    @property
    def active_page_specs(self) -> tuple[tuple[str, str, str], ...]:
        """Page registry for the shipping shell (AI & Knowledge is opt-in)."""

        if self._include_ai_rag:
            return self.PAGE_SPECS
        return tuple(spec for spec in self.PAGE_SPECS if spec[0] != "ai_rag")

    def __init__(
        self,
        state: Any,
        service: Any,
        theme_manager: Any,
        settings: QSettings,
        parent: QWidget | None = None,
        *,
        include_ai_rag: bool = False,
    ) -> None:
        super().__init__(parent)
        self.state = state
        self.service = service
        self.theme_manager = theme_manager
        self._include_ai_rag = bool(include_ai_rag)
        self.settings = settings
        self._sidebar_expanded_width = 232
        self._sidebar_collapsed_width = 72
        self._sidebar_collapsed = bool(
            self.settings.value("window/sidebar_collapsed", False, type=bool)
        )
        self._current_route = "dashboard"
        self._nav_buttons: dict[str, QPushButton] = {}
        self._sidebar_group_labels: list[QLabel] = []
        self._workflow_buttons: dict[str, WorkflowStepButton] = {}
        self._guide_dialog: ProductGuideDialog | None = None
        self._compact_shell = False
        self._sidebar_auto_collapsed = False
        self.pages: dict[str, QWidget] = {}

        self.setWindowTitle("Conversion Studio")
        self.setObjectName("mainWindow")
        # Soft enough for common Windows laptops at 125–150% DPI (logical ~1024–1280).
        self.setMinimumSize(1024, 640)
        self.resize(1440, 900)

        root = QWidget()
        root.setObjectName("appRoot")
        self.setCentralWidget(root)
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        self.sidebar = self._build_sidebar()
        root_layout.addWidget(self.sidebar)

        workspace = QWidget()
        workspace_layout = QVBoxLayout(workspace)
        workspace_layout.setContentsMargins(0, 0, 0, 0)
        workspace_layout.setSpacing(0)
        root_layout.addWidget(workspace, 1)

        workspace_layout.addWidget(self._build_header())
        workspace_layout.addWidget(self._build_demo_banner())
        workspace_layout.addWidget(self._build_workflow_guide())
        self.stack = QStackedWidget()
        self.stack.setObjectName("contentRouter")
        workspace_layout.addWidget(self.stack, 1)
        workspace_layout.addWidget(self._build_status_bar())

        self._create_pages()
        self.toast = ToastOverlay(root)
        self._connect_state()
        self._install_shortcuts()
        self._restore_window_state()
        self.set_sidebar_collapsed(self._sidebar_collapsed, animate=False)

        initial_route = str(self.settings.value("window/current_route", "dashboard"))
        self.navigate(initial_route if initial_route in self.pages else "dashboard")
        self._refresh_global_state()
        self._update_responsive_mode(self.width(), self.height())

    def _build_sidebar(self) -> QFrame:
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        sidebar.setMinimumWidth(self._sidebar_expanded_width)
        sidebar.setMaximumWidth(self._sidebar_expanded_width)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(12, 16, 12, 14)
        layout.setSpacing(3)

        # Brand block: expanded = logo | copy | chevron; collapsed = logo above chevron.
        self.brand_block = QWidget()
        self.brand_block.setObjectName("brandBlock")
        self.brand_block.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.brand_block.setAutoFillBackground(False)
        self.brand_block_layout = QVBoxLayout(self.brand_block)
        self.brand_block_layout.setContentsMargins(0, 0, 0, 0)
        self.brand_block_layout.setSpacing(8)

        self.brand_top = QHBoxLayout()
        self.brand_top.setContentsMargins(0, 0, 0, 0)
        self.brand_top.setSpacing(10)
        self.brand_mark = QLabel()
        self.brand_mark.setProperty("role", "logo")
        self.brand_mark.setFixedSize(40, 40)
        self.brand_mark.setPixmap(pulsemo_logo_pixmap(40))
        self.brand_mark.setScaledContents(False)
        self.brand_mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.brand_mark.setAccessibleName("Pulsemo Conversion Studio")

        self.brand_copy = QWidget()
        self.brand_copy.setObjectName("sidebarBrandCopy")
        brand_copy_layout = QVBoxLayout(self.brand_copy)
        brand_copy_layout.setContentsMargins(0, 0, 0, 0)
        brand_copy_layout.setSpacing(1)
        brand_copy_layout.addWidget(make_label("Conversion Studio", "sidebarBrand"))
        brand_copy_layout.addWidget(make_label("PULSEMO", "sidebarCaption"))

        self.collapse_button = QPushButton()
        self.collapse_button.setProperty("role", "sidebarControl")
        self.collapse_button.setIcon(themed_icon("fa6s.chevron-left", "#8FA1B7"))
        self.collapse_button.setIconSize(QSize(14, 14))
        self.collapse_button.setFixedSize(28, 28)
        self.collapse_button.setToolTip("Collapse navigation")
        self.collapse_button.setAccessibleName("Collapse navigation")
        self.collapse_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.collapse_button.clicked.connect(self.toggle_sidebar)

        self.brand_top.addWidget(self.brand_mark)
        self.brand_top.addWidget(self.brand_copy, 1)
        self.brand_top.addWidget(self.collapse_button)
        self.brand_block_layout.addLayout(self.brand_top)

        self.brand_collapse_row = QHBoxLayout()
        self.brand_collapse_row.setContentsMargins(0, 0, 0, 0)
        self.brand_collapse_row.setSpacing(0)
        self.brand_block_layout.addLayout(self.brand_collapse_row)

        layout.addWidget(self.brand_block)
        layout.addSpacing(12)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        indexed_specs = {
            route: (index, icon_name)
            for index, (route, _label, icon_name) in enumerate(self.active_page_specs)
        }
        tool_routes = ("libraries", "ai_rag") if self._include_ai_rag else ("libraries",)
        groups = (
            ("OVERVIEW", ("dashboard",)),
            (
                "WORKFLOW",
                ("input", "configuration", "conversion", "review", "export"),
            ),
            ("WORKSPACE TOOLS", tool_routes),
        )
        for group_index, (group_name, routes) in enumerate(groups):
            section = make_label(group_name, "sidebarCaption")
            section.setContentsMargins(10, 7 if group_index else 0, 0, 3)
            self._sidebar_group_labels.append(section)
            if group_index == 0:
                self.nav_section_label = section
            layout.addWidget(section)
            for route in routes:
                index, icon_name = indexed_specs[route]
                button = self._make_nav_button(route, icon_name)
                self.nav_group.addButton(button, index)
                self._nav_buttons[route] = button
                layout.addWidget(button)

        layout.addStretch(1)
        self.settings_separator = QFrame()
        self.settings_separator.setProperty("role", "sidebarSeparator")
        self.settings_separator.setFixedHeight(1)
        layout.addWidget(self.settings_separator)
        layout.addSpacing(3)

        settings_index, settings_icon = indexed_specs["settings"]
        settings_button = self._make_nav_button("settings", settings_icon)
        self.nav_group.addButton(settings_button, settings_index)
        self._nav_buttons["settings"] = settings_button
        layout.addWidget(settings_button)

        self.demo_panel = QFrame()
        self.demo_panel.setProperty("role", "sidebarDemo")
        demo_layout = QHBoxLayout(self.demo_panel)
        demo_layout.setContentsMargins(10, 10, 10, 10)
        demo_layout.setSpacing(9)
        demo_icon = QLabel()
        demo_icon.setPixmap(themed_icon("fa6s.flask", "#F59E0B").pixmap(14, 14))
        demo_layout.addWidget(demo_icon)
        self.demo_copy = QWidget()
        self.demo_copy.setObjectName("sidebarDemoCopy")
        demo_copy_layout = QVBoxLayout(self.demo_copy)
        demo_copy_layout.setContentsMargins(0, 0, 0, 0)
        demo_copy_layout.setSpacing(0)
        demo_copy_layout.addWidget(make_label("Demo workspace", "sidebarBody"))
        demo_copy_layout.addWidget(make_label("Sample data only", "sidebarCaption"))
        demo_layout.addWidget(self.demo_copy, 1)
        layout.addWidget(self.demo_panel)
        # Demo state is already explicit in the header and footer. Hiding this
        # repeated card keeps the navigation quiet and focused.
        self.demo_panel.hide()
        return sidebar

    def _make_nav_button(self, route: str, icon_name: str) -> QPushButton:
        label = self.NAV_LABELS[route]
        description = self.NAV_DESCRIPTIONS[route]
        button = QPushButton(label.replace("&", "&&"))
        button.setProperty("role", "nav")
        button.setCheckable(True)
        button.setIcon(themed_icon(icon_name, "#AAB8C8", "#FFFFFF"))
        button.setIconSize(QSize(16, 16))
        button.setAccessibleName(label)
        button.setAccessibleDescription(description)
        button.setToolTip(f"{label}\n{description}")
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        button.clicked.connect(
            lambda _checked=False, destination=route: self.navigate(destination)
        )
        return button

    def _build_header(self) -> QFrame:
        header = QFrame()
        header.setObjectName("appHeader")
        header.setFixedHeight(56)
        layout = QHBoxLayout(header)
        layout.setContentsMargins(22, 0, 18, 0)
        layout.setSpacing(9)

        context = QVBoxLayout()
        context.setSpacing(0)
        self.workspace_label = make_label("Conversion Studio", "headerTitle")
        self.workspace_label.setAccessibleDescription(self.ROUTE_CONTEXT["dashboard"])
        self.breadcrumb_label = make_label(
            self.ROUTE_CONTEXT["dashboard"],
            "caption",
        )
        context.addWidget(self.workspace_label)
        context.addWidget(self.breadcrumb_label)
        self.breadcrumb_label.hide()
        layout.addLayout(context)
        layout.addStretch(1)

        self.domain_badge = StatusBadge("BMS workspace", "info")
        self.domain_badge.setToolTip("The active engineering domain for this workspace")
        layout.addWidget(self.domain_badge)
        self.model_badge = StatusBadge("Local AI · Ready", "neutral")
        self.model_badge.setToolTip(
            "Status of the local Ollama runtime and selected Qwen model"
        )
        layout.addWidget(self.model_badge)
        # Workspace and model details belong on their own pages. Keeping them out
        # of the global header makes every screen calmer without removing access.
        self.domain_badge.hide()
        self.model_badge.hide()
        self.mode_badge = StatusBadge("DEMO MODE", "warning")
        self.mode_badge.setToolTip(
            "Workspace mode: BMS Mode reads company procedures and writes TC2; "
            "Demo Mode uses prepared sample data only."
        )
        layout.addWidget(self.mode_badge)

        self.help_button = make_button(
            "Guide",
            "headerAction",
            icon=themed_icon("fa6s.circle-question"),
            tooltip="Open the product guide and plain-language definitions (F1)",
        )
        self.help_button.setAccessibleName("Open product guide")
        self.help_button.clicked.connect(self.show_product_guide)
        layout.addWidget(self.help_button)
        return header

    def _build_demo_banner(self) -> QFrame:
        banner = QFrame()
        self.demo_banner = banner
        banner.setObjectName("demoModeBanner")
        banner.setProperty("role", "demoBanner")
        banner.setFixedHeight(40)
        layout = QHBoxLayout(banner)
        layout.setContentsMargins(20, 0, 18, 0)
        layout.setSpacing(10)

        icon = QLabel()
        icon.setPixmap(themed_icon("fa6s.flask", "#F59E0B").pixmap(15, 15))
        icon.setAccessibleName("Demo workspace indicator")
        layout.addWidget(icon)
        layout.addWidget(make_label("DEMO WORKSPACE", "demoBannerTitle"))
        self.demo_banner_copy = make_label(
            "Prepared sample input and review proposal · no company workbook is read · "
            "local Qwen available · no Excel export",
            "demoBannerBody",
        )
        self.demo_banner_copy.setToolTip(
            "This interface demonstrates the intended workflow. All source rows, "
            "documents, and export paths are prepared sample data. Qwen runs locally "
            "when enabled."
        )
        layout.addWidget(self.demo_banner_copy, 1)

        learn_more = make_button(
            "What works?",
            "demoLink",
            icon=themed_icon("fa6s.circle-info", "#F59E0B"),
            tooltip="See which features are interactive and which are simulated",
        )
        learn_more.clicked.connect(self.show_product_guide)
        layout.addWidget(learn_more)
        return banner

    def _build_workflow_guide(self) -> QFrame:
        guide = QFrame()
        guide.setObjectName("workflowGuide")
        guide.setProperty("role", "workflowGuide")
        guide.setFixedHeight(52)
        layout = QHBoxLayout(guide)
        layout.setContentsMargins(18, 5, 18, 5)
        layout.setSpacing(7)

        self.workflow_hint = QWidget()
        self.workflow_hint.setObjectName("workflowHintBox")
        hint_layout = QVBoxLayout(self.workflow_hint)
        hint_layout.setContentsMargins(0, 0, 9, 0)
        hint_layout.setSpacing(1)
        hint_layout.addWidget(make_label("YOUR WORKFLOW", "eyebrow"))
        hint_layout.addWidget(make_label("Select a step", "workflowHint"))
        layout.addWidget(self.workflow_hint)
        self.workflow_hint.hide()

        self.workflow_group = QButtonGroup(self)
        self.workflow_group.setExclusive(True)
        for index, (route, number, title, description) in enumerate(self.WORKFLOW_SPECS):
            if index:
                connector = make_label("›", "workflowConnector")
                connector.setAlignment(Qt.AlignmentFlag.AlignCenter)
                connector.setFixedWidth(12)
                layout.addWidget(connector)
            step = WorkflowStepButton(number, title, description, route)
            step.clicked.connect(
                lambda _checked=False, destination=route: self.navigate(destination)
            )
            self.workflow_group.addButton(step, number)
            self._workflow_buttons[route] = step
            step.set_compact(True)
            layout.addWidget(step, 1)
        return guide

    def _build_status_bar(self) -> QFrame:
        status = QFrame()
        status.setObjectName("globalStatusBar")
        status.setFixedHeight(34)
        layout = QHBoxLayout(status)
        layout.setContentsMargins(16, 0, 18, 0)
        layout.setSpacing(8)
        layout.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        self.status_dot = QLabel("●")
        self.status_dot.setProperty("status", "success")
        layout.addWidget(self.status_dot, 0, Qt.AlignmentFlag.AlignVCenter)
        self.status_message = make_label("Workspace ready", "statusText")
        self.status_message.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(self.status_message, 0, Qt.AlignmentFlag.AlignVCenter)
        self.status_mode = make_label("SAMPLE DATA · LOCAL UI", "statusMode")
        layout.addWidget(self.status_mode, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addStretch(1)
        self.status_counts = make_label("126 rows selected", "statusText")
        self.status_counts.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        layout.addWidget(self.status_counts, 0, Qt.AlignmentFlag.AlignVCenter)
        return status

    def _create_pages(self) -> None:
        constructors: dict[str, Callable[[], QWidget]] = {
            "dashboard": lambda: DashboardPage(self.state),
            "input": lambda: InputPage(self.state),
            "configuration": lambda: ConfigurationPage(self.state),
            "libraries": lambda: LibrariesPage(self.state),
            "conversion": lambda: ConversionPage(self.state, self.service),
            "review": lambda: ReviewPage(self.state, self.service),
            "export": lambda: ExportPage(self.state, self.service),
            "settings": lambda: SettingsPage(
                self.state,
                self.service,
                self.theme_manager,
                self.settings,
            ),
        }
        if self._include_ai_rag:
            constructors["ai_rag"] = lambda: AiRagPage(self.state, self.service)
        for route, _label, _icon in self.active_page_specs:
            page = constructors[route]()
            page.setObjectName(f"{route}Page")
            page.setAccessibleName(_label)
            self.pages[route] = page
            self.stack.addWidget(page)

        open_review = self.pages["export"].findChild(QPushButton, "openReviewFromExport")
        if open_review is not None:
            open_review.clicked.connect(lambda: self.navigate("review"))

    def _connect_state(self) -> None:
        for name in (
            "state_changed",
            "workflow_changed",
            "issues_changed",
            "documents_changed",
            "source_rows_changed",
            "model_status_changed",
        ):
            signal = getattr(self.state, name, None)
            if signal is not None:
                signal.connect(self._refresh_global_state)
        navigation = getattr(self.state, "navigation_requested", None)
        if navigation is not None:
            navigation.connect(self.navigate)
        toast_signal = getattr(self.state, "toast_requested", None)
        if toast_signal is not None:
            toast_signal.connect(self._show_toast)
        self.theme_manager.changed.connect(self._theme_changed)

    def _install_shortcuts(self) -> None:
        for number, (route, label, _icon) in enumerate(self.active_page_specs, start=1):
            action = QAction(f"Open {label}", self)
            action.setShortcut(QKeySequence(f"Ctrl+{number}"))
            action.triggered.connect(
                lambda _checked=False, destination=route: self.navigate(destination)
            )
            self.addAction(action)
        collapse_action = QAction("Toggle sidebar", self)
        collapse_action.setShortcut(QKeySequence("Ctrl+\\"))
        collapse_action.triggered.connect(self.toggle_sidebar)
        self.addAction(collapse_action)
        guide_action = QAction("Open product guide", self)
        guide_action.setShortcut(QKeySequence("F1"))
        guide_action.triggered.connect(self.show_product_guide)
        self.addAction(guide_action)

    def navigate(self, route: str) -> bool:
        normalized = str(route).strip().lower().replace("-", "_")
        normalized = self.ROUTE_ALIASES.get(normalized, normalized)
        if normalized not in self.pages:
            return False
        # Lock Review/Export until a real conversion has completed (BMS mode).
        if normalized in {"review", "export"}:
            mode = getattr(self.state, "workspace_mode", "demo")
            completed = bool(getattr(self.state, "conversion_completed", True))
            if mode == "bms" and not completed:
                toast = getattr(self.state, "toast_requested", None)
                if toast is not None:
                    toast.emit(
                        "Conversion required",
                        "Finish Convert with live Qwen before opening Review or Export.",
                    )
                return False
        self._current_route = normalized
        self.stack.setCurrentWidget(self.pages[normalized])
        self._nav_buttons[normalized].setChecked(True)
        self.breadcrumb_label.setText(self.ROUTE_CONTEXT[normalized])
        self.workspace_label.setAccessibleDescription(self.ROUTE_CONTEXT[normalized])
        self.workspace_label.setToolTip(self.ROUTE_CONTEXT[normalized])
        self._set_checked_workflow_route(normalized)
        self.settings.setValue("window/current_route", normalized)
        self.route_changed.emit(normalized)
        self._refresh_workflow_guide()
        return True

    @property
    def current_route(self) -> str:
        return self._current_route

    def show_product_guide(self) -> None:
        """Open the non-blocking, user-invoked product guide."""

        mode = str(getattr(self.state, "workspace_mode", "demo") or "demo")
        if self._guide_dialog is not None:
            self._guide_dialog.close()
            self._guide_dialog.deleteLater()
            self._guide_dialog = None
        self._guide_dialog = ProductGuideDialog(self, workspace_mode=mode)
        self._guide_dialog.navigate_requested.connect(self.navigate)
        self._guide_dialog.show()
        self._guide_dialog.raise_()
        self._guide_dialog.activateWindow()

    def _set_checked_workflow_route(self, route: str) -> None:
        self.workflow_group.setExclusive(False)
        for destination, button in self._workflow_buttons.items():
            button.setChecked(destination == route)
        self.workflow_group.setExclusive(True)

    def toggle_sidebar(self) -> None:
        self._sidebar_auto_collapsed = False
        self.set_sidebar_collapsed(not self._sidebar_collapsed, animate=True)

    def set_sidebar_collapsed(
        self,
        collapsed: bool,
        *,
        animate: bool = False,
        persist: bool = True,
    ) -> None:
        self._sidebar_collapsed = bool(collapsed)
        target = (
            self._sidebar_collapsed_width
            if self._sidebar_collapsed
            else self._sidebar_expanded_width
        )
        self.sidebar.setMinimumWidth(0)
        if animate:
            self._sidebar_animation = QPropertyAnimation(self.sidebar, b"maximumWidth", self)
            self._sidebar_animation.setDuration(180)
            self._sidebar_animation.setStartValue(self.sidebar.width())
            self._sidebar_animation.setEndValue(target)
            self._sidebar_animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
            self._sidebar_animation.finished.connect(lambda: self.sidebar.setMinimumWidth(target))
            self._sidebar_animation.start()
        else:
            self.sidebar.setMaximumWidth(target)
            self.sidebar.setMinimumWidth(target)

        self.brand_copy.setVisible(not self._sidebar_collapsed)
        for section in self._sidebar_group_labels:
            section.setVisible(not self._sidebar_collapsed)
        self.demo_copy.setVisible(not self._sidebar_collapsed)
        self.demo_panel.setToolTip(
            "Demo workspace · sample data only · no file writes"
            if self._sidebar_collapsed
            else ""
        )
        self._layout_brand_for_sidebar_state()
        self.collapse_button.setIcon(
            themed_icon(
                "fa6s.chevron-right" if self._sidebar_collapsed else "fa6s.chevron-left",
                "#8FA1B7",
            )
        )
        self.collapse_button.setToolTip(
            "Expand navigation" if self._sidebar_collapsed else "Collapse navigation"
        )
        self.collapse_button.setAccessibleName(self.collapse_button.toolTip())
        for route, button in self._nav_buttons.items():
            label = self.NAV_LABELS[route]
            button.setText("" if self._sidebar_collapsed else label.replace("&", "&&"))
            button.setProperty("collapsed", "true" if self._sidebar_collapsed else "false")
            repolish(button)
        if persist:
            self.settings.setValue("window/sidebar_collapsed", self._sidebar_collapsed)

    def _clear_layout(self, layout: QHBoxLayout) -> None:
        while layout.count():
            layout.takeAt(0)

    def _layout_brand_for_sidebar_state(self) -> None:
        """Keep logo and chevron from overlapping when the rail is collapsed."""

        self._clear_layout(self.brand_top)
        self._clear_layout(self.brand_collapse_row)
        collapsed = self._sidebar_collapsed
        mark_size = 36 if collapsed else 40
        self.brand_mark.setFixedSize(mark_size, mark_size)
        self.brand_mark.setPixmap(pulsemo_logo_pixmap(mark_size))
        if collapsed:
            self.brand_top.addStretch(1)
            self.brand_top.addWidget(self.brand_mark)
            self.brand_top.addStretch(1)
            self.brand_collapse_row.addStretch(1)
            self.brand_collapse_row.addWidget(self.collapse_button)
            self.brand_collapse_row.addStretch(1)
        else:
            self.brand_top.addWidget(self.brand_mark)
            self.brand_top.addWidget(self.brand_copy, 1)
            self.brand_top.addWidget(self.collapse_button)

    def _refresh_global_state(self, *_args: Any) -> None:
        stage = getattr(self.state, "workflow_stage", "Ready")
        stage_text = str(getattr(stage, "value", stage))
        model = getattr(self.state, "model_name", "Qwen3 4B")
        model_status = getattr(self.state, "model_status", "Ready")
        model_status_text = str(getattr(model_status, "value", model_status))
        model_key = model_status_text.lower()
        model_badge_status = (
            "success"
            if model_key in {"ready", "running"}
            else "info"
            if model_key == "checking"
            else "warning"
            if model_key in {"stopped", "updating"}
            else "danger"
        )
        self.model_badge.set_status(
            model_badge_status,
            f"Local AI · {model_status_text}",
        )
        self.model_badge.setAccessibleDescription(
            f"Local {model} status: {model_status_text}."
        )

        critical = int(getattr(self.state, "critical_issue_count", 0))
        review = int(getattr(self.state, "review_issue_count", 0))
        setup_blockers = tuple(
            getattr(self.state, "export_configuration_blockers", ())
        )
        running = bool(getattr(self.state, "is_running", False))
        if running:
            self.status_dot.setProperty("status", "info")
            self.status_message.setText(f"{stage_text} · {getattr(self.state, 'progress', 0)}%")
        elif critical or review:
            self.status_dot.setProperty("status", "warning")
            self.status_message.setText(f"Review required · {critical} critical · {review} review")
        elif setup_blockers:
            self.status_dot.setProperty("status", "warning")
            self.status_message.setText("Export blocked · current setup changed")
        else:
            self.status_dot.setProperty("status", "success")
            if getattr(self.state, "workspace_mode", "demo") == "bms":
                self.status_message.setText("Ready to export TC2 workbook")
            else:
                self.status_message.setText("Ready for simulated export")
        repolish(self.status_dot)

        selected = int(getattr(self.state, "selected_row_count", 0))
        if getattr(self.state, "workspace_mode", "demo") == "bms":
            load_error = str(getattr(self.state, "workspace_load_error", "") or "")
            self.status_counts.setText(f"{selected} cases selected")
            self.status_mode.setText("BMS · LOCAL QWEN")
            if load_error:
                self.mode_badge.set_status("danger", "BMS LOAD ERROR")
                self.mode_badge.setToolTip(load_error)
                self.mode_badge.setAccessibleDescription(
                    f"BMS workbook failed to load: {load_error}"
                )
            else:
                self.mode_badge.set_status("success", "BMS MODE")
                self.mode_badge.setToolTip(
                    "Live BMS workspace: reads company procedure Excel and writes TC2."
                )
                self.mode_badge.setAccessibleDescription(
                    "Live BMS workspace converting selected cases with local Qwen."
                )
        else:
            self.status_counts.setText(f"{selected} rows selected")
            self.status_mode.setText("SAMPLE DATA · LOCAL UI")
            self.mode_badge.set_status("warning", "DEMO MODE")
            self.mode_badge.setToolTip(
                "Demo workspace using prepared sample data only (not live BMS conversion)."
            )
            self.mode_badge.setAccessibleDescription(
                "Demo workspace using prepared sample data only."
            )
        self._refresh_workflow_guide()

    def _refresh_workflow_guide(self) -> None:
        stage = getattr(self.state, "workflow_stage", "Ready")
        stage_text = str(getattr(stage, "value", stage)).lower()
        running = bool(getattr(self.state, "is_running", False))
        export_succeeded = bool(getattr(self.state, "export_succeeded", False))
        export_eligible = bool(getattr(self.state, "export_eligible", False))
        blocking = bool(
            int(getattr(self.state, "critical_issue_count", 0))
            or int(getattr(self.state, "review_issue_count", 0))
            or tuple(getattr(self.state, "export_configuration_blockers", ()))
        )
        mode = getattr(self.state, "workspace_mode", "demo")
        conversion_done = bool(getattr(self.state, "conversion_completed", mode != "bms"))
        conversion_complete = conversion_done or stage_text == "complete"

        states = {
            "input": "complete",
            "configuration": "complete",
            "conversion": (
                "current"
                if running
                else "complete"
                if conversion_complete
                else "ready"
            ),
            "review": (
                "locked"
                if not conversion_done
                else "attention"
                if blocking
                else "complete"
            ),
            "export": (
                "locked"
                if not conversion_done
                else "complete"
                if export_succeeded
                else "ready"
                if export_eligible
                else "locked"
            ),
        }
        for route, state in states.items():
            self._workflow_buttons[route].set_state(state)

        # Hard-disable Review/Export until BMS Convert finishes (visual lock alone
        # still allowed clicks and could check the exclusive button group).
        bms_conversion_lock = mode == "bms" and not conversion_done
        for route in ("review", "export"):
            enabled = not bms_conversion_lock
            step = self._workflow_buttons[route]
            step.setEnabled(enabled)
            step.setCursor(
                Qt.CursorShape.ArrowCursor
                if bms_conversion_lock
                else Qt.CursorShape.PointingHandCursor
            )
            step.setFocusPolicy(
                Qt.FocusPolicy.NoFocus
                if bms_conversion_lock
                else Qt.FocusPolicy.StrongFocus
            )
            nav = self._nav_buttons.get(route)
            if nav is not None:
                nav.setEnabled(enabled)
                label = self.NAV_LABELS[route]
                description = self.NAV_DESCRIPTIONS[route]
                nav.setToolTip(
                    "Finish Convert with live Qwen before opening Review or Export."
                    if bms_conversion_lock
                    else f"{label}\n{description}"
                )

    def _show_toast(self, first: str, second: str) -> None:
        levels = {"success", "warning", "danger", "error", "info"}
        normalized = str(second).lower()
        if normalized in levels:
            self.toast.show_message(first, normalized)
            return
        combined = f"{first} — {second}"
        first_lower = first.lower()
        level = (
            "success"
            if any(word in first_lower for word in ("complete", "ready", "success"))
            else "warning"
            if any(word in first_lower for word in ("cancel", "warning"))
            else "info"
        )
        self.toast.show_message(combined, level)

    def _theme_changed(self, mode: str, _accent: str) -> None:
        if getattr(self.state, "workspace_mode", "demo") == "bms":
            self.mode_badge.set_status("success", "BMS MODE")
            self.mode_badge.setAccessibleDescription(
                f"Live BMS workspace · {mode} appearance."
            )
        else:
            self.mode_badge.set_status("warning", "DEMO MODE")
            self.mode_badge.setAccessibleDescription(
                f"Demonstration workspace using the {mode} appearance setting."
            )

    def _update_responsive_mode(self, width: int, height: int | None = None) -> None:
        compact = width < 1180
        if height is None:
            height = self.height()
        self.domain_badge.hide()
        self.model_badge.hide()
        self.status_mode.setVisible(width >= 1240)
        # Demo state is already explicit in the header, sidebar, and footer.
        # The old full-width disclosure repeated the same message on every page.
        self.demo_banner.hide()
        if compact and not self._sidebar_collapsed:
            self._sidebar_auto_collapsed = True
            self.set_sidebar_collapsed(True, animate=False, persist=False)
        elif not compact and self._sidebar_auto_collapsed:
            self.set_sidebar_collapsed(False, animate=False, persist=False)
            self._sidebar_auto_collapsed = False
        if compact == self._compact_shell:
            return
        self._compact_shell = compact
        self.workflow_hint.hide()
        if getattr(self.state, "workspace_mode", "demo") != "bms":
            self.demo_banner_copy.setText(
                "Sample input loaded · local Qwen available · no company files or Excel export"
                if compact
                else "Prepared sample input and review proposal · no company workbook is read · "
                "local Qwen available · no Excel export"
            )
        for button in self._workflow_buttons.values():
            button.set_compact(True)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        # Native HWND exists after show — sync Windows 11 title bar to theme.
        self.theme_manager._sync_windows_chrome(
            self.theme_manager.effective_mode == "dark"
        )

    def resizeEvent(self, event: QResizeEvent) -> None:
        self._update_responsive_mode(event.size().width(), event.size().height())
        super().resizeEvent(event)

    def _restore_window_state(self) -> None:
        geometry = self.settings.value("window/geometry")
        if geometry:
            self.restoreGeometry(geometry)

    def closeEvent(self, event: QCloseEvent) -> None:
        model_service = getattr(self, "model_service", None)
        if model_service is not None:
            model_service.cancel_all()
        self.settings.setValue("window/geometry", self.saveGeometry())
        self.settings.setValue("window/current_route", self._current_route)
        self.settings.sync()
        super().closeEvent(event)
