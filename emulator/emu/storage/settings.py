from __future__ import annotations

from datetime import datetime, timezone

from . import db
from .models import DeviceSetting


def _merge(default, stored):
    if isinstance(default, dict) and isinstance(stored, dict):
        out = dict(default)
        out.update(stored)
        return out
    return stored if stored is not None else default


class PgSettingStore:
    async def get(self, device_id: str, key: str, default=None):
        return (await self.get_rev(device_id, key, default))[0]

    async def get_rev(self, device_id: str, key: str, default=None) -> tuple:
        """(значение, revision); revision=1 для ещё не сохранённой коллекции."""
        async with db.sessionmaker()() as s:
            row = await s.get(DeviceSetting, (device_id, key))
            if row is None:
                return _merge(default, None), 1
            return _merge(default, row.value), row.revision or 1

    async def put(self, device_id: str, key: str, value: dict) -> int:
        now = datetime.now(timezone.utc)
        async with db.sessionmaker()() as s, s.begin():
            row = await s.get(DeviceSetting, (device_id, key))
            if row is None:
                # revision=1 — дефолт до первого сохранения, первое сохранение → 2
                s.add(DeviceSetting(device_id=device_id, key=key, value=value,
                                    revision=2, updated_at=now))
                return 2
            row.value = value
            row.revision = max(row.revision or 1, 1) + 1
            row.updated_at = now
            return row.revision


class MemorySettingStore:
    def __init__(self):
        self._d: dict[tuple[str, str], dict] = {}
        self._rev: dict[tuple[str, str], int] = {}

    async def get(self, device_id: str, key: str, default=None):
        return _merge(default, self._d.get((device_id, key)))

    async def get_rev(self, device_id: str, key: str, default=None) -> tuple:
        return _merge(default, self._d.get((device_id, key))), self._rev.get((device_id, key), 1)

    async def put(self, device_id: str, key: str, value: dict) -> int:
        k = (device_id, key)
        self._d[k] = value
        self._rev[k] = self._rev.get(k, 1) + 1
        return self._rev[k]
