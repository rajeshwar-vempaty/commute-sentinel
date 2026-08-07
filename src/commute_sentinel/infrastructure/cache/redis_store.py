from __future__ import annotations

import json
from typing import Any

from commute_sentinel.observability.logging import get_logger

logger = get_logger(__name__)


class InMemoryDedupeStore:
    def __init__(self) -> None:
        self._keys: dict[str, float] = {}

    async def seen_recently(self, key: str, *, ttl_seconds: int) -> bool:
        import time

        now = time.time()
        expires = self._keys.get(key)
        if expires is None:
            return False
        if expires < now:
            del self._keys[key]
            return False
        return True

    async def mark(self, key: str, *, ttl_seconds: int) -> None:
        import time

        self._keys[key] = time.time() + ttl_seconds

    async def get_json(self, key: str) -> dict[str, Any] | None:
        return None

    async def set_json(self, key: str, value: dict[str, Any], *, ttl_seconds: int) -> None:
        return None


class RedisDedupeStore:
    def __init__(self, redis_url: str) -> None:
        self._redis_url = redis_url
        self._client: Any | None = None
        self._fallback = InMemoryDedupeStore()

    async def _get_client(self) -> Any | None:
        if self._client is not None:
            return self._client
        try:
            from redis.asyncio import Redis

            client = Redis.from_url(
                self._redis_url,
                decode_responses=True,
                socket_connect_timeout=0.2,
                socket_timeout=0.2,
            )
            await client.ping()
            self._client = client
            return self._client
        except Exception as exc:  # noqa: BLE001
            logger.warning("redis_unavailable_using_memory", error=str(exc))
            self._client = None
            return None

    async def seen_recently(self, key: str, *, ttl_seconds: int) -> bool:
        client = await self._get_client()
        if client is None:
            return await self._fallback.seen_recently(key, ttl_seconds=ttl_seconds)
        value = await client.get(key)
        return value is not None

    async def mark(self, key: str, *, ttl_seconds: int) -> None:
        client = await self._get_client()
        if client is None:
            await self._fallback.mark(key, ttl_seconds=ttl_seconds)
            return
        await client.set(key, "1", ex=ttl_seconds)

    async def get_json(self, key: str) -> dict[str, Any] | None:
        client = await self._get_client()
        if client is None:
            return await self._fallback.get_json(key)
        raw = await client.get(key)
        if raw is None:
            return None
        return json.loads(raw)

    async def set_json(self, key: str, value: dict[str, Any], *, ttl_seconds: int) -> None:
        client = await self._get_client()
        if client is None:
            await self._fallback.set_json(key, value, ttl_seconds=ttl_seconds)
            return
        await client.set(key, json.dumps(value), ex=ttl_seconds)

    async def acquire_lock(self, key: str, *, ttl_seconds: int) -> bool:
        client = await self._get_client()
        if client is None:
            # single-process fallback: always acquire
            return True
        return bool(await client.set(key, "1", nx=True, ex=ttl_seconds))
