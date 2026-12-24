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
