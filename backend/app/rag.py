from __future__ import annotations

import math
import re
from collections import Counter
from typing import TYPE_CHECKING, Any

from .store import new_id, now_iso
from .tokenization import tokenize

if TYPE_CHECKING:
    from .embeddings import Embedder
    from .vector_store import VectorStore

__all__ = ["RagIndex", "chunk_text", "tokenize"]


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


def _visible(chunk: dict[str, Any], organization_id: str | None) -> bool:
    """Isolation par organisation au niveau du fragment : un fragment sans
    organisation (démonstration) est visible de tous ; sinon, seule son
    organisation le voit. `organization_id=None` désactive le filtrage."""
    if organization_id is None:
        return True
    chunk_org = chunk.get("organization_id")
    return chunk_org is None or chunk_org == organization_id


class RagIndex:
    """Index RAG hybride : TF-IDF lexical + embeddings/vector store.

    Chaque fragment est indexé deux fois : en TF-IDF (score lexical) et en
    vecteur dense via le port `Embedder`/`VectorStore` (défaut local :
    embedding par hachage, magasin mémoire). Le score final combine les
    deux : `alpha * lexical + (1 - alpha) * vectoriel`. Le contrat de
    citations (titre, source, extrait, identifiants) est inchangé ; les
    scores détaillés sont exposés à titre de diagnostic.
    """

    def __init__(
        self,
        seed: bool = True,
        embedder: Embedder | None = None,
        vector_store: VectorStore | None = None,
        hybrid_alpha: float = 0.5,
    ) -> None:
        if embedder is None or vector_store is None:
            from .embeddings import HashingEmbedder
            from .vector_store import MemoryVectorStore

            embedder = embedder or HashingEmbedder()
            vector_store = vector_store or MemoryVectorStore()
        self.embedder = embedder
        self.vector_store = vector_store
        self.hybrid_alpha = min(1.0, max(0.0, hybrid_alpha))
        self.documents: dict[str, dict[str, Any]] = {}
        self.chunks: list[dict[str, Any]] = []
        # Incrémenté à chaque ajout : sert de version d'invalidation du cache.
        self.version = 0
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

    def add_document(self, title: str, content: str, source: str, organization_id: str | None = None) -> dict[str, Any]:
        document: dict[str, Any] = {
            "id": new_id("doc"),
            "title": title,
            "source": source,
            "created_at": now_iso(),
            "chunk_count": 0,
        }
        if organization_id is not None:
            document["organization_id"] = organization_id
        chunks = chunk_text(content)
        document["chunk_count"] = len(chunks)
        self.documents[document["id"]] = document
        for index, text in enumerate(chunks):
            tokens = tokenize(f"{title} {text}")
            chunk: dict[str, Any] = {
                "id": f"{document['id']}:chunk-{index + 1}",
                "document_id": document["id"],
                "title": title,
                "source": source,
                "text": text,
                "tokens": Counter(tokens),
            }
            if organization_id is not None:
                chunk["organization_id"] = organization_id
            self.chunks.append(chunk)
            self.vector_store.upsert(chunk["id"], self.embedder.embed(f"{title} {text}"), organization_id)
        self.version += 1
        return document

    def list_documents(self) -> list[dict[str, Any]]:
        return list(self.documents.values())

    def _lexical_scores(self, query: str, candidates: list[dict[str, Any]]) -> dict[str, float]:
        query_tokens = Counter(tokenize(query))
        if not query_tokens or not candidates:
            return {}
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
        scores: dict[str, float] = {}
        for chunk in candidates:
            chunk_vector = vector(chunk["tokens"])
            dot = sum(query_vector[token] * chunk_vector.get(token, 0.0) for token in query_vector)
            chunk_norm = math.sqrt(sum(value * value for value in chunk_vector.values())) or 1.0
            score = dot / (query_norm * chunk_norm)
            if score > 0:
                scores[chunk["id"]] = score
        return scores

    def search(self, query: str, limit: int = 5, organization_id: str | None = None) -> list[dict[str, Any]]:
        candidates = [chunk for chunk in self.chunks if _visible(chunk, organization_id)]
        if not candidates:
            return []
        lexical = self._lexical_scores(query, candidates)
        vector_scores = dict(
            self.vector_store.search(
                self.embedder.embed(query),
                limit=max(limit * 4, 50),
                organization_id=organization_id,
            )
        )
        by_id = {chunk["id"]: chunk for chunk in candidates}
        results: list[dict[str, Any]] = []
        for chunk_id in set(lexical) | (set(vector_scores) & set(by_id)):
            chunk = by_id[chunk_id]
            lexical_score = lexical.get(chunk_id, 0.0)
            vector_score = vector_scores.get(chunk_id, 0.0)
            score = self.hybrid_alpha * lexical_score + (1 - self.hybrid_alpha) * vector_score
            if score > 0:
                results.append(
                    {
                        "chunk_id": chunk["id"],
                        "document_id": chunk["document_id"],
                        "title": chunk["title"],
                        "source": chunk["source"],
                        "excerpt": chunk["text"],
                        "score": round(float(score), 4),
                        "lexical_score": round(float(lexical_score), 4),
                        "vector_score": round(float(vector_score), 4),
                    }
                )
        return sorted(results, key=lambda item: item["score"], reverse=True)[:limit]
