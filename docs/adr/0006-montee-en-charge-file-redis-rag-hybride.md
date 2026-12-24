# ADR-0006 — Montée en charge : file Redis à réservation, quotas par organisation, RAG hybride

- Statut : Accepté
- Date : 2026-12-24
- Version concernée : v0.5.0

## Contexte

La v0.4.0 a rendu l'état durable et multi-tenant, mais l'exécution restait
mono-processus : file `asyncio` en mémoire, workers limités à un seul
processus, aucun garde-fou contre une organisation qui saturerait la file,
recherche RAG purement lexicale et non filtrée par organisation au niveau
des fragments, événements des workers rattachés au tenant local.

## Décision

1. **File distribuée derrière un port** (`app/task_queue.py`) : adaptateur
   mémoire par défaut ; adaptateur Redis dès que `REDIS_URL` est définie.
   La distribution repose sur une **réservation atomique** : `BLMOVE`
   déplace l'identifiant de la file vers une liste de traitement propre au
   worker, `ack` l'en retire. Deux workers ne traitent donc jamais la même
   tâche, et plusieurs processus backend peuvent partager la file
   (la tâche est rechargée depuis la base si elle n'est pas en mémoire
   locale).
2. **Quotas par organisation** dans l'orchestrateur : file d'attente
   maximale (rejet HTTP 429 explicite à la soumission) et concurrence
   maximale (la tâche repart en fin de file tant que le quota de
   l'organisation est atteint). Compteurs exposés en métriques Prometheus
   et dans le snapshot d'observabilité.
3. **Propagation du tenant dans les workers** : le contexte d'exécution
   d'une tâche est positionné sur l'organisation de la tâche ; événements
   et audit portent donc le bon tenant quel que soit le processus.
4. **RAG hybride derrière deux ports** (`Embedder`, `VectorStore`) :
   défaut local sans dépendance externe (embedding par hachage
   déterministe, magasin mémoire à recherche exhaustive), score combiné
   `alpha * lexical + (1 - alpha) * vectoriel`, filtrage des fragments
   par organisation. Les adaptateurs pgvector et Qdrant sont documentés
   contre le même port, non livrés.
5. **Cache** (recherches RAG, outils en lecture) sur le cache existant
   Redis/mémoire : clé versionnée par l'index RAG (invalidation naturelle
   à l'ajout de document), TTL configurable, désactivable.

## Conséquences

- La montée en charge horizontale devient possible sans changer le cœur :
  `WORKER_COUNT` par processus, ou plusieurs processus sur la même file
  Redis et la même base.
- Une tâche dont le processus meurt en cours de traitement reste dans la
  liste de traitement de son worker (visible dans Redis) ; la reprise
  automatique des réservations expirées est un chantier ultérieur.
- Les événements restent diffusés aux abonnés WebSocket du processus qui
  exécute la tâche ; la diffusion inter-processus n'est pas couverte.
- L'embedding par hachage est un défaut pédagogique : il capture la
  proximité lexicale, pas la sémantique profonde d'un vrai modèle
  d'embeddings. Le port permet de le remplacer sans toucher au RAG.

## Alternatives écartées

- **Celery/RQ/Temporal comme file par défaut** : dépendance lourde et
  modèle d'exécution éloigné de l'orchestrateur maison (ADR-0001) ; le
  port `TaskQueue` laisse la porte ouverte sans l'imposer.
- **Verrouillage par tâche dans la base** (polling SQL) : plus lent et
  plus verbeux que la réservation Redis, pour un bénéfice nul à cette
  échelle.
- **Embeddings distants par défaut** (API Mistral/OpenAI) : clé API et
  réseau requis pour la démonstration, contraires au principe « local
  d'abord » du projet.
