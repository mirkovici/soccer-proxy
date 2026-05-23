"""Integration tests for RequestLoggingMiddleware."""

import json
import sys
from io import StringIO
from unittest.mock import patch

import pytest
import httpx
from httpx import AsyncClient, ASGITransport

from main import create_app
from tests.conftest import RAW_LEAGUES


def _parse_json_lines(text: str) -> list[dict]:
    """Parse all non-empty lines from stdout as JSON records."""
    return [json.loads(line) for line in text.splitlines() if line.strip()]


@pytest.fixture
def app(mock_provider):
    a = create_app()
    a.state.provider = mock_provider
    return a


# ---------------------------------------------------------------------------
# request_id handling
# ---------------------------------------------------------------------------

class TestRequestId:
    async def test_generates_request_id_when_absent(self, app):
        buf = StringIO()
        with patch("sys.stdout", buf):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
                await ac.post("/proxy/execute", json={"operationType": "ListLeagues"})
        records = _parse_json_lines(buf.getvalue())
        req_in = next(r for r in records if r.get("event") == "request_in")
        assert req_in["request_id"]  # non-empty UUID string

    async def test_custom_request_id_is_preserved(self, app):
        custom_id = "my-trace-id-xyz"
        buf = StringIO()
        with patch("sys.stdout", buf):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
                await ac.post(
                    "/proxy/execute",
                    json={"operationType": "ListLeagues"},
                    headers={"x-request-id": custom_id},
                )
        records = _parse_json_lines(buf.getvalue())
        req_in = next(r for r in records if r.get("event") == "request_in")
        assert req_in["request_id"] == custom_id

    async def test_request_id_correlates_in_and_out(self, app):
        buf = StringIO()
        with patch("sys.stdout", buf):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
                await ac.post("/proxy/execute", json={"operationType": "ListLeagues"})
        records = _parse_json_lines(buf.getvalue())
        middleware = [r for r in records if r.get("log_type") == "middleware"]
        req_in = next(r for r in middleware if r["event"] == "request_in")
        resp_out = next(r for r in middleware if r["event"] == "response_out")
        assert req_in["request_id"] == resp_out["request_id"]


# ---------------------------------------------------------------------------
# Sensitive header scrubbing
# ---------------------------------------------------------------------------

class TestSensitiveHeaderStripping:
    @pytest.mark.parametrize("header_name", [
        "authorization",
        "Authorization",
        "cookie",
        "Cookie",
        "x-api-key",
        "X-Api-Key",
        "x-auth-token",
    ])
    async def test_sensitive_header_stripped(self, app, header_name):
        buf = StringIO()
        with patch("sys.stdout", buf):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
                await ac.post(
                    "/proxy/execute",
                    json={"operationType": "ListLeagues"},
                    headers={header_name: "super-secret"},
                )
        records = _parse_json_lines(buf.getvalue())
        req_in = next(r for r in records if r.get("event") == "request_in")
        headers_logged = req_in.get("headers", {})
        for key in headers_logged:
            assert key.lower() != header_name.lower(), (
                f"Sensitive header '{header_name}' leaked into logs"
            )

    async def test_non_sensitive_header_present(self, app):
        buf = StringIO()
        with patch("sys.stdout", buf):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
                await ac.post(
                    "/proxy/execute",
                    json={"operationType": "ListLeagues"},
                    headers={"x-custom-header": "visible-value"},
                )
        records = _parse_json_lines(buf.getvalue())
        req_in = next(r for r in records if r.get("event") == "request_in")
        assert "x-custom-header" in req_in.get("headers", {})


# ---------------------------------------------------------------------------
# Response logging
# ---------------------------------------------------------------------------

class TestResponseLogging:
    async def test_response_out_logged(self, app):
        buf = StringIO()
        with patch("sys.stdout", buf):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
                await ac.post("/proxy/execute", json={"operationType": "ListLeagues"})
        records = _parse_json_lines(buf.getvalue())
        assert any(r.get("event") == "response_out" for r in records)

    async def test_response_out_has_status_code(self, app):
        buf = StringIO()
        with patch("sys.stdout", buf):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
                await ac.post("/proxy/execute", json={"operationType": "ListLeagues"})
        records = _parse_json_lines(buf.getvalue())
        resp_out = next(r for r in records if r.get("event") == "response_out")
        assert resp_out["status_code"] == 200

    async def test_response_out_has_body_size(self, app):
        buf = StringIO()
        with patch("sys.stdout", buf):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
                await ac.post("/proxy/execute", json={"operationType": "ListLeagues"})
        records = _parse_json_lines(buf.getvalue())
        resp_out = next(r for r in records if r.get("event") == "response_out")
        assert resp_out["body_size"] > 0

    async def test_error_response_logged_with_400(self, app):
        buf = StringIO()
        with patch("sys.stdout", buf):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
                await ac.post("/proxy/execute", json={"operationType": "Unknown"})
        records = _parse_json_lines(buf.getvalue())
        resp_out = next(r for r in records if r.get("event") == "response_out")
        assert resp_out["status_code"] == 400


# ---------------------------------------------------------------------------
# Log metadata
# ---------------------------------------------------------------------------

class TestLogMetadata:
    async def test_log_type_is_middleware(self, app):
        buf = StringIO()
        with patch("sys.stdout", buf):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
                await ac.post("/proxy/execute", json={"operationType": "ListLeagues"})
        records = _parse_json_lines(buf.getvalue())
        middleware_records = [r for r in records if r.get("log_type") == "middleware"]
        assert len(middleware_records) >= 2

    async def test_request_in_has_method_and_path(self, app):
        buf = StringIO()
        with patch("sys.stdout", buf):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
                await ac.post("/proxy/execute", json={"operationType": "ListLeagues"})
        records = _parse_json_lines(buf.getvalue())
        req_in = next(r for r in records if r.get("event") == "request_in")
        assert req_in["method"] == "POST"
        assert req_in["path"] == "/proxy/execute"
