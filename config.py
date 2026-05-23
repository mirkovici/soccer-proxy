from functools import lru_cache

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Active provider name (must match a key in providers/registry.py)
    PROVIDER: str = "openliga"

    # Rate limiting – sliding window, per process
    RATE_LIMIT_MAX_CALLS: int = 60   # max upstream calls allowed in the window
    RATE_LIMIT_PERIOD: float = 60.0  # window size in seconds

    # Exponential backoff on transient upstream errors (429 / 5xx / timeout)
    RETRY_MAX_ATTEMPTS: int = 3
    RETRY_BASE_DELAY: float = 0.5    # seconds
    RETRY_MAX_DELAY: float = 10.0    # seconds cap

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


@lru_cache
def get_settings() -> Settings:
    return Settings()
