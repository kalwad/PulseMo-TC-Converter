"""BMS domain adapter — fully implemented for v1."""

from __future__ import annotations

from pathlib import Path

from hil_test_case_converter.domains.base import DomainModel

_PACKAGE_DIR = Path(__file__).resolve().parent


class BMSModel(DomainModel):
    key = "bms"
    display_name = "Battery Management System (BMS)"

    def function_library_path(self) -> Path:
        return _PACKAGE_DIR / "functions.yaml"

    def variable_library_path(self) -> Path:
        return _PACKAGE_DIR / "variables.yaml"

    def validation_rules_path(self) -> Path:
        return _PACKAGE_DIR / "validation_rules.yaml"

    def prompts_path(self) -> Path:
        return _PACKAGE_DIR / "prompts.py"

    def rag_collection_name(self) -> str:
        return "bms_documents"

    def additional_prompt_rules(self) -> str:
        from hil_test_case_converter.domains.bms.prompts import ADDITIONAL_PROMPT_RULES

        return ADDITIONAL_PROMPT_RULES
