from __future__ import annotations

from typing import Any

from PySide6.QtCore import QSettings, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (
    QColorDialog,
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..components import (
    Card,
    PageHeader,
    ScrollPage,
    StatusBadge,
    make_button,
    make_label,
    themed_icon,
)


class SettingsPage(ScrollPage):
    def __init__(
        self,
        state: Any,
        service: Any,
        theme_manager: Any,
        settings: QSettings,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.state = state
        self.service = service
        self.theme_manager = theme_manager
        self.settings = settings

        header = PageHeader(
            "Settings",
            "Appearance, local AI connection, logs, and product information.",
        )
        self.content_layout.addWidget(header)

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.setAccessibleName(
            "Appearance, local AI connection, and license information"
        )
        # Long labels + expanding tabs were eliding to "Appearance & worksp…".
        tab_bar = self.tabs.tabBar()
        tab_bar.setObjectName("settingsTabBar")
        tab_bar.setExpanding(False)
        tab_bar.setElideMode(Qt.TextElideMode.ElideNone)
        tab_bar.setUsesScrollButtons(False)
        self.content_layout.addWidget(self.tabs)

        general = QWidget()
        general_layout = QVBoxLayout(general)
        general_layout.setContentsMargins(12, 14, 12, 14)
        general_layout.setSpacing(16)
        self.tabs.addTab(general, "Appearance")

        appearance = Card(margins=(18, 16, 18, 16), spacing=13)
        title = QHBoxLayout()
        appearance_title = make_label("Appearance", "sectionTitle")
        appearance_title.setToolTip(
            "Theme and accent changes apply immediately and are remembered."
        )
        appearance_title.setAccessibleDescription(appearance_title.toolTip())
        title.addWidget(appearance_title)
        title.addStretch()
        appearance.layout_.addLayout(title)
        form = QFormLayout()
        form.setSpacing(11)
        self.theme_combo = QComboBox()
        self.theme_combo.addItem("Follow system", "system")
        self.theme_combo.addItem("Dark", "dark")
        self.theme_combo.addItem("Light", "light")
        self.theme_combo.setAccessibleName("Application theme")
        index = self.theme_combo.findData(self.theme_manager.mode)
        self.theme_combo.setCurrentIndex(max(0, index))
        form.addRow("Theme", self.theme_combo)

        accent_widget = QWidget()
        accent_layout = QHBoxLayout(accent_widget)
        accent_layout.setContentsMargins(0, 0, 0, 0)
        accent_layout.setSpacing(8)
        self.accent_buttons: list[QPushButton] = []
        for name, color in [
            ("Pulsemo cyan", "#00D6D8"),
            ("Electric blue", "#1E7BFF"),
            ("Deep navy", "#00264C"),
            ("Graphite", "#1A1F27"),
        ]:
            button = QPushButton()
            button.setFixedSize(28, 28)
            button.setToolTip(name)
            button.setAccessibleName(f"Use {name} accent")
            button.setAccessibleDescription(f"Accent color {color}")
            button.setCheckable(True)
            button.setProperty("accentColor", color)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setStyleSheet(
                f"QPushButton {{ background-color: {color}; border-radius: 6px; "
                "border: 1px solid rgba(15, 23, 42, 0.18); color: white; "
                "font-weight: 700; } "
                f"QPushButton:checked {{ border: 2px solid {color}; outline: 2px solid white; }}"
            )
            button.clicked.connect(lambda _checked=False, value=color: self._set_accent(value))
            self.accent_buttons.append(button)
            accent_layout.addWidget(button)
        custom = make_button("Custom…", "secondary")
        custom.setAccessibleName("Choose a custom accent color")
        custom.clicked.connect(self._choose_accent)
        accent_layout.addWidget(custom)
        accent_layout.addStretch()
        form.addRow("Accent", accent_widget)
        appearance.layout_.addLayout(form)
        general_layout.addWidget(appearance)

        behavior = Card(margins=(18, 16, 18, 16), spacing=12)
        behavior_title = QHBoxLayout()
        workspace_title = make_label("Workspace", "sectionTitle")
        workspace_title.setToolTip("Reset the current BMS or demo workspace snapshot.")
        workspace_title.setAccessibleDescription(workspace_title.toolTip())
        behavior_title.addWidget(workspace_title)
        bms_mode = getattr(self.state, "workspace_mode", "") == "bms"
        reset = make_button(
            "Reset BMS workspace" if bms_mode else "Reset demo workspace",
            "danger",
            icon=themed_icon("fa6s.rotate-left", "#EF4444"),
            tooltip=(
                "Reload the BMS workbook and clear conversion results."
                if bms_mode
                else "Return all demo rows, findings, progress, and run history "
                "to their initial state."
            ),
        )
        reset.clicked.connect(self._reset_demo)
        behavior_title.addStretch(1)
        behavior_title.addWidget(reset)
        behavior.layout_.addLayout(behavior_title)
        behavior.layout_.addWidget(
            make_label(
                "Reset clears Convert/Review results and reloads the workspace."
                if bms_mode
                else "Demo preferences such as restore-on-launch are not persisted in this build.",
                "muted",
                word_wrap=True,
            )
        )
        general_layout.addWidget(behavior)
        general_layout.addStretch()

        environment = QWidget()
        environment_layout = QVBoxLayout(environment)
        environment_layout.setContentsMargins(12, 14, 12, 14)
        environment_layout.setSpacing(16)
        self.tabs.addTab(environment, "Local AI")

        paths = Card(margins=(18, 16, 18, 16), spacing=12)
        paths_title = QHBoxLayout()
        paths_heading = make_label("Local data paths", "sectionTitle")
        paths_heading.setToolTip(
            "Active locations used by Conversion Studio on this computer."
        )
        paths_heading.setAccessibleDescription(paths_heading.toolTip())
        paths_title.addWidget(paths_heading)
        paths_title.addStretch()
        paths_title.addWidget(StatusBadge("ACTIVE", "success"))
        paths.layout_.addLayout(paths_title)
        path_form = QFormLayout()
        path_form.setSpacing(10)
        self.path_fields: dict[str, QLineEdit] = {}
        from hil_test_case_converter.core.user_paths import (
            audit_dir,
            exports_dir,
            logs_dir,
        )

        for label, value in [
            ("Application logs", str(logs_dir() / "conversion-studio.log")),
            ("Conversion audit", str(audit_dir())),
            ("Default exports", str(exports_dir())),
            (
                "BMS workbook",
                str(getattr(self.state, "input_workbook_path", "") or "(resolved at launch)"),
            ),
        ]:
            edit = QLineEdit(value)
            edit.setReadOnly(True)
            edit.setToolTip(value)
            edit.setAccessibleName(f"{label} path")
            self.path_fields[label] = edit
            path_form.addRow(label, edit)
        paths.layout_.addLayout(path_form)
        open_logs = make_button("Open logs folder", "secondary")
        open_logs.clicked.connect(self._open_logs_folder)
        paths.layout_.addWidget(open_logs, 0, Qt.AlignmentFlag.AlignLeft)
        environment_layout.addWidget(paths)

        runtime = Card(margins=(18, 16, 18, 16), spacing=12)
        runtime_title = QHBoxLayout()
        runtime_heading = make_label("Local AI connection", "sectionTitle")
        runtime_heading.setToolTip(
            "The model runs through Ollama on this computer. Remote endpoints are blocked."
        )
        runtime_heading.setAccessibleDescription(runtime_heading.toolTip())
        runtime_title.addWidget(runtime_heading)
        runtime_title.addStretch()
        self.runtime_badge = StatusBadge("CHECKING", "info")
        runtime_title.addWidget(self.runtime_badge)
        runtime.layout_.addLayout(runtime_title)
        runtime_form = QFormLayout()
        runtime_form.setSpacing(10)
        self.endpoint = QLineEdit(
            str(getattr(self.state, "model_endpoint", "http://127.0.0.1:11434"))
        )
        self.endpoint.setAccessibleName("Local Ollama endpoint")
        self.model = QComboBox()
        self.model.setObjectName("settingsModelCombo")
        from hil_test_case_converter.core.model_profiles import (
            APPROVED_MODEL_PROFILES,
            resolve_model_id,
        )

        for display, model_id in APPROVED_MODEL_PROFILES:
            suffix = {
                "qwen3:4b": "faster · ~15–30s/case · less reliable JSON",
                "qwen3:8b": "balanced quality / speed",
                "qwen3:14b": "recommended for demos · slower",
                "qwen3.6:27b": "not recommended for Convert",
            }.get(model_id, "")
            label = f"{display} ({suffix})" if suffix else display
            self.model.addItem(label, model_id)
        try:
            current_id = resolve_model_id(str(getattr(self.state, "model_id", "qwen3:14b")))
        except ValueError:
            current_id = "qwen3:14b"
        self.model.setCurrentIndex(max(0, self.model.findData(current_id)))
        self.model.setAccessibleName("Local Qwen model")
        self.endpoint.setToolTip(
            "Only http://127.0.0.1, localhost, or ::1 is accepted in this build."
        )
        runtime_form.addRow("Ollama endpoint", self.endpoint)
        runtime_form.addRow("Model", self.model)
        runtime.layout_.addLayout(runtime_form)
        connection_actions = QHBoxLayout()
        connection_actions.addStretch(1)
        self.save_ai = make_button(
            "Save and check",
            "primary",
            icon=themed_icon("fa6s.plug-circle-check", "#FFFFFF"),
        )
        self.save_ai.setObjectName("settingsSaveAiButton")
        self.save_ai.setToolTip(
            "Saves this local connection and verifies the Ollama runtime and model."
        )
        self.save_ai.clicked.connect(self._save_ai_connection)
        connection_actions.addWidget(self.save_ai)
        runtime.layout_.addLayout(connection_actions)
        environment_layout.insertWidget(0, runtime)

        support = Card(margins=(18, 16, 18, 16), spacing=11)
        support.layout_.addWidget(make_label("Support & audit", "sectionTitle"))
        support.layout_.addWidget(
            make_label(
                "Each Convert run writes a JSON audit file under the Documents/HIL Exports/audit "
                "folder (OneDrive Documents when Windows redirects it). "
                "Application logs are written under Documents/HIL Exports/logs. "
                "This desktop app does not implement network authentication or multi-user roles.",
                "muted",
                word_wrap=True,
            )
        )
        environment_layout.addWidget(support)
        environment_layout.addStretch()

        about = QWidget()
        about_layout = QVBoxLayout(about)
        about_layout.setContentsMargins(12, 14, 12, 14)
        about_layout.setSpacing(16)
        self.tabs.addTab(about, "About")

        from hil_test_case_converter import __version__
        from hil_test_case_converter.ui.components import pulsemo_logo_pixmap

        product = Card(role="hero", horizontal=True, margins=(20, 18, 20, 18), spacing=16)
        mark = QLabel()
        mark.setProperty("role", "logo")
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark.setFixedSize(54, 54)
        mark.setPixmap(pulsemo_logo_pixmap(54))
        product.layout_.addWidget(mark)
        product_text = QVBoxLayout()
        product_text.setSpacing(2)
        product_title = make_label("Conversion Studio", "title")
        product_title.setToolTip(
            f"Pulsemo Conversion Studio · Version {__version__} · Python 3.11 · PySide6"
        )
        product_title.setAccessibleDescription(
            "Pulsemo Conversion Studio. Convert BMS procedures to company-standard TC2 "
            "with local Qwen."
        )
        product_text.addWidget(product_title)
        product_text.addWidget(make_label("by Pulsemo", "caption"))
        product.layout_.addLayout(product_text, 1)
        product.layout_.addWidget(StatusBadge(f"PULSEMO · {__version__}", "info"))
        about_layout.addWidget(product)

        licenses = Card(margins=(18, 16, 18, 16), spacing=10)
        licenses.layout_.addWidget(make_label("Third-party software", "sectionTitle"))
        license_rows = [
            ("PySide6 / Qt", "LGPLv3, GPLv3, or commercial license"),
            ("PyQtDarkTheme", "MIT"),
            ("QExtraWidgets", "MIT"),
            ("QtAwesome", "MIT · Font Awesome attribution applies"),
            ("openpyxl", "MIT"),
            ("PyYAML", "MIT"),
            ("IBM Plex Sans / Mono", "SIL OFL 1.1 · bundled in assets/fonts"),
            ("Ollama (external)", "MIT repository · not bundled"),
            ("Qwen3 (external)", "Model license · not bundled · pull via Ollama"),
            ("Nuitka", "Build-time license and binary exception apply"),
            ("Inno Setup", "Commercial distribution review required"),
        ]
        for library, license_text in license_rows:
            row = QHBoxLayout()
            row.addWidget(make_label(library, "body"))
            row.addStretch()
            row.addWidget(make_label(license_text, "muted"))
            licenses.layout_.addLayout(row)
        licenses.layout_.addWidget(
            make_label(
                "See THIRD_PARTY_NOTICES.md and LICENSES/ in the project for distribution details. "
                "Company legal review remains required before customer release.",
                "caption",
                word_wrap=True,
            )
        )
        about_layout.addWidget(licenses)
        about_layout.addStretch()

        self.theme_combo.currentIndexChanged.connect(self._theme_changed)
        self.state.state_changed.connect(self._refresh_ai_connection)
        self.state.model_status_changed.connect(self._refresh_ai_connection)
        self.model.currentIndexChanged.connect(self._refresh_ai_connection)
        self.endpoint.textChanged.connect(self._refresh_ai_connection)
        self._refresh_accent_buttons()
        self._refresh_ai_connection()

    def _theme_changed(self) -> None:
        mode = str(self.theme_combo.currentData())
        self.theme_manager.apply(mode=mode)
        self._emit_toast(f"Theme changed to {self.theme_combo.currentText()}.", "success")

    def _set_accent(self, color: str) -> None:
        self.theme_manager.apply(accent=color)
        self._refresh_accent_buttons()
        self._emit_toast("Application accent updated.", "success")

    def _refresh_accent_buttons(self) -> None:
        selected = str(self.theme_manager.accent).upper()
        for button in self.accent_buttons:
            color = str(button.property("accentColor")).upper()
            checked = color == selected
            button.setChecked(checked)
            button.setText("✓" if checked else "")

    def _choose_accent(self) -> None:
        color = QColorDialog.getColor(
            QColor(self.theme_manager.accent), self, "Choose accent color"
        )
        if color.isValid():
            self._set_accent(color.name())

    def _reset_demo(self) -> None:
        bms_mode = getattr(self.state, "workspace_mode", "") == "bms"
        self.service.reset()
        if bms_mode:
            self._emit_toast("BMS workspace reloaded; conversion results cleared.", "success")
        else:
            self._emit_toast("Demo workspace restored to its initial state.", "success")

    def _open_logs_folder(self) -> None:
        from hil_test_case_converter.core.user_paths import logs_dir

        path = logs_dir()
        opened = QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        if opened:
            self._emit_toast(f"Opened logs folder · {path}", "info")
        else:
            self._emit_toast(f"Logs folder: {path}", "info")

    def _save_ai_connection(self) -> None:
        endpoint = self.endpoint.text().strip()
        from hil_test_case_converter.core.model_profiles import resolve_model_id

        try:
            model_id = resolve_model_id(str(self.model.currentData() or ""))
        except ValueError as exc:
            self._emit_toast(str(exc), "error")
            return
        try:
            configured = self.service.set_model_configuration(
                endpoint=endpoint,
                model_id=model_id,
            )
        except ValueError as exc:
            self._emit_toast(str(exc), "error")
            return
        if not configured:
            self._emit_toast(
                "Live AI is disabled in this automated-test session.",
                "info",
            )
            return
        self.settings.setValue("model/endpoint", endpoint)
        self.settings.setValue("model/id", model_id)
        self.settings.sync()
        self._emit_toast("Local AI connection saved; checking Ollama…", "info")
        self._refresh_ai_connection()

    def _selection_matches_active(self) -> bool:
        """True when the form matches the live model already applied in AppState."""

        from hil_test_case_converter.core.model_profiles import resolve_model_id

        try:
            selected = resolve_model_id(str(self.model.currentData() or ""))
        except ValueError:
            return False
        endpoint = self.endpoint.text().strip()
        active_id = str(getattr(self.state, "model_id", "") or "")
        active_endpoint = str(getattr(self.state, "model_endpoint", "") or "").strip()
        try:
            active_id = resolve_model_id(active_id)
        except ValueError:
            pass
        return selected == active_id and endpoint == active_endpoint

    def _refresh_ai_connection(self) -> None:
        if not hasattr(self, "runtime_badge"):
            return
        if not self._selection_matches_active():
            self.runtime_badge.set_status("warning", "Save and check")
            self.runtime_badge.setToolTip(
                "This selection is not active yet. Click Save and check to apply it."
            )
            self.runtime_badge.setAccessibleName("Model selection not saved")
            return

        status = str(
            getattr(
                getattr(self.state, "model_status", ""),
                "value",
                getattr(self.state, "model_status", ""),
            )
        )
        status_key = status.upper()
        style = (
            "success"
            if status_key in {"READY", "RUNNING"}
            else "info"
            if status_key == "CHECKING"
            else "warning"
            if status_key in {"STOPPED", "UPDATING"}
            else "danger"
        )
        label = status if status else "Unknown"
        # Prefer the friendly Ready label when the active model is confirmed.
        if status_key == "READY":
            label = "Ready"
        elif status_key == "RUNNING":
            label = "Running"
        elif status_key == "CHECKING":
            label = "Checking"
        self.runtime_badge.set_status(style, label)
        active = str(getattr(self.state, "model_id", "") or "")
        self.runtime_badge.setToolTip(
            f"Active model: {active}" if active else "Local Ollama connection status."
        )
        self.runtime_badge.setAccessibleName(f"Local AI status: {label}")

    def _emit_toast(self, message: str, level: str) -> None:
        signal = getattr(self.state, "toast_requested", None)
        if signal is not None:
            signal.emit(message, level)
