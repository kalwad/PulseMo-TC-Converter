"""Abstract domain adapter interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path


class DomainModel(ABC):
    """Tells the pipeline how a product domain (BMS, Charging, ADAS) behaves."""

    key: str
    display_name: str

    @abstractmethod
    def function_library_path(self) -> Path:
        """Path to the approved function library YAML."""

    @abstractmethod
    def variable_library_path(self) -> Path:
        """Path to the approved variable / alias YAML."""

    @abstractmethod
    def validation_rules_path(self) -> Path:
        """Path to deterministic validation / repair rules YAML."""

    @abstractmethod
    def prompts_path(self) -> Path:
        """Path to domain prompt fragments."""

    @abstractmethod
    def rag_collection_name(self) -> str:
        """Logical RAG collection name (unused until indexing lands)."""

    @abstractmethod
    def additional_prompt_rules(self) -> str:
        """Extra system-prompt rules appended for this domain."""
