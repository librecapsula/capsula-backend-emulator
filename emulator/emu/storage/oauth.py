"""Хранилище OAuth: клиенты, коды (10 мин), токены (access 1ч + refresh)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import secrets

from sqlalchemy import delete, select, update

from . import db
from .models import OAuthClient, OAuthCode, OAuthConsent, OAuthSession, OAuthToken
from .. import oauth as O


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _client_dict(c: OAuthClient) -> dict:
    return {"client_id": c.client_id, "service_token": c.service_token, "name": c.name,
            "redirect_uris": list(c.redirect_uris or []), "scopes": list(c.scopes or []),
            "confidential": c.confidential}


class PgOAuthStore:
    # ── клиенты ──
    async def register_client(self, client_id, *, service_token=None, name="",
                              redirect_uris=None, scopes=None, confidential=False) -> dict:
        async with db.sessionmaker()() as s, s.begin():
            c = await s.get(OAuthClient, client_id)
            if c is None:
                c = OAuthClient(client_id=client_id)
                s.add(c)
            c.service_token = service_token
            c.name = name
            c.redirect_uris = list(redirect_uris or [])
            c.scopes = list(scopes or [])
            c.confidential = bool(confidential)
        return await self.get_client(client_id)

    async def get_client(self, client_id: str) -> dict | None:
        async with db.sessionmaker()() as s:
            c = await s.get(OAuthClient, client_id)
            return _client_dict(c) if c else None

    async def list_clients(self) -> list[dict]:
        async with db.sessionmaker()() as s:
            rows = (await s.scalars(select(OAuthClient).order_by(OAuthClient.created_at))).all()
            return [_client_dict(c) for c in rows]

    async def delete_client(self, client_id: str) -> bool:
        async with db.sessionmaker()() as s, s.begin():
            c = await s.get(OAuthClient, client_id)
            if c is None:
                return False
            await s.delete(c)
            return True

    # ── коды ──
    async def create_code(self, code, *, client_id, user_id, redirect_uri, code_challenge,
                          code_challenge_method, scope, state, device_id, sid=None) -> None:
        async with db.sessionmaker()() as s, s.begin():
            s.add(OAuthCode(
                code=code, client_id=client_id, user_id=user_id, redirect_uri=redirect_uri,
                code_challenge=code_challenge, code_challenge_method=code_challenge_method,
                scope=scope, state=state, device_id=device_id, sid=sid,
                expires_at=_now() + timedelta(seconds=O.CODE_TTL)))

    async def consume_code(self, code: str) -> dict | None:
        """Вернуть код и пометить использованным (одноразовый). None если нет/использован/истёк."""
        async with db.sessionmaker()() as s, s.begin():
            row = await s.get(OAuthCode, code)
            if row is None or row.used or row.expires_at < _now():
                return None
            row.used = True
            return {"client_id": row.client_id, "user_id": row.user_id,
                    "redirect_uri": row.redirect_uri, "code_challenge": row.code_challenge,
                    "code_challenge_method": row.code_challenge_method, "scope": row.scope,
                    "state": row.state, "device_id": row.device_id, "sid": row.sid}

    # ── токены ──
    async def create_tokens(self, *, access_token, refresh_token, id_token, client_id,
                            user_id, device_id, scope, sid=None) -> None:
        async with db.sessionmaker()() as s, s.begin():
            s.add(OAuthToken(
                access_token=access_token, refresh_token=refresh_token, id_token=id_token,
                client_id=client_id, user_id=user_id, device_id=device_id, scope=scope, sid=sid,
                expires_at=_now() + timedelta(seconds=O.ACCESS_TTL),
                refresh_expires_at=_now() + timedelta(seconds=O.REFRESH_TTL)))

    async def by_access(self, access_token: str) -> dict | None:
        async with db.sessionmaker()() as s:
            row = await s.get(OAuthToken, access_token)
            if row is None or row.revoked or row.expires_at < _now():
                return None
            return self._tok(row)

    async def by_refresh(self, refresh_token: str) -> dict | None:
        async with db.sessionmaker()() as s:
            row = await s.scalar(select(OAuthToken).where(OAuthToken.refresh_token == refresh_token))
            if row is None or row.revoked:
                return None
            if row.refresh_expires_at and row.refresh_expires_at < _now():
                return None
            return self._tok(row)

    async def revoke_access(self, access_token: str) -> bool:
        async with db.sessionmaker()() as s, s.begin():
            row = await s.get(OAuthToken, access_token)
            if row is None:
                return False
            row.revoked = True
            return True

    async def revoke_refresh(self, refresh_token: str) -> None:
        async with db.sessionmaker()() as s, s.begin():
            row = await s.scalar(select(OAuthToken).where(OAuthToken.refresh_token == refresh_token))
            if row is not None:
                row.revoked = True

    async def revoke_user_client(self, user_id: str, client_id: str) -> int:
        async with db.sessionmaker()() as s, s.begin():
            r = await s.execute(update(OAuthToken)
                                .where(OAuthToken.user_id == user_id, OAuthToken.client_id == client_id,
                                       OAuthToken.revoked.is_(False))
                                .values(revoked=True))
            return r.rowcount or 0

    # ── SSO-сессии ──
    async def create_session(self, user_id: str) -> str:
        sid = secrets.token_urlsafe(32)
        async with db.sessionmaker()() as s, s.begin():
            s.add(OAuthSession(sid=sid, user_id=user_id,
                               expires_at=_now() + timedelta(seconds=O.SESSION_TTL)))
        return sid

    async def get_session(self, sid: str) -> str | None:
        if not sid:
            return None
        async with db.sessionmaker()() as s:
            row = await s.get(OAuthSession, sid)
            if row is None or row.revoked or row.expires_at < _now():
                return None
            return row.user_id

    async def end_session(self, sid: str) -> None:
        if not sid:
            return
        async with db.sessionmaker()() as s, s.begin():
            row = await s.get(OAuthSession, sid)
            if row is not None:
                row.revoked = True

    # ── согласия ──
    async def get_consent(self, user_id: str, client_id: str) -> str | None:
        async with db.sessionmaker()() as s:
            row = await s.get(OAuthConsent, (user_id, client_id))
            return row.scope if row else None

    async def set_consent(self, user_id: str, client_id: str, scope: str) -> None:
        async with db.sessionmaker()() as s, s.begin():
            row = await s.get(OAuthConsent, (user_id, client_id))
            if row is None:
                s.add(OAuthConsent(user_id=user_id, client_id=client_id, scope=scope))
            else:
                row.scope = " ".join(sorted(set(row.scope.split()) | set(scope.split())))
                row.updated_at = _now()

    async def delete_consent(self, user_id: str, client_id: str) -> bool:
        async with db.sessionmaker()() as s, s.begin():
            r = await s.execute(delete(OAuthConsent).where(OAuthConsent.user_id == user_id,
                                                           OAuthConsent.client_id == client_id))
            return bool(r.rowcount)

    @staticmethod
    def _tok(row: OAuthToken) -> dict:
        return {"access_token": row.access_token, "refresh_token": row.refresh_token,
                "id_token": row.id_token, "client_id": row.client_id, "user_id": row.user_id,
                "device_id": row.device_id, "scope": row.scope, "revoked": row.revoked,
                "sid": row.sid}


class MemoryOAuthStore:
    def __init__(self):
        self._clients: dict[str, dict] = {}
        self._codes: dict[str, dict] = {}
        self._tokens: dict[str, dict] = {}        # access -> record
        self._by_refresh: dict[str, str] = {}     # refresh -> access
        self._sessions: dict[str, dict] = {}
        self._consents: dict[tuple, str] = {}

    async def register_client(self, client_id, *, service_token=None, name="",
                              redirect_uris=None, scopes=None, confidential=False):
        self._clients[client_id] = {"client_id": client_id, "service_token": service_token,
                                    "name": name, "redirect_uris": list(redirect_uris or []),
                                    "scopes": list(scopes or []), "confidential": bool(confidential)}
        return self._clients[client_id]

    async def get_client(self, client_id):
        return self._clients.get(client_id)

    async def list_clients(self):
        return list(self._clients.values())

    async def delete_client(self, client_id):
        return self._clients.pop(client_id, None) is not None

    async def create_code(self, code, **kw):
        kw["expires_at"] = _now() + timedelta(seconds=O.CODE_TTL)
        kw["used"] = False
        self._codes[code] = kw

    async def consume_code(self, code):
        r = self._codes.get(code)
        if not r or r["used"] or r["expires_at"] < _now():
            return None
        r["used"] = True
        return {k: r.get(k) for k in ("client_id", "user_id", "redirect_uri", "code_challenge",
                                      "code_challenge_method", "scope", "state", "device_id", "sid")}

    async def create_tokens(self, *, access_token, refresh_token, id_token, client_id,
                            user_id, device_id, scope, sid=None):
        self._tokens[access_token] = {
            "access_token": access_token, "refresh_token": refresh_token, "id_token": id_token,
            "client_id": client_id, "user_id": user_id, "device_id": device_id, "scope": scope,
            "sid": sid,
            "revoked": False, "exp": _now() + timedelta(seconds=O.ACCESS_TTL),
            "rexp": _now() + timedelta(seconds=O.REFRESH_TTL)}
        self._by_refresh[refresh_token] = access_token

    async def by_access(self, access_token):
        r = self._tokens.get(access_token)
        if not r or r["revoked"] or r["exp"] < _now():
            return None
        return r

    async def by_refresh(self, refresh_token):
        a = self._by_refresh.get(refresh_token)
        r = self._tokens.get(a) if a else None
        if not r or r["revoked"] or r["rexp"] < _now():
            return None
        return r

    async def revoke_access(self, access_token):
        r = self._tokens.get(access_token)
        if not r:
            return False
        r["revoked"] = True
        return True

    async def revoke_refresh(self, refresh_token):
        a = self._by_refresh.get(refresh_token)
        if a and a in self._tokens:
            self._tokens[a]["revoked"] = True

    async def revoke_user_client(self, user_id, client_id):
        n = 0
        for r in self._tokens.values():
            if r["user_id"] == user_id and r["client_id"] == client_id and not r["revoked"]:
                r["revoked"] = True
                n += 1
        return n

    async def create_session(self, user_id):
        sid = secrets.token_urlsafe(32)
        self._sessions[sid] = {"user_id": user_id, "revoked": False,
                               "exp": _now() + timedelta(seconds=O.SESSION_TTL)}
        return sid

    async def get_session(self, sid):
        r = self._sessions.get(sid or "")
        if not r or r["revoked"] or r["exp"] < _now():
            return None
        return r["user_id"]

    async def end_session(self, sid):
        if sid in self._sessions:
            self._sessions[sid]["revoked"] = True

    async def get_consent(self, user_id, client_id):
        return self._consents.get((user_id, client_id))

    async def set_consent(self, user_id, client_id, scope):
        cur = set((self._consents.get((user_id, client_id)) or "").split())
        self._consents[(user_id, client_id)] = " ".join(sorted(cur | set(scope.split())))

    async def delete_consent(self, user_id, client_id):
        return self._consents.pop((user_id, client_id), None) is not None
