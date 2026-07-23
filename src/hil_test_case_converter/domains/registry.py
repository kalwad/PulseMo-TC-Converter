"""Dynamic domain registry used by the conversion pipeline."""

from __future__ import annotations

from .adas.model import ADASModel
from .base import DomainModel
from .bms.model import BMSModel
from .charging.model import ChargingModel


class DomainRegistry:
    def __init__(self) -> None:
        self._domains: dict[str, DomainModel] = {}

    def register(self, domain: DomainModel) -> None:
        self._domains[domain.key] = domain

    def get(self, key: str) -> DomainModel:
        try:
            return self._domains[key]
        except KeyError as exc:
            known = ", ".join(sorted(self._domains)) or "(none)"
            raise KeyError(f"Unknown domain {key!r}. Known: {known}") from exc

    def keys(self) -> tuple[str, ...]:
        return tuple(sorted(self._domains))


def get_default_registry() -> DomainRegistry:
    """v1 registers BMS fully; Charging/ADAS are placeholders."""

    registry = DomainRegistry()
    registry.register(BMSModel())
    registry.register(ChargingModel())
    registry.register(ADASModel())
    return registry
