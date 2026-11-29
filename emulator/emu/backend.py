"""Мимикрия бэкенда vc.go.mail.ru (nginx + JSON-конверт ошибок).

Реальный бэк (снято с https://vc.go.mail.ru):
  Server: nginx, на каждом ответе X-Request-Id, Access-Control-Max-Age, Vary: Origin
  404          -> text/plain "404: Not Found"
  ошибка       -> {"qid","error":"CODE:msg","code":4002,"reason":"msg"} + reason в статус-строке
  успех        -> {"qid": "<32 hex>", "result": {...}}  (qid == X-Request-Id)
"""
from __future__ import annotations

import base64
import json
import logging
import os
import secrets
import time

import msgpack
from aiohttp import web

log = logging.getLogger("emu")
import structlog as _structlog  # noqa: E402
slog = _structlog.get_logger("emu.http")

NGINX_HEADERS = {
    "Server": "nginx",
    "Access-Control-Max-Age": "86400",
    "Vary": "Origin",
}

# Коды ошибок боевого VK (сняты с vc.go.mail.ru, см. reference/vk-responses/errors.json).
# Все — HTTP 400. Слой auth сериализует тело с другим порядком ключей (см. api_error).
E_BAD_CHUNK = 4001        # "Bad chunk num"  (нарушен порядок chunk_num в /phrase/add)
E_BAD_PARAM = 4002        # "Bad param: <name> is required"
E_BODY_REQUIRED = 4003    # "Request body is required"
E_PHRASE_NOT_FOUND = 4005 # "Phrase `<id>` not found"
E_AUTH_FAILED = 4012      # "Authentication failed"
E_ADMIN_SESSION = 4013    # "You must have an admin session to do this" (create_xtoken анонимом)
E_BAD_FORMAT = 4015       # "Bad format of the `<name>` param"
E_BAD_JSON = 4016         # "Bad JSON in body"
E_STREAM_GONE = 4019      # "Stream expired or not exists"
E_INTERNAL = 5000
E_NOT_FOUND = 4040        # наш admin-API
E_CONFLICT = 4090         # наш admin-API
# совместимость со старыми именами
E_UNAUTHORIZED = E_AUTH_FAILED
E_SESSION_INVALID = E_AUTH_FAILED
E_UNKNOWN_DEVICE = E_BAD_PARAM
E_XTOKEN_INVALID = E_BAD_PARAM

_AUTH_LAYER_CODES = {E_AUTH_FAILED, E_ADMIN_SESSION}  # у VK тело этого слоя в другом порядке ключей

def err_required(name):     return _ApiError(E_BAD_PARAM, f"Bad param: {name} is required", 400)
def err_bad_format(name):   return _ApiError(E_BAD_FORMAT, f"Bad format of the `{name}` param", 400)
def err_bad_json():         return _ApiError(E_BAD_JSON, "Bad JSON in body", 400)
def err_body_required():    return _ApiError(E_BODY_REQUIRED, "Request body is required", 400)
def err_phrase_not_found(pid): return _ApiError(E_PHRASE_NOT_FOUND, f"Phrase `{pid}` not found", 400)
def err_auth():             return _ApiError(E_AUTH_FAILED, "Authentication failed", 400)
def err_admin_session():    return _ApiError(E_ADMIN_SESSION, "You must have an admin session to do this", 400)


def qid() -> str:
    from .ids import qid as _qid
    return _qid()


def _pack(body: dict) -> tuple[bytes, str]:
    """Выбор формата кузова по пути: тело для прошивки — msgpack, остальным — JSON.

    use_bin_type=False — это «старый» msgpack: строки идут как raw-type (0xa0+),
    без различия str/bin. Прошивка BES2300, судя по rt_logs/send и ошибкам
    парсинга, работает именно с этим вариантом.
    """
    return msgpack.packb(body, use_bin_type=False), "application/x-msgpack"


_MP_PATHS = ("/rt_logs/", "/data/")


def _wants_msgpack(request) -> bool:
    # Прошивка не шлёт Accept, но стучит исключительно в известные пути.
    p = getattr(request, "path", "")
    return any(p == x or p.startswith(x) for x in _MP_PATHS)


def ok(result: dict, status: int = 200, request=None) -> web.Response:
    """Успешный ответ.

    Capsula-протокол: {"result": "ok", <поля>} на верхнем уровне, msgpack.
    Для admin-API оставляем старую JSON-обёртку, т.к. он для curl'ов.
    """
    if request is not None and _wants_msgpack(request):
        body = {"result": "ok", **(result or {})}
        data, ctype = _pack(body)
        return web.Response(body=data, status=status, content_type=ctype)
    # как у VK: {"qid":"<32 hex>","result":...}; qid совпадает с X-Request-Id
    q = request.get("qid") if request is not None else None
    if q:
        return web.json_response({"qid": q, "result": result}, status=status)
    return web.json_response({"result": result}, status=status)


def _reason_phrase(message: str) -> str:
    """HTTP reason-строка не может содержать \\r\\n (aiohttp кидает ValueError).
    Берём первую строку и обрезаем — тело ответа несёт полное сообщение."""
    return message.splitlines()[0][:200] if message else "error"


def api_error(qid_: str, code: int, message: str, status: int = 400,
              request=None) -> web.Response:
    """Ошибка в формате бэка + кастомный reason-phrase в статус-строке."""
    err = f"{code}:{message}"
    if code in _AUTH_LAYER_CODES:        # auth-слой VK: code,error,qid,reason
        body = {"code": code, "error": err, "qid": qid_, "reason": message}
    else:                                # app-слой VK: qid,error,code,reason
        body = {"qid": qid_, "error": err, "code": code, "reason": message}
    # статус-строка как у VK: auth-слой — «Bad Request», app-слой — текст причины
    reason = "Bad Request" if code in _AUTH_LAYER_CODES else _reason_phrase(message)
    if request is not None and _wants_msgpack(request):
        data, ctype = _pack(body)
        return web.Response(body=data, status=status, reason=reason,
                            content_type=ctype)
    return web.json_response(body, status=status, reason=reason)


