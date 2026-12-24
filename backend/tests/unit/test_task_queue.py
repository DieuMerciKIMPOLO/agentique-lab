from __future__ import annotations

import asyncio

from app.task_queue import MemoryTaskQueue, RedisTaskQueue


class FakeRedis:
    """Mini-client Redis en mémoire : listes + BLMOVE, pour tester
    l'adaptateur sans serveur Redis."""

    def __init__(self) -> None:
        self.lists: dict[str, list[str]] = {}

    def rpush(self, key: str, value: str) -> int:
        self.lists.setdefault(key, []).append(value)
        return len(self.lists[key])

    def llen(self, key: str) -> int:
        return len(self.lists.get(key, []))

    def lrem(self, key: str, count: int, value: str) -> int:
        items = self.lists.get(key, [])
        removed = 0
        while value in items and removed < count:
            items.remove(value)
            removed += 1
        return removed

    def blmove(self, src: str, dst: str, timeout: int = 0, src_pos: str = "LEFT", dest_pos: str = "LEFT") -> str | None:
        # Même signature positionnelle que redis-py : (source, destination,
        # délai, position source, position destination).
        items = self.lists.get(src, [])
        if not items:
            return None
        value = items.pop(0)
        self.lists.setdefault(dst, []).insert(0, value)
        return value


def test_memory_queue_claim_ack_depth() -> None:
    async def scenario() -> None:
        queue = MemoryTaskQueue()
        assert queue.name == "memory"
        assert queue.depth() == 0
        await queue.enqueue("task_1")
        await queue.enqueue("task_2")
        assert queue.depth() == 2
        assert await queue.claim("w0", timeout=0.1) == "task_1"
        await queue.ack("w0", "task_1")
        assert await queue.claim("w0", timeout=0.05) == "task_2"
        assert await queue.claim("w0", timeout=0.05) is None
        await queue.requeue("w0", "task_2")
        assert queue.depth() == 1

    asyncio.run(scenario())


def test_redis_queue_claim_is_exclusive_between_workers() -> None:
    async def scenario() -> None:
        queue = RedisTaskQueue(FakeRedis())
        assert queue.name == "redis"
        await queue.enqueue("task_1")
        await queue.enqueue("task_2")
        assert queue.depth() == 2
        first = await queue.claim("worker-a")
        second = await queue.claim("worker-b")
        # Réservation atomique : deux workers, deux tâches distinctes.
        assert {first, second} == {"task_1", "task_2"}
        assert await queue.claim("worker-c") is None
        assert queue.depth() == 0
        await queue.ack("worker-a", first or "")
        # La tâche du worker B reste réservée tant qu'elle n'est pas acquittée.
        assert await queue.claim("worker-c") is None
        await queue.requeue("worker-b", second or "")
        assert queue.depth() == 1
        assert await queue.claim("worker-c") == second

    asyncio.run(scenario())
