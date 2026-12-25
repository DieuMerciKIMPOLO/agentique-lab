"""Compatibilité : le workflow vit dans ``workflows.incident``."""

from workflows.incident import (
    ApprovalInput,
    IncidentAnalysisTemplateWorkflow,
    IncidentInput,
    IncidentOutput,
    summarize_incident,
)

__all__ = [
    "ApprovalInput",
    "IncidentAnalysisTemplateWorkflow",
    "IncidentInput",
    "IncidentOutput",
    "summarize_incident",
]
