"""Application settings loaded from environment variables."""

import os
from functools import lru_cache

from dotenv import load_dotenv

load_dotenv()


def normalize_database_url(raw_url: str) -> str:
    """Normalize Postgres URLs so SQLAlchemy uses the psycopg v3 driver."""
    if raw_url.startswith("postgres://"):
        return raw_url.replace("postgres://", "postgresql+psycopg://", 1)
    if raw_url.startswith("postgresql://"):
        return raw_url.replace("postgresql://", "postgresql+psycopg://", 1)
    return raw_url


class Settings:
    """Runtime configuration for the ShopPulse storefront API."""

    def __init__(self) -> None:
        self.app_env: str = os.getenv("APP_ENV", "local")
        raw_db_url = os.getenv("DATABASE_URL", "sqlite:///./data/shoppulse_oltp.db")
        self.database_url: str = normalize_database_url(raw_db_url)
        self.api_host: str = os.getenv("API_HOST", "127.0.0.1")
        self.api_port: int = int(os.getenv("API_PORT", "8000"))


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
