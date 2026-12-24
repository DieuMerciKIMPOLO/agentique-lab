"""Compatibilité : le workflow vit dans ``workflows.incident``."""

from workflows.incident import (
    ApprovalInput,
    IncidentAnalysisWorkflow,
    IncidentInput,
    IncidentOutput,
    summarize_incident,
)

__all__ = [
    "ApprovalInput",
    "IncidentAnalysisWorkflow",
    "IncidentInput",
    "IncidentOutput",
    "summarize_incident",
]
