"""CLI orchestration for BMS → Qwen → TC2 → accuracy."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from hil_test_case_converter.domains.registry import get_default_registry
from hil_test_case_converter.pipeline.accuracy import compare_workbooks
from hil_test_case_converter.pipeline.bms_reader import load_cases_for_manifest, load_manifest
from hil_test_case_converter.pipeline.converter import QwenConverter
from hil_test_case_converter.pipeline.domain_config import load_domain_config
from hil_test_case_converter.pipeline.models import TestCaseBlock
from hil_test_case_converter.pipeline.ollama_client import PipelineOllamaClient
from hil_test_case_converter.pipeline.tc2_io import write_tc2_workbook

REPO_ROOT = Path(__file__).resolve().parents[3]


def _resolve(path: str | Path, base: Path = REPO_ROOT) -> Path:
    candidate = Path(path)
    if candidate.is_absolute():
        return candidate
    return (base / candidate).resolve()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Convert BMS procedures to TC2 layout and score against gold TC2.xlsx",
    )
    parser.add_argument(
        "--input",
        default="BMS_Test_Procedures_LB_6B_CR7.xlsx",
        help="Customer BMS workbook path",
    )
    parser.add_argument(
        "--gold",
        default="TC2.xlsx",
        help="Gold TC2 workbook used for accuracy scoring",
    )
    parser.add_argument(
        "--manifest",
        default="assets/gold/manifest.json",
        help="Gold mapping manifest",
    )
    parser.add_argument(
        "--out",
        default="artifacts/runs/latest/generated.xlsx",
        help="Generated TC2 workbook path",
    )
    parser.add_argument(
        "--report",
        default="artifacts/accuracy/accuracy_report.json",
        help="Accuracy report JSON path",
    )
    parser.add_argument("--domain", default="bms", help="Domain key (default: bms)")
    parser.add_argument(
        "--model",
        default=PipelineOllamaClient.DEFAULT_MODEL_ID,
        help=f"Ollama model id (default: {PipelineOllamaClient.DEFAULT_MODEL_ID})",
    )
    parser.add_argument(
        "--endpoint",
        default=PipelineOllamaClient.DEFAULT_ENDPOINT,
        help="Loopback Ollama endpoint",
    )
    parser.add_argument(
        "--cache-dir",
        default="artifacts/runs/latest/cache",
        help="Disk cache for model responses",
    )
    parser.add_argument(
        "--no-model",
        action="store_true",
        help="Skip Ollama and rely on deterministic repair/canonical sequence",
    )
    parser.add_argument(
        "--prefer-canonical-repair",
        action="store_true",
        help=(
            "Replace model output with the gold POWER-UP sequence when cues match "
            "(evaluation only — not used by the GUI live path)"
        ),
    )
    parser.add_argument(
        "--context-size",
        type=int,
        default=4096,
        help="Ollama num_ctx (keep modest on 24 GB MacBooks)",
    )
    parser.add_argument(
        "--roundtrip-only",
        action="store_true",
        help="Read gold TC2, rewrite it, and score (no BMS/LLM)",
    )
    return parser


def run_roundtrip(gold_path: Path, out_path: Path, report_path: Path) -> dict[str, Any]:
    from hil_test_case_converter.pipeline.tc2_io import read_tc2_workbook

    blocks = read_tc2_workbook(gold_path)
    write_tc2_workbook(blocks, out_path)
    report = compare_workbooks(gold_path, out_path)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report.to_dict(), indent=2), encoding="utf-8")
    return report.to_dict()


def run_pipeline(args: argparse.Namespace) -> dict[str, Any]:
    input_path = _resolve(args.input)
    gold_path = _resolve(args.gold)
    manifest_path = _resolve(args.manifest)
    out_path = _resolve(args.out)
    report_path = _resolve(args.report)
    cache_dir = _resolve(args.cache_dir)

    if args.roundtrip_only:
        return run_roundtrip(gold_path, out_path, report_path)

    manifest = load_manifest(manifest_path)
    cases = load_cases_for_manifest(input_path, manifest)
    registry = get_default_registry()
    domain = registry.get(args.domain)
    config = load_domain_config(domain)

    client = PipelineOllamaClient(endpoint=args.endpoint, model_id=args.model)
    converter = QwenConverter(
        config,
        client=client,
        cache_dir=cache_dir,
        use_model=not args.no_model,
        prefer_canonical_repair=bool(args.prefer_canonical_repair),
        context_size=args.context_size,
    )

    blocks: list[TestCaseBlock] = []
    conversion_meta: list[dict[str, Any]] = []
    for case in cases:
        result = converter.convert(case)
        blocks.append(TestCaseBlock(tc_id=result.output_tc_id, steps=result.steps))
        conversion_meta.append(
            {
                "output_tc_id": result.output_tc_id,
                "source_test_case_id": result.source.test_case_id,
                "step_count": len(result.steps),
                "model_id": result.model_id,
                "elapsed_seconds": round(result.elapsed_seconds, 3),
                "used_cache": result.used_cache,
            }
        )

    max_steps = int(config.rules.get("max_steps", 50))
    write_tc2_workbook(blocks, out_path, max_steps=max_steps)
    report = compare_workbooks(gold_path, out_path)
    payload = report.to_dict()
    payload["conversions"] = conversion_meta
    payload["generated_path"] = str(out_path)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        payload = run_pipeline(args)
    except Exception as exc:  # CLI boundary
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    accuracy = payload.get("overall_accuracy_percent", 0.0)
    print(f"Generated: {payload.get('generated_path', args.out)}")
    print(f"Overall accuracy: {accuracy:.4f}%")
    print(f"Function accuracy: {payload.get('function_accuracy_percent', 0.0):.4f}%")
    print(f"Parameter accuracy: {payload.get('parameter_accuracy_percent', 0.0):.4f}%")
    print(f"Mismatches: {payload.get('mismatch_count', 0)}")
    print(f"Report: {args.report}")
    return 0 if float(accuracy) >= 95.0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
