"""VK ID-совместимый OAuth 2.1 + PKCE (ядро).

Строго по справочнику id.vk.ru (reference/vk-responses/vkid_oauth_api.md):
code живёт 10 мин, access token — 1 час, token_type=Bearer, PKCE S256,
scope по умолчанию vkid.personal_info.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time

# ── сроки жизни (VK ID) ───────────────────────────────────────────────────────
CODE_TTL = 600          # authorization_code — 10 минут
ACCESS_TTL = 3600       # access token — 1 час
REFRESH_TTL = 60 * 60 * 24 * 90   # refresh — 90 дней (в доке не указан; наш выбор)
TOKEN_TYPE = "Bearer"
SESSION_TTL = 60 * 60 * 24 * 30   # SSO-сессия /authorize — 30 дней (в доке не указан; наш выбор)
SESSION_COOKIE = "vkid_sid"

DEFAULT_SCOPE = "vkid.personal_info"   # фамилия, имя, пол, фото, дата рождения

# lang_id (точно по доке)
LANG_IDS = {"RUS": 0, "UKR": 1, "ENG": 3, "SPA": 4, "GERMAN": 6, "POL": 15, "FRA": 16, "TURKEY": 82}

# ── ошибки (точно по доке) ────────────────────────────────────────────────────
E_INVALID_REQUEST = "invalid_request"
E_INVALID_SCOPE = "invalid_scope"
E_INVALID_CLIENT = "invalid_client"
E_INVALID_TOKEN = "invalid_token"
E_INVALID_ID_TOKEN = "invalid_id_token"
E_ACCESS_DENIED = "access_denied"
E_LOGIN_REQUIRED = "login_required"
E_INTERACTION_REQUIRED = "interaction_required"
E_SERVER_ERROR = "server_error"


class OAuthError(Exception):
    """Ошибка OAuth: error + человекочитаемое описание (+ опц. state/redirect)."""

    def __init__(self, error: str, description: str = "", *, state: str = "",
                 status: int = 400, redirect_uri: str = ""):
        super().__init__(f"{error}: {description}")
        self.error = error
        self.description = description or error
        self.state = state
        self.status = status
        self.redirect_uri = redirect_uri

    def body(self, with_state: bool = False) -> dict:
        b = {"error": self.error, "error_description": self.description}
        if with_state and self.state:
            b["state"] = self.state
        return b


# ── base64url без паддинга ────────────────────────────────────────────────────
def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def b64url_decode(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


# ── PKCE ──────────────────────────────────────────────────────────────────────
_VERIFIER_RE = re.compile(r"^[A-Za-z0-9_-]{43,128}$")


def verify_pkce(code_verifier: str, code_challenge: str, method: str = "S256") -> bool:
    """code_challenge == BASE64URL(SHA256(ASCII(code_verifier))). Метод S256.
    (plain в VK ID не описан — принимаем только S256.)"""
    if not code_verifier or not _VERIFIER_RE.match(code_verifier):
        return False
    if (method or "S256") != "S256":
        return False
    calc = b64url(hashlib.sha256(code_verifier.encode("ascii")).digest())
    return hmac.compare_digest(calc, code_challenge)


# ── генераторы токенов/кодов ──────────────────────────────────────────────────
def gen_code() -> str:
    return "vk1.code." + secrets.token_urlsafe(48)


def gen_access() -> str:
    return "vk1.a." + secrets.token_urlsafe(48)


def gen_refresh() -> str:
    return "vk1.r." + secrets.token_urlsafe(48)


def new_device_id() -> str:
    return secrets.token_urlsafe(24)


# ── id_token (JWT HS256, без внешних зависимостей) ────────────────────────────
def _secret() -> bytes:
    return (os.environ.get("CAPSULA_OAUTH_SECRET") or "capsula-oauth-dev-secret").encode()


def make_id_token(*, user_id: int, client_id: str, claims: dict, ttl: int = ACCESS_TTL) -> str:
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "iss": os.environ.get("CAPSULA_OAUTH_ISS", "https://id.vk.ru"),
        "sub": str(user_id),
        "aud": client_id,
        "iat": now,
        "exp": now + ttl,
        **claims,
    }
    seg = b64url(json.dumps(header, separators=(",", ":")).encode()) + "." + \
        b64url(json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode())
    sig = b64url(hmac.new(_secret(), seg.encode(), hashlib.sha256).digest())
    return seg + "." + sig


def verify_id_token(token: str) -> dict | None:
    try:
        seg, sig = token.rsplit(".", 1)
        expect = b64url(hmac.new(_secret(), seg.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(expect, sig):
            return None
        payload = json.loads(b64url_decode(seg.split(".", 1)[1]))
        if payload.get("exp", 0) < int(time.time()):
            return None
        return payload
    except Exception:  # noqa: BLE001
        return None


# ── проверки параметров запроса ───────────────────────────────────────────────
def valid_state(state: str) -> bool:
    # ≥32 символа a-z A-Z 0-9 _ -
    return bool(state) and len(state) >= 32 and re.fullmatch(r"[A-Za-z0-9_-]+", state) is not None
