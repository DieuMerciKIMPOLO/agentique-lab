# Module RAG

## Rôle

Indexer des documents locaux et produire des réponses traçables avec citations.

## Entrées

- titre, contenu texte/Markdown et source ;
- question ;
- nombre maximal de fragments ;
- synthèse LLM optionnelle.

## Sorties

- document et nombre de fragments ;
- fragments classés avec score hybride (et scores lexical/vectoriel détaillés) ;
- réponse locale ou Mistral ;
- citations avec titre, source, extrait et identifiant.

## Recherche hybride (v0.5.0)

Chaque fragment est indexé deux fois :

1. **lexical** : TF-IDF sur les tokens (historique) ;
2. **vectoriel** : embedding dense rangé dans un vector store.

Le score final combine les deux :

```
score = RAG_HYBRID_ALPHA * score_lexical + (1 - RAG_HYBRID_ALPHA) * score_vectoriel
```

`RAG_HYBRID_ALPHA` vaut 0,5 par défaut ; 1,0 redonne la recherche purement
lexicale, 0,0 la recherche purement vectorielle.

```mermaid
flowchart LR
    Add["Ajout document"] --> Chunk["Fragments"]
    Chunk --> TFIDF["Index TF-IDF"]
    Chunk --> Emb["Embedding"]
    Emb --> VS["Vector store"]
    Query["Question"] --> Search["Recherche hybride"]
    TFIDF --> Search
    VS --> Search
    Search --> Citations["Citations"]
    Citations --> Answer["Réponse sourcée"]
```

## Ports et adaptateurs

- `Embedder` (`backend/app/embeddings.py`) : texte → vecteur normalisé.
  Défaut local `HashingEmbedder` : projection des tokens par hachage
  stable (MD5) dans un espace de `EMBEDDING_DIMENSION` dimensions
  (256 par défaut) — déterministe, sans clé API ni réseau. Un adaptateur
  distant (Mistral `mistral-embed`, OpenAI, sentence-transformers…)
  implémente le même protocole et se sélectionne par `EMBEDDING_PROVIDER`.
- `VectorStore` (`backend/app/vector_store.py`) : `upsert`, `search`,
  `remove`, avec filtrage par organisation. Défaut `MemoryVectorStore`
  (recherche cosinus exhaustive, échelle prototype). Adaptateurs
  externes prévus par le port, à brancher sans toucher au RAG :
  - **pgvector** : table `chunk_embeddings (chunk_id, organization_id,
    embedding vector(n))`, recherche par l'opérateur `<=>` de PostgreSQL ;
  - **Qdrant** : collection dédiée, `organization_id` en payload filtré
    côté serveur.

## Isolation par organisation

Chaque fragment porte l'organisation de son document. La recherche ne
retient que les fragments de l'organisation du demandeur, plus les
fragments sans organisation (documents de démonstration). Le filtrage
s'applique à l'API, aux outils et aux tâches asynchrones (le tenant est
propagé aux workers).

## Cache

Les résultats de recherche sont mis en cache (voir
[Montée en charge](montee-en-charge.md)) : la clé contient la version de
l'index, incrémentée à chaque ajout de document — l'invalidation est
donc naturelle, en plus du TTL.

## Fichiers

- `backend/app/rag.py` : tokenisation, découpage, index hybride.
- `backend/app/embeddings.py` : port `Embedder` et adaptateur local.
- `backend/app/vector_store.py` : port `VectorStore` et adaptateur mémoire.
- `backend/app/services/rag_service.py` : recherche, cache et synthèse.
- `backend/app/api/documents.py` : routes.
- `frontend/src/components/RagPanel.jsx` : interface.

## Tester et étendre

Tester qu'une question retrouve le bon document et conserve la citation,
et qu'une organisation ne voit pas les fragments d'une autre
(`tests/unit/test_rag_hybrid_cache.py`,
`tests/integration/test_scaling_api.py`). Pour une recherche sémantique
profonde, brancher un vrai modèle d'embeddings derrière le port
`Embedder` en conservant le format de citation.
