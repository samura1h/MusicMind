from functools import lru_cache
from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://musicmind:musicmind@127.0.0.1:55432/musicmind"
    redis_url: str = "redis://127.0.0.1:6380/0"
    secret_key: str = "dev-only-secret-change-me-please-32b"
    lastfm_api_key: str = ""
    frontend_url: str = "http://127.0.0.1:8080"
    mb_user_agent: str = "MusicMind/1.0 (your-email@example.com)"
    # letters with links for a new password; without a host the site cannot send them
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    seed_password: str = "musicmind-demo"
    seed_demo: bool = True  # made-up accounts and ratings in an empty database

    @model_validator(mode="after")
    def public_site_needs_a_secret(self):
        if self.frontend_url.startswith("https://") and (len(self.secret_key) < 32 or "change-me" in self.secret_key):
            raise ValueError("SECRET_KEY must be a random string of at least 32 characters on a public site")
        return self

    @property
    def mb_contact_set(self) -> bool:
        return "example.com" not in self.mb_user_agent


@lru_cache
def get_settings() -> Settings:
    return Settings()
