"""Unit tests for config.py — Settings defaults and env-var overrides."""

import pytest

from config import Settings


class TestSettingsDefaults:
    def test_provider_default(self):
        assert Settings().PROVIDER == "openliga"

    def test_rate_limit_defaults(self):
        s = Settings()
        assert s.RATE_LIMIT_MAX_CALLS == 60
        assert s.RATE_LIMIT_PERIOD == 60.0

    def test_backoff_defaults(self):
        s = Settings()
        assert s.RETRY_MAX_ATTEMPTS == 3
        assert s.RETRY_BASE_DELAY == 0.5
        assert s.RETRY_MAX_DELAY == 10.0


class TestSettingsEnvOverrides:
    def test_provider_override(self, monkeypatch):
        monkeypatch.setenv("PROVIDER", "custom")
        assert Settings().PROVIDER == "custom"

    def test_rate_limit_max_calls_override(self, monkeypatch):
        monkeypatch.setenv("RATE_LIMIT_MAX_CALLS", "10")
        assert Settings().RATE_LIMIT_MAX_CALLS == 10

    def test_rate_limit_period_override(self, monkeypatch):
        monkeypatch.setenv("RATE_LIMIT_PERIOD", "30.0")
        assert Settings().RATE_LIMIT_PERIOD == 30.0

    def test_retry_max_attempts_override(self, monkeypatch):
        monkeypatch.setenv("RETRY_MAX_ATTEMPTS", "5")
        assert Settings().RETRY_MAX_ATTEMPTS == 5

    def test_retry_base_delay_override(self, monkeypatch):
        monkeypatch.setenv("RETRY_BASE_DELAY", "1.0")
        assert Settings().RETRY_BASE_DELAY == 1.0

    def test_retry_max_delay_override(self, monkeypatch):
        monkeypatch.setenv("RETRY_MAX_DELAY", "60.0")
        assert Settings().RETRY_MAX_DELAY == 60.0

    def test_multiple_overrides(self, monkeypatch):
        monkeypatch.setenv("RATE_LIMIT_MAX_CALLS", "20")
        monkeypatch.setenv("RETRY_MAX_ATTEMPTS", "1")
        s = Settings()
        assert s.RATE_LIMIT_MAX_CALLS == 20
        assert s.RETRY_MAX_ATTEMPTS == 1

    def test_invalid_int_raises(self, monkeypatch):
        monkeypatch.setenv("RATE_LIMIT_MAX_CALLS", "not_a_number")
        with pytest.raises(Exception):
            Settings()
