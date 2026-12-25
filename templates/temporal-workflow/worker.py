"""Worker Temporal du template `temporal-workflow`.

Lance un worker sur la file `agentique-incident-analysis` : il héberge
le workflow d'analyse d'incident et ses deux activités.

Configuration par l'environnement : `TEMPORAL_ADDRESS` (défaut
`localhost:7233`), `TEMPORAL_NAMESPACE` (défaut `default`), plus la
configuration du cœur consommée par les activités (voir
`activities.py`).
"""

from __future__ import annotations

import asyncio
import os

from temporalio.client import Client
from temporalio.worker import Worker

from activities import analyze_incident, record_decision
from workflow import TASK_QUEUE, IncidentAnalysisWorkflow


async def main() -> None:
    client = await Client.connect(
        os.getenv("TEMPORAL_ADDRESS", "localhost:7233"),
        namespace=os.getenv("TEMPORAL_NAMESPACE", "default"),
    )
    worker = Worker(
        client,
        task_queue=TASK_QUEUE,
        workflows=[IncidentAnalysisWorkflow],
        activities=[analyze_incident, record_decision],
    )
    await worker.run()


if __name__ == "__main__":
    asyncio.run(main())
