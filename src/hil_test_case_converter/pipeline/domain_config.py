"""Load domain YAML configuration for conversion / repair."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from hil_test_case_converter.domains.base import DomainModel
from hil_test_case_converter.pipeline.models import PipelineStep


@dataclass(slots=True)
class FunctionSpec:
    name: str
    parameters: list[str] = field(default_factory=list)
    purpose: str = ""


@dataclass(slots=True)
class DomainConfig:
    domain: DomainModel
    functions: list[FunctionSpec]
    canonical_variables: list[str]
    aliases: dict[str, list[str]]
    rules: dict[str, Any]
    additional_prompt_rules: str

    @property
    def function_names(self) -> list[str]:
        return [item.name for item in self.functions]

    @property
    def function_arity(self) -> dict[str, int]:
        configured = dict(self.rules.get("function_arity") or {})
        for spec in self.functions:
            configured.setdefault(spec.name, len(spec.parameters))
        return {str(key): int(value) for key, value in configured.items()}

    def canonical_sequence(self) -> list[PipelineStep]:
        raw = self.rules.get("canonical_power_up_sequence") or []
        steps: list[PipelineStep] = []
        for item in raw:
            steps.append(
                PipelineStep(
                    function=str(item.get("function", "")),
                    p1=str(item.get("p1", "")),
                    p2=str(item.get("p2", "")),
                    p3=str(item.get("p3", "")),
                    p4=str(item.get("p4", "")),
                    p5=str(item.get("p5", "")),
                )
            )
        return steps

    def power_up_cues(self) -> list[str]:
        return [str(item) for item in (self.rules.get("power_up_cues") or [])]

    def alias_lookup(self) -> dict[str, str]:
        lookup: dict[str, str] = {}
        for canonical in self.canonical_variables:
            lookup[canonical.lower()] = canonical
        for canonical, alias_list in self.aliases.items():
            lookup[canonical.lower()] = canonical
            for alias in alias_list:
                lookup[str(alias).lower()] = canonical
        return lookup


def _load_yaml(path: Path) -> Any:
    with path.open(encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def load_domain_config(domain: DomainModel) -> DomainConfig:
    functions_raw = _load_yaml(domain.function_library_path())
    variables_raw = _load_yaml(domain.variable_library_path())
    rules_raw = _load_yaml(domain.validation_rules_path())

    functions: list[FunctionSpec] = []
    for item in functions_raw.get("functions") or []:
        functions.append(
            FunctionSpec(
                name=str(item["name"]),
                parameters=[str(p) for p in (item.get("parameters") or [])],
                purpose=str(item.get("purpose", "")),
            )
        )
    return DomainConfig(
        domain=domain,
        functions=functions,
        canonical_variables=[
            str(v) for v in (variables_raw.get("canonical_variables") or [])
        ],
        aliases={
            str(key): [str(alias) for alias in (value or [])]
            for key, value in (variables_raw.get("aliases") or {}).items()
        },
        rules=dict(rules_raw),
        additional_prompt_rules=domain.additional_prompt_rules(),
    )
