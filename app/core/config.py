"""Environment-backed application settings."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Presidential Accountability System"
    env: str = "development"
    debug: bool = False
    auto_init_db: bool = True
    database_url: str = "sqlite:///./pas.db"
    jwt_secret: str = "dev-only-secret-change-before-deployment"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 480
    password_hash_rounds: int = 12


@lru_cache

def get_settings() -> Settings:
    return Settings()


settings = get_settings()
