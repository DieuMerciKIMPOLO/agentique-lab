# Template `vector-pgvector` — brancher le RAG du cœur sur PostgreSQL + pgvector

Les vecteurs des fragments RAG vivent dans une table PostgreSQL dédiée
plutôt qu'en mémoire, via le port `VectorStore` du cœur
(`backend/app/vector_store.py`) : le cœur ne change pas, seul
l'adaptateur change. Cette base est **séparée** de la base d'état du
cœur (sessions, tâches, audit) : chacune évolue à son rythme.

## Contenu

| Fichier | Rôle |
|---|---|
| `docker-compose.yml` | PostgreSQL 16 + pgvector (port hôte 5433), healthcheck, volume `pgvector_data`. |
| `db/init/01-pgvector.sql` | Extension `vector` + table `chunk_embeddings` (dimension 256, celle de l'embedder local). |
| `.env.example` | Configuration exemple : DSN et paramètres du service (valeurs fictives). |
| `pgvector_vector_store.py` | Adaptateur `PgVectorVectorStore` (psycopg, fabrique de connexions injectable). |
| `tests/` | Tests de contrat de l'adaptateur, fausse connexion DB-API, aucun serveur. |

## Branchement pas à pas

1. **Démarrer la base** :

   ```bash
   cd templates/vector-pgvector
   cp .env.example .env
   docker compose up -d
   ```

   Au premier démarrage, `db/init/01-pgvector.sql` crée l'extension et
   la table. Pour réinitialiser : `docker compose down -v` puis
   redémarrer.

2. **Installer l'adaptateur dans le cœur** : copier
   `pgvector_vector_store.py` dans `backend/app/`, puis enregistrer la
   branche `pgvector` dans `build_vector_store`
   (`backend/app/vector_store.py`) :

   ```python
   if kind == "pgvector":
       from .pgvector_vector_store import PgVectorVectorStore
       return PgVectorVectorStore()
   ```

3. **Sélectionner l'adaptateur** dans l'environnement du backend :
   `VECTOR_STORE=pgvector` et `PGVECTOR_DSN` pointant sur cette base,
   puis redémarrer le backend. Les fragments sont réindexés au
   démarrage ; ensuite, chaque ajout/suppression de document écrit
   dans la table.

## Tests

```bash
python3 -m unittest discover -s templates/vector-pgvector/tests -v
```

## Limites

- La dimension du type `vector(256)` est figée par le schéma : changer
  de fournisseur d'embeddings impose de recréer la table à la bonne
  dimension.
- L'index IVFFlat n'est pas créé par défaut (recherche exhaustive) :
  au-delà de quelques dizaines de milliers de fragments, créer l'index
  indiqué en commentaire du SQL et analyser la table.
