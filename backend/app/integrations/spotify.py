"""Spotify OAuth (Authorization Code + PKCE) and the three "my taste" endpoints."""

import base64
import hashlib
import secrets
from urllib.parse import urlencode

import httpx

from app.core.config import get_settings
from app.integrations.base import ProviderError, request_json

AUTH_URL = "https://accounts.spotify.com/authorize"
TOKEN_URL = "https://accounts.spotify.com/api/token"
API = "https://api.spotify.com/v1"
SCOPES = "user-top-read user-read-recently-played user-library-read"


def new_pkce() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode()).digest()
    return verifier, base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def authorize_url(state: str, challenge: str) -> str:
    s = get_settings()
    return AUTH_URL + "?" + urlencode({
        "client_id": s.spotify_client_id, "response_type": "code", "redirect_uri": s.spotify_redirect_uri,
        "state": state, "scope": SCOPES, "code_challenge_method": "S256", "code_challenge": challenge,
    })


async def _token(data: dict) -> dict:
    s = get_settings()
    data["client_id"] = s.spotify_client_id
    auth = (s.spotify_client_id, s.spotify_client_secret) if s.spotify_client_secret else None
    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.post(TOKEN_URL, data=data, auth=auth)
    if response.status_code != 200:
        raise ProviderError("spotify", f"не вдалося отримати токен ({response.status_code})", response.status_code)
    return response.json()


async def exchange_code(code: str, verifier: str) -> dict:
    return await _token({"grant_type": "authorization_code", "code": code, "code_verifier": verifier,
                         "redirect_uri": get_settings().spotify_redirect_uri})


async def refresh(refresh_token: str) -> dict:
    return await _token({"grant_type": "refresh_token", "refresh_token": refresh_token})


def photo(profile: dict) -> str | None:
    """The largest profile picture, if the user has one."""
    images = [i for i in profile.get("images") or [] if str(i.get("url", "")).startswith("https://")]
    return max(images, key=lambda i: i.get("width") or 0)["url"] if images else None


async def get(token: str, path: str, **params) -> dict:
    try:
        return await request_json("spotify", f"{API}/{path}", endpoint=path, params=params,
                                  headers={"Authorization": f"Bearer {token}"})
    except ProviderError as exc:
        if exc.upstream == 403:
            raise ProviderError("spotify", "доступ заборонено: додайте свій акаунт у User Management застосунку "
                                "та перевірте, що власник має Premium", 403) from exc
        raise
