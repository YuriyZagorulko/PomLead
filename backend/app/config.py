import socket
from functools import lru_cache
from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


def _reachable(host: str) -> bool:
    try:
        socket.getaddrinfo(host, None)
    except socket.gaierror:
        return False
    return True


def _host_for_this_machine(url: str) -> str:
    """Use the Compose hostname inside Docker and localhost when it does not resolve."""
    if "@pomlead-postgres:" not in url and "@pomlead-postgres/" not in url:
        return url
    if _reachable("pomlead-postgres"):
        return url
    return url.replace("@pomlead-postgres:5432", "@localhost:5437").replace("@pomlead-postgres/", "@localhost:5437/")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(_ENV_FILE), env_file_encoding="utf-8", extra="ignore")

    secret_key: str = "dev-secret-change-me"
    environment: str = "development"
    log_level: str = "INFO"

    database_url: str = "postgresql+asyncpg://pomlead:pomlead@localhost:5437/pomlead"
    database_url_sync: str = "postgresql+psycopg://pomlead:pomlead@localhost:5437/pomlead"

    redis_url: str = "redis://localhost:6387/0"
    celery_broker_url: str = "redis://localhost:6387/0"
    celery_result_backend: str = "redis://localhost:6387/1"

    cors_origins: str = "http://localhost:4317"

    brave_search_api_key: str | None = None

    @model_validator(mode="after")
    def use_local_database_host(self):
        self.database_url = _host_for_this_machine(self.database_url)
        self.database_url_sync = _host_for_this_machine(self.database_url_sync)
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
