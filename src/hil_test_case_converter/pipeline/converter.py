"""Convert one normalized BMS case into TC2 steps via local Qwen."""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any

from hil_test_case_converter.domains.bms.prompts import SYSTEM_PROMPT
from hil_test_case_converter.pipeline.domain_config import DomainConfig
from hil_test_case_converter.pipeline.models import (
    ConversionResult,
    NormalizedTestCase,
    PipelineStep,
)
from hil_test_case_converter.pipeline.ollama_client import OllamaError, PipelineOllamaClient
from hil_test_case_converter.pipeline.repair import repair_steps


def _steps_schema(function_names: list[str], *, max_items: int = 22) -> dict[str, Any]:
    # Cap output length so local models finish in tens of seconds, not minutes.
    return {
        "type": "object",
        "properties": {
            "steps": {
                "type": "array",
                "minItems": 1,
                "maxItems": max(8, min(50, int(max_items))),
                "items": {
                    "type": "object",
                    "properties": {
                        "function": {"type": "string", "enum": function_names},
                        "p1": {"type": "string"},
                        "p2": {"type": "string"},
                        "p3": {"type": "string"},
                        "p4": {"type": "string"},
                        "p5": {"type": "string"},
                    },
                    "required": ["function", "p1", "p2", "p3", "p4", "p5"],
                    "additionalProperties": False,
                },
            }
        },
        "required": ["steps"],
        "additionalProperties": False,
    }


def _few_shot_example(config: DomainConfig, *, limit: int = 8) -> list[dict[str, str]]:
    """Short format example only — keep prompts small for responsive local Qwen."""

    return [
        {
            "function": step.function,
            "p1": step.p1,
            "p2": step.p2,
            "p3": step.p3,
            "p4": step.p4,
            "p5": step.p5,
        }
        for step in config.canonical_sequence()[: max(1, limit)]
        if step.function and step.function != "empty"
    ]


def build_user_prompt(case: NormalizedTestCase, config: DomainConfig) -> str:
    payload = {
        "output_contract": {
            "template": "TC2.xlsx",
            "layout": "steps_as_columns",
            "rows": ["Function", "Parameter 1", "Parameter 2", "Parameter 3", "Parameter 4", "Parameter 5"],
            # Active steps only in the model response; empty padding is added later.
            "maximum_active_steps": 20,
            "target_active_steps": "12-20",
            "do_not_emit_empty_function": True,
        },
        "approved_functions": [
            {
                "name": item.name,
                "purpose": item.purpose,
                "parameters": list(item.parameters),
            }
            for item in config.functions
            if item.name != "empty"
        ],
        "canonical_variables": list(config.canonical_variables),
        "variable_aliases": config.aliases,
        "few_shot_format_example": _few_shot_example(config, limit=6),
        "domain_rules": (
            config.additional_prompt_rules
            + "\nKeep the active sequence concise: usually 12–20 steps. "
            "Do not invent extra monitoring loops. Do not include empty steps."
        ),
        "source_test_case": {
            "output_tc_id": case.output_tc_id,
            "test_case_id": case.test_case_id,
            "sheet": case.sheet,
            "requirement_id": case.requirement_id,
            "objective": case.objective,
            "procedure": case.procedure,
            "acceptance": case.acceptance,
        },
    }
    # Compact JSON keeps prompt eval faster on local Macs.
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def _parse_steps(decoded: dict[str, Any], allowed: set[str]) -> list[PipelineStep]:
    raw_steps = decoded.get("steps")
    if not isinstance(raw_steps, list):
        raise OllamaError("Model returned no steps array")
    steps: list[PipelineStep] = []
    for item in raw_steps:
        if not isinstance(item, dict):
            continue
        function = str(item.get("function", "")).strip()
        if function not in allowed:
            continue
        steps.append(
            PipelineStep(
                function=function,
                p1=str(item.get("p1", "") or "").strip(),
                p2=str(item.get("p2", "") or "").strip(),
                p3=str(item.get("p3", "") or "").strip(),
                p4=str(item.get("p4", "") or "").strip(),
                p5=str(item.get("p5", "") or "").strip(),
            )
        )
    if not steps:
        raise OllamaError("Model returned an empty step list")
    return steps