def not_found() -> web.Response:
    return web.Response(status=404, reason="Not Found", text="404: Not Found",
                        content_type="text/plain", charset="utf-8")


def require_device_id(request) -> str:
    """device_id обязателен на большинстве эндпоинтов (иначе 400/4002, как у бэка)."""
    dev = request.query.get("device_id", "")
    if not dev:
        raise _ApiError(E_BAD_PARAM, "Bad param: device_id is required", 400)
    return dev


class _ApiError(Exception):
    def __init__(self, code: int, message: str, status: int = 400):
        self.code, self.message, self.status = code, message, status


_DUMP_HEADERS = {
    "host", "user-agent", "content-type", "content-length", "authorization",
    "upgrade", "connection", "sec-websocket-version", "sec-websocket-key",
    "sec-websocket-protocol", "sec-websocket-extensions",
    "x-vc-device-secret", "x-voice-client-time", "x-super-token",
    "x-csrf-protection",
}


_BODY_MAX = int(os.environ.get("CAPSULA_LOG_BODY_MAX", "65536") or 65536)
_SKIP_BODY_PATHS = ("/phrase/add", "/stream", "/admin/live")


def _body_repr(raw, ctype: str):
    """Тело для журнала: json / text / b64, аудио — только размер."""
    if raw is None:
        return None
    if isinstance(raw, str):
        raw = raw.encode()
    if not isinstance(raw, (bytes, bytearray)) or not raw:
        return None
    r = {"size": len(raw)}
    ct = (ctype or "").lower()
    if "audio" in ct:
        return r
    chunk = bytes(raw[:_BODY_MAX])
    if len(raw) > _BODY_MAX:
        r["truncated"] = True
    if "msgpack" in ct:
        try:
            r["msgpack"] = msgpack.unpackb(bytes(raw), raw=False, strict_map_key=False)
            return r
        except Exception:  # noqa: BLE001
            pass
    try:
        txt = chunk.decode("utf-8")
    except UnicodeDecodeError:
        r["b64"] = base64.b64encode(chunk).decode()
        return r
    if not r.get("truncated"):
        try:
            r["json"] = json.loads(txt)
            return r
        except ValueError:
            pass
    r["text"] = txt
    return r


def _log_http(request, resp, req_body: bytes, auth: str, ms: int) -> None:
    """Одна структурированная запись на запрос (в stdout и в файл журнала)."""
    path = request.path
    skip = path.startswith(_SKIP_BODY_PATHS)
    resp_body = None
    if not skip and isinstance(resp, web.Response) and resp.body is not None:
        try:
            resp_body = _body_repr(resp.body if isinstance(resp.body, (bytes, bytearray))
                                   else resp.text, resp.content_type)
        except Exception:  # noqa: BLE001
            resp_body = None
    req_ct = request.headers.get("Content-Type", "")
    slog.info(
        "http",
        rid=request.headers.get("X-Capsula-Rid") or request["qid"],
        qid=request["qid"],
        method=request.method,
        path=path,
        query=dict(request.query),
        device_id=request.query.get("device_id") or None,
        status=resp.status,
        ms=ms,
        auth=auth,
        req={"headers": {k: v for k, v in request.headers.items()
                         if k.lower() not in ("x-capsula-rid",)},
             "body": ({"size": len(req_body)} if skip and req_body
                      else _body_repr(req_body, req_ct))},
        resp={"headers": dict(resp.headers), "body": resp_body},
    )


@web.middleware
async def backend_mw(request, handler):
    """Единый конверт: X-Request-Id, nginx-заголовки, ошибки, логирование."""
    request["qid"] = qid()
    dev = (request.query.get("device_id", "") or "-")[-12:]

    # распаковка входящего msgpack тела — чтоб лог видел структуру, а не байты.
    # (хэндлеры тоже могут читать request._dec_body вместо json.loads.)
    # дамп входящего запроса — чтоб видеть, что реально шлёт колонка.
    # Тело читаем сразу (повторный await request.read() у aiohttp отдаёт тот
    # же буфер — handler ничего не теряет). Для /phrase/add и крупных тел
    # печатаем только размер.
    body = b""
    try:
        if request.can_read_body:
            body = await request.read()
    except Exception:
        pass
    t0 = time.monotonic()
    try:
        resp = await handler(request)
    except _ApiError as e:
        resp = api_error(request["qid"], e.code, e.message, e.status, request=request)
    except web.HTTPNotFound:
        resp = not_found()
    except web.HTTPException as e:
        if e.status < 400:
            resp = e            # редиректы (302 и пр.) и прочие не-ошибки — как есть
        else:
            resp = api_error(request["qid"], E_INTERNAL, e.reason or "error", e.status,
                             request=request)
    except Exception as e:  # noqa: BLE001
        log.exception("handler error")
        resp = api_error(request["qid"], E_INTERNAL, f"internal: {e}", 500,
                         request=request)

    for k, v in NGINX_HEADERS.items():
        resp.headers.setdefault(k, v)
    resp.headers["X-Request-Id"] = request["qid"]

    auth = request.get("auth_state", "-")
    _log_http(request, resp, body, auth, int((time.monotonic() - t0) * 1000))
    return resp
