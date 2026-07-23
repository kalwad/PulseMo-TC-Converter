"""Domain adapters (BMS first; Charging/ADAS as extension points)."""

from __future__ import annotations

from .base import DomainModel
from .registry import DomainRegistry, get_default_registry

__all__ = ["DomainModel", "DomainRegistry", "get_default_registry"]
