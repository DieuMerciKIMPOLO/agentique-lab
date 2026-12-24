"""File de tâches : port, adaptateur mémoire et adaptateur Redis.

Le port `TaskQueue` distribue les identifiants de tâches aux workers :

- `enqueue` : dépose un identifiant en fin de file ;
- `claim` : réserve atomiquement un identifiant pour un worker nommé
  (aucun double traitement : un identifiant réclamé n'est plus visible
  des autres workers) ;
- `ack` : confirme la fin du traitement d'un identifiant réclamé ;
- `requeue` : libère une réservation et remet l'identifiant en file ;
- `depth` : nombre d'identifiants en attente (métriques).

Sans `REDIS_URL` (ou si Redis est injoignable), l'adaptateur mémoire
historique est utilisé : la file est alors propre au processus. Avec
Redis, plusieurs processus backend peuvent se partager la même file
(workers horizontaux) : la réservation passe par `BLMOVE` vers une liste
de traitement par worker, et `ack` la retire de cette liste. Une tâche
dont le processus meurt pendant le traitement reste dans sa liste de
traitement — elle est visible dans Redis et rejouable manuellement ;
la reprise automatique des réservations expirées est hors périmètre.
"""

from __future__ import annotations

import asyncio
from typing import Any, Protocol, runtime_checkable

QUEUE_KEY = "agentique:tasks:queue"
PROCESSING_PREFIX = "agentique:tasks:processing:"


@runtime_checkable
class TaskQueue(Protocol):
    name: str

    async def enqueue(self, task_id: str) -> None: ...

    async def claim(self, worker: str, timeout: float = 1.0) -> str | None: ...

    async def ack(self, worker: str, task_id: str) -> None: ...

    async def requeue(self, worker: str, task_id: str) -> None: ...

    def depth(self) -> int: ...


class MemoryTaskQueue:
    """File asyncio mono-processus : comportement historique."""

    name = "memory"

    def __init__(self) -> None:
        self._queue: asyncio.Queue[str] = asyncio.Queue()

    async def enqueue(self, task_id: str) -> None:
        await self._queue.put(task_id)

    async def claim(self, worker: str, timeout: float = 1.0) -> str | None:
        try:
            return await asyncio.wait_for(self._queue.get(), timeout=timeout)
        except TimeoutError:
            return None

    async def ack(self, worker: str, task_id: str) -> None:
        try:
            self._queue.task_done()
        except ValueError:
            pass

    async def requeue(self, worker: str, task_id: str) -> None:
        await self.ack(worker, task_id)
        await self.enqueue(task_id)

    def depth(self) -> int:
        return self._queue.qsize()


class RedisTaskQueue:
    """File Redis partagée entre processus, réservation par `BLMOVE`."""

    name = "redis"

    def __init__(self, client: Any) -> None:
        self._client = client

    def _processing_key(self, worker: str) -> str:
        return f"{PROCESSING_PREFIX}{worker}"

    async def enqueue(self, task_id: str) -> None:
        self._client.rpush(QUEUE_KEY, task_id)

    async def claim(self, worker: str, timeout: float = 1.0) -> str | None:
        # BLMOVE est bloquant : il s'exécute dans un thread pour ne pas
        # geler la boucle asyncio du processus. Arguments positionnels :
        # (liste source, liste de traitement, délai, LEFT, LEFT).
        return await asyncio.to_thread(
            self._client.blmove,
            QUEUE_KEY,
            self._processing_key(worker),
            max(1, int(timeout)),
            "LEFT",
            "LEFT",
        )

    async def ack(self, worker: str, task_id: str) -> None:
        self._client.lrem(self._processing_key(worker), 1, task_id)

    async def requeue(self, worker: str, task_id: str) -> None:
        await self.ack(worker, task_id)
        await self.enqueue(task_id)

    def depth(self) -> int:
        return int(self._client.llen(QUEUE_KEY))


def build_task_queue(redis_url: str | None) -> TaskQueue:
    if redis_url:
        from .cache import build_redis_client

        client = build_redis_client(redis_url)
        if client is not None:
            return RedisTaskQueue(client)
    return MemoryTaskQueue()
