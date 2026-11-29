#!/usr/bin/env python3
"""Просмотр журналов capsula-backend (logs/mirror/*.jsonl[.gz], logs/emulator/*.jsonl*).

Разворачивает бинарные тела и WS-кадры: base64 → msgpack (включая вложенный
msgpack в поле `data`, как в control-кадрах), печатает компактно или целиком.

Примеры:
  scripts/logview.py                                  # сегодняшний журнал mirror
  scripts/logview.py -f                               # следить в реальном времени
  scripts/logview.py --ws                             # только WebSocket (open/кадры/close)
  scripts/logview.py --path /account/attach_xtoken -v # эндпоинт, полные тела
  scripts/logview.py --device capsula_mini --since 2026-11-22T16:00
  scripts/logview.py --rid <rid> logs/mirror/*.jsonl* logs/emulator/emulator.jsonl*
  scripts/logview.py --flow                           # хронология: http + ws, без тел
Зависимости: scripts/requirements.txt (запуск: .venv/bin/python scripts/logview.py).
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import glob
import gzip
import json
import os
import sys
import time

try:
    import msgpack
except ImportError:
    sys.exit("нет модуля msgpack: python3 -m venv .venv && .venv/bin/pip install -r scripts/requirements.txt,\n"
             "запуск: .venv/bin/python scripts/logview.py ...")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _open(path):
    return gzip.open(path, "rt", encoding="utf-8") if path.endswith(".gz") else open(path, encoding="utf-8")


def _unpack(b: bytes):
    try:
        obj = msgpack.unpackb(b, raw=False, strict_map_key=False)
    except Exception:  # noqa: BLE001
        try:
            obj = msgpack.unpackb(b, raw=True, strict_map_key=False)
        except Exception:  # noqa: BLE001
            return None
    return _expand(obj)


def _expand(o):
    """Рекурсивно: bytes → вложенный msgpack / utf-8 / hex."""
    if isinstance(o, dict):
        return {(_expand(k) if isinstance(k, bytes) else k): _expand(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_expand(x) for x in o]
    if isinstance(o, (bytes, bytearray)):
        inner = _unpack(bytes(o)) if len(o) > 1 else None
        if inner is not None and not isinstance(inner, (int, float)):
            return {"msgpack": inner}
        try:
            return bytes(o).decode("utf-8")
        except UnicodeDecodeError:
            return {"hex": bytes(o).hex()}
    return o


def decode_body(body):
    if not isinstance(body, dict):
        return body
    if "b64" in body:
        raw = base64.b64decode(body["b64"])
        mp = _unpack(raw)
        out = {k: v for k, v in body.items() if k != "b64"}
        if mp is not None:
            out["msgpack"] = mp
        else:
            out["hex"] = raw[:512].hex()
        return out
    return body


def norm(rec: dict) -> dict:
    """Приводит записи mirror/эмулятора к общему виду."""
    t = rec.get("type")
    if not t:
        t = "http" if "method" in rec else rec.get("event", "log")
        if rec.get("event") == "http":
            t = "http"
    rec["_type"] = t
    for side in ("req", "resp"):
        if isinstance(rec.get(side), dict) and "body" in rec[side]:
            rec[side]["body"] = decode_body(rec[side]["body"])
    if "body" in rec:
        rec["body"] = decode_body(rec["body"])
    rec["_src"] = "emu" if "event" in rec else "mirror"
    rec["_ts"] = rec.get("ts") or rec.get("timestamp") or ""
    return rec


def brief_body(b, n=160):
    if not b:
        return ""
    for k in ("json", "msgpack", "text", "hex"):
        if k in b:
            s = b[k] if isinstance(b[k], str) else json.dumps(b[k], ensure_ascii=False)
            return (s[:n] + "…") if len(s) > n else s
    return f"<{b.get('size')}B>"


def line(rec: dict, verbose: bool) -> str:
    t, ts, src = rec["_type"], rec["_ts"][:23], rec["_src"]
    dev = (rec.get("device_id") or "")[-12:]
    if verbose:
        clean = {k: v for k, v in rec.items() if not k.startswith("_")}
        return json.dumps(clean, ensure_ascii=False, indent=2, default=str)
    if t == "http":
        path = rec.get("path") or rec.get("uri", "")
        req_b = brief_body((rec.get("req") or {}).get("body"))
        resp_b = brief_body((rec.get("resp") or {}).get("body"))
        return (f"{ts} {src:6} HTTP {rec.get('method',''):4} {path} → {rec.get('status')} "
                f"{rec.get('ms','')}ms dev={dev}\n"
                + (f"      req:  {req_b}\n" if req_b else "")
                + (f"      resp: {resp_b}" if resp_b else "")).rstrip()
    if t == "ws":
        arrow = "колонка→сервер" if rec.get("dir") == "up" else "сервер→колонка"
        extra = brief_body(rec.get("body")) or (f"code={rec.get('code')}" if rec.get("op") == "close" else "")
        return f"{ts} {src:6} WS   {arrow} {rec.get('op')} {rec.get('size')}B {extra}"
    if t in ("ws_open", "ws_close", "ws_reject", "ws_error"):
        keep = {k: rec.get(k) for k in ("uri", "status", "closed_by", "up_end", "down_end",
                                        "duration_s", "up", "down", "error") if rec.get(k) is not None}
        return f"{ts} {src:6} {t.upper()} dev={dev} {json.dumps(keep, ensure_ascii=False)}"
    return f"{ts} {src:6} {rec.get('level','')} {rec.get('event') or t}"


def iter_files(paths, follow):
    if not follow:
        for p in paths:
            with _open(p) as f:
                for ln in f:
                    yield ln
        return
    p = paths[-1]
    with open(p, encoding="utf-8") as f:
        f.seek(0, 2)
        while True:
            ln = f.readline()
            if not ln:
                time.sleep(0.3)
                continue
            yield ln


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="*")
    ap.add_argument("-f", "--follow", action="store_true")
    ap.add_argument("-v", "--verbose", action="store_true", help="запись целиком")
    ap.add_argument("--path", help="подстрока пути")
    ap.add_argument("--device", help="подстрока device_id")
    ap.add_argument("--rid")
    ap.add_argument("--ws", action="store_true", help="только WebSocket")
    ap.add_argument("--flow", action="store_true", help="http + ws, без служебных событий эмулятора")
    ap.add_argument("--since", help="ISO-время, напр. 2026-11-22T16:00")
    a = ap.parse_args()

    files = a.files or [os.path.join(ROOT, "logs", "mirror", dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d") + ".jsonl")]
    files = [g for p in files for g in (sorted(glob.glob(p)) or [p])]
    for ln in iter_files(files, a.follow):
        try:
            rec = norm(json.loads(ln))
        except ValueError:
            continue
        t = rec["_type"]
        if a.ws and not t.startswith("ws"):
            continue
        if a.flow and t not in ("http", "ws", "ws_open", "ws_close", "ws_reject", "ws_error"):
            continue
        if a.path and a.path not in (rec.get("path") or rec.get("uri") or ""):
            continue
        if a.device and a.device not in (rec.get("device_id") or ""):
            continue
        if a.rid and rec.get("rid") != a.rid:
            continue
        if a.since and rec["_ts"] < a.since:
            continue
        print(line(rec, a.verbose), flush=True)


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, BrokenPipeError):
        sys.exit(0)
