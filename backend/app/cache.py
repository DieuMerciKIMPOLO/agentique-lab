"""Cache et verrous éphémères : Redis si `REDIS_URL` est configurée et la
bibliothèque disponible, mémoire du processus sinon.

Le cache n'est jamais la source de vérité : toute donnée importante vit
dans la base (PostgreSQL/SQLite). Redis sert au cache de réponses, aux
verrous courts et à l'état éphémère multi-instances.
"""

from __future__ import annotations

import time
from typing import Any


class MemoryCache:
    name = "memory"

    def __init__(self) -> None:
        self._values: dict[str, tuple[float, Any]] = {}
        self._locks: dict[str, float] = {}

    def get(self, key: str) -> Any | None:
        item = self._values.get(key)
        if item is None:
            return None
        expires_at, value = item
        if expires_at < time.monotonic():
            self._values.pop(key, None)
            return None
        return value

    def set(self, key: str, value: Any, ttl_seconds: int = 60) -> None:
        self._values[key] = (time.monotonic() + ttl_seconds, value)

    def acquire_lock(self, key: str, ttl_seconds: int = 30) -> bool:
        now = time.monotonic()
        if self._locks.get(key, 0) > now:
            return False
        self._locks[key] = now + ttl_seconds
        return True

    def release_lock(self, key: str) -> None:
        self._locks.pop(key, None)


class RedisCache:
    name = "redis"

    def __init__(self, client: Any) -> None:
        self._client = client

    def get(self, key: str) -> Any | None:
        import json

        raw = self._client.get(key)
        return None if raw is None else json.loads(raw)

    def set(self, key: str, value: Any, ttl_seconds: int = 60) -> None:
        import json

        self._client.setex(key, ttl_seconds, json.dumps(value))

    def acquire_lock(self, key: str, ttl_seconds: int = 30) -> bool:
        return bool(self._client.set(f"lock:{key}", "1", nx=True, ex=ttl_seconds))

    def release_lock(self, key: str) -> None:
        self._client.delete(f"lock:{key}")


def build_cache(redis_url: str | None) -> MemoryCache | RedisCache:
    if redis_url:
        try:
            import redis

            client = redis.Redis.from_url(redis_url, socket_connect_timeout=2, decode_responses=True)
            client.ping()
            return RedisCache(client)
        except Exception:
            # Redis indisponible : repli mémoire documenté, jamais d'échec fatal.
            return MemoryCache()
    return MemoryCache()
