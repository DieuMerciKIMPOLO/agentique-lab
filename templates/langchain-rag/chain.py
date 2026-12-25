"""Template `langchain-rag` — chaîne LangChain branchée sur le RAG du cœur.

Adaptateur **optionnel et externe** : l'indexation, la recherche
hybride et la génération de réponses avec citations restent dans le
cœur agentique-lab (port RAG, `POST /api/rag/answer`). Cette chaîne
LangChain (LCEL) ne fait que l'appeler et remettre la réponse en forme
pour un consommateur LangChain : texte de la réponse, citations
numérotées et scores des fragments.

Configuration par l'environnement : `AGENTIQUE_API_URL` (défaut
`http://localhost:8000`), `AGENTIQUE_API_TOKEN` (JWT si le cœur exige
l'authentification).
"""

from __future__ import annotations

import os
from typing import Any

import httpx
from langchain_core.runnables import RunnableLambda

API_URL = os.getenv("AGENTIQUE_API_URL", "http://localhost:8000").rstrip("/")
API_TOKEN = os.getenv("AGENTIQUE_API_TOKEN", "")


def _headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {API_TOKEN}"} if API_TOKEN else {}


def ask_core(question: str) -> dict[str, Any]:
    """Interroge le port RAG du cœur et retourne sa réponse brute."""
    with httpx.Client(base_url=API_URL, headers=_headers(), timeout=30, trust_env=False) as client:
        response = client.post("/api/rag/answer", json={"question": question})
        response.raise_for_status()
    return response.json()


def format_answer(payload: dict[str, Any]) -> str:
    """Met en forme la réponse du cœur : texte + citations numérotées."""
    lines = [str(payload.get("answer", "")).strip()]
    citations = payload.get("citations") or []
    if citations:
        lines.append("")
        lines.append("Sources :")
        for index, citation in enumerate(citations, start=1):
            source = citation.get("source") or citation.get("document_id") or "document"
            score = citation.get("score")
            suffix = f" (score {score:.2f})" if isinstance(score, (int, float)) else ""
            lines.append(f"[{index}] {source}{suffix}")
    return "\n".join(lines).strip()


def build_chain() -> Any:
    """Construit la chaîne LCEL : question → cœur RAG → réponse formatée."""
    return RunnableLambda(ask_core) | RunnableLambda(format_answer)


if __name__ == "__main__":  # démonstration minimale, à adapter
    chain = build_chain()
    print(chain.invoke("Comment le harness gère-t-il les approbations ?"))
