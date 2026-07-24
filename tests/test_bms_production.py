"""Guards for BMS-supervised production hardening."""

from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtWidgets import QLabel

from hil_test_case_converter.core.audit import new_conversion_id, write_conversion_audit
from hil_test_case_converter.core.domain import ProposedStep
from hil_test_case_converter.core.state import AppState
from hil_test_case_converter.domains.registry import get_default_registry
from hil_test_case_converter.pipeline.converter import QwenConverter


def test_production_registry_is_bms_only() -> None:
    registry = get_default_registry()
    assert registry.keys() == ("bms",)

    stubs = get_default_registry(include_stubs=True)
    assert set(stubs.keys()) == {"adas", "bms", "charging"}


def test_converter_defaults_prefer_canonical_repair_off() -> None:
    from hil_test_case_converter.domains.bms.model import BMSModel
    from hil_test_case_converter.pipeline.domain_config import load_domain_config

    config = load_domain_config(BMSModel())
    converter = QwenConverter(config, use_model=False)
    assert converter.prefer_canonical_repair is False


def test_write_conversion_audit_roundtrip(tmp_path: Path, monkeypatch) -> None:
    target = tmp_path / "audit"
    target.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(
        "hil_test_case_converter.core.audit._audit_dir",
        lambda: target,
    )
    conversion_id = new_conversion_id()
    path = write_conversion_audit(
        conversion_id=conversion_id,
        model_id="qwen3:4b",
        workbook_path="/tmp/bms.xlsx",
        summary={"case_count": 2, "step_count": 10, "issue_count": 1},
        timings=[{"case_id": "TC-1", "seconds": 1.2, "ok": True}],
        failures=[{"case_id": "TC-2", "error": "timeout"}],
        total_seconds=12.5,
    )
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["conversion_id"] == conversion_id
    assert payload["domain"] == "bms"
    assert payload["failure_count"] == 1
    assert payload["prefer_canonical_repair"] is False
    assert path.parent == tmp_path / "audit"


def test_bms_export_blocked_when_conversion_failures_present() -> None:
    state = AppState(use_gold_workspace=False)
    state.workspace_mode = "bms"
    state.conversion_completed = True
    state.conversion_failure_count = 2
    state.proposed_steps = [
        ProposedStep(step_number=1, function="Wait", p1="1000", active=True)
    ]
    state.issues = []
    for row in state.source_rows:
        row.selected = True

    blockers = state.export_configuration_blockers
    assert any("failed during Convert" in reason for reason in blockers)
    assert not state.export_eligible

    state.conversion_failure_count = 0
    assert not any(
        "failed during Convert" in reason for reason in state.export_configuration_blockers
    )


def test_settings_exposes_audit_paths_not_fake_admin(application_harness) -> None:
    _app, window, _settings, _path = application_harness
    page = window.pages["settings"]
    assert "Application logs" in page.path_fields
    assert "Conversion audit" in page.path_fields
    label_text = " ".join(
        label.text() for label in page.findChildren(QLabel) if label.text()
    )
    assert "Future administrator controls" not in label_text
    assert "Support & audit" in label_text
    assert "IBM Plex" in label_text


def test_bundled_fonts_and_logo_resolve_from_repo_assets() -> None:
    from hil_test_case_converter.ui.assets import fonts_dir, resolve_asset
    from hil_test_case_converter.ui.theme import register_application_fonts

    font_root = fonts_dir()
    assert font_root is not None
    assert (font_root / "IBMPlexSans-Regular.otf").is_file()
    assert resolve_asset("assets", "pulsemo_logo.png") is not None
    assert register_application_fonts() == "IBM Plex Sans"


def test_exports_dir_is_under_documents() -> None:
    from hil_test_case_converter.core.user_paths import documents_dir, exports_dir

    exports = exports_dir()
    assert exports.name == "HIL Exports"
    assert documents_dir() in exports.parents or exports.parent == documents_dir()


def test_window_minimum_size_fits_windows_laptop_scaling(application_harness) -> None:
    _app, window, _settings, _path = application_harness
    assert window.minimumWidth() <= 1024
    assert window.minimumHeight() <= 640
