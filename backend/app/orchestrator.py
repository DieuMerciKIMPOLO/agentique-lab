from __future__ import annotations

import asyncio
import inspect
import time
from collections.abc import Awaitable, Callable
from contextlib import nullcontext
from typing import Any

from .observability import Observability, bind_context, log_event
from .store import Store, new_id, now_iso, stamp

ProgressCallback = Callable[[int, str], Awaitable[None]]
Handler = Callable[[dict[str, Any], ProgressCallback], Awaitable[Any] | Any]


class Orchestrator:
    def __init__(
        self,
        store: Store,
        handlers: dict[str, Handler],
        worker_count: int = 2,
        observability: Observability | None = None,
    ) -> None:
        self.store = store
        self.handlers = handlers
        self.worker_count = worker_count
        self.observability = observability
        self.queue: asyncio.Queue[str] = asyncio.Queue()
        self.workers: list[asyncio.Task[None]] = []
        self.running: dict[str, asyncio.Task[Any]] = {}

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
        await self.queue.put(task["id"])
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

    async def _worker(self, _: int) -> None:
        while True:
            task_id = await self.queue.get()
            try:
                await self._run(task_id)
            finally:
                self.queue.task_done()

    async def _run(self, task_id: str) -> None:
        task = self.store.tasks[task_id]
        if task["status"] == "cancelled":
            return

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
