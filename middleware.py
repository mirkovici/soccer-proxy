import json
import sys
import uuid
from typing import Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

# Headers that must never appear in logs
_SENSITIVE_HEADERS = frozenset(
    {"authorization", "cookie", "x-api-key", "x-auth-token", "proxy-authorization"}
)

# Headers whose values Starlette recalculates when we reconstruct the Response
_SKIP_RESPONSE_HEADERS = frozenset({"content-length", "transfer-encoding"})

# Truncate body previews at this many characters
_BODY_PREVIEW_LEN = 500


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """
    Logs inbound request metadata and outbound response metadata to stdout
    as newline-delimited JSON.  Correlates both entries via requestId.
    Sensitive headers are stripped; large bodies are truncated.
    """

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # Assign / inherit a request ID
        request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
        request.state.request_id = request_id

        safe_headers = {
            k: v
            for k, v in request.headers.items()
            if k.lower() not in _SENSITIVE_HEADERS
        }

        _emit(
            {
                "log_type": "middleware",
                "event": "request_in",
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "headers": safe_headers,
                "body_size": request.headers.get("content-length", "unknown"),
            }
        )

        response = await call_next(request)

        # Buffer the response body so we can measure its size, then re-stream it.
        body_chunks: list[bytes] = []
        async for chunk in response.body_iterator:
            body_chunks.append(chunk)
        body_bytes = b"".join(body_chunks)

        _emit(
            {
                "log_type": "middleware",
                "event": "response_out",
                "request_id": request_id,
                "status_code": response.status_code,
                "body_size": len(body_bytes),
                "body_preview": body_bytes[:_BODY_PREVIEW_LEN].decode("utf-8", errors="replace"),
            }
        )

        # Rebuild the response without hop-by-hop headers; Starlette sets them correctly.
        headers = {
            k: v
            for k, v in response.headers.items()
            if k.lower() not in _SKIP_RESPONSE_HEADERS
        }
        return Response(
            content=body_bytes,
            status_code=response.status_code,
            headers=headers,
            media_type=response.media_type,
        )


def _emit(record: dict) -> None:
    print(json.dumps(record), file=sys.stdout, flush=True)
