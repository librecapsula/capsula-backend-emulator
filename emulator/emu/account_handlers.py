"""Цепочка аккаунта и привязки колонки — как у веб-клиента VK (marusia.vk.com/start).

Снято из бандла VK (_nuxt/125c2f1.js, a1a9cef.js) и живых ответов vc.go.mail.ru,
см. reference/vk-responses/vk_account_model.md:

  account/create_anonymous           → анонимная сессия веб-клиента
  account/vk/exchange_silent_token   → VK access_token + user_id
  registration/by_vk                 → reg_token
  registration/get_session           → админская сессия аккаунта
  account/create_xtoken              → xtoken (только админская сессия, иначе 4013)
  account/info_xtoken                → status (3 — колонка привязана), device_id
  device/attach_ticket/resolve_code  → привязка по коду (без перенастройки колонки)

Ошибки — точь-в-точь VK там, где они сняты (4002 «Bad param: X is required», 4012, 4013).
Помечено «наше» — где ответ VK не снят.
"""
from __future__ import annotations

import logging

from . import ids as IDS
from . import vkformat as VK
from .backend import (
    _ApiError, err_admin_session, err_auth, err_required, ok, require_device_id,
)
from .storage import events

log = logging.getLogger("emu")

E_XTOKEN_INVALID = 4027      # наше: ответ VK на неверный xtoken не снят


def _param(request, name: str) -> str:
    v = request.query.get(name, "")
    if not v:
        raise err_required(name)
    return v


def _with_secret(request) -> bool:
    return request.query.get("with_secret", "") not in ("", "0", "false")


def _session(request):
    """Сессия по Bearer. Нет/неверный Bearer → 4012 (как VK).
    Принятый «на веру» легаси-Bearer (adopted) для аккаунтных методов не годится."""
    dev = request["device"]
    reg = request.app["reg"]
    if not dev or not dev.device_id or not reg.valid_bearer(dev) or dev.adopted:
        raise err_auth()
    return dev


def _admin(request):
    dev = _session(request)
    if dev.session_kind != "admin":
        raise err_admin_session()
    return dev


def _session_body(dev, with_secret: bool) -> dict:
    # порядок полей как в ответе VK на create_anonymous: session_id, account_id, session_secret
    body = {"session_id": dev.session_id, "account_id": dev.account_id}
    if with_secret:
        body["session_secret"] = dev.session_secret
    return body


async def _vk_user_by_token(request, token: str):
    """Наш эквивалент VK-токена: access_token нашего VK ID (/oauth2/auth)."""
    rec = await request.app["oauth"].by_access(token)
    if rec is None:
        return None, None
    return rec, IDS.vk_user_id(rec["user_id"])


# ── account/create_anonymous ─────────────────────────────────────────────────
async def create_anonymous(request):
    """POST account/create_anonymous ?device_id&capabilities&dialog_mode&with_secret=1"""
    device_id = require_device_id(request)
    reg = request.app["reg"]
    dev = request["device"]
    await reg.register_device(device_id, None, "", "", device_id, device_type="app")
    dev = await reg.issue_session(dev, kind="anonymous", account_id=IDS.account_id(),
                                  exclusive=True)
    await events.log_event("account", device_id=device_id, event="create_anonymous")
    return ok(_session_body(dev, _with_secret(request)), request=request)


# ── account/vk/exchange_silent_token ─────────────────────────────────────────
async def exchange_silent_token(request):
    """POST account/vk/exchange_silent_token ?app_id&<сессия>&no_kw=1&token&uuid
    → {access_token, user_id}. У VK token — silent_token VK Connect; у нас — access_token
    нашего VK ID (/oauth2/auth)."""
    require_device_id(request)
    token = _param(request, "token")
    rec, vk_uid = await _vk_user_by_token(request, token)
    if rec is None:
        raise err_auth()                      # наше: ответ VK на неверный токен не снят
    return ok({"access_token": token, "user_id": vk_uid}, request=request)


# ── registration/by_vk ───────────────────────────────────────────────────────
async def registration_by_vk(request):
    """POST registration/by_vk ?allow_rebind&allow_rebind_with_delete&vk_access_token&vk_user_id
    → {token} (reg_token)."""
    token = _param(request, "vk_access_token")
    vk_uid = _param(request, "vk_user_id")
    rec, real_uid = await _vk_user_by_token(request, token)
    if rec is None or str(real_uid) != str(vk_uid):
        raise err_auth()                      # наше
    reg_token = await request.app["attach"].create_reg_token(rec["user_id"])
    return ok({"token": reg_token}, request=request)


