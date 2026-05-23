"""Integration tests for POST /proxy/execute with a mocked provider."""

import pytest
import httpx
from httpx import AsyncClient, ASGITransport
from unittest.mock import AsyncMock

from main import create_app
from providers.base import RateLimitError, UpstreamError
from tests.conftest import RAW_LEAGUES, RAW_MATCH, RAW_TEAM


def _app_with_provider(mock_provider):
    app = create_app()
    app.state.provider = mock_provider
    return app


@pytest.fixture
async def client(mock_provider):
    app = _app_with_provider(mock_provider)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


# ---------------------------------------------------------------------------
# Happy paths — all four operations
# ---------------------------------------------------------------------------

class TestListLeagues:
    async def test_200_returned(self, client):
        resp = await client.post("/proxy/execute", json={"operationType": "ListLeagues"})
        assert resp.status_code == 200

    async def test_leagues_key_present(self, client):
        resp = await client.post("/proxy/execute", json={"operationType": "ListLeagues"})
        assert "leagues" in resp.json()

    async def test_provider_called_once(self, client, mock_provider):
        await client.post("/proxy/execute", json={"operationType": "ListLeagues"})
        mock_provider.list_leagues.assert_awaited_once()

    async def test_empty_payload_accepted(self, client):
        resp = await client.post("/proxy/execute", json={"operationType": "ListLeagues", "payload": {}})
        assert resp.status_code == 200


class TestGetLeagueMatches:
    _PAYLOAD = {"operationType": "GetLeagueMatches", "payload": {"leagueShortcut": "bl1", "leagueSeason": 2023}}

    async def test_200_returned(self, client):
        resp = await client.post("/proxy/execute", json=self._PAYLOAD)
        assert resp.status_code == 200

    async def test_matches_key_present(self, client):
        resp = await client.post("/proxy/execute", json=self._PAYLOAD)
        assert "matches" in resp.json()

    async def test_provider_called_with_payload(self, client, mock_provider):
        await client.post("/proxy/execute", json=self._PAYLOAD)
        mock_provider.get_league_matches.assert_awaited_once_with(
            {"leagueShortcut": "bl1", "leagueSeason": 2023}
        )


class TestGetTeam:
    _PAYLOAD = {
        "operationType": "GetTeam",
        "payload": {"teamId": 40, "leagueShortcut": "bl1", "leagueSeason": 2023},
    }

    async def test_200_returned(self, client):
        resp = await client.post("/proxy/execute", json=self._PAYLOAD)
        assert resp.status_code == 200

    async def test_teamId_present(self, client):
        resp = await client.post("/proxy/execute", json=self._PAYLOAD)
        assert resp.json()["teamId"] == 40

    async def test_provider_called_with_payload(self, client, mock_provider):
        await client.post("/proxy/execute", json=self._PAYLOAD)
        mock_provider.get_team.assert_awaited_once_with(
            {"teamId": 40, "leagueShortcut": "bl1", "leagueSeason": 2023}
        )


class TestGetMatch:
    _PAYLOAD = {"operationType": "GetMatch", "payload": {"matchId": 66630}}

    async def test_200_returned(self, client):
        resp = await client.post("/proxy/execute", json=self._PAYLOAD)
        assert resp.status_code == 200

    async def test_match_and_league_keys_present(self, client):
        body = resp = await client.post("/proxy/execute", json=self._PAYLOAD)
        data = body.json()
        assert "matchId" in data
        assert "league" in data

    async def test_provider_called_with_payload(self, client, mock_provider):
        await client.post("/proxy/execute", json=self._PAYLOAD)
        mock_provider.get_match.assert_awaited_once_with({"matchId": 66630})


# ---------------------------------------------------------------------------
# Validation / error cases
# ---------------------------------------------------------------------------

class TestValidationErrors:
    async def test_unknown_operation_returns_400(self, client):
        resp = await client.post("/proxy/execute", json={"operationType": "Bogus"})
        assert resp.status_code == 400

    async def test_unknown_op_error_message(self, client):
        resp = await client.post("/proxy/execute", json={"operationType": "Bogus"})
        assert "Bogus" in resp.json()["error"]

    async def test_missing_required_field_returns_400(self, client):
        resp = await client.post(
            "/proxy/execute",
            json={"operationType": "GetMatch", "payload": {}},
        )
        assert resp.status_code == 400

    async def test_missing_field_detail_contains_field_name(self, client):
        resp = await client.post(
            "/proxy/execute",
            json={"operationType": "GetMatch", "payload": {}},
        )
        body = resp.json()
        assert "matchId" in body["details"]["missing_fields"]

    async def test_get_league_matches_missing_both_fields(self, client):
        resp = await client.post(
            "/proxy/execute",
            json={"operationType": "GetLeagueMatches", "payload": {}},
        )
        assert resp.status_code == 400
        missing = resp.json()["details"]["missing_fields"]
        assert set(missing) == {"leagueShortcut", "leagueSeason"}

    async def test_provider_not_called_on_validation_error(self, client, mock_provider):
        await client.post("/proxy/execute", json={"operationType": "GetMatch", "payload": {}})
        mock_provider.get_match.assert_not_awaited()


# ---------------------------------------------------------------------------
# Provider error propagation
# ---------------------------------------------------------------------------

class TestProviderErrors:
    async def test_rate_limit_error_returns_429(self, mock_provider):
        mock_provider.list_leagues.side_effect = RateLimitError("limit hit")
        app = _app_with_provider(mock_provider)
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            resp = await ac.post("/proxy/execute", json={"operationType": "ListLeagues"})
        assert resp.status_code == 429

    async def test_upstream_error_503_returns_502(self, mock_provider):
        mock_provider.list_leagues.side_effect = UpstreamError("bad gateway", status_code=503)
        app = _app_with_provider(mock_provider)
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            resp = await ac.post("/proxy/execute", json={"operationType": "ListLeagues"})
        assert resp.status_code == 502

    async def test_upstream_error_404_returns_404(self, mock_provider):
        mock_provider.get_team.side_effect = UpstreamError("not found", status_code=404)
        app = _app_with_provider(mock_provider)
        payload = {"operationType": "GetTeam", "payload": {"teamId": 999, "leagueShortcut": "bl1", "leagueSeason": 2023}}
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            resp = await ac.post("/proxy/execute", json=payload)
        assert resp.status_code == 404

    async def test_upstream_error_401_returns_502(self, mock_provider):
        mock_provider.list_leagues.side_effect = UpstreamError("unauthorized", status_code=401)
        app = _app_with_provider(mock_provider)
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            resp = await ac.post("/proxy/execute", json={"operationType": "ListLeagues"})
        assert resp.status_code == 502
