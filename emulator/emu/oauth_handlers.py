"""VK ID-совместимые OAuth-эндпоинты (id.vk.ru):
  GET/POST /authorize, POST /oauth2/auth, /oauth2/revoke, /oauth2/logout,
  /oauth2/public_info, /oauth2/user_info.
Сверено с reference/vk-responses/vkid_oauth_api.md.
"""
from __future__ import annotations

import html
import urllib.parse

from aiohttp import web

from . import ids as IDS
from . import oauth as O


def _json_err(err: O.OAuthError, with_state: bool = False) -> web.Response:
    status = 500 if err.error == O.E_SERVER_ERROR else err.status
    return web.json_response(err.body(with_state=with_state), status=status)


async def _form(request) -> dict:
    """Тело application/x-www-form-urlencoded → dict (VK ID: только такой тип)."""
    raw = await request.read()
    return {k: v[0] for k, v in urllib.parse.parse_qs(raw.decode("utf-8", "replace")).items()}


def _bearer_or_param(request, params: dict) -> str:
    """Access token: в заголовке Authorization: Bearer или в теле (как у VK ID)."""
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        return auth[7:].strip()
    return params.get("access_token", "")


# ─── данные пользователя для user_info / public_info / id_token ────────────────
async def _profile(app, user_id: str) -> dict:
    """Собрать профиль из users.vk_profile (+ display_name). Поля — как в user_info VK."""
    data = await app["users"].get_vk_profile(user_id) or {}
    prof = data.get("profile") or {}
    name = data.get("display_name") or ""
    first = prof.get("first_name") or (name.split(" ")[0] if name else "")
    last = prof.get("last_name") or (name.split(" ", 1)[1] if " " in name else "")
    return {
        "user_id": int(prof.get("user_id") or IDS.vk_user_id(user_id)),
        "first_name": first,
        "last_name": last,
        "avatar": prof.get("avatar", ""),
        "sex": int(prof.get("sex") or 0),
        "verified": bool(prof.get("verified", False)),
        "birthday": prof.get("bdate") or prof.get("birthday") or "",
        "phone": prof.get("mobile_phone") or prof.get("phone") or "",
        "email": prof.get("email") or "",
    }


def _mask_phone(p: str) -> str:
    d = "".join(c for c in p if c.isdigit())
    return ("+*******" + d[-2:]) if len(d) >= 2 else ""


def _mask_email(e: str) -> str:
    if "@" not in e:
        return ""
    user, dom = e.split("@", 1)
    return (user[0] + "***@" + dom) if user else ("***@" + dom)


