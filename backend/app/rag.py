from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from typing import Any

from .store import new_id, now_iso

STOP_WORDS = {
    "avec",
    "dans",
    "des",
    "du",
    "de",
    "la",
    "le",
    "les",
    "un",
    "une",
    "et",
    "à",
    "au",
    "aux",
    "pour",
    "par",
    "sur",
    "est",
    "sont",
    "qui",
    "que",
    "quoi",
    "comment",
    "the",
    "and",
    "for",
}


def tokenize(text: str) -> list[str]:
    normalized = unicodedata.normalize("NFKD", text.lower())
    ascii_text = "".join(char for char in normalized if not unicodedata.combining(char))
    return [token for token in re.findall(r"[a-z0-9_]{2,}", ascii_text) if token not in STOP_WORDS]


def chunk_text(text: str, size: int = 750, overlap: int = 120) -> list[str]:
    clean = re.sub(r"\n{3,}", "\n\n", text.strip())
    if len(clean) <= size:
        return [clean] if clean else []
    chunks: list[str] = []
    start = 0
    while start < len(clean):
        end = min(len(clean), start + size)
        if end < len(clean):
            boundary = max(clean.rfind("\n", start, end), clean.rfind(". ", start, end))
            if boundary > start + size // 2:
                end = boundary + 1
        chunks.append(clean[start:end].strip())
        if end >= len(clean):
            break
        start = max(start + 1, end - overlap)
    return [chunk for chunk in chunks if chunk]


class RagIndex:
    """Index TF-IDF local, sans service externe.

    Il sert de base pédagogique et testable. Une évolution naturelle consiste
    à remplacer cette classe par des embeddings + une base vectorielle tout en
    conservant le même contrat de citations.
    """

    def __init__(self, seed: bool = True) -> None:
        self.documents: dict[str, dict[str, Any]] = {}
        self.chunks: list[dict[str, Any]] = []
        if seed:
            self.add_document(
                "Architecture d'un harness d'agent",
                "Un harness d'agent sépare la boucle conversationnelle réactive des tâches longues. "
                "La session conserve le contexte, l'orchestrateur crée des tâches corrélées, les workers "
                "exécutent les outils en arrière-plan et les résultats reviennent comme événements. "
                "Les actions sensibles exigent une approbation humaine et chaque étape est auditée.",
                "documentation de démonstration",
            )
            self.add_document(
                "Diagnostic d'incidents PySpark",
                "Pour un incident PySpark, il faut isoler la première erreur causale, conserver les lignes "
                "de preuve, examiner mémoire executor, shuffle, skew et schéma, puis proposer un correctif "
                "réversible avec un plan de validation. Aucun correctif ne doit être appliqué sans validation humaine.",
                "documentation de démonstration",
            )
            self.add_document(
                "RAG et outils de type MCP",
                "Un système RAG découpe les documents, indexe les fragments et retourne des citations avec "
                "provenance. Un registre d'outils inspiré de MCP décrit les schémas, les permissions et les "
                "approbations requises avant invocation. La traçabilité relie question, sources, outil et résultat.",
                "documentation de démonstration",
            )

    def add_document(self, title: str, content: str, source: str) -> dict[str, Any]:
        document: dict[str, Any] = {
            "id": new_id("doc"),
            "title": title,
            "source": source,
            "created_at": now_iso(),
            "chunk_count": 0,
        }
        chunks = chunk_text(content)
        document["chunk_count"] = len(chunks)
        self.documents[document["id"]] = document
        for index, text in enumerate(chunks):
            tokens = tokenize(f"{title} {text}")
            self.chunks.append(
                {
                    "id": f"{document['id']}:chunk-{index + 1}",
                    "document_id": document["id"],
                    "title": title,
                    "source": source,
                    "text": text,
                    "tokens": Counter(tokens),
                }
            )
        return document

    def list_documents(self) -> list[dict[str, Any]]:
        return list(self.documents.values())

    def search(self, query: str, limit: int = 5) -> list[dict[str, Any]]:
        query_tokens = Counter(tokenize(query))
        if not query_tokens or not self.chunks:
            return []
        document_frequency: Counter[str] = Counter()
        for chunk in self.chunks:
            document_frequency.update(set(chunk["tokens"]))
        total = len(self.chunks)

        def vector(tokens: Counter[str]) -> dict[str, float]:
            return {
                token: (1 + math.log(count)) * (math.log((1 + total) / (1 + document_frequency[token])) + 1)
                for token, count in tokens.items()
            }

        query_vector = vector(query_tokens)
        query_norm = math.sqrt(sum(value * value for value in query_vector.values())) or 1.0
        results: list[dict[str, Any]] = []
        for chunk in self.chunks:
            chunk_vector = vector(chunk["tokens"])
            dot = sum(query_vector[token] * chunk_vector.get(token, 0.0) for token in query_vector)
            chunk_norm = math.sqrt(sum(value * value for value in chunk_vector.values())) or 1.0
            score = dot / (query_norm * chunk_norm)
            if score > 0:
                results.append(
                    {
                        "chunk_id": chunk["id"],
                        "document_id": chunk["document_id"],
                        "title": chunk["title"],
                        "source": chunk["source"],
                        "excerpt": chunk["text"],
                        "score": round(float(score), 4),
                    }
                )
        return sorted(results, key=lambda item: item["score"], reverse=True)[:limit]
