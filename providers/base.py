from abc import ABC, abstractmethod
from typing import Any


class ProviderError(Exception):
    """Base class for all provider-layer errors."""


class RateLimitError(ProviderError):
    """Raised when the per-process rate limit for upstream calls is exceeded."""


class UpstreamError(ProviderError):
    """Raised when the upstream API fails (after exhausting retries, or on a hard error)."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class SportsProvider(ABC):
    """
    Provider-agnostic interface for sports data sources.

    Every method returns a 2-tuple: (raw_data, target_url).
      - raw_data   – the upstream JSON payload (list or dict).
      - target_url – the exact URL that was called (logged for audit; must contain no secrets).
    """

    @abstractmethod
    async def list_leagues(self, payload: dict) -> tuple[Any, str]:
        """Return all available leagues."""

    @abstractmethod
    async def get_league_matches(self, payload: dict) -> tuple[Any, str]:
        """Return all matches for a league + season."""

    @abstractmethod
    async def get_team(self, payload: dict) -> tuple[Any, str]:
        """Return a single team's information."""

    @abstractmethod
    async def get_match(self, payload: dict) -> tuple[Any, str]:
        """Return a single match by ID."""