# ─── GET/POST /authorize ──────────────────────────────────────────────────────
async def authorize(request):
    """/authorize как у VK ID: SSO-сессия (cookie) + сохранённые согласия + prompt.
    prompt: пусто — вход, если не вошёл; согласие, если не давал. none — без взаимодействия
    (login_required / interaction_required). login — всегда вход. consent — всегда согласие.
    none с другими значениями нельзя."""
    q = dict(request.query)
    store = request.app["oauth"]
    users = request.app["users"]
    if request.method == "POST":
        q = {**q, **(await _form(request))}

    client_id = q.get("client_id", "")
    redirect_uri = q.get("redirect_uri", "")
    state = q.get("state", "")
    response_type = q.get("response_type", "")
    code_challenge = q.get("code_challenge", "")
    method = q.get("code_challenge_method", "")
    scope = q.get("scope", "") or O.DEFAULT_SCOPE
    prompts = set((q.get("prompt") or "").split())

    # клиент и redirect_uri — ПЕРВЫМИ: без валидного redirect некуда слать ошибку
    client = await store.get_client(client_id)
    if client is None:
        return _authorize_error_page(O.E_INVALID_CLIENT, "client not found", 400)
    uris = client["redirect_uris"]
    if uris and redirect_uri not in uris:
        return _authorize_error_page(O.E_INVALID_REQUEST, "redirect_uri mismatch", 400)

    def redirect_err(error, desc):
        qs = urllib.parse.urlencode({"error": error, "error_description": desc, "state": state})
        raise web.HTTPFound(f"{redirect_uri}?{qs}")

    if response_type != "code":
        redirect_err(O.E_INVALID_REQUEST, "response_type must be 'code'")
    if not code_challenge or (method and method != "S256"):
        redirect_err(O.E_INVALID_REQUEST, "code_challenge with code_challenge_method=S256 required")
    if not O.valid_state(state):
        redirect_err(O.E_INVALID_REQUEST, "state must be >=32 chars [A-Za-z0-9_-]")
    if client["scopes"]:
        bad = [x for x in scope.split() if x not in client["scopes"]]
        if bad:
            redirect_err(O.E_INVALID_SCOPE, "scope not allowed: " + " ".join(bad))
    if prompts - {"none", "login", "consent"}:
        redirect_err(O.E_INVALID_REQUEST, "unknown prompt value")
    if "none" in prompts and len(prompts) > 1:
        redirect_err(O.E_INVALID_REQUEST, "prompt=none cannot be combined with other values")

    async def grant(user_id: str, sid: str) -> web.Response:
        code = O.gen_code()
        device_id = q.get("device_id") or O.new_device_id()
        await store.create_code(
            code, client_id=client_id, user_id=user_id, redirect_uri=redirect_uri,
            code_challenge=code_challenge, code_challenge_method=method or "S256",
            scope=scope, state=state, device_id=device_id, sid=sid)
        out = urllib.parse.urlencode({"code": code, "device_id": device_id, "state": state})
        return web.Response(status=302, headers={"Location": f"{redirect_uri}?{out}"})

    async def consented(user_id: str) -> bool:
        have = await store.get_consent(user_id, client_id)
        return have is not None and set(scope.split()) <= set(have.split())

    # текущая SSO-сессия
    sid = request.cookies.get(O.SESSION_COOKIE, "")
    sess_uid = await store.get_session(sid)
    sess_user = await users.get_user(sess_uid) if sess_uid else None
    if sess_user and sess_user.get("disabled"):
        redirect_err(O.E_ACCESS_DENIED, "user blocked")
    if sess_user is None:
        sid = ""

    if request.method == "GET":
        if "none" in prompts:
            if sess_user is None:
                redirect_err(O.E_LOGIN_REQUIRED, "user is not logged in to VK ID")
            if not await consented(sess_uid):
                redirect_err(O.E_INTERACTION_REQUIRED, "user has not granted access")
            return await grant(sess_uid, sid)
        if sess_user is None or "login" in prompts:
            return _login_form(q, scope, mode=q.get("mode", "login"))
        if "consent" in prompts or not await consented(sess_uid):
            return _consent_form(q, scope, sess_user)
        return await grant(sess_uid, sid)

    # ── POST ──
    action = q.get("action", "")
    if action == "deny":
        redirect_err(O.E_ACCESS_DENIED, "user denied access")

    if action == "allow":                      # кнопка формы согласия
        if sess_user is None:
            return _login_form(q, scope)
        await store.set_consent(sess_uid, client_id, scope)
        return await grant(sess_uid, sid)

    # вход / регистрация (регистрация — часть шага аутентификации, как у VK ID)
    if action == "signup":
        username = (q.get("username") or "").strip()
        password = q.get("password") or ""
        first = (q.get("first_name") or "").strip()
        last = (q.get("last_name") or "").strip()
        err = _signup_error(username, password, first)
        if err:
            return _login_form(q, scope, error=err, mode="signup")
        try:
            created = await users.create_user(username, password, f"{first} {last}".strip())
        except ValueError:
            return _login_form(q, scope, error="Такой логин уже занят", mode="signup")
        await users.set_vk_profile(created["user_id"], {"first_name": first, "last_name": last})
        user = await users.verify(username, password)
    else:
        user = await users.verify(q.get("username", ""), q.get("password", ""))
    if user is None:
        return _login_form(q, scope, error="Неверный логин или пароль")
    if user.get("disabled"):
        redirect_err(O.E_ACCESS_DENIED, "user blocked")

    if sid:                                    # входим заново (prompt=login / смена аккаунта)
        await store.end_session(sid)
    sid = await store.create_session(user["user_id"])
    if "consent" in prompts or not await consented(user["user_id"]):
        resp = _consent_form(q, scope, user)
    else:
        resp = await grant(user["user_id"], sid)
    _set_session_cookie(request, resp, sid)
    return resp


