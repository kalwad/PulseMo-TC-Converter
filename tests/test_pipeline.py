"""Tests for the BMS → TC2 core conversion pipeline."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hil_test_case_converter.domains.registry import get_default_registry
from hil_test_case_converter.pipeline.accuracy import compare_blocks, compare_workbooks
from hil_test_case_converter.pipeline.bms_reader import (
    load_all_bms_cases,
    load_cases_for_manifest,
    load_manifest,
    read_bms_sheet,
)
from hil_test_case_converter.pipeline.converter import (
    QwenConverter,
    _normalize_function,
    build_user_prompt,
)
from hil_test_case_converter.pipeline.domain_config import load_domain_config
from hil_test_case_converter.pipeline.models import NormalizedTestCase, PipelineStep, TestCaseBlock
from hil_test_case_converter.pipeline.repair import (
    canonicalize_variable,
    matches_power_up_pattern,
    repair_steps,
)
from hil_test_case_converter.pipeline.tc2_io import read_tc2_workbook, write_tc2_workbook

REPO_ROOT = Path(__file__).resolve().parents[1]
GOLD_TC2 = REPO_ROOT / "TC2.xlsx"
BMS_INPUT = REPO_ROOT / "BMS_Test_Procedures_LB_6B_CR7.xlsx"
MANIFEST = REPO_ROOT / "assets" / "gold" / "manifest.json"


pytestmark = pytest.mark.skipif(
    not GOLD_TC2.exists() or not BMS_INPUT.exists(),
    reason="Gold BMS/TC2 workbooks are not present in the workspace",
)


def test_manifest_maps_ten_impact_cases() -> None:
    manifest = load_manifest(MANIFEST)
    assert manifest["domain"] == "bms"
    assert len(manifest["cases"]) == 10
    assert manifest["cases"][0]["output_tc_id"] == "TC1"
    assert manifest["cases"][-1]["test_case_id"] == "TC_ImpactResponse_010"


def test_tc2_roundtrip_scores_100(tmp_path: Path) -> None:
    blocks = read_tc2_workbook(GOLD_TC2)
    assert len(blocks) == 10
    assert blocks[0].tc_id == "TC1"
    active = [step for step in blocks[0].steps if step.function != "empty"]
    assert len(active) == 20

    out = tmp_path / "roundtrip.xlsx"
    write_tc2_workbook(blocks, out)
    report = compare_workbooks(GOLD_TC2, out)
    assert report.overall_accuracy == 1.0
    assert len(report.mismatches) == 0


def test_bms_reader_loads_manifest_cases() -> None:
    manifest = load_manifest(MANIFEST)
    cases = load_cases_for_manifest(BMS_INPUT, manifest)
    assert len(cases) == 10
    assert cases[0].test_case_id == "TC_ImpactResponse_001"
    assert cases[0].output_tc_id == "TC1"
    assert "POWER UP" in cases[0].procedure.upper() or cases[0].procedure


def test_read_impact_response_sheet() -> None:
    cases = read_bms_sheet(BMS_INPUT, "Impact Response")
    assert len(cases) >= 10
    ids = {case.test_case_id for case in cases}
    assert "TC_ImpactResponse_001" in ids


def test_load_all_bms_cases_covers_diverse_sheets() -> None:
    cases = load_all_bms_cases(BMS_INPUT)
    sheets = {case.sheet for case in cases}
    assert len(cases) >= 600
    assert "Impact Response" in sheets
    assert "SOC" in sheets
    assert "Contactor Control" in sheets


def test_normalize_function_aliases() -> None:
    allowed = {"xILWrite", "xILRead", "wait", "xILRevertAll", "empty"}
    assert _normalize_function("xilwrite", allowed) == "xILWrite"
    assert _normalize_function("Write", allowed) == "xILWrite"
    assert _normalize_function("delay", allowed) == "wait"


def test_load_selected_cases_fails_loud_on_missing_ids() -> None:
    from hil_test_case_converter.core.domain import SourceRow
    from hil_test_case_converter.core.live_conversion import _load_selected_cases

    rows = [
        SourceRow(
            row_number=9999,
            worksheet="Impact Response",
            test_case_id="TC_DOES_NOT_EXIST",
            requirement_id="",
            description="",
            precondition="",
            action="",
            expected_result="",
            variable="",
            value="",
            unit="",
            selected=True,
        )
    ]
    with pytest.raises(ValueError, match="could not be loaded"):
        _load_selected_cases(BMS_INPUT, rows)


def test_bms_workspace_has_no_fake_history() -> None:
    from hil_test_case_converter.core.gold_workspace import build_bms_workspace

    fixture, _format_steps, _blocks = build_bms_workspace()
    assert fixture.documents == []
    assert fixture.runs == []
    assert len(fixture.source_rows) >= 600
    assert any(item.name == "xILWrite" for item in fixture.library_definitions)


def test_domain_registry_and_bms_config() -> None:
    registry = get_default_registry()
    assert registry.keys() == ("bms",)
    stubs = get_default_registry(include_stubs=True)
    assert set(stubs.keys()) == {"adas", "bms", "charging"}
    config = load_domain_config(registry.get("bms"))
    assert "xILWrite" in config.function_names
    assert "VCUPowerSupply" in config.canonical_variables
    assert len(config.canonical_sequence()) == 20


def test_repair_uses_canonical_for_power_up_cases() -> None:
    config = load_domain_config(get_default_registry().get("bms"))
    case = NormalizedTestCase(
        test_case_id="TC_ImpactResponse_001",
        sheet="Impact Response",
        requirement_id="Pre-Conditions",
        objective="Verify BPCM is Up and Running",
        procedure="1. POWER UP BPCM\n- Set DC Power Supply to 14 Volt (KL30)",
        acceptance="Check BPCM Power Up",
        output_tc_id="TC1",
    )
    assert matches_power_up_pattern(case, config)
    assert canonicalize_variable("KL30", config) == "VCUPowerSupply"

    noisy = [
        PipelineStep("xILWrite", "KL30", "1"),
        PipelineStep("xILWrite", "IgnitionStatus", "1"),
    ]
    repaired = repair_steps(noisy, case, config, prefer_canonical=True)
    assert repaired[0].function == "xILWrite"
    assert repaired[0].p1 == "VCUPowerSupply"
    assert repaired[0].p2 == "1"
    assert repaired[1].function == "wait"
    assert repaired[1].p1 == "2"
    assert len(repaired) == 50
    assert repaired[-1].function == "empty"


def test_no_model_pipeline_matches_gold(tmp_path: Path) -> None:
    """Evaluation path: canonical repair reproduces gold without calling Ollama."""

    manifest = load_manifest(MANIFEST)
    cases = load_cases_for_manifest(BMS_INPUT, manifest)
    config = load_domain_config(get_default_registry().get("bms"))
    converter = QwenConverter(
        config,
        use_model=False,
        prefer_canonical_repair=True,
        cache_dir=tmp_path / "cache",
    )

    blocks = [
        TestCaseBlock(tc_id=result.output_tc_id, steps=result.steps)
        for result in (converter.convert(case) for case in cases)
    ]
    out = tmp_path / "generated.xlsx"
    write_tc2_workbook(blocks, out, max_steps=50)
    report = compare_workbooks(GOLD_TC2, out)
    assert report.overall_accuracy == 1.0
    assert report.per_tc["TC1"] == 1.0


def test_compare_detects_mismatch() -> None:
    gold = read_tc2_workbook(GOLD_TC2)
    bad_steps = list(gold[0].steps)
    bad_steps[0] = PipelineStep("xILWrite", "WrongSignal", "1")
    actual = [TestCaseBlock(tc_id=gold[0].tc_id, steps=bad_steps), *gold[1:]]
    report = compare_blocks(gold, actual)
    assert report.overall_accuracy < 1.0
    assert any(item.field == "p1" for item in report.mismatches)


def test_user_prompt_contains_tc2_contract() -> None:
    config = load_domain_config(get_default_registry().get("bms"))
    case = NormalizedTestCase(
        test_case_id="TC_ImpactResponse_001",
        sheet="Impact Response",
        procedure="POWER UP BPCM",
        output_tc_id="TC1",
    )
    prompt = build_user_prompt(case, config)
    payload = json.loads(prompt)
    assert payload["output_contract"]["template"] == "TC2.xlsx"
    examples = payload["few_shot_format_examples"]
    assert examples["when_power_up_or_impact_described"][0]["function"] == "xILWrite"
    assert examples["generic_stimulus_read_revert"][-1]["function"] == "xILRevertAll"


@pytest.mark.ollama
def test_live_ollama_conversion_optional(tmp_path: Path) -> None:
    """Optional live check: pytest -m ollama tests/test_pipeline.py"""

    from hil_test_case_converter.pipeline.ollama_client import OllamaError, PipelineOllamaClient

    client = PipelineOllamaClient()
    try:
        decoded = client.chat(
            system_prompt="Return JSON steps only.",
            user_prompt='{"task":"emit one wait step with p1=2"}',
            schema={
                "type": "object",
                "properties": {
                    "steps": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "function": {"type": "string"},
                                "p1": {"type": "string"},
                                "p2": {"type": "string"},
                                "p3": {"type": "string"},
                                "p4": {"type": "string"},
                                "p5": {"type": "string"},
                            },
                            "required": ["function", "p1", "p2", "p3", "p4", "p5"],
                        },
                    }
                },
                "required": ["steps"],
            },
            context_size=2048,
            response_limit=256,
        )
    except OllamaError as exc:
        pytest.skip(f"Ollama unavailable: {exc}")

    assert isinstance(decoded.get("steps"), list)
