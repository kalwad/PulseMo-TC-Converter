"""Unit tests for tolerant model JSON decoding (no live Ollama)."""

from __future__ import annotations

import pytest

from hil_test_case_converter.pipeline.ollama_client import OllamaError, loads_model_json


def test_loads_model_json_direct_object() -> None:
    decoded = loads_model_json('{"steps":[{"function":"wait","p1":"1","p2":"","p3":"","p4":"","p5":""}]}')
    assert isinstance(decoded["steps"], list)
    assert decoded["steps"][0]["function"] == "wait"


def test_loads_model_json_strips_markdown_fence() -> None:
    raw = """Here you go:
```json
{"steps":[{"function":"xILWrite","p1":"IgnitionStatus","p2":"1","p3":"","p4":"","p5":""}]}
```
"""
    decoded = loads_model_json(raw)
    assert decoded["steps"][0]["function"] == "xILWrite"


def test_loads_model_json_extracts_embedded_object() -> None:
    raw = 'Sure.\n{"steps":[{"function":"wait","p1":"2","p2":"","p3":"","p4":"","p5":""}]}\nThanks'
    decoded = loads_model_json(raw)
    assert decoded["steps"][0]["p1"] == "2"


def test_loads_model_json_keeps_raw_excerpt_on_failure() -> None:
    with pytest.raises(OllamaError) as caught:
        loads_model_json("not json at all {{{")
    assert "not valid JSON" in str(caught.value)
    assert "not json at all" in caught.value.raw_response