def _set_session_cookie(request, resp: web.StreamResponse, sid: str) -> None:
    secure = request.secure or request.headers.get("X-Forwarded-Proto", "") == "https"
    resp.set_cookie(O.SESSION_COOKIE, sid, max_age=O.SESSION_TTL, path="/",
                    httponly=True, samesite="Lax", secure=secure)


def _authorize_error_page(error: str, desc: str, status: int) -> web.Response:
    body = (f"<!doctype html><meta charset=utf-8><title>Ошибка авторизации</title>"
            f"<body style='font-family:system-ui;padding:2rem'>"
            f"<h1>Ошибка авторизации</h1><p><b>{html.escape(error)}</b></p>"
            f"<p>{html.escape(desc)}</p></body>")
    return web.Response(text=body, status=status, content_type="text/html")


_USERNAME_RE = __import__("re").compile(r"^[A-Za-z0-9_.@+-]{3,64}$")


def _signup_error(username: str, password: str, first: str) -> str:
    if not _USERNAME_RE.match(username):
        return "Логин: 3–64 символа, латиница, цифры, _ . @ + -"
    if len(password) < 8:
        return "Пароль — не короче 8 символов"
    if not first:
        return "Укажите имя"
    return ""


_OAUTH_KEYS = ("client_id", "redirect_uri", "state", "response_type", "code_challenge",
               "code_challenge_method", "scope", "device_id", "prompt")


def _login_form(q: dict, scope: str, error: str = "", mode: str = "login") -> web.Response:
    signup = mode == "signup"
    hidden = "".join(
        f'<input type=hidden name="{html.escape(k)}" value="{html.escape(str(v))}">'
        for k, v in q.items() if k in _OAUTH_KEYS)
    params = {k: v for k, v in q.items() if k in _OAUTH_KEYS}
    switch_q = urllib.parse.urlencode({**params, "mode": "login" if signup else "signup"})
    err = f'<p class=err>{html.escape(error)}</p>' if error else ""
    scopes = " · ".join(html.escape(x) for x in scope.split())
    val = lambda k: html.escape(str(q.get(k, "")))  # noqa: E731
    extra = (f'<input name=first_name placeholder="Имя" value="{val("first_name")}">'
             f'<input name=last_name placeholder="Фамилия" value="{val("last_name")}">') if signup else ""
    title = "Регистрация" if signup else "Вход"
    action = "signup" if signup else "login"
    button = "Создать аккаунт" if signup else "Войти"
    switch = ("Уже есть аккаунт? Войти" if signup else "Нет аккаунта? Зарегистрироваться")
    body = f"""<!doctype html><html lang=ru><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>{title} — VK ID</title>
<style>
:root{{--bg:#fff;--fg:#111;--muted:#666;--field:#f2f3f5;--accent:#07f;--err:#c00}}
@media (prefers-color-scheme:dark){{:root{{--bg:#19191a;--fg:#eee;--muted:#999;--field:#2a2a2c;--accent:#3b8cff;--err:#ff6b6b}}}}
body{{background:var(--bg);color:var(--fg);font-family:system-ui,sans-serif;max-width:360px;margin:3rem auto;padding:0 16px}}
h1{{font-size:1.3rem}} p{{color:var(--muted);font-size:.9rem}} .err{{color:var(--err)}}
input{{display:block;width:100%;padding:.65rem;margin:.4rem 0;box-sizing:border-box;border:0;border-radius:8px;background:var(--field);color:var(--fg);font-size:1rem}}
button{{width:100%;padding:.7rem;margin-top:.5rem;border:0;border-radius:8px;font-size:1rem;cursor:pointer}}
.primary{{background:var(--accent);color:#fff}} .secondary{{background:var(--field);color:var(--fg)}}
a{{color:var(--accent);font-size:.9rem}}
</style>
<body><h1>{title}</h1>
<p>Приложение запрашивает доступ: {scopes}</p>
{err}
<form method=post action="/authorize">{hidden}
  {extra}
  <input name=username placeholder="Логин" autocomplete=username value="{val("username")}" autofocus>
  <input name=password type=password placeholder="Пароль" autocomplete="{"new-password" if signup else "current-password"}">
  <button class=primary name=action value={action}>{button}</button>
  <button class=secondary name=action value=deny>Отклонить</button>
</form>
<p><a href="/authorize?{html.escape(switch_q)}">{switch}</a></p>
</body></html>"""
    return web.Response(text=body, content_type="text/html")


