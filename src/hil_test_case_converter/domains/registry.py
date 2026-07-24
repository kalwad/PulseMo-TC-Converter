"""Dynamic domain registry used by the conversion pipeline."""

from __future__ import annotations

from .base import DomainModel
from .bms.model import BMSModel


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


def get_default_registry(*, include_stubs: bool = False) -> DomainRegistry:
    """Production registry ships BMS only.

    Pass ``include_stubs=True`` only for development experiments; ADAS/Charging
    are not production converters and must not appear in the shipping GUI.
    """

    registry = DomainRegistry()
    registry.register(BMSModel())
    if include_stubs:
        from .adas.model import ADASModel
        from .charging.model import ChargingModel

        registry.register(ChargingModel())
        registry.register(ADASModel())
    return registry
