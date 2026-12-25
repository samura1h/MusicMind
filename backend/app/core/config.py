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
    spotify_enabled: bool = True
    spotify_client_id: str = ""
    spotify_client_secret: str = ""
    spotify_redirect_uri: str = "http://127.0.0.1:8080/api/v1/integrations/spotify/callback"
    frontend_url: str = "http://127.0.0.1:8080"
    mb_user_agent: str = "MusicMind/1.0 (your-email@example.com)"
    seed_password: str = "musicmind-demo"
    seed_demo: bool = True  # made-up accounts and ratings in an empty database

    @model_validator(mode="after")
    def public_site_needs_a_secret(self):
        if self.frontend_url.startswith("https://") and (len(self.secret_key) < 32 or "change-me" in self.secret_key):
            raise ValueError("SECRET_KEY must be a random string of at least 32 characters on a public site")
        return self

    @property
    def spotify_ready(self) -> bool:
        return self.spotify_enabled and bool(self.spotify_client_id)

    @property
    def mb_contact_set(self) -> bool:
        return "example.com" not in self.mb_user_agent


@lru_cache
def get_settings() -> Settings:
    return Settings()
