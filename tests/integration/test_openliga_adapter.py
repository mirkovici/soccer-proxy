"""Integration tests for OpenLigaAdapter using respx to mock httpx."""

import asyncio
from unittest.mock import patch

import pytest
import respx
import httpx

from config import Settings
from providers.base import RateLimitError, UpstreamError
from providers.openliga import OpenLigaAdapter


def _adapter(**overrides) -> OpenLigaAdapter:
    defaults = dict(
        PROVIDER="openliga",
        RATE_LIMIT_MAX_CALLS=1000,
        RATE_LIMIT_PERIOD=60.0,
        RETRY_MAX_ATTEMPTS=3,
        RETRY_BASE_DELAY=0.0,
        RETRY_MAX_DELAY=0.0,
    )
    defaults.update(overrides)
    return OpenLigaAdapter(Settings(**defaults))


_BASE = "https://api.openligadb.de"

_LEAGUE_DATA = [
    {"leagueId": 3, "leagueName": "Bundesliga", "leagueShortcut": "bl1", "leagueSeason": "2023"}
]
_MATCH_DATA = [
    {
        "matchID": 66630,
        "matchDateTime": "2023-08-18T20:30:00",
        "team1": {"teamId": 134, "teamName": "Werder"},
        "team2": {"teamId": 40, "teamName": "Bayern"},
        "matchResults": [{"resultOrderID": 1, "pointsTeam1": 0, "pointsTeam2": 4}],
        "matchIsFinished": True,
        "leagueId": 4608,
        "leagueName": "Bundesliga 2023/24",
        "leagueShortcut": "bl1",
    }
]
_TEAMS_DATA = [
    {"teamId": 40, "teamName": "FC Bayern", "shortName": "FCB", "teamIconUrl": "https://x.com/1.svg"},
    {"teamId": 7, "teamName": "Other FC", "shortName": "OFC", "teamIconUrl": "https://x.com/2.svg"},
]


# ---------------------------------------------------------------------------
# URL construction
# ---------------------------------------------------------------------------

class TestUrls:
    async def test_list_leagues_url(self):
        with respx.mock:
            route = respx.get(f"{_BASE}/getavailableleagues").mock(
                return_value=httpx.Response(200, json=_LEAGUE_DATA)
            )
            adapter = _adapter()
            data, url = await adapter.list_leagues({})
        assert route.called
        assert url == f"{_BASE}/getavailableleagues"

    async def test_get_league_matches_url(self):
        with respx.mock:
            route = respx.get(f"{_BASE}/getmatchdata/bl1/2023").mock(
                return_value=httpx.Response(200, json=_MATCH_DATA)
            )
            adapter = _adapter()
            data, url = await adapter.get_league_matches({"leagueShortcut": "bl1", "leagueSeason": 2023})
        assert route.called
        assert "bl1" in url and "2023" in url

    async def test_get_team_uses_available_teams_url(self):
        with respx.mock:
            route = respx.get(f"{_BASE}/getavailableteams/bl1/2023").mock(
                return_value=httpx.Response(200, json=_TEAMS_DATA)
            )
            adapter = _adapter()
            await adapter.get_team({"teamId": 40, "leagueShortcut": "bl1", "leagueSeason": 2023})
        assert route.called

    async def test_get_match_url(self):
        with respx.mock:
            route = respx.get(f"{_BASE}/getmatchdata/66630").mock(
                return_value=httpx.Response(200, json=_MATCH_DATA[0])
            )
            adapter = _adapter()
            data, url = await adapter.get_match({"matchId": 66630})
        assert route.called
        assert "66630" in url


# ---------------------------------------------------------------------------
# get_team filter logic
# ---------------------------------------------------------------------------

