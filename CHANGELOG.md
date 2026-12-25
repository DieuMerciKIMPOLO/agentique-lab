# Changelog

Toutes les modifications notables de **agentique-lab** sont consignées dans ce fichier.

Le format s'inspire de [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/) et le projet suit le [versionnement sémantique](https://semver.org/lang/fr/) : `vMAJEUR.MINEUR.CORRECTIF`.

Chaque version publiée correspond à :

- une branche visible `release/vX.Y.Z` ;
- un tag Git `vX.Y.Z` ;
- une release GitHub avec ses notes ;
- une entrée datée dans ce changelog.

Voir le [processus de release](docs/processus-release.md) et les [décisions d'architecture](docs/adr/README.md).

## [Non publié]

## [0.8.0] — 2026-12-25

Branche : `release/v0.8.0`. Cas d'usage Jupyter/Spark : logs réels et source de logs interchangeable (release intercalée avant la v1.0.0, trajectoire portée à 9 releases).

### Ajouté

- Cas d'usage **`use-cases/spark-logs/`**, paquet complet et exécutable construit **par-dessus** le cœur, sans le modifier, et **hors générateur** (qui reste générique) :
  - **Conteneur Jupyter + Spark** : service Compose `jupyter-spark` sous **profil `usecase`** (jamais démarré par défaut), image officielle `jupyter/pyspark-notebook:spark-3.5.0` (JupyterLab, PySpark, JDK), dossier du cas d'usage monté en volume, Jupyter sur 8888 (jeton fictif documenté), Spark UI sur 4040, event logs activés par `conf/spark-defaults.conf` ;
  - **Spark History Server** : service `spark-history` du même profil (port 18080), qui rejoue la Spark UI depuis les event logs après la fin des jobs ;
  - **Scénarios étiquetés** en notebooks (`notebooks/01` à `05`) et en ligne de commande (`scenarios/run_scenario.py`, un processus Spark dédié par scénario, journal log4j2 par scénario via `conf/log4j2-scenario.properties`) : job nominal témoin, dépassement mémoire executor (`spark_executor_oom`), fichier d'entrée absent (`missing_path`), shuffle déséquilibré avec spill (warnings) ; étiquettes et statuts réels consignés dans `labels.json` ;
  - **Source de logs interchangeable** : port `LogSource` (`log_source.py`, bibliothèque standard) et adaptateurs `spark` (défaut : journaux du conteneur + étiquettes), `file` (dossier de journaux d'un autre service), `http` (journaux exposés en HTTP, JSON ou texte) et `stub` ; sélection par `LOG_SOURCE_TYPE`, `LOG_SOURCE_PATH`, `LOG_SOURCE_URL` ;
  - **Pipeline d'analyse** (`pipeline.py`) : classification de chaque bloc de log par **LLM Mistral** (niveau erreur/warning/info, type d'erreur aligné sur les catégories du cœur, correctif proposé) avec **repli local déterministe explicite** sans clé, soumission optionnelle au cœur (`POST /api/incidents/analyze`, enrichissement LLM), comparaison aux étiquettes et rapport JSON ; l'incident reste en attente d'**approbation humaine**, aucune action externe automatique ;
  - **Tests** du cas d'usage sur fixtures étiquetées (19 tests, bibliothèque standard : adaptateurs, classification, pipeline) et **contrats structurels racine** (`tests/test_use_cases_contracts.py`), dont la garde explicite « le générateur n'intègre pas le cas d'usage » ;
  - **Documentation d'utilisation** : README du cas d'usage (déploiement du conteneur et son fonctionnement — image, volumes, ports, cycle de vie —, exécution des notebooks, accès aux logs via la Spark UI et le History Server, chemin complet des logs jusqu'à l'analyse, remplacement de la source de logs et écriture d'un adaptateur), module `docs/modules/cas-usage-spark-logs.md`, **ADR-0009** (frontière cas d'usage + port `LogSource`), index des cas d'usage `use-cases/README.md`.
- Variables `.env.example` du cas d'usage (ports Jupyter/Spark, `LOG_SOURCE_*`) à la racine et dans `use-cases/spark-logs/.env.example`.

### Modifié

- Version du backend portée à `0.8.0` (`backend/app/main.py`, `backend/app/api/system.py`, `backend/pyproject.toml`) ; aucun changement d'API ni de comportement du cœur.
- Feuille de route harmonisée : la v0.8.0 est intercalée avant la v1.0.0 (production), trajectoire portée de 8 à **9 releases** (README, `docs/processus-release.md`).
- Vérification octet par octet : aucun marqueur `<redacted>` dans les fichiers `docker-compose.yml` et `.env.example` touchés (contrôlé par grep et par les tests de contrat racine).

### Limites connues

- Spark en mode `local[*]` dans un conteneur unique : signatures de logs réelles, exécution non distribuée.
- L'exécution réelle des scénarios Spark dans le conteneur est une étape manuelle documentée, hors CI (image ~1,7 Go) ; la CI couvre les contrats, les fixtures et le reste de la pile comme pour les releases précédentes.
- Le scénario `executor-oom` peut tuer le processus JVM avant le bilan du lanceur selon les machines ; journal et event logs restent exploitables et `labels.json` se régénère (`--labels-only`).

## [0.7.0] — 2026-12-25

Branche : `release/v0.7.0`. Templates et générateur de projet.

### Ajouté

- Templates prêts à brancher sous `templates/`, chacun autonome (README de branchement pas à pas, configuration exemple sans secret réel, tests de contrat en bibliothèque standard) et optionnel — le cœur ne dépend d'aucun d'eux :
  - `vector-qdrant` : service Qdrant en Docker Compose et adaptateur `QdrantVectorStore` (API REST, bibliothèque standard) pour le port `VectorStore` du cœur, avec filtrage par organisation conforme au contrat du port ;
  - `vector-pgvector` : PostgreSQL 16 + pgvector en Compose (schéma d'initialisation `chunk_embeddings`, dimension 256) et adaptateur `PgVectorVectorStore` (psycopg, fabrique de connexions injectable) pour le même port ;
  - `mcp-airflow` : squelette de serveur MCP Airflow séparé sur le patron de `mcp-server/` — lecture libre (`airflow.list_failed_runs`, `get_task_logs`, `get_dag`), écritures sous double garde (`airflow.retry_task`, `pause_dag` : opt-in serveur + `confirm=true`) ;
  - `mcp-github` : squelette de serveur MCP GitHub séparé, même patron — lecture libre (pull requests, issues), actions sensibles sous double garde (fusion de PR, fermeture d'issue) ;
  - `langgraph-incident` : graphe LangGraph d'analyse d'incidents branché sur l'API du cœur (`analyze` → interruption d'approbation humaine → `record_decision`) ;
  - `langchain-rag` : chaîne LangChain (LCEL, `langchain-core` seul) branchée sur le port RAG du cœur (`/api/rag/answer`), réponse formatée avec citations ;
  - `mistral-workflow-incident` : variante template du workflow Mistral d'analyse d'incidents, déployable séparément sous le nom `incident-analysis-template` (l'exemple déployé `examples/mistral-workflows/` est inchangé) ;
  - `temporal-workflow` : squelette d'orchestration Temporal (workflow + activités d'appel au cœur, approbation par signal, serveur local en Compose).
- Générateur de projet `scripts/generate-project.py` (bibliothèque standard uniquement) : instancie un squelette en choisissant ses briques — backend seul (défaut), backend + frontend, serveur MCP seul, worker seul (squelette autonome généré), documentation seule — plus la sélection optionnelle de templates (`--templates`, ou `all`). Manifeste `.agentique-generated.json` et README de démarrage dans le projet généré ; gardes : refus d'une cible non vide sans `--force`, refus de générer dans le dépôt source, exclusion des artefacts de build et de tout fichier `.env` réel. Le générateur est générique : aucun cas d'usage métier n'y est codé.
- Tests racine (`tests/`, bibliothèque standard) : contrats structurels des 8 templates (documentation, configuration, tests présents, aucun marqueur `<redacted>`, aucun secret évident) et tests du générateur (chaque combinaison générée en dossier temporaire, fichiers produits vérifiés).
- Documentation : module « Templates et générateur de projet », ADR-0008 (frontière cœur/templates : la spécificité produit hors du cœur), section README dédiée, feuille de route et index mis à jour.

### Modifié

- Version du backend portée à `0.7.0` (`backend/app/main.py`, `backend/app/api/system.py`, `backend/pyproject.toml`) ; aucun changement d'API, de comportement du cœur ni de la pile Docker racine.

### Validation

- Tests racine : 16 tests verts (contrats des templates + générateur, toutes combinaisons générées en dossiers temporaires).
- Tests de contrat des templates : 40 tests verts au total (adaptateurs vectoriels contre transports/connexions factices, gardes d'approbation des serveurs MCP contre clients factices, structures LangGraph/LangChain/Mistral/Temporal par AST et compilation).
- Backend : 83 tests verts (unitaires + intégration), ruff et mypy propres, y compris l'assertion de version mise à jour ; serveur MCP du cœur : 4 tests verts. Frontend et workflows CI inchangés.
- Vérification octet par octet : aucun marqueur `<redacted>` dans les `docker-compose.yml` et `.env.example` créés ou touchés (racine inchangée, templates contrôlés par les tests de contrat).

### Limites connues

- Les templates sont des squelettes de branchement : leurs tests de contrat vérifient structure et gardes sans infrastructure réelle (pas de Qdrant/PostgreSQL/Airflow/Temporal/Mistral démarrés en CI) ; les moteurs et durcissements de production restent à la charge de l'équipe qui les adopte.
- Les adaptateurs vectoriels des templates ne sont pas enregistrés dans `build_vector_store` du cœur : le branchement (copie + enregistrement + `VECTOR_STORE`) est une étape manuelle documentée dans chaque README, le repli mémoire du cœur reste le défaut.
- Le générateur copie l'état courant du dépôt ; il ne met pas à jour un projet déjà généré et ne gère pas les migrations entre versions.
- Le worker généré scrute l'API du cœur (scrutation HTTP) ; la consommation directe de la file distribuée Redis reste le patron des workers internes du backend.

## [0.6.0] — 2026-12-25

Branche : `release/v0.6.0`. Voix serveur, MCP officiel et qualité.

### Ajouté

- Voix serveur : ports `AsrProvider`/`TtsProvider` (`backend/app/voice.py`) avec adaptateurs `stub` (double de démonstration explicitement étiqueté `is_stub`, WAV de silence valide pour le TTS), `command` (moteur externe par stdin/stdout — point d'extension documenté pour whisper/piper) et `disabled` (échec propre). Aucune dépendance lourde ajoutée au backend.
- Session vocale : nouveau message WebSocket `audio_turn` (audio base64 borné par `VOICE_AUDIO_MAX_BYTES`) transcrit côté serveur (`voice.transcript_final`), et synthèse de la réponse envoyée en `voice.audio` après le tour texte, sans jamais casser le tour en cas d'échec TTS. `GET /api/health` expose `voice` (asr, tts, transport).
- Serveur MCP officiel : processus séparé `mcp-server/` sur le SDK Python officiel `mcp` (FastMCP, transports stdio et streamable-http), consommant l'API REST du backend. Outils : `tools_list`, `rag_search`, `incident_analyze`, `tasks_list`, `task_get`, `task_submit` et `incident_approve_fix` — ce dernier protégé par une double garde (`AGENTIQUE_MCP_ALLOW_APPROVALS=true` côté serveur **et** `confirm=true` à l'appel). Authentification par jeton JWT alignée sur l'existant (`AGENTIQUE_API_TOKEN`). Service Compose optionnel derrière le profil `mcp` ; job CI dédié avec tests du protocole réel (transport mémoire du SDK).
- Évaluation qualité : harnais reproductible (`backend/app/evaluation.py`), jeu de scénarios versionné `evaluation/scenarios.json` (6 incidents, 3 questions RAG), métriques (taux de réussite, précision incidents, pertinence des citations, latences moyenne/p95), script `scripts/evaluate.py` avec rapport JSON et seuils planchers, test d'intégration anti-régression.
- Scans de sécurité en CI (nouveau job « Sécurité ») : `pip-audit` sur les dépendances Python (backend et serveur MCP), `npm audit --audit-level=high` dans le job frontend, `bandit` sur le code Python, `gitleaks` sur l'historique (configuration `.gitleaks.toml` : allowlist limitée aux valeurs de développement fictives marquées « fictif »).
- Documentation : modules « Voix serveur », « Serveur MCP officiel » et « Évaluation qualité », ADR-0007 (ports ASR/TTS, WebSocket maintenant, conception WebRTC différée), modules harness vocal et outils MCP mis à jour.

### Modifié

- Durcissement : la WebSocket vocale exige désormais le jeton JWT **avant acceptation** quand `AUTH_REQUIRED=true` (en-tête `Authorization` ou paramètre `token` ; fermeture `4401` sinon) — ferme la limite connue des v0.4.0/v0.5.0. Le frontend ajoute automatiquement le jeton stocké à l'URL WebSocket. Le tenant de la session vocale est positionné depuis l'utilisateur authentifié.
- `hashlib.md5` de l'embedding local passe `usedforsecurity=False` (dispersion d'index, pas un usage de sécurité) — finding bandit B324 corrigé à la source.

### Validation

- Nouveaux tests backend : fournisseurs vocaux (stub étiqueté, commande externe réelle, désactivé, inconnu rejeté), WebSocket authentifiée (refus sans jeton et avec jeton invalide, acceptation avec jeton valide, tenant), tour audio de bout en bout (transcription + synthèse WAV), évaluation (jeu versionné à 100 %, seuils). Backend : 83 tests, couverture 86 %.
- Serveur MCP : 4 tests (protocole réel via transport mémoire, double garde d'approbation, erreurs propres) ; vérification manuelle de bout en bout contre un backend réel (stdio) : découverte des 7 outils, `rag_search`, `incident_analyze`, `task_submit`, `tasks_list` et refus de l'approbation sans opt-in.
- Évaluation : 9 scénarios, réussite 100 % (incidents 100 %, RAG 100 %), latence moyenne 0,4 ms en processus.
- Scans : `pip-audit` sans vulnérabilité connue sur les deux jeux de dépendances ; `bandit` à zéro finding ; `gitleaks` sans fuite sur l'arbre source.

### Limites connues

- Aucun moteur de parole réel n'est embarqué : sans moteur externe branché sur l'adaptateur `command`, l'ASR/TTS serveur restent le stub étiqueté. Pas de WebRTC (conception dans l'ADR-0007), pas de VAD ni de streaming audio.
- Le serveur MCP n'expose ni ressources ni prompts MCP ; l'approbation via MCP reste désactivée par défaut.
- L'évaluation couvre les moteurs locaux déterministes et les documents amorcés ; elle ne note pas les réponses d'un LLM externe.
- Une tâche dont le processus meurt pendant le traitement n'est toujours pas reprise automatiquement ; pas de récupération de mot de passe.

## [0.5.0] — 2026-12-24

Branche : `release/v0.5.0`. Montée en charge : file distribuée, quotas, cache et RAG hybride.

### Ajouté

- File de tâches distribuée derrière le port `TaskQueue` : adaptateur mémoire par défaut, adaptateur Redis dès que `REDIS_URL` est définie. Réservation atomique par `BLMOVE` vers une liste de traitement par worker (aucun double traitement), `ack`/`requeue` explicites, profondeur exposée en métrique. Workers horizontaux : plusieurs processus backend peuvent partager la file et la base, une tâche absente de la mémoire locale est rechargée depuis la base.
- Quotas par organisation : `QUOTA_MAX_QUEUED_PER_ORG` (défaut 100, rejet HTTP 429 explicite avec `Retry-After` à la soumission) et `QUOTA_MAX_CONCURRENT_PER_ORG` (défaut 10, la tâche repart en file tant que le quota est atteint) ; compteurs Prometheus `agentique_task_quota_rejections_total` et section `runtime.quotas` du snapshot d'observabilité. 0 = illimité.
- Propagation du tenant dans les workers : événements et audit portent l'organisation et l'utilisateur de la tâche exécutée, quel que soit le processus exécutant.
- Cache des recherches RAG et des résultats d'outils en lecture (Redis ou mémoire) : clé de recherche versionnée par l'index (invalidation naturelle à l'ajout de document), invalidation par préfixe pour les outils, TTL `CACHE_TTL_SECONDS`, désactivation par `CACHE_ENABLED=false`, métriques `agentique_cache_total`.
- RAG hybride : ports `Embedder` et `VectorStore`, adaptateur d'embedding local déterministe par hachage (aucune dépendance externe) et magasin vectoriel mémoire ; score combiné `RAG_HYBRID_ALPHA * lexical + (1 - alpha) * vectoriel` (défaut 0,5), scores détaillés exposés dans les résultats ; adaptateurs pgvector et Qdrant documentés contre le même port. Tokenisation extraite dans `app/tokenization.py`.
- Filtrage des fragments RAG par organisation (API, outils et tâches), fermant une limite connue de la v0.4.0.
- Test de charge reproductible : test d'intégration (40 tâches, 4 workers, débit et latences mesurés) et script autonome `scripts/load-test.py` contre un serveur réel, avec cible documentée.
- Documentation : module « Montée en charge », ADR-0006, module RAG réécrit ; `GET /api/health` expose le backend de file (`queue`) et la version 0.5.0.

### Validation

- Nouveaux tests : file mémoire et file Redis (réservation exclusive entre workers, `BLMOVE` vérifié aussi contre un faux serveur Redis complet), quotas (rejet à la soumission, sérialisation par la concurrence, organisations indépendantes), propagation du tenant dans les événements des workers, embeddings (déterminisme, proximité), magasin vectoriel (filtrage par organisation), recherche hybride et isolation des fragments entre organisations via l'API authentifiée, cache (hit, invalidation par version d'index, désactivation, outils en lecture seuls), rejet HTTP 429 via l'API, charge intégrée.
- Charge réelle locale : 60 tâches de 0,2 s, 4 workers, file mémoire — 3,7 s au total (≈ 16 tâches/s), 0 échec, latence de soumission p50 22 ms.

### Limites connues

- Une tâche dont le processus meurt pendant le traitement reste dans la liste de traitement de son worker (visible dans Redis, rejouable manuellement) ; pas de reprise automatique des réservations expirées.
- Les événements restent diffusés aux abonnés WebSocket du processus exécutant ; pas de diffusion inter-processus.
- L'embedding local par hachage capture la proximité lexicale, pas la sémantique d'un modèle d'embeddings ; les adaptateurs pgvector/Qdrant sont documentés, non livrés.
- WebSocket vocal sans jeton (durcissement prévu en v0.6.0) ; pas de récupération de mot de passe.

## [0.4.0] — 2026-12-24

Branche : `release/v0.4.0`. Persistance et authentification multi-utilisateur.

### Ajouté

- Persistance PostgreSQL (Docker) / SQLite (local et tests) via SQLAlchemy : sessions, tâches, événements, audit, incidents et documents RAG survivent à un redémarrage ; mode mémoire conservé sans `DATABASE_URL`.
- Migrations de schéma versionnées (`0001_initial`) consignées dans `schema_migrations`.
- Redis optionnel pour le cache et les verrous, avec repli mémoire automatique ; services `postgres` et `redis` ajoutés à Docker Compose (stack complète par défaut conservée).
- Authentification : inscription créant une organisation et son admin, connexion JWT HS256, mots de passe PBKDF2-HMAC-SHA256 salés, rôles `admin`/`user`, création d'utilisateurs par un admin, compte d'amorçage `BOOTSTRAP_ADMIN_*`.
- Isolation multi-tenant : lectures filtrées par organisation, identifiants étrangers en 404.
- API `/api/auth/*` (config, register, login, me, users) ; `AUTH_REQUIRED` activé par défaut dans Docker Compose, désactivé en local pour préserver la démonstration.
- Frontend : écran de connexion / création d'organisation, jeton transmis en `Authorization: Bearer`, affichage de l'utilisateur et déconnexion.
- Documentation : module « Persistance et authentification » et ADR-0005.

### Validation

- Nouveaux tests : hachage et JWT, rôles, isolation entre organisations, migrations idempotentes, protection des endpoints (401/403), reprise complète après redémarrage sur la même base.
- Suite complète relancée : backend, frontend, lint, types et build (voir la release GitHub pour les chiffres).

### Corrigé

- Échec du smoke test Docker en CI : le backend bouclait sur `password authentication failed` contre PostgreSQL. Le `DATABASE_URL` du backend est désormais construit dans Docker Compose à partir des mêmes variables `POSTGRES_*` que le service `postgres` (source unique de vérité des identifiants), le healthcheck PostgreSQL vérifie une connexion TCP authentifiée (et plus seulement `pg_isready`, qui répond dès la phase d'initialisation), et le backend réessaie la connexion initiale en cas d'échec transitoire au démarrage (les refus d'authentification restent fatals immédiatement).
- Cause racine de la persistance de l'échec CI après ce premier correctif : les lignes `JWT_SECRET`, `BOOTSTRAP_ADMIN_PASSWORD` et `POSTGRES_PASSWORD` de `docker-compose.yml` (et les lignes correspondantes de `.env.example`) contenaient le marqueur littéral `<redacted>` à la place des expressions d'interpolation `${...:-...}` — le conteneur PostgreSQL utilisait donc ce marqueur comme mot de passe, différent de celui du `DATABASE_URL` construit pour le backend. Valeurs par défaut fictives restaurées depuis les sources documentées du dépôt (README, `backend/app/config.py`, expression déjà présente dans le `DATABASE_URL` Compose). Garde-fou ajouté au smoke test : les empreintes SHA-256 des identifiants PostgreSQL résolus (service `postgres` et `DATABASE_URL` du backend) sont comparées dès `docker compose config`, avec échec immédiat et explicite en cas de divergence au lieu d'un timeout de 240 s.

### Limites connues

- WebSocket vocal sans jeton pour l'instant ; propagation du tenant dans les workers et filtrage RAG par organisation au niveau des fragments prévus ensuite (v0.5.0/v0.6.0).
- Pas de récupération de mot de passe ni de vérification d'e-mail.

## [0.3.1] — 2026-12-24

Branche : `release/v0.3.1`. Pull request #16 fusionnée dans `main` après CI verte ; release GitHub publiée.

### Ajouté

- Worker `incident-analysis` déployable en managed deployment Mistral (Dockerfile, entrypoint, workflows) dans `examples/mistral-workflows/`.
- Validation réelle : déploiement `agentique-lab-incident-analysis` actif, exécution de test terminée en `COMPLETED` avec le signal `human_approval` accepté et aucune action externe appliquée.

### Corrigé

- Bug de tracing du SDK Mistral : `custom_tracing_attributes` retiré de l'exécution ; la corrélation passe par `call_context` et `X-Correlation-ID`.

## [0.3.0] — 2026-12-24

Branche : `release/v0.3.0`. Pull request #15 fusionnée dans `main` après CI verte ; release GitHub publiée. Limite consignée : l'exécution Mistral Workflows réelle et la vérification dans le dashboard Mistral restent à faire séparément.

### Ajouté

- Port `WorkflowProvider` séparé du domaine, adaptateur local par défaut et adaptateur HTTP Mistral Workflows injectable.
- Workflow d'incident data : diagnostic structuré, correctif proposé, validation humaine par signal, annulation et aucune action externe appliquée.
- API `/api/workflows/*` : statut, démarrage, lecture, approbation et annulation.
- `execution_id` déterministe via `idempotency_key`, corrélation propagée et logs bruts non envoyés au fournisseur distant.
- Configuration par variables d'environnement, timeouts et retries prudents, repli local explicite sans clé ou en cas d'erreur au démarrage.
- Squelette worker `incident-analysis` dans `examples/mistral-workflows/`.
- Documentation Mistral Workflows, orchestrateurs, changelog, ADR et processus de release.

### Validation

- Tests unitaires et d'intégration avec mocks HTTP : succès, approbation, annulation, erreur API, timeout, idempotence et repli local.
- Clé Mistral enregistrée dans le stockage sécurisé Muse et API Mistral de base vérifiée par appels réels le 24 décembre 2026.
- Reste à vérifier séparément : worker enregistré, exécution Mistral Workflows réelle, signal d'approbation et dashboard Mistral.

## [0.2.0] — 2026-12-24

Branche : `release/v0.2.0`. Pull request #14 fusionnée dans `main` après CI verte ; release GitHub publiée.

### Ajouté

- Stack d'observabilité démarrée **par défaut** dans Docker Compose, sans profil optionnel :
  - Grafana, outil principal de visualisation, avec datasources et dashboard provisionnés ;
  - Prometheus pour les métriques ;
  - Loki et Alloy pour les logs ;
  - Tempo et OpenTelemetry Collector pour les traces.
- Logs backend structurés en JSON, avec contexte `request_id`, `correlation_id`, `session_id` et `task_id`, sans prompts, documents, logs bruts ni secrets.
- Middleware HTTP : identifiant de requête propagé, durée, statut, route et span.
- Endpoint `/metrics` au format Prometheus : HTTP, tâches et retries, appels LLM, outils, WebSocket, workers et file, histogrammes de latence, cardinalité bornée.
- Endpoint `/api/observability` : compteurs, erreurs, latences moyenne et p95, état des workers et de la file, état du tracing.
- Traces OpenTelemetry sur HTTP, tâches, outils, LLM, incidents et RAG ; export OTLP vers le Collector et Tempo en Docker, repli propre hors Docker.
- Panneau « Santé du harness » dans le frontend React.
- Smoke test Docker étendu : API, `/metrics`, snapshot d'observabilité, frontend, Prometheus, Grafana, Loki, Tempo, Alloy, Collector et scrape Prometheus.

### Tests

- 48 tests automatisés : 21 unitaires backend, 10 d'intégration backend, 8 unitaires/services frontend, 9 de composants frontend, plus le smoke test Docker en CI.
- Couverture backend : 87,59 %, au-dessus du seuil de 80 %.
- CI verte : backend, frontend et smoke test Docker réussis.

## [0.1.0] — 2026-12-24

Branche : `release/v0.1.0`. Première version publique du prototype.

### Ajouté

- Backend Python/FastAPI modulaire : routes, services métier, modèles Pydantic, orchestrateur `asyncio` avec workers, file de tâches, progression, annulation, retries, timeouts, corrélations, événements et audit.
- Agent d'analyse d'incidents data : signatures PySpark/Spark et cloud, preuves, confiance, cause probable, correctif proposé, plan de validation et approbation humaine.
- Harness vocal : WebSocket, réponse segmentée, interruption, tâche longue en arrière-plan, dictée et synthèse via Web Speech API lorsque le navigateur les fournit, repli texte.
- RAG local : ingestion texte/Markdown, découpage, index TF-IDF, recherche, scores, provenance et citations.
- Registre d'outils de type MCP : schémas JSON, permissions lecture/écriture, approbation obligatoire pour l'outil sensible et traces. Ce n'est pas encore un serveur MCP officiel complet.
- Adaptateur Mistral AI optionnel, côté backend uniquement, avec mode local par défaut et repli explicite si la clé est absente ou en cas d'erreur.
- Frontend React/Vite : panneaux architecture, voix, tâches, incidents, RAG, outils et événements ; interface française responsive.
- Dockerfiles backend/frontend et `docker-compose.yml`.
- GitHub Actions : CI backend et frontend, smoke test Docker, publication des images GHCR, release sur tag avec archive source et `SHA256SUMS.txt`, Dependabot, templates d'issues et de pull request.
- Documentation : README détaillé et schématisé, architecture et documentation par module.
- Observabilité de base : journal d'événements, journal d'audit, identifiants de corrélation et endpoint `/api/health`.

### Tests

- 41 tests automatisés : 18 unitaires backend, 9 d'intégration API/WebSocket, 7 unitaires/services frontend, 7 de composants frontend, plus le smoke test Docker en CI.
- Couverture backend : 89,25 %, au-dessus du seuil de 80 %.
- CI et publication des images GHCR vérifiées sur GitHub.

### Limites connues

- État en mémoire, un seul processus, pas de persistance ni d'authentification multi-utilisateur.
- RAG TF-IDF lexical, sans embeddings sémantiques.
- Voix navigateur plutôt que WebRTC/ASR/TTS serveur.
- Registre d'outils inspiré de MCP, pas encore serveur MCP officiel.
- Appel Mistral réel à tester avec une clé enregistrée de façon sécurisée.
- Pas encore de test E2E navigateur complet type Playwright.

[Non publié]: https://github.com/DieuMerciKIMPOLO/agentique-lab/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/DieuMerciKIMPOLO/agentique-lab/releases/tag/v0.3.0
[0.2.0]: https://github.com/DieuMerciKIMPOLO/agentique-lab/releases/tag/v0.2.0
[0.1.0]: https://github.com/DieuMerciKIMPOLO/agentique-lab/releases/tag/v0.1.0
