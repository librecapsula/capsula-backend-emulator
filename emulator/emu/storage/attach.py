"""Хранилище цепочки привязки VK: xtoken (create_xtoken/info_xtoken/attach_xtoken),
reg_token (registration/by_vk → get_session), коды привязки (attach_ticket)."""
from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import update

from . import db
from .models import AttachTicket, RegToken, XToken

XTOKEN_TTL = 30 * 60        # в доке VK не указан; хватает на звук и опрос
REG_TOKEN_TTL = 5 * 60
TICKET_TTL = 10 * 60

XT_ISSUED = 1               # выдан (значение до привязки у VK не снято)
XT_ATTACHED = 3             # колонка привязана — снято из веб-клиента VK (status == 3)


def _now():
    return datetime.now(timezone.utc)


def new_xtoken() -> str:
    return uuid.uuid4().hex + uuid.uuid4().hex[:4]


def new_ticket_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


class PgAttachStore:
    async def create_xtoken(self, account_id, creator_device_id, tz) -> str:
        xt = new_xtoken()
        async with db.sessionmaker()() as s, s.begin():
            s.add(XToken(xtoken=xt, account_id=account_id, creator_device_id=creator_device_id,
                         timezone=tz or "", status=XT_ISSUED,
                         expires_at=_now() + timedelta(seconds=XTOKEN_TTL)))
        return xt

    async def get_xtoken(self, xt) -> dict | None:
        async with db.sessionmaker()() as s:
            r = await s.get(XToken, xt)
            if r is None:
                return None
            return {"xtoken": r.xtoken, "account_id": r.account_id, "timezone": r.timezone,
                    "status": r.status, "device_id": r.device_id,
                    "expired": r.expires_at < _now() and r.status != XT_ATTACHED}

    async def mark_attached(self, xt, device_id) -> None:
        async with db.sessionmaker()() as s, s.begin():
            await s.execute(update(XToken).where(XToken.xtoken == xt)
                            .values(status=XT_ATTACHED, device_id=device_id))

    async def create_reg_token(self, user_id) -> str:
        tok = secrets.token_urlsafe(32)
        async with db.sessionmaker()() as s, s.begin():
            s.add(RegToken(token=tok, user_id=user_id,
                           expires_at=_now() + timedelta(seconds=REG_TOKEN_TTL)))
        return tok

    async def consume_reg_token(self, tok) -> str | None:
        async with db.sessionmaker()() as s, s.begin():
            r = await s.get(RegToken, tok)
            if r is None or r.used or r.expires_at < _now():
                return None
            r.used = True
            return r.user_id

    async def create_ticket(self, device_id) -> str:
        async with db.sessionmaker()() as s, s.begin():
            # у устройства один действующий код
            await s.execute(update(AttachTicket).where(AttachTicket.device_id == device_id,
                                                       AttachTicket.used.is_(False))
                            .values(used=True))
            for _ in range(10):
                code = new_ticket_code()
                if await s.get(AttachTicket, code) is None:
                    break
            s.add(AttachTicket(code=code, device_id=device_id,
                               expires_at=_now() + timedelta(seconds=TICKET_TTL)))
        return code

    async def resolve_ticket(self, code) -> str | None:
        async with db.sessionmaker()() as s, s.begin():
            r = await s.get(AttachTicket, code)
            if r is None or r.used or r.expires_at < _now():
                return None
            r.used = True
            return r.device_id


class MemoryAttachStore:
    def __init__(self):
        self._xt, self._reg, self._tk = {}, {}, {}

    async def create_xtoken(self, account_id, creator_device_id, tz):
        xt = new_xtoken()
        self._xt[xt] = {"xtoken": xt, "account_id": account_id, "timezone": tz or "",
                        "status": XT_ISSUED, "device_id": None,
                        "exp": _now() + timedelta(seconds=XTOKEN_TTL)}
        return xt

    async def get_xtoken(self, xt):
        r = self._xt.get(xt)
        if not r:
            return None
        return {**{k: v for k, v in r.items() if k != "exp"},
                "expired": r["exp"] < _now() and r["status"] != XT_ATTACHED}

    async def mark_attached(self, xt, device_id):
        if xt in self._xt:
            self._xt[xt].update(status=XT_ATTACHED, device_id=device_id)

    async def create_reg_token(self, user_id):
        tok = secrets.token_urlsafe(32)
        self._reg[tok] = {"user_id": user_id, "used": False,
                          "exp": _now() + timedelta(seconds=REG_TOKEN_TTL)}
        return tok

    async def consume_reg_token(self, tok):
        r = self._reg.get(tok)
        if not r or r["used"] or r["exp"] < _now():
            return None
        r["used"] = True
        return r["user_id"]

    async def create_ticket(self, device_id):
        for r in self._tk.values():
            if r["device_id"] == device_id:
                r["used"] = True
        code = new_ticket_code()
        self._tk[code] = {"device_id": device_id, "used": False,
                          "exp": _now() + timedelta(seconds=TICKET_TTL)}
        return code

    async def resolve_ticket(self, code):
        r = self._tk.get(code)
        if not r or r["used"] or r["exp"] < _now():
            return None
        r["used"] = True
        return r["device_id"]
