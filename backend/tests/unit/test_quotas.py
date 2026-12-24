from __future__ import annotations

import asyncio

import pytest

from app.orchestrator import Orchestrator, QuotaExceeded
from app.store import Store, current_tenant


def test_quota_queued_rejects_beyond_limit_per_org() -> None:
    async def scenario() -> None:
        store = Store()

        async def noop(payload, progress):
            return {"ok": True}

        orchestrator = Orchestrator(store, {"noop": noop}, worker_count=1, quota_max_queued_per_org=2)
        token = current_tenant.set({"organization_id": "org-a", "user_id": "u1"})
        try:
            await orchestrator.create_task("noop", {})
            await orchestrator.create_task("noop", {})
            with pytest.raises(QuotaExceeded) as caught:
                await orchestrator.create_task("noop", {})
            assert caught.value.limit == 2
            # Une autre organisation a son propre compteur.
            current_tenant.set({"organization_id": "org-b", "user_id": "u2"})
            task = await orchestrator.create_task("noop", {})
            assert task["organization_id"] == "org-b"
            snapshot = orchestrator.quota_snapshot()
            assert snapshot["organizations"]["org-a"]["queued"] == 2
            assert snapshot["queue_backend"] == "memory"
        finally:
            current_tenant.reset(token)

    asyncio.run(scenario())


def test_quota_zero_means_unlimited() -> None:
    async def scenario() -> None:
        store = Store()

        async def noop(payload, progress):
            return {"ok": True}

        orchestrator = Orchestrator(store, {"noop": noop}, worker_count=1, quota_max_queued_per_org=0)
        for _ in range(5):
            await orchestrator.create_task("noop", {})
        assert len(store.tasks) == 5

    asyncio.run(scenario())


def test_concurrent_quota_serializes_same_org_only() -> None:
    async def scenario() -> None:
        store = Store()
        state = {"active": 0, "peak": 0}

        async def tracked(payload, progress):
            state["active"] += 1
            state["peak"] = max(state["peak"], state["active"])
            await asyncio.sleep(0.05)
            state["active"] -= 1
            return {"ok": True}

        orchestrator = Orchestrator(store, {"tracked": tracked}, worker_count=3, quota_max_concurrent_per_org=1)
        await orchestrator.start()
        try:
            token = current_tenant.set({"organization_id": "org-a", "user_id": "u1"})
            try:
                ids = [(await orchestrator.create_task("tracked", {}))["id"] for _ in range(3)]
            finally:
                current_tenant.reset(token)
            for _ in range(300):
                if all(store.tasks[task_id]["status"] == "completed" for task_id in ids):
                    break
                await asyncio.sleep(0.01)
            assert all(store.tasks[task_id]["status"] == "completed" for task_id in ids)
            # Trois workers, mais jamais deux tâches de la même organisation
            # en parallèle : le quota de concurrence est respecté.
            assert state["peak"] == 1
        finally:
            await orchestrator.stop()

    asyncio.run(scenario())


def test_worker_events_carry_task_tenant() -> None:
    async def scenario() -> None:
        store = Store()

        async def noop(payload, progress):
            await progress(50, "mi-parcours")
            return {"ok": True}

        orchestrator = Orchestrator(store, {"noop": noop}, worker_count=1)
        token = current_tenant.set({"organization_id": "org-cliente", "user_id": "user-9"})
        try:
            task = await orchestrator.create_task("noop", {})
        finally:
            current_tenant.reset(token)
        # Le worker s'exécute hors du contexte de la requête : les événements
        # doivent néanmoins porter l'organisation de la tâche.
        await orchestrator.start()
        try:
            for _ in range(200):
                if store.tasks[task["id"]]["status"] == "completed":
                    break
                await asyncio.sleep(0.01)
        finally:
            await orchestrator.stop()
        task_events = [event for event in store.events if event["payload"].get("task", {}).get("id") == task["id"]]
        assert task_events
        assert all(event["organization_id"] == "org-cliente" for event in task_events)
        assert all(event["user_id"] == "user-9" for event in task_events)
        completed_audit = [entry for entry in store.audit if entry["action"] == "task.completed"]
        assert completed_audit and completed_audit[0]["organization_id"] == "org-cliente"

    asyncio.run(scenario())
