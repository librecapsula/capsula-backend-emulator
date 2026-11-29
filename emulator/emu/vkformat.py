"""Форматы ответов боевого vc.go.mail.ru (снято с живой Capsula Mini, fw 44.90).

Здесь только структура ответов и значения по умолчанию для новой колонки.
Данные конкретных устройств и аккаунтов лежат в БД:
  настройки коллекций  → device_settings (PUT /device/settings/v1/<device>/<name>)
  тогглы устройства    → device_settings, коллекция "toggles"
  профиль VK-аккаунта  → users.vk_profile (POST /admin/users/vk_profile)
"""
from __future__ import annotations

import copy

from . import ids as IDS
import hashlib
import json
import time

# ---- device/settings/v1/<device_id>/<collection> ----------------------------
# VK отвечает {"qid","result":[{"id":<device_id>,"revision":N, ...поля}]}
# Коллекции-списки (будильники, музыка будильника, ночник) — плоский массив.

LIST_COLLECTIONS = {"alarms", "alarm_music", "alarm_sound", "night_light"}

OBJECT_DEFAULTS: dict[str, dict] = {
    "general": {
        "home_id": None,
        "room_id": None,
        "groups": [],
        # id / revision / name / coordinates / timezone подставляются в build_setting
        "keyword_sound": False,
        "children_mode": False,
        "alarm_volume": 40,
        "master_volume": 15,
        "skillserver_type": "",
        "reminder_sync": True,
        "allow_music_from_app": True,
        "upnp_discovery": False,
        "bt_handsfree": False,
        "blackbox_depth": 30,
        "clock_brightness": -1,
        "clock_night_brightness": -1,
        "clock_enabled": True,
        "demomode_enabled_at": None,
        "is_blocked": False,
        "speaker_calls_available": True,
        "baby_monitor_calls_available": True,
    },
    "night_mode": {"enabled": False, "scheduled": False, "start_at": 79200, "stop_at": 36000},
    "safe_mode": {"enabled": False},
    "vk_calls": {"enabled": True, "available": True, "ring_volume": 40, "speech_volume": 40},
    "content_privacy": {
        "mail": False,
        "calendar": False,
        "vk_messages": False,
        "telegram": False,
        "vk_messages_notifications": False,
    },
    "spotify": {"enabled": True},
    "stereo": {
        "enabled": False,
        "name": "",
        "pair_id": None,
        "master_id": "",
        "auto_reconnect": True,
        "mic_muted": False,
        "mode": "master",
        "channel": "front_left",
        "volume": 100,
        "slave_id": "",
        "slave_volume": 100,
        "slave_channel": "front_right",
    },
    "telegram": {"telegram_auth": False, "telegram_username": "", "telegram_phone": ""},
}

# поля, которые VK держит в начале объекта general (порядок как у VK)
_GENERAL_HEAD = ("home_id", "room_id", "groups")
_SERVICE_KEYS = ("id", "revision")


def is_list_collection(name: str) -> bool:
    return name in LIST_COLLECTIONS


def default_for(name: str):
    """Значение коллекции по умолчанию: list для списков, dict для объектов."""
    if is_list_collection(name):
        return []
    return copy.deepcopy(OBJECT_DEFAULTS.get(name, {}))


def device_display_name(device_id: str, serial: str = "", meta: dict | None = None) -> str:
    """Имя как у VK: «VK Capsula Mini-EB20» (модель из device_id + 4 последних знака серийника)."""
    if meta and meta.get("name") and not str(meta["name"]).startswith(":"):
        return str(meta["name"])
    parts = device_id.split(":")
    model = parts[3] if len(parts) >= 4 else "capsula"
    base = "VK " + model.replace("_", " ").title()
    return f"{base}-{serial[-4:].upper()}" if serial else base


def coordinates_list(coords: str) -> list[float]:
    """VK отдаёт [lon, lat] числами; в конфиге эмулятора строка «lat,lon»."""
    try:
        lat, lon = (float(x) for x in coords.split(","))
        return [lon, lat]
    except Exception:  # noqa: BLE001
        return [37.618423, 55.751244]


