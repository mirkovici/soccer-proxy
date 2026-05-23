"""Shared pytest fixtures available to all test packages."""

import pytest
from unittest.mock import AsyncMock

from config import Settings
from providers.base import SportsProvider

# ---------------------------------------------------------------------------
# Raw upstream data used across multiple test files
# ---------------------------------------------------------------------------

RAW_LEAGUES = [
    {
        "leagueId": 3,
        "leagueName": "Test Bundesliga",
        "leagueShortcut": "bl1",
        "leagueSeason": "2023",
        "sport": {"sportId": 1, "sportName": "Football"},
    }
]

RAW_MATCH = {
    "matchID": 66630,
    "matchDateTime": "2023-08-18T20:30:00",
    "team1": {"teamId": 134, "teamName": "SV Werder Bremen"},
    "team2": {"teamId": 40, "teamName": "FC Bayern München"},
    "matchResults": [
        {"resultOrderID": 0, "pointsTeam1": 0, "pointsTeam2": 2},   # half-time
        {"resultOrderID": 1, "pointsTeam1": 0, "pointsTeam2": 4},   # full-time
    ],
    "matchIsFinished": True,
    "leagueId": 4608,
    "leagueName": "Test Bundesliga 2023/24",
    "leagueShortcut": "bl1",
}

RAW_TEAM = {
    "teamId": 40,
    "teamName": "FC Bayern München",
    "shortName": "Bayern",
    "teamIconUrl": "https://example.com/fcb.svg",
}


@pytest.fixture
def test_settings() -> Settings:
    """Settings with test-friendly defaults (fast retries, high rate limit)."""
    return Settings(
        PROVIDER="openliga",
        RATE_LIMIT_MAX_CALLS=1000,
        RATE_LIMIT_PERIOD=60.0,
        RETRY_MAX_ATTEMPTS=3,
        RETRY_BASE_DELAY=0.0,
        RETRY_MAX_DELAY=0.0,
    )


@pytest.fixture
def mock_provider() -> AsyncMock:
    """AsyncMock of SportsProvider pre-wired with sensible defaults."""
    provider = AsyncMock(spec=SportsProvider)
    provider.list_leagues.return_value = (
        RAW_LEAGUES,
        "https://api.openligadb.de/getavailableleagues",
    )
    provider.get_league_matches.return_value = (
        [RAW_MATCH],
        "https://api.openligadb.de/getmatchdata/bl1/2023",
    )
    provider.get_team.return_value = (
        RAW_TEAM,
        "https://api.openligadb.de/getavailableteams/bl1/2023",
    )
    provider.get_match.return_value = (
        RAW_MATCH,
        "https://api.openligadb.de/getmatchdata/66630",
    )
    return provider
