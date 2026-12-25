"""Point d'entrée du worker Mistral Workflows du template incident."""

from __future__ import annotations

import asyncio

import mistralai.workflows as workflows

from workflows.incident import IncidentAnalysisTemplateWorkflow


async def main() -> None:
    await workflows.run_worker([IncidentAnalysisTemplateWorkflow])


if __name__ == "__main__":
    asyncio.run(main())
