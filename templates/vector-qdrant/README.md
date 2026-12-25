# Template `vector-qdrant` — brancher le RAG du cœur sur Qdrant

Qdrant devient le moteur vectoriel du RAG à la place de l'adaptateur
mémoire par défaut, via le port `VectorStore` du cœur
(`backend/app/vector_store.py`) : le cœur ne change pas, seul
l'adaptateur change.

## Contenu

| Fichier | Rôle |
|---|---|
| `docker-compose.yml` | Service Qdrant autonome (ports 6333/6334, volume `qdrant_data`). |
| `.env.example` | Configuration exemple : URL, collection, clé d'API (vide en local). |
| `qdrant_vector_store.py` | Adaptateur `QdrantVectorStore` (API REST, bibliothèque standard uniquement). |
| `tests/` | Tests de contrat de l'adaptateur, transport factice, aucun réseau. |

## Branchement pas à pas

1. **Démarrer Qdrant** :

   ```bash
   cd templates/vector-qdrant
   cp .env.example .env
   docker compose up -d
   ```

2. **Créer la collection** (distance cosinus, dimension = celle de
   l'embedder du cœur, 256 par défaut pour `HashingEmbedder`) :

   ```bash
   curl -X PUT http://localhost:6333/collections/agentique_chunks \
     -H 'Content-Type: application/json' \
     -d '{"vectors": {"size": 256, "distance": "Cosine"}}'
   ```

3. **Installer l'adaptateur dans le cœur** : copier
   `qdrant_vector_store.py` dans `backend/app/`, puis enregistrer la
   branche `qdrant` dans `build_vector_store`
   (`backend/app/vector_store.py`) :

   ```python
   if kind == "qdrant":
       from .qdrant_vector_store import QdrantVectorStore
       return QdrantVectorStore()
   ```

4. **Sélectionner l'adaptateur** dans l'environnement du backend :
   `VECTOR_STORE=qdrant` (plus `QDRANT_URL` / `QDRANT_COLLECTION` /
   `QDRANT_API_KEY` si besoin), puis redémarrer le backend. Les fragments
   sont réindexés au démarrage comme avec l'adaptateur mémoire.

## Tests

```bash
python3 -m unittest discover -s templates/vector-qdrant/tests -v
```

## Limites

- L'adaptateur couvre le contrat du port (`upsert`, `remove`, `search`
  cosinus, filtrage par organisation) ; la création de collection et les
  index de payload restent à la charge de l'opérateur (étape 2).
- Sans `QDRANT_API_KEY`, le service est ouvert sur le réseau local :
  réserver aux environnements de développement.
