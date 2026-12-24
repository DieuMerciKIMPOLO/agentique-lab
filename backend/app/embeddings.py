"""Embeddings : port et adaptateur local déterministe.

Le port `Embedder` transforme un texte en vecteur dense. L'adaptateur par
défaut, `HashingEmbedder`, est local, sans dépendance externe ni réseau :
chaque token est projeté par hachage stable (MD5) dans un espace de
dimension fixe, pondéré en fréquence — une forme simple d'embedding par
« feature hashing », suffisante pour la démonstration et les tests.

Un adaptateur vers un fournisseur d'embeddings (Mistral `mistral-embed`,
OpenAI, modèle local type sentence-transformers…) s'ajoute en implémentant
le même protocole et en le sélectionnant via `EMBEDDING_PROVIDER`.
"""

from __future__ import annotations

import hashlib
import math
from typing import Protocol, runtime_checkable

from .tokenization import tokenize


@runtime_checkable
class Embedder(Protocol):
    dimension: int

    def embed(self, text: str) -> list[float]:
        """Vecteur normalisé (norme L2 = 1) associé au texte."""
        ...


class HashingEmbedder:
    """Embedding local par hachage de tokens, déterministe entre processus."""

    name = "hashing-local"

    def __init__(self, dimension: int = 256) -> None:
        self.dimension = max(16, dimension)

    def embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dimension
        for token in tokenize(text):
            # MD5 utilisé comme fonction de dispersion d'embeddings
            # (seau d'index), jamais pour un usage de sécurité.
            digest = hashlib.md5(token.encode("utf-8"), usedforsecurity=False).digest()
            index = int.from_bytes(digest[:4], "little") % self.dimension
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vector[index] += sign
        norm = math.sqrt(sum(value * value for value in vector))
        if norm == 0:
            return vector
        return [value / norm for value in vector]


def build_embedder(provider: str, dimension: int) -> Embedder:
    if provider != "local":
        # Aucun adaptateur distant n'est livré dans cette release : repli
        # explicite sur le local plutôt qu'un échec au démarrage.
        provider = "local"
    return HashingEmbedder(dimension)
