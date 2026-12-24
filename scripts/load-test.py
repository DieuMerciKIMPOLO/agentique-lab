#!/usr/bin/env python3
"""Test de charge reproductible contre une API agentique-lab en cours d'exécution.

Soumet N tâches `demo_long` courtes, attend leur terminaison et rapporte
débit (tâches/s) et latences (soumission et bout-en-bout, p50/p95).
Bibliothèque standard uniquement : aucun prérequis hors Python 3.

Exemple :
    python3 scripts/load-test.py --base-url http://localhost:8000 --tasks 200 --duration 0.2 --workers-note "4 workers"

Cible documentée (docs/modules/montee-en-charge.md) : sur un poste de
développement courant, 200 tâches de 0,2 s avec 4 workers doivent se
terminer en moins de 20 s (débit > 10 tâches/s) sans aucun échec.
Le script sort avec un code non nul si une tâche échoue ou dépasse le délai.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor


def call(base_url: str, method: str, path: str, payload: dict | None = None, token: str | None = None) -> dict:
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(base_url + path, data=data, method=method)
    request.add_header("Content-Type", "application/json")
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode())


def percentile(values: list[float], ratio: float) -> float:
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, int(round(ratio * len(ordered) + 0.5)) - 1))
    return ordered[index]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--tasks", type=int, default=200)
    parser.add_argument("--duration", type=float, default=0.2, help="durée simulée de chaque tâche (secondes)")
    parser.add_argument("--concurrency", type=int, default=10, help="soumissions parallèles")
    parser.add_argument("--timeout", type=float, default=120, help="délai maximal d'attente (secondes)")
    parser.add_argument("--token", default=None, help="jeton Bearer si AUTH_REQUIRED=true")
    args = parser.parse_args()

    def submit(_: int) -> tuple[str, float]:
        started = time.perf_counter()
        created = call(
            args.base_url,
            "POST",
            "/api/tasks",
            {"type": "demo_long", "payload": {"duration_seconds": args.duration}, "timeout_seconds": 60},
            token=args.token,
        )
        return created["id"], time.perf_counter() - started

    started_all = time.perf_counter()
    with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        submissions = list(pool.map(submit, range(args.tasks)))
    submit_latencies = [latency for _, latency in submissions]
    pending = {task_id for task_id, _ in submissions}

    deadline = time.monotonic() + args.timeout
    by_id: dict[str, dict] = {}
    while pending and time.monotonic() < deadline:
        listing = call(args.base_url, "GET", "/api/tasks", token=args.token)
        by_id = {task["id"]: task for task in listing} if isinstance(listing, list) else {}
        pending = {task_id for task_id in pending if by_id.get(task_id, {}).get("status") not in {"completed", "failed", "cancelled"}}
        if pending:
            time.sleep(0.2)
    elapsed = time.perf_counter() - started_all

    failed = [task_id for task_id, _ in submissions if by_id.get(task_id, {}).get("status") != "completed"]

    print(f"Tâches soumises      : {args.tasks}")
    print(f"Durée totale         : {elapsed:.2f} s")
    print(f"Débit                : {args.tasks / elapsed:.2f} tâches/s")
    print(f"Latence soumission   : p50 {statistics.median(submit_latencies) * 1000:.0f} ms, "
          f"p95 {percentile(submit_latencies, 0.95) * 1000:.0f} ms")
    print(f"Échecs               : {len(failed)}")
    if failed or pending:
        print(f"ERREUR : {len(failed)} tâche(s) non terminées, {len(pending)} encore en attente", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