def _consent_form(q: dict, scope: str, user: dict) -> web.Response:
    """Форма разрешения доступов (пользователь уже вошёл)."""
    hidden = "".join(
        f'<input type=hidden name="{html.escape(k)}" value="{html.escape(str(v))}">'
        for k, v in q.items() if k in _OAUTH_KEYS and k != "prompt")
    params = {k: v for k, v in q.items() if k in _OAUTH_KEYS}
    other_q = urllib.parse.urlencode({**params, "prompt": "login"})
    who = html.escape(user.get("display_name") or user.get("username") or "")
    items = "".join(f"<li>{html.escape(_SCOPE_TITLES.get(x, x))}</li>" for x in scope.split())
    body = f"""<!doctype html><html lang=ru><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>Разрешение доступа — VK ID</title>
<style>
:root{{--bg:#fff;--fg:#111;--muted:#666;--field:#f2f3f5;--accent:#07f}}
@media (prefers-color-scheme:dark){{:root{{--bg:#19191a;--fg:#eee;--muted:#999;--field:#2a2a2c;--accent:#3b8cff}}}}
body{{background:var(--bg);color:var(--fg);font-family:system-ui,sans-serif;max-width:360px;margin:3rem auto;padding:0 16px}}
h1{{font-size:1.3rem}} p,li{{color:var(--muted);font-size:.95rem}}
button{{width:100%;padding:.7rem;margin-top:.5rem;border:0;border-radius:8px;font-size:1rem;cursor:pointer}}
.primary{{background:var(--accent);color:#fff}} .secondary{{background:var(--field);color:var(--fg)}}
a{{color:var(--accent);font-size:.9rem}}
</style>
<body><h1>Разрешить доступ?</h1>
<p>Вы вошли как <b>{who}</b>. Приложению будут доступны:</p>
<ul>{items}</ul>
<form method=post action="/authorize">{hidden}
  <button class=primary name=action value=allow>Разрешить</button>
  <button class=secondary name=action value=deny>Отклонить</button>
</form>
<p><a href="/authorize?{html.escape(other_q)}">Это не я — войти в другой аккаунт</a></p>
</body></html>"""
    return web.Response(text=body, content_type="text/html")


_SCOPE_TITLES = {
    "vkid.personal_info": "имя, фамилия, пол, фото профиля, дата рождения",
    "email": "почта",
    "phone": "номер телефона",
}


