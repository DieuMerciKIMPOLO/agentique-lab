# Module Montée en charge

## Rôle

Faire passer l'orchestrateur d'un prototype mono-processus à une
exécution distribuable : file de tâches partagée, workers horizontaux,
quotas par organisation, cache et test de charge reproductible.
Décisions consignées dans [ADR-0006](../adr/0006-montee-en-charge-file-redis-rag-hybride.md).

## File distribuée et workers horizontaux

Le port `TaskQueue` (`backend/app/task_queue.py`) distribue les
identifiants de tâches :

| Opération | Sémantique |
|---|---|
| `enqueue` | dépose un identifiant en fin de file |
| `claim` | réserve atomiquement un identifiant pour un worker nommé |
| `ack` | confirme la fin de traitement d'une réservation |
| `requeue` | libère la réservation et remet l'identifiant en fin de file |
| `depth` | nombre d'identifiants en attente (métrique) |

- **Sans `REDIS_URL`** : adaptateur mémoire (`asyncio.Queue`), file propre
  au processus — comportement historique.
- **Avec `REDIS_URL`** : adaptateur Redis. La réservation utilise `BLMOVE`
  de la liste `agentique:tasks:queue` vers une liste de traitement par
  worker (`agentique:tasks:processing:<worker>`) : un identifiant réclamé
  est invisible des autres workers, donc **aucun double traitement**, y
  compris entre plusieurs processus backend. Un worker qui réclame une
  tâche absente de sa mémoire la recharge depuis la base (PostgreSQL /
  SQLite partagée). Si Redis est injoignable au démarrage, repli mémoire
  documenté, jamais d'échec fatal.

Pour scaler : augmenter `WORKER_COUNT` (workers asyncio par processus)
et/ou lancer plusieurs processus backend sur la même base et le même
Redis. Avec Docker Compose, les processus supplémentaires se lancent
sans publier le port hôte (accès par le réseau interne ou le frontend).

Limite assumée : une tâche dont le processus meurt pendant le traitement
reste dans la liste de traitement de son worker — visible et rejouable
manuellement dans Redis. La reprise automatique des réservations
expirées (lease + balayage) est hors périmètre de cette release.

## Quotas et backpressure

Deux limites **par organisation**, configurables (0 = illimité) :

| Variable | Défaut | Effet |
|---|---|---|
| `QUOTA_MAX_QUEUED_PER_ORG` | 100 | tâches en attente max ; au-delà, soumission rejetée en **HTTP 429** (`Retry-After: 5`) |
| `QUOTA_MAX_CONCURRENT_PER_ORG` | 10 | tâches en exécution simultanées max ; au-delà, la tâche repart en fin de file jusqu'à libération d'un créneau |

Le rejet est explicite et journalisé : compteur Prometheus
`agentique_task_quota_rejections_total{limit="queued"|"concurrent"}`,
section `tasks.quota_rejections` du snapshot `/api/observability`, et
compteurs par organisation dans `runtime.quotas` (limites, file,
profondeur, tâches en attente/en cours par organisation).

## Propagation du tenant

Le worker positionne son contexte sur l'organisation et l'utilisateur de
la tâche exécutée : les événements (`task.started`, `task.progress`,
`task.completed`…) et les entrées d'audit portent le tenant de la tâche,
quel que soit le processus qui l'exécute — et non plus le tenant local.

## Cache

Le cache existant (Redis si `REDIS_URL`, mémoire sinon) couvre désormais :

- **les recherches RAG** : clé `rag:search:<org>:v<version d'index>:<empreinte>`
  — tout ajout de document incrémente la version et invalide donc les
  entrées précédentes ; TTL `CACHE_TTL_SECONDS` (défaut 120 s) ;
- **les outils en lecture** sans approbation : clé
  `tool:<nom>:<empreinte des arguments>`, invalidation explicite par
  `ToolRegistry.invalidate_cache()` (suppression par préfixe) et TTL.

`CACHE_ENABLED=false` désactive les deux caches. Hits et misses sont
comptés dans `agentique_cache_total{area="rag"|"tool",status="hit"|"miss"}`
et dans la section `cache` du snapshot d'observabilité. Le cache n'est
jamais la source de vérité.

## Test de charge

Deux niveaux reproductibles :

1. **Intégré à la suite** (`backend/tests/integration/test_load.py`) :
   40 tâches courtes, 4 workers, toutes terminées, débit et latences
   mesurés avec des seuils planchers anti-régression (CI-compatible).
2. **Contre un serveur réel** (`scripts/load-test.py`, bibliothèque
   standard uniquement) :

   ```bash
   python3 scripts/load-test.py --base-url http://localhost:8000 --tasks 200 --duration 0.2
   ```

   Cible documentée : sur un poste de développement courant, 200 tâches
   de 0,2 s avec 4 workers se terminent en moins de 20 s (débit
   > 10 tâches/s), sans échec. Mesure de référence au développement de
   la release (file mémoire, 4 workers) : 60 tâches en 3,7 s, soit
   ≈ 16 tâches/s, latence de soumission p50 22 ms.

## Fichiers

- `backend/app/task_queue.py` : port et adaptateurs mémoire/Redis.
- `backend/app/orchestrator.py` : réservation, quotas, propagation du tenant.
- `backend/app/cache.py` : cache/verrous, invalidation par préfixe.
- `backend/app/services/rag_service.py`, `backend/app/tools.py` : points de cache.
- `scripts/load-test.py` : charge contre un serveur réel.
