"""
End-to-end tests — calls the real OpenLiga API over the network.

Run with:
    pytest tests/e2e/ -m e2e
"""

import pytest
import httpx
from httpx import AsyncClient, ASGITransport

from main import create_app

pytestmark = pytest.mark.e2e


@pytest.fixture(scope="module")
def live_app():
    """App wired with the real OpenLigaAdapter (no mocks)."""
    return create_app()


@pytest.fixture
async def client(live_app):
    async with AsyncClient(transport=ASGITransport(app=live_app), base_url="http://test") as ac:
        yield ac


# ---------------------------------------------------------------------------
# ListLeagues
# ---------------------------------------------------------------------------

class TestE2EListLeagues:
    async def test_returns_200(self, client):
        resp = await client.post("/proxy/execute", json={"operationType": "ListLeagues"})
        assert resp.status_code == 200

    async def test_returns_non_empty_list(self, client):
        resp = await client.post("/proxy/execute", json={"operationType": "ListLeagues"})
        leagues = resp.json()["leagues"]
        assert len(leagues) > 0

    async def test_league_shape(self, client):
        resp = await client.post("/proxy/execute", json={"operationType": "ListLeagues"})
        league = resp.json()["leagues"][0]
        assert "leagueId" in league
        assert "leagueName" in league
        assert "leagueShortcut" in league


# ---------------------------------------------------------------------------
# GetLeagueMatches
# ---------------------------------------------------------------------------

class TestE2EGetLeagueMatches:
    _PAYLOAD = {
        "operationType": "GetLeagueMatches",
        "payload": {"leagueShortcut": "bl1", "leagueSeason": 2023},
    }

    async def test_returns_200(self, client):
        resp = await client.post("/proxy/execute", json=self._PAYLOAD)
        assert resp.status_code == 200

    async def test_returns_matches_list(self, client):
        resp = await client.post("/proxy/execute", json=self._PAYLOAD)
        matches = resp.json()["matches"]
        assert len(matches) > 0

    async def test_match_shape(self, client):
        resp = await client.post("/proxy/execute", json=self._PAYLOAD)
        match = resp.json()["matches"][0]
        assert "matchId" in match
        assert "team1" in match
        assert "team2" in match
        assert "score" in match
        assert "isFinished" in match


# ---------------------------------------------------------------------------
# GetTeam
# ---------------------------------------------------------------------------

class TestE2EGetTeam:
    _PAYLOAD = {
        "operationType": "GetTeam",
        "payload": {"teamId": 40, "leagueShortcut": "bl1", "leagueSeason": 2023},
    }

    async def test_returns_200(self, client):
        resp = await client.post("/proxy/execute", json=self._PAYLOAD)
        assert resp.status_code == 200

    async def test_correct_team_returned(self, client):
        resp = await client.post("/proxy/execute", json=self._PAYLOAD)
        assert resp.json()["teamId"] == 40

    async def test_team_shape(self, client):
        resp = await client.post("/proxy/execute", json=self._PAYLOAD)
        team = resp.json()
        assert "teamId" in team
        assert "teamName" in team
        assert "shortName" in team
        assert "teamIconUrl" in team

    async def test_unknown_team_returns_404(self, client):
        resp = await client.post(
            "/proxy/execute",
            json={
                "operationType": "GetTeam",
                "payload": {"teamId": 999999, "leagueShortcut": "bl1", "leagueSeason": 2023},
            },
        )
        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# GetMatch
# ---------------------------------------------------------------------------

class TestE2EGetMatch:
    _PAYLOAD = {"operationType": "GetMatch", "payload": {"matchId": 66630}}

    async def test_returns_200(self, client):
        resp = await client.post("/proxy/execute", json=self._PAYLOAD)
        assert resp.status_code == 200

    async def test_correct_match_id(self, client):
        resp = await client.post("/proxy/execute", json=self._PAYLOAD)
        assert resp.json()["matchId"] == 66630

    async def test_league_present(self, client):
        resp = await client.post("/proxy/execute", json=self._PAYLOAD)
        assert "league" in resp.json()

    async def test_league_shape(self, client):
        resp = await client.post("/proxy/execute", json=self._PAYLOAD)
        league = resp.json()["league"]
        assert "id" in league
        assert "name" in league
        assert "shortcut" in league
