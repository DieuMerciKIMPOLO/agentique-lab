"""Tokenisation partagée (RAG lexical et embeddings locaux)."""

from __future__ import annotations

import re
import unicodedata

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
