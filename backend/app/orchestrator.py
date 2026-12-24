from __future__ import annotations

import asyncio
import inspect
import time
from collections.abc import Awaitable, Callable
from contextlib import nullcontext
from typing import Any

from .observability import Observability, bind_context, log_event
from .store import Store, current_tenant, new_id, now_iso, stamp
from .task_queue import MemoryTaskQueue, TaskQueue

ProgressCallback = Callable[[int, str], Awaitable[None]]
Handler = Callable[[dict[str, Any], ProgressCallback], Awaitable[Any] | Any]


class QuotaExceeded(Exception):
    """Limite de tâches atteinte pour une organisation (backpressure).

    Levée à la soumission quand la file d'attente de l'organisation est
    pleine ; l'API la traduit en HTTP 429 explicite plutôt qu'en file
    sans borne.
    """

    def __init__(self, organization_id: str, limit: int, current: int) -> None:
        super().__init__(f"Quota de tâches en attente atteint pour l'organisation {organization_id}: {current}/{limit}")
        self.organization_id = organization_id
        self.limit = limit
        self.current = current


class Orchestrator:
    def __init__(
        self,
        store: Store,
        handlers: dict[str, Handler],
        worker_count: int = 2,
        observability: Observability | None = None,
        queue: TaskQueue | None = None,
        quota_max_queued_per_org: int = 0,
        quota_max_concurrent_per_org: int = 0,
    ) -> None:
        self.store = store
        self.handlers = handlers
        self.worker_count = worker_count
        self.observability = observability
        self.queue: TaskQueue = queue or MemoryTaskQueue()
        self.quota_max_queued_per_org = quota_max_queued_per_org
        self.quota_max_concurrent_per_org = quota_max_concurrent_per_org
        self.worker_id = new_id("worker")
        self.workers: list[asyncio.Task[None]] = []
        self.running: dict[str, asyncio.Task[Any]] = {}
        self._org_running: dict[str, int] = {}

    async def start(self) -> None:
        if not self.workers:
            self.workers = [asyncio.create_task(self._worker(index)) for index in range(self.worker_count)]

    async def stop(self) -> None:
        for task in list(self.running.values()):
            task.cancel()
        for worker in self.workers:
            worker.cancel()
        pending = [*self.running.values(), *self.workers]
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
        self.workers.clear()

    def _org_counts(self, organization_id: str) -> tuple[int, int]:
        queued = running = 0
        for task in self.store.tasks.values():
            if (task.get("organization_id") or "local") != organization_id:
                continue
            if task["status"] == "queued":
                queued += 1
            elif task["status"] == "running":
                running += 1
        return queued, running

    def quota_snapshot(self) -> dict[str, Any]:
        """Limites configurées et compteurs par organisation (observabilité)."""
        organizations: dict[str, dict[str, int]] = {}
        for task in self.store.tasks.values():
            counts = organizations.setdefault(task.get("organization_id") or "local", {"queued": 0, "running": 0})
            if task["status"] in counts:
                counts[task["status"]] += 1
        return {
            "max_queued_per_org": self.quota_max_queued_per_org,
            "max_concurrent_per_org": self.quota_max_concurrent_per_org,
            "queue_backend": self.queue.name,
            "queue_depth": self.queue.depth(),
            "organizations": organizations,
        }

    async def create_task(
        self,
        task_type: str,
        payload: dict[str, Any],
        *,
        session_id: str | None = None,
        max_retries: int = 1,
        timeout_seconds: float = 30.0,
    ) -> dict[str, Any]:
        if task_type not in self.handlers:
            raise ValueError(f"Type de tâche inconnu: {task_type}")
        task: dict[str, Any] = stamp(
            {
                "id": new_id("task"),
                "type": task_type,
                "session_id": session_id,
                "correlation_id": new_id("corr"),
                "status": "queued",
                "progress": 0,
                "message": "En file d'attente",
                "payload": payload,
                "result": None,
                "error": None,
                "attempts": 0,
                "max_retries": max_retries,
                "timeout_seconds": timeout_seconds,
                "created_at": now_iso(),
                "updated_at": now_iso(),
            }
        )
        if self.quota_max_queued_per_org > 0:
            organization_id = task.get("organization_id") or "local"
            queued, _ = self._org_counts(organization_id)
            if queued >= self.quota_max_queued_per_org:
                if self.observability:
                    self.observability.metrics.inc("agentique_task_quota_rejections_total", {"limit": "queued"})
                raise QuotaExceeded(organization_id, self.quota_max_queued_per_org, queued)
        self.store.tasks[task["id"]] = task
        self.store.sync_task(task)
        if self.observability:
            self.observability.metrics.inc("agentique_tasks_total", {"type": task_type, "status": "queued"})
        self.store.audit_log("task.created", {"task_id": task["id"], "type": task_type})
        await self.store.publish(
            "task.queued",
            session_id=session_id,
            correlation_id=task["correlation_id"],
            payload={"task": self.public_task(task)},
        )
        await self.queue.enqueue(task["id"])
        return task

    @staticmethod
    def public_task(task: dict[str, Any]) -> dict[str, Any]:
        return {key: value for key, value in task.items() if key != "payload"}

    def _record_final(self, task: dict[str, Any], status: str, started: float | None) -> None:
        if not self.observability:
            return
        self.observability.metrics.inc("agentique_tasks_total", {"type": task["type"], "status": status})
        if started is not None:
            self.observability.metrics.observe(
                "agentique_task_duration_seconds",
                time.perf_counter() - started,
                {"type": task["type"], "status": status},
            )
        log_event("task.finished", task_id=task["id"], task_type=task["type"], status=status, attempts=task["attempts"])

    async def cancel_task(self, task_id: str) -> dict[str, Any] | None:
        task = self.store.tasks.get(task_id)
        if task is None:
            return None
        if task["status"] in {"completed", "failed", "cancelled"}:
            return task
        running = self.running.get(task_id)
        if running:
            running.cancel()
        else:
            task.update(status="cancelled", message="Annulée avant exécution", updated_at=now_iso())
            self._record_final(task, "cancelled", None)
            await self._publish(task, "task.cancelled")
        self.store.audit_log("task.cancel_requested", {"task_id": task_id})
        self.store.sync_task(task)
        return task

    async def _publish(self, task: dict[str, Any], event_type: str) -> None:
        self.store.sync_task(task)
        await self.store.publish(
            event_type,
            session_id=task.get("session_id"),
            correlation_id=task["correlation_id"],
            payload={"task": self.public_task(task)},
        )

    def _load_task(self, task_id: str) -> dict[str, Any] | None:
        """Tâche locale, ou rechargée depuis la base (workers multi-processus)."""
        task = self.store.tasks.get(task_id)
        if task is None and self.store.repository is not None:
            task = self.store.repository.get_task(task_id)
            if task is not None:
                self.store.tasks[task_id] = task
        return task

    def _acquire_org_slot(self, organization_id: str) -> bool:
        # Aucun await entre le test et l'incrément : atomique dans la boucle.
        if self.quota_max_concurrent_per_org <= 0:
            return True
        if self._org_running.get(organization_id, 0) >= self.quota_max_concurrent_per_org:
            return False
        self._org_running[organization_id] = self._org_running.get(organization_id, 0) + 1
        return True

    def _release_org_slot(self, organization_id: str) -> None:
        remaining = self._org_running.get(organization_id, 0) - 1
        if remaining > 0:
            self._org_running[organization_id] = remaining
        else:
            self._org_running.pop(organization_id, None)

    async def _worker(self, index: int) -> None:
        name = f"{self.worker_id}-{index}"
        while True:
            task_id = await self.queue.claim(name)
            if task_id is None:
                continue
            released = False
            try:
                task = self._load_task(task_id)
                if task is None:
                    continue
                organization_id = task.get("organization_id") or "local"
                if task["status"] not in {"queued", "running"}:
                    continue
                if not self._acquire_org_slot(organization_id):
                    # Quota de concurrence de l'organisation atteint :
                    # la tâche repart en fin de file (backpressure douce).
                    await self.queue.requeue(name, task_id)
                    released = True
                    if self.observability:
                        self.observability.metrics.inc("agentique_task_quota_rejections_total", {"limit": "concurrent"})
                    await asyncio.sleep(0.1)
                    continue
                try:
                    await self._run(task_id)
                finally:
                    self._release_org_slot(organization_id)
            finally:
                if not released:
                    await self.queue.ack(name, task_id)

    async def _run(self, task_id: str) -> None:
        task = self.store.tasks[task_id]
        if task["status"] == "cancelled":
            return
        # Propagation du tenant : les événements et l'audit émis par le
        # worker portent l'organisation de la tâche, pas le tenant local
        # du processus qui l'exécute.
        tenant_token = current_tenant.set(
            {"organization_id": task.get("organization_id") or "local", "user_id": task.get("user_id")}
        )
        try:
            await self._run_as_tenant(task_id, task)
        finally:
            current_tenant.reset(tenant_token)

    async def _run_as_tenant(self, task_id: str, task: dict[str, Any]) -> None:
        async def progress(value: int, message: str) -> None:
            task.update(progress=max(0, min(100, value)), message=message, updated_at=now_iso())
            await self._publish(task, "task.progress")

        started = time.perf_counter()
        while True:
            task["attempts"] += 1
            task.update(status="running", message="Exécution en cours", updated_at=now_iso())
            await self._publish(task, "task.started")
            try:
                with bind_context(
                    task_id=task_id, session_id=task.get("session_id"), correlation_id=task["correlation_id"]
                ):
                    span = (
                        self.observability.tracer.span("task.execute", **{"task.type": task["type"]})
                        if self.observability
                        else nullcontext()
                    )
                    with span:
                        result_or_coro = self.handlers[task["type"]](task["payload"], progress)
                        if inspect.isawaitable(result_or_coro):
                            current = asyncio.ensure_future(result_or_coro)
                            self.running[task_id] = current
                            result = await asyncio.wait_for(current, timeout=task["timeout_seconds"])
                        else:
                            result = result_or_coro
            except asyncio.CancelledError:
                task.update(status="cancelled", message="Annulée pendant l'exécution", updated_at=now_iso())
                self._record_final(task, "cancelled", started)
                await self._publish(task, "task.cancelled")
                return
            except Exception as exc:  # noqa: BLE001 - frontière worker volontaire
                if task["attempts"] <= task["max_retries"]:
                    task.update(
                        status="queued",
                        message=f"Nouvelle tentative après erreur: {type(exc).__name__}",
                        updated_at=now_iso(),
                    )
                    if self.observability:
                        self.observability.metrics.inc("agentique_task_retries_total", {"type": task["type"]})
                        self.observability.record_error("task", type(exc).__name__, "retrying")
                    await self._publish(task, "task.retrying")
                    await asyncio.sleep(0.05)
                    continue
                task.update(
                    status="failed",
                    error=f"{type(exc).__name__}: {exc}",
                    message="Échec définitif",
                    updated_at=now_iso(),
                )
                self.store.audit_log("task.failed", {"task_id": task_id, "error": task["error"]})
                if self.observability:
                    self.observability.record_error("task", type(exc).__name__, "failed")
                self._record_final(task, "failed", started)
                await self._publish(task, "task.failed")
                return
            finally:
                self.running.pop(task_id, None)

            task.update(
                status="completed",
                progress=100,
                message="Terminée",
                result=result,
                error=None,
                updated_at=now_iso(),
            )
            self.store.audit_log("task.completed", {"task_id": task_id, "type": task["type"]})
            self._record_final(task, "completed", started)
            await self._publish(task, "task.completed")
            return
