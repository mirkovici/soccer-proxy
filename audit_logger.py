import json
import sys
from dataclasses import asdict, dataclass, field
from typing import Optional


@dataclass
class AuditLog:
    """
    Structured audit record for a single proxy request.
    Build it incrementally in the request handler, then call .emit() at the end.
    """

    request_id: str
    timestamp: str                                    # ISO-8601 UTC
    operation_type: str
    validation_outcome: str = "unknown"               # "pass" | "fail"
    validation_errors: list[str] = field(default_factory=list)
    provider: Optional[str] = None
    target_url: Optional[str] = None                  # upstream URL, no secrets
    upstream_status: Optional[int] = None
    latency_ms: Optional[float] = None
    outcome: str = "unknown"                          # "success" | "error"
    error_detail: Optional[str] = None

    def emit(self) -> None:
        """Print the audit record as a JSON line to stdout."""
        record = {"log_type": "audit", **asdict(self)}
        print(json.dumps(record), file=sys.stdout, flush=True)
