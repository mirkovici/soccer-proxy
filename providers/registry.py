"""
Provider registry – maps provider names to their adapter classes.
To add a new provider: implement SportsProvider, then add it here.
Select the active provider via the PROVIDER environment variable.
"""

from config import Settings
from providers.base import SportsProvider
from providers.openliga import OpenLigaAdapter

_REGISTRY: dict[str, type[SportsProvider]] = {
    "openliga": OpenLigaAdapter,
}


def get_provider(name: str, settings: Settings) -> SportsProvider:
    """Return a configured SportsProvider instance by name."""
    cls = _REGISTRY.get(name.lower())
    if cls is None:
        available = sorted(_REGISTRY)
        raise ValueError(f"Unknown provider {name!r}. Available: {available}")
    return cls(settings)
