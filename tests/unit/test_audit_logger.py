"""Unit tests for audit_logger.py — AuditLog dataclass and emit()."""

import io
import json
from unittest.mock import patch

import pytest

from audit_logger import AuditLog


def _capture(log: AuditLog) -> dict:
    """Emit *log* and return the parsed JSON record."""
    buf = io.StringIO()
    with patch("sys.stdout", buf):
        log.emit()
    return json.loads(buf.getvalue().strip())


def _make_log(**kwargs) -> AuditLog:
    defaults = dict(
        request_id="req-001",
        timestamp="2026-05-21T10:00:00+00:00",
        operation_type="ListLeagues",
    )
    defaults.update(kwargs)
    return AuditLog(**defaults)


# ---------------------------------------------------------------------------
# Output format
# ---------------------------------------------------------------------------

class TestEmitFormat:
    def test_outputs_valid_json(self):
        record = _capture(_make_log())
        assert isinstance(record, dict)

    def test_log_type_is_audit(self):
        assert _capture(_make_log())["log_type"] == "audit"

    def test_single_json_line(self):
        buf = io.StringIO()
        with patch("sys.stdout", buf):
            _make_log().emit()
        lines = [l for l in buf.getvalue().split("\n") if l.strip()]
        assert len(lines) == 1


# ---------------------------------------------------------------------------
# Required fields
# ---------------------------------------------------------------------------

class TestRequiredFields:
    EXPECTED_KEYS = {
        "log_type",
        "request_id",
        "timestamp",
        "operation_type",
        "validation_outcome",
        "validation_errors",
        "provider",
        "target_url",
        "upstream_status",
        "latency_ms",
        "outcome",
        "error_detail",
    }

    def test_all_fields_present(self):
        record = _capture(_make_log())
        assert self.EXPECTED_KEYS.issubset(record.keys())

    def test_default_values(self):
        record = _capture(_make_log())
        assert record["validation_outcome"] == "unknown"
        assert record["validation_errors"] == []
        assert record["provider"] is None
        assert record["outcome"] == "unknown"
        assert record["error_detail"] is None


# ---------------------------------------------------------------------------
# Success path
# ---------------------------------------------------------------------------

class TestSuccessAudit:
    def test_success_fields(self):
        log = _make_log(
            validation_outcome="pass",
            provider="openliga",
            target_url="https://api.openligadb.de/getavailableleagues",
            upstream_status=200,
            latency_ms=312.4,
            outcome="success",
        )
        record = _capture(log)
        assert record["validation_outcome"] == "pass"
        assert record["provider"] == "openliga"
        assert record["upstream_status"] == 200
        assert record["latency_ms"] == 312.4
        assert record["outcome"] == "success"
        assert record["target_url"] == "https://api.openligadb.de/getavailableleagues"

    def test_empty_validation_errors_on_success(self):
        log = _make_log(validation_outcome="pass", outcome="success")
        assert _capture(log)["validation_errors"] == []


# ---------------------------------------------------------------------------
# Failure path
# ---------------------------------------------------------------------------

class TestFailureAudit:
    def test_validation_failure_fields(self):
        log = _make_log(
            operation_type="GetLeagueMatches",
            validation_outcome="fail",
            validation_errors=["Missing required field: leagueSeason"],
            outcome="error",
            error_detail="validation_failure",
        )
        record = _capture(log)
        assert record["validation_outcome"] == "fail"
        assert "Missing required field: leagueSeason" in record["validation_errors"]
        assert record["outcome"] == "error"
        assert record["error_detail"] == "validation_failure"
        assert record["target_url"] is None
        assert record["upstream_status"] is None

    def test_upstream_error_fields(self):
        log = _make_log(
            validation_outcome="pass",
            provider="openliga",
            target_url="https://api.openligadb.de/getavailableleagues",
            upstream_status=503,
            latency_ms=5000.0,
            outcome="error",
            error_detail="Upstream API failed after 3 attempts",
        )
        record = _capture(log)
        assert record["upstream_status"] == 503
        assert record["outcome"] == "error"

    def test_unknown_operation_fields(self):
        log = _make_log(
            operation_type="Bogus",
            validation_outcome="fail",
            validation_errors=["Unknown operationType: 'Bogus'"],
            outcome="error",
            error_detail="unknown_operation",
        )
        record = _capture(log)
        assert record["operation_type"] == "Bogus"
        assert record["error_detail"] == "unknown_operation"
