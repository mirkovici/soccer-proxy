"""
OpenLiga DB adapter  –  https://api.openligadb.de
All OpenLiga-specific URLs, rate limiting, and retry logic live here.
Nothing outside this file knows about the OpenLiga API shape.
"""

import asyncio
import random
import time
from collections import deque
from threading import Lock
from typing import Any

import httpx

from config import Settings
from providers.base import RateLimitError, SportsProvider, UpstreamError


class OpenLigaAdapter(SportsProvider):
    """Implements SportsProvider against the public OpenLiga DB REST API."""

    BASE_URL = "https://api.openligadb.de"

    def __init__(self, settings: Settings) -> None:
        self._cfg = settings
        # Sliding-window rate limiter state
        self._lock = Lock()
        self._call_times: deque[float] = deque()

    # ------------------------------------------------------------------
    # Rate limiting (sliding window, per process)
    # ------------------------------------------------------------------

    def _check_rate_limit(self) -> None:
        """Record a call or raise RateLimitError if the window is full."""
        with self._lock:
            now = time.monotonic()
            cutoff = now - self._cfg.RATE_LIMIT_PERIOD
            # Evict timestamps outside the window
            while self._call_times and self._call_times[0] < cutoff:
                self._call_times.popleft()
            if len(self._call_times) >= self._cfg.RATE_LIMIT_MAX_CALLS:
                raise RateLimitError(
                    f"Rate limit exceeded: max {self._cfg.RATE_LIMIT_MAX_CALLS} calls "
                    f"per {self._cfg.RATE_LIMIT_PERIOD}s"
                )
            self._call_times.append(now)

    # ------------------------------------------------------------------
    # HTTP helper with exponential backoff + jitter
    # ------------------------------------------------------------------

    async def _request(self, url: str) -> tuple[Any, str]:
        """
        GET *url* respecting rate limits.  Retries on transient errors
        (429, 5xx, timeouts) with exponential backoff + jitter.
        Returns (parsed_json, url).
        """
        self._check_rate_limit()
        cfg = self._cfg
        last_status: int | None = None

        for attempt in range(cfg.RETRY_MAX_ATTEMPTS):
            try:
                async with httpx.AsyncClient(timeout=10.0) as client:
                    response = await client.get(url)
                    status = response.status_code

                    # Non-retryable client errors (4xx, except 429)
                    if 400 <= status < 500 and status != 429:
                        raise UpstreamError(
                            f"Upstream returned HTTP {status} for {url}",
                            status_code=status,
                        )

                    # Transient errors – schedule a retry
                    if status == 429 or status >= 500:
                        last_status = status
                        raise httpx.HTTPStatusError(
                            f"Upstream {status}",
                            request=response.request,
                            response=response,
                        )

                    return response.json(), url

            except UpstreamError:
                raise  # non-retryable; propagate immediately

            except (httpx.TimeoutException, httpx.HTTPStatusError):
                if attempt < cfg.RETRY_MAX_ATTEMPTS - 1:
                    delay = (
                        min(cfg.RETRY_BASE_DELAY * (2**attempt), cfg.RETRY_MAX_DELAY)
                        + random.uniform(0, 0.5)
                    )
                    await asyncio.sleep(delay)

        raise UpstreamError(
            f"Upstream API failed after {cfg.RETRY_MAX_ATTEMPTS} attempts "
            f"(last HTTP status: {last_status})",
            status_code=last_status,
        )

    # ------------------------------------------------------------------
    # SportsProvider interface
    # ------------------------------------------------------------------

    async def list_leagues(self, payload: dict) -> tuple[Any, str]:
        url = f"{self.BASE_URL}/getavailableleagues"
        return await self._request(url)

    async def get_league_matches(self, payload: dict) -> tuple[Any, str]:
        shortcut = payload["leagueShortcut"]
        season = payload["leagueSeason"]
        url = f"{self.BASE_URL}/getmatchdata/{shortcut}/{season}"
        return await self._request(url)

    async def get_team(self, payload: dict) -> tuple[Any, str]:
        shortcut = payload["leagueShortcut"]
        season = payload["leagueSeason"]
        url = f"{self.BASE_URL}/getavailableteams/{shortcut}/{season}"
        teams, target_url = await self._request(url)
        team_id = int(payload["teamId"])
        team = next((t for t in teams if t.get("teamId") == team_id), None)
        if team is None:
            raise UpstreamError(
                f"Team {team_id} not found in league '{shortcut}' season {season}",
                status_code=404,
            )
        return team, target_url

    async def get_match(self, payload: dict) -> tuple[Any, str]:
        match_id = payload["matchId"]
        # OpenLiga uses /getmatchdata/{matchId} (integer) for single-match lookup;
        # the same path with a string resolves to league matches.
        url = f"{self.BASE_URL}/getmatchdata/{match_id}"
        return await self._request(url)