class TestGetTeamFilter:
    async def test_returns_matched_team(self):
        with respx.mock:
            respx.get(f"{_BASE}/getavailableteams/bl1/2023").mock(
                return_value=httpx.Response(200, json=_TEAMS_DATA)
            )
            adapter = _adapter()
            team, _ = await adapter.get_team({"teamId": 40, "leagueShortcut": "bl1", "leagueSeason": 2023})
        assert team["teamId"] == 40
        assert team["teamName"] == "FC Bayern"

    async def test_returns_second_team(self):
        with respx.mock:
            respx.get(f"{_BASE}/getavailableteams/bl1/2023").mock(
                return_value=httpx.Response(200, json=_TEAMS_DATA)
            )
            adapter = _adapter()
            team, _ = await adapter.get_team({"teamId": 7, "leagueShortcut": "bl1", "leagueSeason": 2023})
        assert team["teamId"] == 7

    async def test_team_not_found_raises_404(self):
        with respx.mock:
            respx.get(f"{_BASE}/getavailableteams/bl1/2023").mock(
                return_value=httpx.Response(200, json=_TEAMS_DATA)
            )
            adapter = _adapter()
            with pytest.raises(UpstreamError) as exc_info:
                await adapter.get_team({"teamId": 999, "leagueShortcut": "bl1", "leagueSeason": 2023})
        assert exc_info.value.status_code == 404


# ---------------------------------------------------------------------------
# Retry logic — 5xx triggers retries
# ---------------------------------------------------------------------------

class TestRetry:
    async def test_retries_on_503(self):
        """First two calls return 503, third returns 200 — should succeed."""
        with respx.mock:
            route = respx.get(f"{_BASE}/getavailableleagues").mock(
                side_effect=[
                    httpx.Response(503),
                    httpx.Response(503),
                    httpx.Response(200, json=_LEAGUE_DATA),
                ]
            )
            adapter = _adapter()
            with (
                patch("providers.openliga.asyncio.sleep"),
                patch("providers.openliga.random.uniform", return_value=0.0),
            ):
                data, _ = await adapter.list_leagues({})
        assert route.call_count == 3
        assert data == _LEAGUE_DATA

    async def test_retries_on_429(self):
        """429 should also trigger a retry."""
        with respx.mock:
            route = respx.get(f"{_BASE}/getavailableleagues").mock(
                side_effect=[
                    httpx.Response(429),
                    httpx.Response(200, json=_LEAGUE_DATA),
                ]
            )
            adapter = _adapter()
            with (
                patch("providers.openliga.asyncio.sleep"),
                patch("providers.openliga.random.uniform", return_value=0.0),
            ):
                data, _ = await adapter.list_leagues({})
        assert route.call_count == 2

    async def test_exhausted_retries_raises_upstream_error(self):
        """All 3 attempts return 503 — should raise UpstreamError."""
        with respx.mock:
            respx.get(f"{_BASE}/getavailableleagues").mock(return_value=httpx.Response(503))
            adapter = _adapter()
            with (
                patch("providers.openliga.asyncio.sleep"),
                patch("providers.openliga.random.uniform", return_value=0.0),
                pytest.raises(UpstreamError),
            ):
                await adapter.list_leagues({})

    async def test_no_retry_on_4xx_non_429(self):
        """Client errors (e.g. 403) should NOT be retried — call count must be 1."""
        with respx.mock:
            route = respx.get(f"{_BASE}/getavailableleagues").mock(
                return_value=httpx.Response(403)
            )
            adapter = _adapter()
            with pytest.raises(UpstreamError) as exc_info:
                await adapter.list_leagues({})
        assert route.call_count == 1
        assert exc_info.value.status_code == 403

    async def test_no_retry_on_404(self):
        with respx.mock:
            route = respx.get(f"{_BASE}/getavailableleagues").mock(
                return_value=httpx.Response(404)
            )
            adapter = _adapter()
            with pytest.raises(UpstreamError):
                await adapter.list_leagues({})
        assert route.call_count == 1


# ---------------------------------------------------------------------------
# Return data shape
# ---------------------------------------------------------------------------

class TestReturnShape:
    async def test_list_leagues_returns_list(self):
        with respx.mock:
            respx.get(f"{_BASE}/getavailableleagues").mock(
                return_value=httpx.Response(200, json=_LEAGUE_DATA)
            )
            data, url = await _adapter().list_leagues({})
        assert isinstance(data, list)
        assert isinstance(url, str)

    async def test_get_match_returns_dict(self):
        with respx.mock:
            respx.get(f"{_BASE}/getmatchdata/66630").mock(
                return_value=httpx.Response(200, json=_MATCH_DATA[0])
            )
            data, url = await _adapter().get_match({"matchId": 66630})
        assert isinstance(data, dict)
        assert data["matchID"] == 66630