# ─── POST /oauth2/auth ────────────────────────────────────────────────────────
async def token(request):
    """Обмен на токены. grant_type=authorization_code | refresh_token.
    Только POST, application/x-www-form-urlencoded (VK ID)."""
    store = request.app["oauth"]
    f = await _form(request)
    grant = f.get("grant_type", "")
    client_id = f.get("client_id", "")
    state = f.get("state", "")

    # неизвестный grant_type → 404 NOT FOUND (точно по доке), раньше проверки клиента
    if grant not in ("authorization_code", "refresh_token"):
        return web.json_response(
            {"error": O.E_INVALID_REQUEST, "error_description": "unsupported grant_type"}, status=404)

    client = await store.get_client(client_id)
    if client is None:
        return _json_err(O.OAuthError(O.E_INVALID_CLIENT, "client not found", state=state))
    # конфиденциальное приложение — требуем service_token
    if client["confidential"] and f.get("service_token") != client["service_token"]:
        return _json_err(O.OAuthError(O.E_INVALID_CLIENT, "service_token required", state=state))

    if grant == "authorization_code":
        rec = await store.consume_code(f.get("code", ""))
        if rec is None:
            return _json_err(O.OAuthError(O.E_INVALID_REQUEST, "code invalid or expired", state=state))
        if rec["client_id"] != client_id:
            return _json_err(O.OAuthError(O.E_INVALID_CLIENT, "client mismatch", state=state))
        if rec["redirect_uri"] != f.get("redirect_uri", ""):
            return _json_err(O.OAuthError(O.E_INVALID_REQUEST, "redirect_uri mismatch", state=state))
        if not O.verify_pkce(f.get("code_verifier", ""), rec["code_challenge"], rec["code_challenge_method"]):
            return _json_err(O.OAuthError(O.E_INVALID_REQUEST, "PKCE verification failed", state=state))
        return await _issue(request, client_id, rec["user_id"], rec["device_id"],
                            rec["scope"], state, with_id_token=True, sid=rec.get("sid"))

    if grant == "refresh_token":
        rec = await store.by_refresh(f.get("refresh_token", ""))
        if rec is None:
            return _json_err(O.OAuthError(O.E_INVALID_TOKEN, "refresh_token invalid or expired", state=state))
        if rec["client_id"] != client_id:
            return _json_err(O.OAuthError(O.E_INVALID_CLIENT, "client mismatch", state=state))
        # инвалидируем прежнюю пару (VK ID: после обмена старая пара недействительна)
        await store.revoke_refresh(f.get("refresh_token", ""))
        scope = f.get("scope", "") or rec["scope"]
        return await _issue(request, client_id, rec["user_id"], rec.get("device_id", ""),
                            scope, state, with_id_token=False, sid=rec.get("sid"))


async def _issue(request, client_id, user_id, device_id, scope, state, *, with_id_token, sid=None):
    store = request.app["oauth"]
    prof = await _profile(request.app, user_id)
    access = O.gen_access()
    refresh = O.gen_refresh()
    id_token = None
    if with_id_token:
        id_token = O.make_id_token(user_id=prof["user_id"], client_id=client_id, claims={
            "uid": user_id,     # наш внутренний user_id для public_info (sub — числовой VK)
            "first_name": prof["first_name"], "last_name": prof["last_name"],
            "avatar": prof["avatar"], "sex": prof["sex"], "verified": prof["verified"],
        })
    await store.create_tokens(access_token=access, refresh_token=refresh, id_token=id_token,
                              client_id=client_id, user_id=user_id, device_id=device_id,
                              scope=scope, sid=sid)
    body = {
        "refresh_token": refresh,
        "access_token": access,
        "token_type": O.TOKEN_TYPE,          # Bearer
        "expires_in": O.ACCESS_TTL,          # 3600
        "user_id": prof["user_id"],
        "state": state,
        "scope": scope,
    }
    if with_id_token:
        # порядок полей как у VK: refresh, access, id_token, token_type, ...
        body = {"refresh_token": refresh, "access_token": access, "id_token": id_token,
                "token_type": O.TOKEN_TYPE, "expires_in": O.ACCESS_TTL,
                "user_id": prof["user_id"], "state": state, "scope": scope}
    return web.json_response(body)


# ─── POST /oauth2/revoke ──────────────────────────────────────────────────────
async def revoke(request):
    """Отозвать у приложения разрешения, выданные пользователем: удалить согласие и
    инвалидировать все токены этого пользователя у этого приложения."""
    store = request.app["oauth"]
    f = await _form(request)
    client_id = f.get("client_id", "")
    if await store.get_client(client_id) is None:
        return _json_err(O.OAuthError(O.E_INVALID_CLIENT, "client not found"))
    rec = await store.by_access(_bearer_or_param(request, f))
    if rec is None:
        return _json_err(O.OAuthError(O.E_INVALID_TOKEN, "access_token invalid"))
    if rec["client_id"] != client_id:
        return _json_err(O.OAuthError(O.E_INVALID_CLIENT, "client mismatch"))
    await store.delete_consent(rec["user_id"], client_id)
    await store.revoke_user_client(rec["user_id"], client_id)
    return web.json_response({"response": 1})


