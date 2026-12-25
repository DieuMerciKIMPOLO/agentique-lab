"""Adaptateur Qdrant pour le port `VectorStore` du cœur agentique-lab.

Le cœur (voir `backend/app/vector_store.py`) définit le port :

    upsert(chunk_id, vector, organization_id=None)
    remove(chunk_id)
    search(vector, limit=5, organization_id=None) -> [(chunk_id, score)]

Cet adaptateur l'implémente contre l'API REST de Qdrant, en bibliothèque
standard uniquement (aucune dépendance à installer) : il se copie tel quel
dans `backend/app/` et s'enregistre dans `build_vector_store` (voir le
README de ce template).

Choix d'implémentation :

- l'identifiant de point Qdrant est un UUID déterministe dérivé du
  `chunk_id` (uuid5) : Qdrant exige un entier ou un UUID, le `chunk_id`
  d'origine voyage dans le payload ;
- le filtrage multi-tenant suit le contrat du cœur : avec un
  `organization_id`, seuls les fragments de cette organisation **ou** sans
  organisation (données de démonstration) sont candidats ;
- le score retourné est la similarité cosinus calculée par Qdrant
  (collection à créer en distance `Cosine`, voir le README).
"""

from __future__ import annotations

import json
import os
import urllib.request
import uuid
from typing import Any, Callable

_NAMESPACE = uuid.UUID("6f9619ff-8b86-d011-b42d-00c04fc964ff")  # NAMESPACE_URL


def _point_id(chunk_id: str) -> str:
    return str(uuid.uuid5(_NAMESPACE, chunk_id))


class QdrantVectorStore:
    """VectorStore distant adossé à Qdrant (API REST)."""

    name = "qdrant"

    def __init__(
        self,
        url: str | None = None,
        collection: str | None = None,
        api_key: str | None = None,
        request: Callable[[str, str, dict[str, Any] | None], dict[str, Any]] | None = None,
    ) -> None:
        self._url = (url or os.getenv("QDRANT_URL", "http://localhost:6333")).rstrip("/")
        self._collection = collection or os.getenv("QDRANT_COLLECTION", "agentique_chunks")
        self._api_key = api_key if api_key is not None else os.getenv("QDRANT_API_KEY", "")
        self._request = request or self._request_http

    # -- transport ------------------------------------------------------
    def _request_http(self, method: str, path: str, payload: dict[str, Any] | None) -> dict[str, Any]:
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        req = urllib.request.Request(f"{self._url}{path}", data=data, method=method)
        req.add_header("Content-Type", "application/json")
        if self._api_key:
            req.add_header("api-key", self._api_key)
        with urllib.request.urlopen(req, timeout=10) as response:  # noqa: S310 - URL opérateur
            return json.loads(response.read().decode("utf-8"))

    # -- port VectorStore ------------------------------------------------
    def upsert(self, chunk_id: str, vector: list[float], organization_id: str | None = None) -> None:
        point = {
            "id": _point_id(chunk_id),
            "vector": vector,
            "payload": {"chunk_id": chunk_id, "organization_id": organization_id},
        }
        self._request("PUT", f"/collections/{self._collection}/points", {"points": [point]})

    def remove(self, chunk_id: str) -> None:
        self._request(
            "POST",
            f"/collections/{self._collection}/points/delete",
            {"points": [_point_id(chunk_id)]},
        )

    def search(
        self, vector: list[float], limit: int = 5, organization_id: str | None = None
    ) -> list[tuple[str, float]]:
        payload: dict[str, Any] = {"vector": vector, "limit": limit, "with_payload": True}
        if organization_id is not None:
            payload["filter"] = {
                "should": [
                    {"key": "organization_id", "match": {"value": organization_id}},
                    {"is_null": {"key": "organization_id"}},
                ]
            }
        body = self._request("POST", f"/collections/{self._collection}/points/search", payload)
        results: list[tuple[str, float]] = []
        for hit in body.get("result", []):
            chunk_id = (hit.get("payload") or {}).get("chunk_id")
            if chunk_id is not None:
                results.append((str(chunk_id), float(hit.get("score", 0.0))))
        return results
