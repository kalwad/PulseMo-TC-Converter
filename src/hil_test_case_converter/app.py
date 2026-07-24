from __future__ import annotations

import os
import sys
from collections.abc import Sequence

from PySide6.QtCore import QCoreApplication, QSettings, Qt, QTimer
from PySide6.QtWidgets import QApplication

from . import __version__
from .core.logging_setup import configure_logging
from .core.ollama_service import OllamaClient, OllamaModelService
from .core.services import WorkflowService
from .core.state import AppState
from .ui.components import build_app_icon
from .ui.main_window import MainWindow
from .ui.theme import ThemeManager

ORGANIZATION_NAME = "Pulsemo"
APPLICATION_NAME = "Conversion Studio"


def _env_flag(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in {"1", "true", "yes", "on"}


def create_application(
    argv: Sequence[str] | None = None,
    *,
    settings: QSettings | None = None,
    enable_live_model: bool = True,
    use_bms_workspace: bool = False,
    include_ai_rag: bool | None = None,
) -> tuple[QApplication, MainWindow]:
    """Create the application graph without starting the event loop.

    ``include_ai_rag`` defaults to False for shipping. Pass True or set
    ``HIL_ENABLE_AI_RAG=1`` to show the experimental AI & Knowledge page.
    """

    configure_logging()
    QCoreApplication.setOrganizationName(ORGANIZATION_NAME)
    QCoreApplication.setApplicationName(APPLICATION_NAME)
    QCoreApplication.setApplicationVersion(__version__)
    existing_app = QApplication.instance()
    if existing_app is None:
        QApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )
        app = QApplication(list(argv or sys.argv))
    else:
        app = existing_app
    app.setApplicationDisplayName(APPLICATION_NAME)
    app.setWindowIcon(build_app_icon())
    app.setQuitOnLastWindowClosed(True)

    app_settings = settings or QSettings()
    theme_manager = ThemeManager(app, app_settings)
    theme_manager.apply()
    state = AppState(use_bms_workspace=use_bms_workspace)
    model_service: OllamaModelService | None = None
    if enable_live_model:
        endpoint = str(
            app_settings.value(
                "model/endpoint",
                OllamaClient.DEFAULT_ENDPOINT,
            )
        )
        from hil_test_case_converter.core.model_profiles import resolve_model_id

        raw_model_id = str(
            app_settings.value(
                "model/id",
                OllamaClient.DEFAULT_MODEL_ID,
            )
        )
        try:
            model_id = resolve_model_id(raw_model_id)
        except ValueError:
            model_id = OllamaClient.DEFAULT_MODEL_ID
            app_settings.setValue("model/id", model_id)
        # One-time upgrade from the old 4B product default (flaky JSON on live Convert).
        if not app_settings.value("model/stable_default_v1", False):
            if model_id == "qwen3:4b":
                model_id = OllamaClient.DEFAULT_MODEL_ID
            app_settings.setValue("model/stable_default_v1", True)
        # Always persist the resolved demo default so Settings cannot show a blank model.
        app_settings.setValue("model/id", model_id)
        try:
            client = OllamaClient(endpoint=endpoint, model_id=model_id)
        except ValueError:
            client = OllamaClient()
            model_id = client.model_id
            app_settings.setValue("model/id", model_id)
        model_service = OllamaModelService(state, client)
        # Keep shell labels in sync with the resolved runtime model.
        from hil_test_case_converter.core.model_profiles import DISPLAY_NAME_BY_MODEL_ID

        state.model_id = client.model_id
        state.model_name = DISPLAY_NAME_BY_MODEL_ID.get(client.model_id, client.model_id)
    service = WorkflowService(state, model_service=model_service)
    if include_ai_rag is None:
        include_ai_rag = _env_flag("HIL_ENABLE_AI_RAG")
    window = MainWindow(
        state,
        service,
        theme_manager,
        app_settings,
        include_ai_rag=include_ai_rag,
    )

    # Keep the graph discoverable for tests and future application integrations.
    window.app_state = state
    window.workflow_service = service
    window.model_service = model_service
    window.theme = theme_manager
    if model_service is not None:
        QTimer.singleShot(0, model_service.check_connection)
    return app, window


def main(argv: Sequence[str] | None = None) -> int:
    app, window = create_application(argv, use_bms_workspace=True)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
