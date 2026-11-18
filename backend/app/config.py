from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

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

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
