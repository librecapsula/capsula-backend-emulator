"""Идентификаторы в форматах боевого VK (vc.go.mail.ru).

Сверено с живыми ответами VK и session.json колонки (fw 44.90):
  qid / X-Request-Id   uuid4 в hex, 32 симв.        3cb227142bab47b9a19dcd687dbe203d
  phrase_id            YYYYMMDD-HHMM (МСК) + 3 последние группы uuid4
                                                    20261122-1942-4477-b96c-73a478bfceae
  stream_id            uuid4 с дефисами             46a1250c-433a-4120-a27f-9a844b0984f7
  session_id           uuid4 с дефисами             017b242a-b6eb-425d-a077-1c6a1d23595b
  session_secret       base64url, 43 симв. (32 байта)
  account_id           uuid5 с дефисами
  VK access_token      "vk1.a." + base64url, 214 симв.
  VK user_id           int, 9 цифр
"""
from __future__ import annotations

import base64
import hashlib
import secrets
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

# пространство имён для uuid5 аккаунтов этого сервера
_NS_ACCOUNT = uuid.UUID("6f1c1b2e-7d4a-5b8e-9c3f-0a1b2c3d4e5f")


def qid() -> str:
    return uuid.uuid4().hex


def phrase_id() -> str:
    stamp = datetime.now(ZoneInfo("Europe/Moscow")).strftime("%Y%m%d-%H%M")
    return stamp + "-" + "-".join(str(uuid.uuid4()).split("-")[2:])


def stream_id() -> str:
    return str(uuid.uuid4())


def session_id() -> str:
    return str(uuid.uuid4())


def session_secret() -> str:
    return secrets.token_urlsafe(32)


def account_id(name: str | None = None) -> str:
    """uuid5; name задан — детерминированный (от него), иначе случайный."""
    return str(uuid.uuid5(_NS_ACCOUNT, name or uuid.uuid4().hex))


def vk_access_token(seed: str) -> str:
    """Стабильный для seed токен в формате VK: vk1.a.<214 симв. base64url>."""
    raw = b"".join(hashlib.sha512(f"{seed}:{i}".encode()).digest() for i in range(3))
    return "vk1.a." + base64.urlsafe_b64encode(raw).decode().rstrip("=")[:214]


def vk_user_id(seed: str) -> int:
    return int(hashlib.sha256(seed.encode()).hexdigest()[:12], 16) % 900_000_000 + 100_000_000
