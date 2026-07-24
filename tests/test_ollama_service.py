from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

import pytest

from hil_test_case_converter.core import (
    AppState,
    DemoWorkflowService,
    ModelStatus,
    OllamaClient,
    OllamaClientError,
    OllamaModelService,
    build_demo_fixture,
)
from hil_test_case_converter.core.model_profiles import (
    MODEL_ID_BY_DISPLAY_NAME,
    model_is_installed,
    resolve_model_id,
)


def _structured_response() -> Mapping[str, Any]:
    return {
        "message": {
            "content": json.dumps(
                {
                    "steps": [
                        {
                            "source_row": 8,
                            "function": "xILRead",
                            "p1": "VCUPowerSupply",
                            "p2": "12",
                            "p3": "",
                            "p4": "V",
                            "p5": "",
                            "description": "Read the VCU supply voltage",
                            "confidence": 0.91,
                        }
                    ]
                }
            )
        }
    }


def test_resolve_model_id_maps_all_approved_display_names() -> None:
    assert resolve_model_id("Qwen3 4B") == "qwen3:4b"
    assert resolve_model_id("Qwen3 8B") == "qwen3:8b"
    assert resolve_model_id("Qwen3 14B Q4_K_M") == "qwen3:14b"
    assert resolve_model_id("Qwen3.6 27B") == "qwen3.6:27b"
    assert resolve_model_id("qwen3:4b") == "qwen3:4b"
    assert set(MODEL_ID_BY_DISPLAY_NAME) == {
        "Qwen3 4B",
        "Qwen3 8B",
        "Qwen3 14B Q4_K_M",
        "Qwen3.6 27B",
    }
    with pytest.raises(ValueError, match="Unsupported model"):
        resolve_model_id("totally-unknown:99b")


def test_model_is_installed_accepts_compatible_tags() -> None:
    installed = ["qwen3:4b", "qwen3:8b", "qwen3:14b"]
    assert model_is_installed("qwen3:4b", installed)
    assert model_is_installed("qwen3:8b", installed)
    assert not model_is_installed("qwen3.6:27b", installed)
    assert model_is_installed("qwen3:4b", ["qwen3:4b-q4_K_M"])


def test_client_configure_accepts_display_name() -> None:
    client = OllamaClient(model_id="Qwen3 8B")
    assert client.model_id == "qwen3:8b"
    client.configure(model_id="Qwen3 4B")
    assert client.model_id == "qwen3:4b"


def test_client_health_finds_exact_local_model() -> None:
    calls: list[tuple[str, str]] = []

    def transport(
        method: str,
        url: str,
        _payload: dict[str, Any] | None,
        _timeout: float,
    ) -> Mapping[str, Any]:
        calls.append((method, url))
        if url.endswith("/api/version"):
            return {"version": "0.31.2"}
        return {"models": [{"name": "qwen3:14b"}, {"name": "nomic-embed-text:latest"}]}

    result = OllamaClient(transport=transport).health()

    assert result["version"] == "0.31.2"
    assert result["model_installed"] is True
    assert calls == [
        ("GET", "http://127.0.0.1:11434/api/version"),
        ("GET", "http://127.0.0.1:11434/api/tags"),
    ]


def test_client_rejects_remote_endpoint() -> None:
    with pytest.raises(ValueError, match="Only a local Ollama endpoint"):
        OllamaClient(endpoint="https://models.example.com")


def test_client_parses_strict_structured_tc1_result() -> None:
    captured: dict[str, Any] = {}

    def transport(
        method: str,
        url: str,
        payload: dict[str, Any] | None,
        _timeout: float,
    ) -> Mapping[str, Any]:
        captured.update({"method": method, "url": url, "payload": payload})
        return _structured_response()

    fixture = build_demo_fixture()
    result = OllamaClient(transport=transport).analyze_rows(
        "analysis-test",
        fixture.source_rows[:2],
        fixture.library_definitions,
    )

    assert result.model_id == "qwen3:14b"
    assert result.input_row_count == 2
    assert result.step_count == 1
    assert result.proposed_steps[0].function == "xILRead"
    assert result.proposed_steps[0].p1 == "VCUPowerSupply"
    assert result.proposed_steps[0].confidence == pytest.approx(0.91)
    assert captured["method"] == "POST"
    assert captured["url"].endswith("/api/chat")
    assert captured["payload"]["stream"] is False
    assert captured["payload"]["think"] is False
    assert captured["payload"]["format"]["properties"]["steps"]["type"] == "array"


def test_client_rejects_unstructured_model_text() -> None:
    def transport(
        _method: str,
        _url: str,
        _payload: dict[str, Any] | None,
        _timeout: float,
    ) -> Mapping[str, Any]:
        return {"message": {"content": "I would use xILRead."}}

    fixture = build_demo_fixture()
    with pytest.raises(OllamaClientError, match="required JSON structure"):
        OllamaClient(transport=transport).analyze_rows(
            "analysis-test",
            fixture.source_rows[:1],
            fixture.library_definitions,
        )


def test_qt_model_service_updates_state_without_blocking(qtbot) -> None:
    def transport(
        _method: str,
        url: str,
        _payload: dict[str, Any] | None,
        _timeout: float,
    ) -> Mapping[str, Any]:
        if url.endswith("/api/version"):
            return {"version": "0.31.2"}
        return {"models": [{"name": "qwen3:14b"}]}

    state = AppState()
    service = OllamaModelService(state, OllamaClient(transport=transport))

    with qtbot.waitSignal(service.health_checked, timeout=1500) as signal:
        service.check_connection()

    assert signal.args[0] is True
    assert state.model_status is ModelStatus.READY
    assert state.model_installed is True
    assert state.model_runtime_version == "0.31.2"


def test_conversion_replaces_fixture_with_live_structured_result(qtbot) -> None:
    def transport(
        _method: str,
        url: str,
        _payload: dict[str, Any] | None,
        _timeout: float,
    ) -> Mapping[str, Any]:
        if url.endswith("/api/chat"):
            return _structured_response()
        raise AssertionError(f"Unexpected request: {url}")

    state = AppState()
    model_service = OllamaModelService(state, OllamaClient(transport=transport))
    workflow = DemoWorkflowService(
        state,
        model_service=model_service,
        tick_interval_ms=100_000,
    )

    assert workflow.start()
    for _ in range(9):
        workflow.advance_once()
    qtbot.waitUntil(lambda: workflow._used_live_agent, timeout=1500)

    assert state.step_count == 1
    assert state.proposed_steps[0].p1 == "VCUPowerSupply"
    assert state.agent_last_result is not None
    assert state.model_status is ModelStatus.RUNNING
    assert any(
        issue.title == "Expected result not verified"
        for issue in state.issues
    )

    while state.is_running:
        workflow.advance_once()
    assert state.progress == 100
