from app.rag import RagIndex, chunk_text, tokenize


def test_tokenize_normalizes_accents_and_stop_words() -> None:
    assert tokenize("Les tâches longues et les événements") == ["taches", "longues", "evenements"]


def test_chunk_text_handles_empty_and_long_documents() -> None:
    assert chunk_text("  ") == []
    chunks = chunk_text("Phrase utile. " * 80, size=180, overlap=30)
    assert len(chunks) > 1
    assert all(chunks)


def test_rag_search_returns_citation_and_provenance() -> None:
    index = RagIndex(seed=False)
    index.add_document("Guide workers", "Les workers asynchrones exécutent les tâches longues.", "test")
    results = index.search("workers tâches longues")
    assert results[0]["title"] == "Guide workers"
    assert results[0]["source"] == "test"
    assert results[0]["chunk_id"].endswith("chunk-1")
    assert results[0]["score"] > 0


def test_rag_search_without_match_returns_empty_list() -> None:
    index = RagIndex(seed=False)
    index.add_document("Guide", "Contenu sur les workers.", "test")
    assert index.search("xylophone introuvable") == []
