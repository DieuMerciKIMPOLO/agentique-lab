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
- fragments classés avec score ;
- réponse locale ou Mistral ;
- citations avec titre, source, extrait et identifiant.

## Flux

```mermaid
flowchart LR
    Add["Ajout document"] --> Chunk["Fragments"]
    Chunk --> TFIDF["Index TF-IDF"]
    Query["Question"] --> Search["Recherche cosinus"]
    TFIDF --> Search
    Search --> Citations["Citations"]
    Citations --> Answer["Réponse sourcée"]
```

## Fichiers

- `backend/app/rag.py` : tokenisation, découpage, index.
- `backend/app/services/rag_service.py` : recherche et synthèse.
- `backend/app/api/documents.py` : routes.
- `frontend/src/components/RagPanel.jsx` : interface.

## Tester et étendre

Tester qu'une question retrouve le bon document et conserve la citation. Pour une recherche sémantique, remplacer `RagIndex` par un adaptateur embeddings/base vectorielle en conservant le format de citation.