# ─── POST /oauth2/logout ──────────────────────────────────────────────────────
async def logout(request):
    """Завершить сессию пользователя: SSO-сессию, в которой выдан токен, и токены этой сессии."""
    store = request.app["oauth"]
    f = await _form(request)
    client_id = f.get("client_id", "")
    if await store.get_client(client_id) is None:
        return _json_err(O.OAuthError(O.E_INVALID_CLIENT, "client not found"))
    tok = _bearer_or_param(request, f)
    rec = await store.by_access(tok)
    if rec is None:
        return _json_err(O.OAuthError(O.E_INVALID_TOKEN, "access_token invalid"))
    if rec["client_id"] != client_id:
        return _json_err(O.OAuthError(O.E_INVALID_CLIENT, "client mismatch"))
    await store.revoke_access(tok)
    await store.revoke_refresh(rec["refresh_token"])
    if rec.get("sid"):
        await store.end_session(rec["sid"])
    return web.json_response({"response": 1})


# ─── POST /oauth2/public_info (по id_token) ──────────────────────────────────
async def public_info(request):
    store = request.app["oauth"]
    f = await _form(request)
    state = f.get("state", "")
    if await store.get_client(f.get("client_id", "")) is None:
        return _json_err(O.OAuthError(O.E_INVALID_CLIENT, "client not found", state=state), with_state=True)
    payload = O.verify_id_token(f.get("id_token", ""))
    if payload is None:
        return _json_err(O.OAuthError(O.E_INVALID_ID_TOKEN, "id_token invalid", state=state), with_state=True)
    prof = await _profile(request.app, payload.get("uid") or payload.get("sub", ""))
    # last_name → первая буква; phone/email маскированные
    return web.json_response({"user": {
        "user_id": str(prof["user_id"]),
        "first_name": prof["first_name"],
        "last_name": prof["last_name"][:1],
        "phone": _mask_phone(prof["phone"]),
        "avatar": prof["avatar"],
        "email": _mask_email(prof["email"]),
    }})


# ─── POST /oauth2/user_info (по access_token) ────────────────────────────────
async def user_info(request):
    store = request.app["oauth"]
    f = await _form(request)
    state = f.get("state", "")
    if await store.get_client(f.get("client_id", "")) is None:
        return _json_err(O.OAuthError(O.E_INVALID_CLIENT, "client not found", state=state), with_state=True)
    tok = _bearer_or_param(request, f)
    rec = await store.by_access(tok)
    if rec is None:
        return _json_err(O.OAuthError(O.E_INVALID_TOKEN, "access_token invalid", state=state), with_state=True)
    prof = await _profile(request.app, rec["user_id"])
    scopes = set((rec.get("scope") or "").split())
    user = {
        "user_id": str(prof["user_id"]),
        "first_name": prof["first_name"],
        "last_name": prof["last_name"],
        "avatar": prof["avatar"],
        "sex": prof["sex"],
        "verified": prof["verified"],
        "birthday": prof["birthday"],
    }
    # phone/email — только при наличии прав (VK ID)
    if "phone" in scopes and prof["phone"]:
        user["phone"] = prof["phone"]
    if "email" in scopes and prof["email"]:
        user["email"] = prof["email"]
    return web.json_response({"user": user})


# ─── admin: управление OAuth-клиентами ────────────────────────────────────────
async def admin_clients(request):
    return web.json_response({"clients": await request.app["oauth"].list_clients()})


async def admin_client_create(request):
    import json as _json
    try:
        body = _json.loads(await request.read() or b"{}")
    except ValueError:
        return web.json_response({"error": "bad json"}, status=400)
    client_id = (body.get("client_id") or "").strip()
    if not client_id:
        return web.json_response({"error": "client_id required"}, status=400)
    confidential = bool(body.get("confidential", False))
    service_token = body.get("service_token")
    if confidential and not service_token:
        service_token = O.gen_access()   # сгенерировать сервисный ключ
    c = await request.app["oauth"].register_client(
        client_id, service_token=service_token, name=body.get("name", ""),
        redirect_uris=body.get("redirect_uris") or [], scopes=body.get("scopes") or [],
        confidential=confidential)
    return web.json_response({"client": c})


async def admin_client_delete(request):
    import json as _json
    try:
        body = _json.loads(await request.read() or b"{}")
    except ValueError:
        return web.json_response({"error": "bad json"}, status=400)
    ok_ = await request.app["oauth"].delete_client(body.get("client_id") or "")
    return web.json_response({"deleted": ok_})
