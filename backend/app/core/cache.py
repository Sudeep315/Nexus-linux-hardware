"""Thread-safe short-lived TTL cache for hardware inspection outputs."""

from __future__ import annotations

import time
from threading import Lock
from typing import Any


class HardwareCache:
    """Short-lived in-memory cache keyed by inspection category."""

    def __init__(self, default_ttl_sec: int = 30) -> None:
        self._default_ttl = default_ttl_sec
        self._store: dict[str, tuple[float, Any]] = {}
        self._lock = Lock()

    def get(self, key: str) -> Any | None:
        now = time.monotonic()
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            expires_at, value = entry
            if now >= expires_at:
                del self._store[key]
                return None
            return value

    def set(self, key: str, value: Any, ttl_sec: int | None = None) -> None:
        ttl = self._default_ttl if ttl_sec is None else ttl_sec
        if ttl <= 0:
            return
        expires_at = time.monotonic() + ttl
        with self._lock:
            self._store[key] = (expires_at, value)

    def invalidate(self, key: str | None = None) -> None:
        with self._lock:
            if key is None:
                self._store.clear()
            else:
                self._store.pop(key, None)

    def snapshot_keys(self) -> list[dict[str, Any]]:
        now = time.monotonic()
        out: list[dict[str, Any]] = []
        with self._lock:
            for k, (exp, _) in list(self._store.items()):
                remaining = max(0.0, exp - now)
                if remaining <= 0:
                    del self._store[k]
                else:
                    out.append({"key": k, "ttl_remaining_sec": round(remaining, 2)})
        return out


_hardware_cache = HardwareCache()


def get_hardware_cache() -> HardwareCache:
    return _hardware_cache
