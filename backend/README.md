# Backend Python

Backend FastAPI du prototype `agentique-lab`.

## Rôle

- exposer l'API REST et le WebSocket de session ;
- orchestrer les tâches asynchrones ;
- analyser les incidents data ;
- indexer et interroger les documents RAG ;
- contrôler les outils et approbations ;
- appeler Mistral côté serveur si l'option est activée ;
- démarrer/piloter le workflow d'incident local ou Mistral Workflows ;
- émettre logs JSON, métriques Prometheus et traces OpenTelemetry.

## Entrées et sorties

Entrées : JSON validé par Pydantic, messages WebSocket, variables d'environnement.

Sorties : JSON structuré, événements temps réel, diagnostics, citations, résultats de tâches et journal d'audit.

## Fichiers clés

| Fichier | Responsabilité |
|---|---|
| `app/main.py` | assemblage de l'application |
| `app/state.py` | injection des dépendances |
| `app/api/` | routes par domaine |
| `app/services/` | logique métier incidents, RAG, voix |
| `app/orchestrator.py` | workers, réservation de file, quotas, retries, timeouts, annulation |
| `app/task_queue.py` | port de file de tâches, adaptateurs mémoire et Redis (réservation `BLMOVE`) |
| `app/store.py` | état mémoire + persistance optionnelle, événements, audit |
| `app/db.py` / `app/repository.py` | schéma SQLAlchemy et accès persistant (PostgreSQL/SQLite) |
| `app/migrations.py` | migrations de schéma versionnées |
| `app/auth.py` | comptes, PBKDF2, JWT, rôles et tenants |
| `app/cache.py` | cache et verrous Redis ou mémoire, invalidation par préfixe |
| `app/llm.py` | adaptateurs local et Mistral |
| `app/workflows.py` | port workflows, adaptateurs local et Mistral Workflows |
| `app/services/incident_workflow_service.py` | cas d'usage incident, approbation, repli, idempotence |
| `app/rag.py` | découpage et recherche hybride TF-IDF + vectorielle |
| `app/embeddings.py` / `app/vector_store.py` | ports embeddings et vector store, adaptateurs locaux |
| `app/tokenization.py` | tokenisation partagée (lexical et embeddings) |
| `app/incidents.py` | signatures et exemples |
| `app/tools.py` | registre et permissions |
| `app/observability.py` | logs JSON, métriques, traces, snapshot |
| `app/middleware.py` | request ID, durée et métriques HTTP |

## Lancer

```bash
pip install -r requirements-dev.txt
uvicorn app.main:app --reload --port 8000
```

## Tester

```bash
ruff check .
ruff format --check .
mypy app
pytest -q -m unit
pytest -q -m integration
pytest -q --cov=app --cov-report=term-missing
```

Organisation : `tests/unit/` pour les règles métier et adaptateurs mockés, `tests/integration/` pour l'API REST et le WebSocket via `TestClient`. La couverture des branches doit rester au-dessus du seuil prudent de 80 % configuré dans `pyproject.toml`.

```bash
# Suite complète sans couverture
pytest -q
```

## Étendre

- Ajouter un service dans `app/services/`, puis une route mince dans `app/api/`.
- Ajouter un type de tâche dans `app/handlers.py` et son littéral dans `app/models.py`.
- Ajouter un outil dans `app/tool_factory.py` avec schéma et permission.
- Ajouter un fournisseur LLM derrière `LlmService`, avec mock HTTP en test.
- Ajouter un fournisseur de workflows derrière `WorkflowProvider`, avec mock HTTP en test.