def build_setting(name: str, device_id: str, revision: int, value: dict, *,
                  display_name: str = "", coordinates: str = "",
                  timezone: str = "") -> dict:
    """Один объект коллекции в порядке полей VK: id, revision, ...поля."""
    value = {k: v for k, v in (value or {}).items() if k not in _SERVICE_KEYS}
    if name == "general":
        head = {k: value.pop(k, None if k != "groups" else []) for k in _GENERAL_HEAD}
        out = {**head, "id": device_id, "revision": revision}
        out["name"] = value.pop("name", None) or display_name
        out["coordinates"] = value.pop("coordinates", None) or coordinates_list(coordinates)
        out["timezone"] = value.pop("timezone", None) or timezone or "Europe/Moscow"
        out.update(value)
        return out
    return {"id": device_id, "revision": revision, **value}


def parse_setting_body(raw: bytes, default):
    """Тело PUT/POST от колонки/приложения → значение коллекции.

    Принимает формат VK (`[{"id","revision",...}]` или объект) и старый
    (`{"settings":{...}}`). Служебные id/revision отбрасываются."""
    if not raw:
        return copy.deepcopy(default)
    try:
        body = json.loads(raw)
    except Exception:  # noqa: BLE001
        return copy.deepcopy(default)
    if isinstance(body, dict) and "settings" in body:
        body = body["settings"]
    if isinstance(default, list):
        return body if isinstance(body, list) else copy.deepcopy(default)
    if isinstance(body, list):
        body = body[0] if body and isinstance(body[0], dict) else {}
    if not isinstance(body, dict):
        return copy.deepcopy(default)
    return {k: v for k, v in body.items() if k not in _SERVICE_KEYS}


# ---- /device/toggles ---------------------------------------------------------
# Колонка: POST {"available_toggles":["grpc_flowmode","grpc_mainflow"]}
# VK:      {"config":{"grpc_flowmode":true,"grpc_mainflow":true},"splits":"","revision":1748863023}
# Эмулятор gRPC не обслуживает → по умолчанию тогглы false, колонка остаётся на HTTP.
# Значения для устройства переопределяются в БД (коллекция "toggles").

TOGGLES_REVISION = 1748863023


def asked_toggles(raw_body: bytes) -> list[str]:
    try:
        body = json.loads(raw_body) if raw_body else {}
    except Exception:  # noqa: BLE001
        return []
    t = body.get("available_toggles") if isinstance(body, dict) else None
    if isinstance(t, list):
        return [str(x) for x in t]
    if isinstance(t, dict):
        return list(t)
    return []


def toggles_response(asked: list[str], overrides: dict | None = None) -> dict:
    over = overrides or {}
    return {"config": {k: bool(over.get(k, False)) for k in asked},
            "splits": "", "revision": TOGGLES_REVISION}


# ---- /account/vk/info --------------------------------------------------------
# VK отдаёт профиль привязанного VK-аккаунта и VK access_token.

VK_PROFILE_FIELDS = ("access_token", "expires_in", "user_id", "email", "created",
                     "first_name", "last_name", "sex", "bdate", "mobile_phone")


def vk_account_info(account_id: str, user: dict | None) -> dict:
    """Профиль в формате VK. user — из users store: {"profile","display_name","created"}.
    Поля, не заданные в БД, заполняются стабильными значениями от account_id."""
    seed = account_id or "local"
    user = user or {}
    prof = user.get("profile") or {}
    out = {
        "access_token": IDS.vk_access_token(seed),
        "expires_in": 0,
        "user_id": IDS.vk_user_id(seed),
        "email": None,
        "created": user.get("created") or time.time(),
        "first_name": user.get("display_name") or "Капсула",
        "last_name": "",
        "sex": 0,
        "bdate": "",
        "mobile_phone": "",
    }
    out.update({k: v for k, v in prof.items() if k in VK_PROFILE_FIELDS})
    return out


# ---- /global_settings --------------------------------------------------------

def global_settings() -> dict:
    return {"vk_domain": "vk.com"}
