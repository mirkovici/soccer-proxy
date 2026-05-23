import time
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

import schemas
from audit_logger import AuditLog
from config import get_settings
from decision_mapper import OPERATION_MAP, normalize, validate
from middleware import RequestLoggingMiddleware
from providers.base import RateLimitError, UpstreamError
from providers.registry import get_provider


class ProxyRequest(BaseModel):
    operationType: str
    payload: dict[str, Any] = Field(default_factory=dict)


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Moonlight Reverse Proxy",
        description=(
            "A schema-driven reverse proxy that maps generic operation requests to "
            "a pluggable sports-data provider (default: OpenLiga DB).\n\n"
            "All operations are invoked via a single `POST /proxy/execute` endpoint "
            "using an `operationType` selector and a typed `payload`.\n\n"
            "Supported operations: `ListLeagues`, `GetLeagueMatches`, `GetTeam`, `GetMatch`."
        ),
        version="1.0.0",
        contact={
            "name": "Moonlight SW Engineering",
            "url": "https://github.com/moonlight-proxy",
        },
        openapi_tags=[
            {
                "name": "proxy",
                "description": "Single entrypoint for all proxied operations.",
            }
        ],
    )
    app.add_middleware(RequestLoggingMiddleware)
    app.state.provider = get_provider(settings.PROVIDER, settings)
    app.state.settings = settings

    @app.post(
        "/proxy/execute",
        summary="Execute a proxied operation",
        description=(
            "Dispatch an operation to the configured sports-data provider and return "
            "the normalised response.\n\n"
            "**Request body fields:**\n"
            "- `operationType` – one of `ListLeagues`, `GetLeagueMatches`, `GetTeam`, `GetMatch`\n"
            "- `payload` – operation-specific key/value pairs (see examples)\n\n"
            "**Required payload fields per operation:**\n"
            "| Operation | Required payload fields |\n"
            "|---|---|\n"
            "| `ListLeagues` | *(none)* |\n"
            "| `GetLeagueMatches` | `leagueShortcut`, `leagueSeason` |\n"
            "| `GetTeam` | `teamId`, `leagueShortcut`, `leagueSeason` |\n"
            "| `GetMatch` | `matchId` |"
        ),
        tags=["proxy"],
        responses=schemas.RESPONSES,
        openapi_extra=schemas.OPENAPI_EXTRA,
    )
    async def proxy_execute(body: ProxyRequest, request: Request) -> JSONResponse:
        _settings = request.app.state.settings
        provider = request.app.state.provider
        request_id = getattr(request.state, "request_id", None) or str(uuid.uuid4())

        audit = AuditLog(
            request_id=request_id,
            timestamp=datetime.now(timezone.utc).isoformat(),
            operation_type=body.operationType,
            provider=_settings.PROVIDER,
        )

        # ── 1. Operation lookup ──────────────────────────────────────────────
        if body.operationType not in OPERATION_MAP:
            audit.validation_outcome = "fail"
            audit.validation_errors = [f"Unknown operationType: {body.operationType!r}"]
            audit.outcome = "error"
            audit.error_detail = "unknown_operation"
            audit.emit()
            return JSONResponse(
                status_code=400,
                content={"error": f"Unknown operationType: {body.operationType!r}"},
            )

        # ── 2. Payload validation ────────────────────────────────────────────
        missing = validate(body.operationType, body.payload)
        if missing:
            audit.validation_outcome = "fail"
            audit.validation_errors = [f"Missing required field: {f}" for f in missing]
            audit.outcome = "error"
            audit.error_detail = "validation_failure"
            audit.emit()
            return JSONResponse(
                status_code=400,
                content={
                    "error": "Payload validation failed",
                    "details": {"missing_fields": missing},
                },
            )

        audit.validation_outcome = "pass"

        # ── 3. Call provider ─────────────────────────────────────────────────
        op_def = OPERATION_MAP[body.operationType]
        method = getattr(provider, op_def.provider_method)

        t0 = time.monotonic()
        try:
            raw_data, target_url = await method(body.payload)
            audit.upstream_status = 200
        except RateLimitError as exc:
            audit.latency_ms = round((time.monotonic() - t0) * 1000, 2)
            audit.outcome = "error"
            audit.error_detail = str(exc)
            audit.emit()
            return JSONResponse(
                status_code=429,
                content={"error": "Rate limit exceeded for upstream provider"},
            )
        except UpstreamError as exc:
            audit.latency_ms = round((time.monotonic() - t0) * 1000, 2)
            audit.upstream_status = exc.status_code
            audit.outcome = "error"
            audit.error_detail = str(exc)
            audit.emit()
            if exc.status_code == 404:
                return JSONResponse(
                    status_code=404,
                    content={"error": "Resource not found"},
                )
            return JSONResponse(
                status_code=502,
                content={"error": "Upstream API failed"},
            )

        audit.latency_ms = round((time.monotonic() - t0) * 1000, 2)
        audit.target_url = target_url

        # ── 4. Normalize ─────────────────────────────────────────────────────
        result = normalize(body.operationType, raw_data)
        audit.outcome = "success"
        audit.emit()

        return JSONResponse(content=result)

    return app


app = create_app()