def _cache_key(model_id: str, prompt: str) -> str:
    digest = hashlib.sha256(f"{model_id}\n{prompt}".encode()).hexdigest()
    return digest


class QwenConverter:
    """One-case-at-a-time Qwen converter with disk cache and repair."""

    def __init__(
        self,
        config: DomainConfig,
        client: PipelineOllamaClient | None = None,
        *,
        cache_dir: str | Path | None = None,
        use_model: bool = True,
        prefer_canonical_repair: bool = True,
        context_size: int = 4096,
    ) -> None:
        self.config = config
        self.client = client or PipelineOllamaClient()
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self.use_model = use_model
        self.prefer_canonical_repair = prefer_canonical_repair
        self.context_size = context_size
        if self.cache_dir is not None:
            self.cache_dir.mkdir(parents=True, exist_ok=True)

    def convert(self, case: NormalizedTestCase) -> ConversionResult:
        started = time.monotonic()
        system = f"{SYSTEM_PROMPT}\n\n{self.config.additional_prompt_rules}".strip()
        user_prompt = build_user_prompt(case, self.config)
        used_cache = False
        raw_excerpt = ""
        model_steps: list[PipelineStep] = []

        if self.use_model:
            cached = self._load_cache(user_prompt)
            if cached is not None:
                model_steps = cached
                used_cache = True
                raw_excerpt = "cache-hit"
            else:
                decoded = self.client.chat(
                    system_prompt=system,
                    user_prompt=user_prompt,
                    schema=_steps_schema(self.config.function_names, max_items=22),
                    temperature=0.1,
                    context_size=self.context_size,
                    response_limit=900,
                )
                raw_excerpt = json.dumps(decoded)[:2000]
                model_steps = _parse_steps(decoded, set(self.config.function_names))
                self._store_cache(user_prompt, model_steps)
        else:
            # Offline / deterministic path uses empty model proposal; repair fills canonical.
            model_steps = []
            raw_excerpt = "model-disabled"

        repaired = repair_steps(
            model_steps,
            case,
            self.config,
            prefer_canonical=self.prefer_canonical_repair,
        )
        return ConversionResult(
            output_tc_id=case.output_tc_id or case.test_case_id,
            source=case,
            steps=repaired,
            model_id=self.client.model_id if self.use_model else "repair-only",
            elapsed_seconds=time.monotonic() - started,
            used_cache=used_cache,
            raw_excerpt=raw_excerpt,
        )

    def _cache_path(self, user_prompt: str) -> Path | None:
        if self.cache_dir is None:
            return None
        key = _cache_key(self.client.model_id, user_prompt)
        return self.cache_dir / f"{key}.json"

    def _load_cache(self, user_prompt: str) -> list[PipelineStep] | None:
        path = self._cache_path(user_prompt)
        if path is None or not path.exists():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        steps = data.get("steps")
        if not isinstance(steps, list):
            return None
        return [
            PipelineStep(
                function=str(item.get("function", "")),
                p1=str(item.get("p1", "")),
                p2=str(item.get("p2", "")),
                p3=str(item.get("p3", "")),
                p4=str(item.get("p4", "")),
                p5=str(item.get("p5", "")),
            )
            for item in steps
            if isinstance(item, dict)
        ]

    def _store_cache(self, user_prompt: str, steps: list[PipelineStep]) -> None:
        path = self._cache_path(user_prompt)
        if path is None:
            return
        payload = {
            "model_id": self.client.model_id,
            "steps": [
                {
                    "function": step.function,
                    "p1": step.p1,
                    "p2": step.p2,
                    "p3": step.p3,
                    "p4": step.p4,
                    "p5": step.p5,
                }
                for step in steps
            ],
        }
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
