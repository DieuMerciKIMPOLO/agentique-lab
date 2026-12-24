"""Point d'entrée du worker Mistral Workflows incident-analysis."""

from __future__ import annotations

import asyncio

import mistralai.workflows as workflows

from workflows.incident import IncidentAnalysisWorkflow


async def main() -> None:
    await workflows.run_worker([IncidentAnalysisWorkflow])


if __name__ == "__main__":
    asyncio.run(main())