# ── registration/get_session ─────────────────────────────────────────────────
async def registration_get_session(request):
    """POST registration/get_session ?device_id&reg_token&with_secret=1
    → админская сессия аккаунта для этого клиента."""
    device_id = require_device_id(request)
    reg_token = _param(request, "reg_token")
    user_id = await request.app["attach"].consume_reg_token(reg_token)
    if user_id is None:
        raise err_auth()                      # наше
    reg = request.app["reg"]
    await reg.register_device(device_id, user_id, "", "", device_id, device_type="app")
    dev = await reg.issue_session(request["device"], kind="admin", account_id=user_id,
                                  exclusive=True)
    await events.log_event("account", device_id=device_id, account_id=user_id,
                           event="get_session")
    return ok(_session_body(dev, _with_secret(request)), request=request)


# ── account/create_xtoken ────────────────────────────────────────────────────
async def create_xtoken(request):
    """POST account/create_xtoken ?session_id&device_id&timezone → {xtoken}.
    Только админская сессия: анонимная → 400 4013 (снято у VK)."""
    require_device_id(request)
    dev = _admin(request)
    xt = await request.app["attach"].create_xtoken(
        dev.account_id, dev.device_id, request.query.get("timezone", ""))
    log.info("   create_xtoken account=%s xtoken=%s..", (dev.account_id or "")[:8], xt[:8])
    return ok({"xtoken": xt}, request=request)


# ── account/info_xtoken ──────────────────────────────────────────────────────
async def info_xtoken(request):
    """GET account/info_xtoken ?session_id&device_id&xtoken_id → {status, device_id?}.
    status 3 — колонка привязана (снято из веб-клиента VK); 1 — выдан (наше)."""
    require_device_id(request)
    dev = _admin(request)
    xt_id = _param(request, "xtoken_id")
    rec = await request.app["attach"].get_xtoken(xt_id)
    if rec is None or rec["account_id"] != dev.account_id:
        raise _ApiError(E_XTOKEN_INVALID, "XToken is not valid", 400)
    body = {"status": rec["status"]}
    if rec.get("device_id"):
        body["device_id"] = rec["device_id"]
    return ok(body, request=request)


# ── device/attach_ticket/resolve_code ────────────────────────────────────────
async def resolve_code(request):
    """POST device/attach_ticket/resolve_code ?session_id&device_id&code
    Привязка колонки по коду, который она назвала голосом. Без перенастройки:
    сессия колонки не меняется, меняется только владелец на сервере."""
    require_device_id(request)
    dev = _admin(request)
    code = _param(request, "code")
    speaker = await request.app["attach"].resolve_ticket(code.strip().replace(" ", ""))
    if speaker is None:
        raise _ApiError(4002, "Bad param: code is invalid", 400)   # наше
    users = request.app["users"]
    prev = await users.account_for_device(speaker)
    await users.bind_device(speaker, dev.account_id, source="code")
    await events.log_event("attach", device_id=speaker, account_id=dev.account_id,
                           via="code", previous=prev)
    log.info("   resolve_code device=%s -> account=%s (было %s)", speaker[-10:],
             (dev.account_id or "")[:8], (prev or "-")[:8])
    return ok({"device_id": speaker}, request=request)


# ── attach_xtoken (колонка) ──────────────────────────────────────────────────
async def attach_with_xtoken(request, dev, xt_id: str, serial: str) -> str:
    """Привязать колонку к аккаунту из xtoken (вызов из account_attach).
    Как у VK: колонка после сброса перехватывается новым владельцем; прежние
    сессии колонки закрываются. Возвращает account_id."""
    store = request.app["attach"]
    rec = await store.get_xtoken(xt_id)
    if rec is None or rec["expired"]:
        raise _ApiError(E_XTOKEN_INVALID, "XToken is not valid", 400)
    acc = rec["account_id"]
    users = request.app["users"]
    prev = await users.account_for_device(dev.device_id)
    await request.app["reg"].register_device(
        dev.device_id, acc, serial or "", _model(dev.device_id),
        VK.device_display_name(dev.device_id, serial or ""))
    await users.bind_device(dev.device_id, acc, source="attach")
    await store.mark_attached(xt_id, dev.device_id)
    if rec.get("timezone"):                   # таймзона браузера из create_xtoken → general
        st = request.app["settings"]
        cur = await st.get(dev.device_id, "general", default=VK.default_for("general"))
        await st.put(dev.device_id, "general", {**cur, "timezone": rec["timezone"]})
    await events.log_event("attach", device_id=dev.device_id, account_id=acc,
                           via="xtoken", previous=prev)
    return acc


def _model(device_id: str) -> str:
    parts = device_id.split(":")
    return parts[3] if len(parts) >= 4 else ""
