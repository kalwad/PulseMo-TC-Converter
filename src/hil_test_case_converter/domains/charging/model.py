"""Charging domain placeholder — extension point for a later release."""

from __future__ import annotations

from pathlib import Path

from hil_test_case_converter.domains.base import DomainModel

_PACKAGE_DIR = Path(__file__).resolve().parent


class ChargingModel(DomainModel):
    key = "charging"
    display_name = "Charging"

    def function_library_path(self) -> Path:
        return _PACKAGE_DIR / "functions.yaml"

    def variable_library_path(self) -> Path:
        return _PACKAGE_DIR / "variables.yaml"

    def validation_rules_path(self) -> Path:
        return _PACKAGE_DIR / "validation_rules.yaml"

    def prompts_path(self) -> Path:
        return _PACKAGE_DIR / "prompts.py"

    def rag_collection_name(self) -> str:
        return "charging_documents"

    def additional_prompt_rules(self) -> str:
        return "Charging domain is not implemented in v1."
