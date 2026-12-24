import asyncio

import pytest

from app.orchestrator import Orchestrator
from app.store import Store


async def wait_for_status(store: Store, task_id: str, status: str) -> dict:
    for _ in range(200):
        task = store.tasks[task_id]
        if task["status"] == status:
            return task
        await asyncio.sleep(0.01)
    raise AssertionError(f"Statut {status} non atteint: {store.tasks[task_id]}")


def test_orchestrator_retries_then_completes() -> None:
    async def scenario() -> dict:
        store = Store()
        calls = {"count": 0}

        async def flaky(payload, progress):
            calls["count"] += 1
            if calls["count"] == 1:
                raise RuntimeError("erreur transitoire")
            await progress(100, "ok")
            return {"ok": True}

        orchestrator = Orchestrator(store, {"flaky": flaky}, worker_count=1)
        await orchestrator.start()
        try:
            task = await orchestrator.create_task("flaky", {}, max_retries=1, timeout_seconds=2)
            return await wait_for_status(store, task["id"], "completed")
        finally:
            await orchestrator.stop()

    task = asyncio.run(scenario())
    assert task["attempts"] == 2
    assert task["result"] == {"ok": True}
    assert task["progress"] == 100


def test_orchestrator_cancels_running_task() -> None:
    async def scenario() -> dict:
        store = Store()

        async def slow(payload, progress):
            await asyncio.sleep(10)
            return {"ok": True}

        orchestrator = Orchestrator(store, {"slow": slow}, worker_count=1)
        await orchestrator.start()
        try:
            task = await orchestrator.create_task("slow", {}, max_retries=0, timeout_seconds=20)
            await wait_for_status(store, task["id"], "running")
            await orchestrator.cancel_task(task["id"])
            return await wait_for_status(store, task["id"], "cancelled")
        finally:
            await orchestrator.stop()

    assert asyncio.run(scenario())["status"] == "cancelled"


def test_orchestrator_timeout_marks_task_failed() -> None:
    async def scenario() -> dict:
        store = Store()

        async def slow(payload, progress):
            await asyncio.sleep(1)
            return {"ok": True}

        orchestrator = Orchestrator(store, {"slow": slow}, worker_count=1)
        await orchestrator.start()
        try:
            task = await orchestrator.create_task("slow", {}, max_retries=0, timeout_seconds=0.01)
            return await wait_for_status(store, task["id"], "failed")
        finally:
            await orchestrator.stop()

    task = asyncio.run(scenario())
    assert "TimeoutError" in task["error"]


def test_orchestrator_rejects_unknown_task_type() -> None:
    orchestrator = Orchestrator(Store(), {}, worker_count=1)
    with pytest.raises(ValueError, match="Type de tâche inconnu"):
        asyncio.run(orchestrator.create_task("missing", {}))
