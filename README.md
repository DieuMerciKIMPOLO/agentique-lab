# agentique-lab

[![CI](https://github.com/DieuMerciKIMPOLO/agentique-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/DieuMerciKIMPOLO/agentique-lab/actions/workflows/ci.yml)
[![Images Docker](https://github.com/DieuMerciKIMPOLO/agentique-lab/actions/workflows/docker-publish.yml/badge.svg)](https://github.com/DieuMerciKIMPOLO/agentique-lab/actions/workflows/docker-publish.yml)
[![Licence MIT](https://img.shields.io/badge/licence-MIT-green.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](backend/pyproject.toml)
[![React](https://img.shields.io/badge/React-18-61dafb.svg)](frontend/package.json)

**agentique-lab** est un prototype open source, en français, qui réunit trois briques d'agentique dans une application démontrable de bout en bout :

1. **un agent d'analyse d'incidents data** pour des logs PySpark/Spark et cloud ;
2. **un harness d'agent vocal** qui sépare la conversation temps réel des tâches longues asynchrones ;
3. **une boîte à outils RAG et outils de type MCP** avec citations, permissions et approbation humaine.

Le projet fonctionne **sans clé API** grâce à un mode local déterministe. Une intégration **Mistral AI optionnelle**, uniquement côté backend, permet ensuite de tester un vrai LLM. La branche v0.3.0 ajoute aussi un adaptateur **Mistral Workflows** pour le workflow d'incident avec validation humaine, avec repli local explicite. Depuis la v0.4.0, l'état peut être **persisté** (PostgreSQL en Docker, SQLite en local) et l'API supporte une **authentification multi-utilisateur** avec rôles et organisations isolées — voir [Persistance et authentification](docs/modules/persistance-auth.md). La v0.5.0 ajoute la **montée en charge** : file de tâches Redis partagée entre workers, quotas par organisation, cache et RAG hybride (TF-IDF + embeddings) filtré par organisation — voir [Montée en charge](docs/modules/montee-en-charge.md). La v0.6.0 ajoute la **voix serveur** (ports ASR/TTS), le **serveur MCP officiel** et un **harnais d'évaluation qualité** — voir [Voix serveur](docs/modules/voix-serveur.md), [Serveur MCP officiel](docs/modules/serveur-mcp.md) et [Évaluation qualité](docs/modules/evaluation.md). Sans configuration, le mode mémoire et sans mot de passe de la démonstration reste le comportement par défaut.

> Ce prototype décrit et implémente une architecture générale et pédagogique. Il ne reproduit pas l'implémentation interne de Muse, Meta ou d'un autre produit propriétaire.

## Sommaire

- [Vision](#vision)
- [Fonctionnalités](#fonctionnalités)
- [Architecture en un coup d'œil](#architecture-en-un-coup-dœil)
- [Les deux boucles](#les-deux-boucles)
- [Arborescence](#arborescence)
- [Prérequis](#prérequis)
- [Démarrage rapide avec Docker Compose](#démarrage-rapide-avec-docker-compose)
- [Démarrage local sans Docker](#démarrage-local-sans-docker)
- [Configurer Mistral AI](#configurer-mistral-ai)
- [Mistral Workflows v0.3.0](#mistral-workflows-v030)
- [Observabilité avec Grafana](#observabilité-avec-grafana)
- [Variables d'environnement](#variables-denvironnement)
- [Exemples d'utilisation](#exemples-dutilisation)
- [API REST et WebSocket](#api-rest-et-websocket)
- [Tests et qualité](#tests-et-qualité)
- [CI/CD GitHub Actions](#cicd-github-actions)
- [Sécurité](#sécurité)
- [Limites actuelles](#limites-actuelles)
- [Templates et générateur](#templates-et-générateur)
- [Cas d'usage](#cas-dusage)
- [Feuille de route](#feuille-de-route)
- [Contribution](#contribution)
- [Licence](#licence)

## Vision

Beaucoup de démonstrations d'agents montrent un modèle qui répond, mais pas le système complet autour du modèle : sessions, événements, files de tâches, outils, permissions, preuves, approbations, erreurs et observabilité.

`agentique-lab` rend ces mécanismes visibles et manipulables. L'objectif est de fournir une base claire pour apprendre, expérimenter et construire ensuite trois produits plus spécialisés :

- un copilote d'incidents data fiable et auditable ;
- un harness vocal capable de lancer des travaux longs sans bloquer la conversation ;
- une boîte à outils RAG/MCP réutilisable par des développeurs.

Le principe directeur est simple : **le modèle propose, le harness contrôle, l'humain approuve les actions sensibles**.

## Fonctionnalités

### Agent d'incidents data

- Analyse de logs PySpark/Spark, schéma, stockage cloud et connectivité.
- Règles déterministes transparentes, sans LLM obligatoire.
- Diagnostic structuré : catégorie, cause probable, preuves extraites, confiance, correctif proposé et plan de validation.
- Alternatives lorsqu'un log correspond à plusieurs signatures.
- Enrichissement Mistral optionnel, avec repli local explicite.
- Approbation ou rejet humain avant toute action.
- Exemples intégrés : OOM executor, colonne absente, accès refusé.

### Harness vocal et tâches asynchrones

- Session conversationnelle et WebSocket temps réel.
- Tour vocal simulé par texte, dictée navigateur si Web Speech API est disponible, synthèse vocale navigateur optionnelle.
- Réponse segmentée en streaming.
- Interruption d'une réponse en cours.
- Lancement d'une tâche longue en arrière-plan sans bloquer la conversation.
- File `asyncio`, workers, progression, annulation, retries limités et timeouts.
- Identifiants de corrélation, événements et journal d'audit.

### RAG local

- Ingestion de texte et Markdown.
- Découpage en fragments avec recouvrement.
- Index TF-IDF local, sans base vectorielle ni service externe.
- Recherche avec score, extrait, titre, source et identifiant de fragment.
- Réponse extractive locale ou synthèse Mistral optionnelle.
- Citations conservées dans les deux modes.

### Outils de type MCP

- Registre d'outils avec description, schéma d'entrée JSON, permission `read`/`write` et exigence d'approbation.
- Outils fournis : `rag.search`, `incident.analyze`, `tasks.summary`, `incident.approve_fix`.
- Refus explicite d'un outil sensible sans approbation.
- Traces d'invocation dans l'audit et les événements.

> Le registre est **inspiré de MCP** et porte le contrat métier. Depuis la v0.6.0, un **serveur MCP officiel** séparé (SDK `mcp`, dossier `mcp-server/`) l'expose aux clients externes via l'API REST — voir [docs/modules/serveur-mcp.md](docs/modules/serveur-mcp.md).

### Observabilité complète

- **Grafana** comme outil principal de visualisation, dashboard provisionné.
- **Prometheus** scrape les métriques HTTP, tâches, LLM, outils, WebSocket et workers.
- **Loki + Alloy** collectent les logs JSON du backend.
- **Tempo + OpenTelemetry Collector** reçoivent les traces HTTP, tâches, outils, LLM, incidents et RAG.
- Panneau React « Santé du harness » pour la vue immédiate, `/metrics` pour Prometheus et `/api/observability` pour le JSON.

### Mistral Workflows (v0.3.0)

- Port `WorkflowProvider` séparé du domaine incident.
- Adaptateur local par défaut, sans réseau ni clé.
- Adaptateur HTTP Mistral Workflows injectable et testé par mocks : démarrage, statut, signal d'approbation et annulation.
- `execution_id` déterministe via `idempotency_key`, corrélation propagée, logs bruts non envoyés au fournisseur distant.
- Squelette worker `incident-analysis` dans `examples/mistral-workflows/`.
- Test API Mistral de base déjà vérifié dans l'environnement Muse ; exécution Workflows réelle et dashboard Mistral restent à vérifier séparément, limite explicitement consignée dans la release v0.3.0.

Guide complet : [docs/modules/mistral-workflows.md](docs/modules/mistral-workflows.md).

### Interface React

- Tableau de bord français et responsive.
- Schéma visuel des deux boucles.
- Panneaux fonctionnels voix, tâches, incidents, RAG, outils, observabilité et événements.
- États de chargement et d'erreur, libellés accessibles et navigation au clavier de base.

## Architecture en un coup d'œil

```mermaid
flowchart TB
    subgraph Client["Client React"]
        UI["Tableau de bord"]
        Speech["Web Speech API<br/>dictée et synthèse optionnelles"]
    end

    subgraph Backend["Backend Python / FastAPI"]
        API["API REST"]
        WS["WebSocket de session"]
        Harness["Orchestrateur / harness<br/>sessions, événements, audit"]
        Queue["File asyncio"]
        Workers["Workers"]
        Incidents["Service incidents"]
        Rag["Service RAG"]
        Tools["Registre d'outils<br/>permissions et approbations"]
        Llm["Adaptateur LLM"]
    end

    subgraph Providers["Fournisseurs LLM"]
        Local["Mode local déterministe<br/>par défaut"]
        Mistral["Mistral AI<br/>optionnel, backend uniquement"]
    end

    UI --> API
    UI <--> WS
    Speech --> UI
    API --> Harness
    WS --> Harness
    Harness --> Queue --> Workers
    Workers --> Incidents
    Workers --> Rag
    Workers --> Tools
    API --> Incidents
    API --> Rag
    API --> Tools
    Incidents --> Llm
    Rag --> Llm
    WS --> Llm
    Llm --> Local
    Llm -.-> Mistral
    Workers -->|événements de progression et résultat| Harness
    Harness -->|événements temps réel| WS
```

### Responsabilités

| Couche | Rôle | Exemples |
|---|---|---|
| Interface | Présenter, saisir, approuver, interrompre | composants React, hooks, service API |
| API | Valider les entrées et exposer les contrats | routes FastAPI, modèles Pydantic, WebSocket |
| Harness | Coordonner sessions, tâches, événements et audit | orchestrateur, store, workers |
| Services métier | Appliquer les règles du domaine | incidents, RAG, voix |
| Adaptateurs | Isoler les dépendances externes | LLM local, Mistral HTTP |
| Outils | Exposer des capacités contrôlées | schémas, permissions, approbations |

## Les deux boucles

### Boucle conversationnelle temps réel

```mermaid
sequenceDiagram
    participant U as Utilisateur
    participant R as React
    participant W as WebSocket
    participant H as Harness
    participant L as LLM local ou Mistral

    U->>R: Parle ou saisit un message
    R->>W: voice_turn(text, launch_task)
    W-->>R: voice.transcript_partial
    W->>H: Publie voice.turn_received
    W->>L: Demande une réponse courte
    L-->>W: Texte de réponse
    loop Pour chaque segment
        W-->>R: voice.response_segment
    end
    W-->>R: voice.response_complete
    opt Interruption
        U->>R: Clique sur Interrompre
        R->>W: interrupt
        W-->>R: voice.interrupted
    end
```

### Boucle asynchrone

```mermaid
sequenceDiagram
    participant R as React
    participant H as Harness
    participant Q as File asyncio
    participant W as Worker
    participant S as Service métier

    R->>H: Crée une tâche ou la lance depuis la voix
    H-->>R: task.queued + correlation_id
    H->>Q: Ajoute l'identifiant de tâche
    Q->>W: Distribue la tâche
    W-->>H: task.started
    W->>S: Exécute incident, RAG ou démo longue
    S-->>W: Progression
    W-->>H: task.progress
    alt Succès
        S-->>W: Résultat structuré
        W-->>H: task.completed
    else Erreur transitoire
        W-->>H: task.retrying
    else Annulation
        R->>H: cancel
        H-->>R: task.cancelled
    end
    H-->>R: Événement temps réel
```

La documentation détaillée se trouve dans [docs/architecture.md](docs/architecture.md).

## Arborescence

```text
agentique-lab/
├── backend/
│   ├── app/
│   │   ├── api/              # Routes REST et WebSocket, une responsabilité par fichier
│   │   ├── services/         # Incidents, RAG et voix
│   │   ├── config.py         # Configuration par variables d'environnement
│   │   ├── handlers.py       # Liaison types de tâches -> services
│   │   ├── incidents.py      # Règles déterministes et exemples
│   │   ├── llm.py            # Adaptateurs local et Mistral
│   │   ├── main.py           # Assemblage FastAPI uniquement
│   │   ├── middleware.py     # Request ID, durée et métriques HTTP
│   │   ├── models.py         # Contrats Pydantic
│   │   ├── observability.py  # Logs JSON, métriques, traces, snapshot
│   │   ├── orchestrator.py   # File, workers, retries, timeouts, annulation
│   │   ├── rag.py            # Découpage et index TF-IDF
│   │   ├── state.py          # Conteneur de dépendances
│   │   ├── store.py          # Sessions, événements et audit en mémoire
│   │   ├── tool_factory.py   # Déclaration des outils fournis
│   │   └── tools.py          # Registre et contrôle d'approbation
│   ├── tests/
│   │   ├── unit/             # Incidents, RAG, outils, orchestrateur, Mistral mocké
│   │   └── integration/      # API REST et WebSocket via TestClient
│   ├── Dockerfile
│   ├── pyproject.toml
│   └── requirements*.txt
├── frontend/
│   ├── src/
│   │   ├── components/       # Panneaux UI spécialisés
│   │   ├── hooks/            # Données et WebSocket
│   │   ├── services/         # Client API
│   │   ├── lib/              # Fonctions pures et tests unitaires
│   │   ├── test/             # Setup Testing Library
│   │   ├── App.jsx           # Composition de la page
│   │   └── styles.css
│   ├── Dockerfile
│   ├── nginx.conf
│   └── package.json
├── docs/
│   ├── architecture.md
│   └── modules/              # Documentation par domaine
├── examples/                 # Logs et document de démonstration
├── observability/            # Prometheus, Loki, Tempo, Collector, Grafana provisionné
├── templates/                # Squelettes prêts à brancher (v0.7.0) : vecteurs, MCP produit, orchestrateurs
├── use-cases/                # Cas d'usage construits par-dessus le cœur (v0.8.0) : spark-logs (Jupyter/Spark)
├── tests/                    # Contrats des templates, des cas d'usage et tests du générateur (bibliothèque standard)
├── scripts/
│   ├── generate-project.py   # Générateur de projet à briques optionnelles (v0.7.0)
│   └── smoke-test.sh         # Stack complète + vérifications app/observabilité
├── .github/
│   ├── workflows/            # CI, publication GHCR, release
│   ├── ISSUE_TEMPLATE/
│   └── dependabot.yml
├── docker-compose.yml
├── .env.example
├── CONTRIBUTING.md
├── SECURITY.md
└── README.md
```

## Prérequis

### Avec Docker

- Docker Engine ou Docker Desktop ;
- Docker Compose v2 (`docker compose`).

### Sans Docker

- Python 3.11 ou supérieur ;
- Node.js 20 ou supérieur, npm 10 ou supérieur ;
- un navigateur moderne. La dictée vocale dépend du navigateur ; le mode texte fonctionne partout.

## Démarrage rapide avec Docker Compose

```bash
git clone https://github.com/DieuMerciKIMPOLO/agentique-lab.git
cd agentique-lab
cp .env.example .env
docker compose up --build
```

Ouvrez ensuite :

- interface : <http://localhost:8080>
- **Grafana (observabilité)** : <http://localhost:3000> (`admin` / `admin` en local, à changer)
- API : <http://localhost:8000/api/health>
- métriques : <http://localhost:8000/metrics>
- documentation OpenAPI : <http://localhost:8000/docs>
- Prometheus : <http://localhost:9090>

`docker compose up --build` démarre par défaut backend, frontend, Grafana,
Prometheus, Loki, Alloy, Tempo et OpenTelemetry Collector, plus **PostgreSQL**
et **Redis** depuis la v0.4.0. Prévoyez environ 4 Go de RAM libre. Détails,
ports, requêtes et désactivation propre :
[docs/modules/observabilite.md](docs/modules/observabilite.md).

Dans Docker, l'authentification est **activée par défaut** : connectez-vous
avec le compte d'amorçage de développement `admin@agentique-lab.dev` /
`admin-dev-fictif` (valeurs fictives, à remplacer via `BOOTSTRAP_ADMIN_EMAIL`
et `BOOTSTRAP_ADMIN_PASSWORD`), ou créez votre organisation depuis l'écran
de connexion. Détails : [docs/modules/persistance-auth.md](docs/modules/persistance-auth.md).

Arrêt :

```bash
docker compose down
```

Le mode local est actif par défaut. Aucune clé n'est nécessaire.

## Démarrage local sans Docker

### 1. Backend Python

Depuis la racine du dépôt :

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements-dev.txt
cd backend
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Vérification :

```bash
curl http://localhost:8000/api/health
```

### 2. Frontend React

Dans un second terminal :

```bash
cd frontend
npm ci
npm run dev
```

Ouvrez <http://localhost:5173>.

Si le backend écoute ailleurs :

```bash
VITE_API_URL=http://localhost:8000 npm run dev
```

`VITE_API_URL` est une variable publique de build. N'y placez jamais de secret.

## Configurer Mistral AI

Mistral est **optionnel**. Sans clé, le prototype reste entièrement utilisable en mode local.

### Obtenir une clé

1. Créez ou ouvrez votre compte sur la console Mistral AI.
2. Créez une clé API dans l'espace développeur.
3. Conservez-la dans un gestionnaire de secrets ou dans votre fichier `.env` local non commité.
4. Ne la collez jamais dans le frontend, une issue GitHub, une capture ou un log.

### Activer Mistral avec Docker Compose

Dans `.env` :

```dotenv
LLM_PROVIDER=mistral
MISTRAL_API_KEY=votre_cle_locale
MISTRAL_MODEL=mistral-small-latest
MISTRAL_BASE_URL=https://api.mistral.ai/v1
MISTRAL_TIMEOUT_SECONDS=20
```

Puis :

```bash
docker compose up --build
curl http://localhost:8000/api/health
```

La réponse de santé indique le fournisseur actif et le modèle, mais jamais la clé.

### Activer Mistral en local

```bash
export LLM_PROVIDER=mistral
export MISTRAL_API_KEY='votre_cle_locale'
export MISTRAL_MODEL='mistral-small-latest'
cd backend
uvicorn app.main:app --reload --port 8000
```

### Où Mistral est utilisé

| Fonction | Comportement |
|---|---|
| Incident | Enrichit le diagnostic structuré sans remplacer les preuves ni l'approbation |
| Harness vocal | Produit une réponse courte segmentée |
| RAG | Synthétise uniquement à partir des fragments cités |

Si la clé est absente, si Mistral renvoie une erreur ou si le timeout est atteint, le backend utilise le **repli local** et l'indique avec `fallback_used` et `fallback_reason`. Les retries sont limités aux erreurs transitoires pertinentes.

### Test manuel optionnel

```bash
curl -X POST http://localhost:8000/api/rag/answer \
  -H 'Content-Type: application/json' \
  -d '{"query":"Comment fonctionnent les workers ?","limit":3,"use_llm":true}'
```

Vérifiez `provider`, `model`, `fallback_used` et les citations. Les tests automatisés utilisent un transport HTTP simulé : ils ne font aucun appel réseau réel et ne demandent aucune clé.

## Mistral Workflows v0.3.0

Le workflow d'incident peut être démarré via l'adaptateur local ou via Mistral Workflows :

```bash
curl -X POST http://localhost:8000/api/workflows/incidents \
  -H 'Content-Type: application/json' \
  -d '{"title":"PySpark OOM","logs":"java.lang.OutOfMemoryError: Java heap space","idempotency_key":"incident-001"}'
```

Activation distante, après enregistrement du worker `incident-analysis` côté Mistral :

```dotenv
WORKFLOW_PROVIDER=mistral
MISTRAL_API_KEY=<secret backend uniquement>
MISTRAL_WORKFLOW_NAME=incident-analysis
MISTRAL_WORKFLOW_APPROVAL_SIGNAL=human_approval
```

Sans clé ou en cas d'erreur au démarrage, le backend utilise le repli local et l'indique explicitement. L'approbation humaine ne déclenche aucune action externe. Détails, mapping API et validation dashboard restante : [docs/modules/mistral-workflows.md](docs/modules/mistral-workflows.md).

## Observabilité avec Grafana

L’outil de visualisation principal est **Grafana** : <http://localhost:3000>.
Le dashboard `agentique-lab — Observabilité` et les datasources Prometheus,
Loki et Tempo sont provisionnés automatiquement au démarrage Docker.

- Métriques : Prometheus scrape `backend:8000/metrics` toutes les 15 secondes.
- Logs : Alloy envoie les logs JSON Docker du backend vers Loki.
- Traces : le backend envoie ses spans OpenTelemetry au Collector, qui les transmet à Tempo.
- Vue immédiate : panneau React « Santé du harness » alimenté par `/api/observability`.

Guide complet : [docs/modules/observabilite.md](docs/modules/observabilite.md).

## Variables d'environnement

| Variable | Défaut | Rôle |
|---|---:|---|
| `CORS_ORIGINS` | origines Vite locales | Origines frontend autorisées, séparées par des virgules |
| `WORKER_COUNT` | `2` | Nombre de workers asyncio, borné de 1 à 8 |
| `TASK_TIMEOUT_SECONDS` | `30` | Timeout par défaut d'une tâche |
| `LLM_PROVIDER` | `local` | `local` ou `mistral` |
| `MISTRAL_API_KEY` | vide | Secret backend uniquement |
| `MISTRAL_MODEL` | `mistral-small-latest` | Modèle Mistral à appeler |
| `MISTRAL_BASE_URL` | `https://api.mistral.ai/v1` | Base URL de l'API compatible chat completions |
| `MISTRAL_TIMEOUT_SECONDS` | `20` | Timeout HTTP Mistral |
| `WORKFLOW_PROVIDER` | `local` | `local` ou `mistral` |
| `MISTRAL_WORKFLOW_NAME` | `incident-analysis` | Nom du workflow distant enregistré |
| `MISTRAL_WORKFLOW_DEPLOYMENT_NAME` | vide | Déploiement Mistral Workflows optionnel |
| `MISTRAL_WORKFLOW_APPROVAL_SIGNAL` | `human_approval` | Signal de validation humaine |
| `MISTRAL_WORKFLOW_TIMEOUT_SECONDS` | `30` | Timeout HTTP Workflows |
| `VITE_API_URL` | `http://localhost:8000` | URL publique du backend pour le frontend |
| `LOG_LEVEL` / `LOG_FORMAT` | `INFO` / `json` | Logs backend structurés |
| `INSTALL_OBSERVABILITY` | `true` en Compose | Installe les dépendances OpenTelemetry dans l’image backend |
| `OTEL_ENABLED` / `OTEL_EXPORTER` | `true` / `otlp` en Compose | Traces vers Tempo via Collector |
| `GRAFANA_ADMIN_USER` / `GRAFANA_ADMIN_PASSWORD` | `admin` / `admin` | Identifiants Grafana locaux, à changer |
| `*_PORT` | voir `.env.example` | Ports frontend, backend et observabilité |

Voir [.env.example](.env.example).

## Exemples d'utilisation

### Analyser un incident

```bash
curl -X POST http://localhost:8000/api/incidents/analyze \
  -H 'Content-Type: application/json' \
  -d '{
    "title": "Job PySpark en échec",
    "logs": "Lost executor 7\njava.lang.OutOfMemoryError: Java heap space",
    "enrich_with_llm": false
  }'
```

La réponse contient notamment `diagnosis`, `evidence`, `confidence`, `proposed_fix`, `validation_plan` et `status: awaiting_approval`.

### Ajouter et interroger un document

```bash
curl -X POST http://localhost:8000/api/documents \
  -H 'Content-Type: application/json' \
  -d '{
    "title": "Runbook workers",
    "content": "Les workers exécutent les tâches longues et publient leur progression.",
    "source": "runbook interne"
  }'

curl -X POST http://localhost:8000/api/rag/answer \
  -H 'Content-Type: application/json' \
  -d '{"query":"Qui exécute les tâches longues ?","limit":3,"use_llm":false}'
```

### Lancer une tâche longue

```bash
curl -X POST http://localhost:8000/api/tasks \
  -H 'Content-Type: application/json' \
  -d '{"type":"demo_long","payload":{"duration_seconds":6}}'
```

Suivez ensuite `GET /api/tasks/{task_id}` ou les événements WebSocket.

### Invoquer un outil en lecture

```bash
curl -X POST http://localhost:8000/api/tools/rag.search/invoke \
  -H 'Content-Type: application/json' \
  -d '{"arguments":{"query":"approbation humaine","limit":3},"approved":false}'
```

Un outil sensible comme `incident.approve_fix` renvoie `403` tant que `approved` n'est pas explicitement vrai.

## API REST et WebSocket

### REST

| Méthode | Route | Description |
|---|---|---|
| `GET` | `/api/health` | Santé, workers et état LLM sans secret |
| `GET` | `/api/observability` | Snapshot JSON compteurs, latences, erreurs, workers/file |
| `GET` | `/metrics` | Métriques au format Prometheus |
| `POST` | `/api/sessions` | Créer une session |
| `GET` | `/api/sessions` | Lister les sessions |
| `GET` | `/api/events` | Journal d'événements, filtrable par session |
| `GET` | `/api/audit` | Journal d'audit |
| `POST` | `/api/tasks` | Créer une tâche asynchrone |
| `GET` | `/api/tasks` | Lister les tâches |
| `GET` | `/api/tasks/{id}` | Lire une tâche |
| `POST` | `/api/tasks/{id}/cancel` | Annuler une tâche |
| `GET` | `/api/examples/incidents` | Exemples de logs |
| `POST` | `/api/incidents/analyze` | Analyser un incident |
| `GET` | `/api/incidents` | Lister les diagnostics |
| `POST` | `/api/incidents/{id}/approval` | Approuver ou rejeter |
| `GET` | `/api/documents` | Lister les documents RAG |
| `POST` | `/api/documents` | Indexer un document |
| `POST` | `/api/rag/search` | Rechercher des fragments cités |
| `POST` | `/api/rag/answer` | Répondre avec citations |
| `GET` | `/api/tools` | Lister outils, schémas et permissions |
| `POST` | `/api/tools/{name}/invoke` | Invoquer un outil contrôlé |

La spécification interactive complète est générée par FastAPI sur `/docs`.

### WebSocket

Connexion :

```text
ws://localhost:8000/ws/sessions/{session_id}
```

Messages client :

```json
{"type":"voice_turn","text":"Recherche dans les documents RAG","launch_task":true}
{"type":"interrupt"}
{"type":"launch_task","duration_seconds":6}
{"type":"ping"}
```

Messages serveur principaux :

- `connected`
- `voice.transcript_partial`
- `voice.response_segment`
- `voice.response_complete`
- `voice.interrupted`
- `voice.task_launched`
- `event` pour les événements du harness
- `pong`, `error`

## Tests et qualité

La suite compte **48 tests automatisés** (31 backend, 17 frontend), plus le smoke test Docker complet. La stratégie suit une pyramide simple : beaucoup de tests rapides et ciblés, des tests d'intégration sur les contrats API/WebSocket, puis un smoke test de la stack Docker complète en CI.

| Niveau | Périmètre | Commande |
|---|---|---|
| Unitaire backend | incidents, RAG, outils/permissions, orchestrateur, Mistral mocké, métriques/logs/tracing no-op | `pytest -q -m unit` |
| Intégration backend | API REST, approbation, documents/RAG, tâches, annulation, WebSocket, `/metrics`, `/api/observability` | `pytest -q -m integration` |
| Couverture backend | branches du package `app`, seuil prudent de 80 % | `pytest -q --cov=app --cov-report=term-missing` |
| Unitaire frontend | fonctions pures et service API avec `fetch` mocké | `npm run test:unit` |
| Composants frontend | tâches, événements, outils sensibles, RAG et observabilité avec Testing Library | `npm run test:components` |
| Smoke test Docker | stack complète, API/métriques, frontend, Prometheus/Grafana/Loki/Tempo/Alloy/Collector, scrape, logs si échec, arrêt propre | `bash scripts/smoke-test.sh` |

### Backend

```bash
cd backend
ruff check .
ruff format --check .
mypy app
pytest -q -m unit
pytest -q -m integration
pytest -q --cov=app --cov-report=term-missing
```

Les tests Mistral utilisent un transport HTTP simulé : aucun appel réseau réel et aucune clé ne sont requis.

### Frontend

```bash
cd frontend
npm ci
npm run lint
npm run test:unit
npm run test:components
npm test
npm run build
```

### Docker et smoke test

```bash
bash scripts/smoke-test.sh
```

Le script valide Compose, construit et démarre la stack complète, vérifie API, `/metrics`, `/api/observability`, frontend, Prometheus, Grafana, Loki, Tempo, Alloy, le Collector et le scrape Prometheus, affiche état et logs en cas d’échec, puis arrête toujours la stack proprement.

Il n'y a pas encore de test E2E navigateur complet type Playwright : le smoke test couvre le démarrage réel et les réponses HTTP, tandis que les interactions UI sont couvertes par les tests de composants. Un E2E navigateur pourra être ajouté lorsque les parcours critiques seront stabilisés, sans alourdir inutilement la CI du prototype.

## CI/CD GitHub Actions

```mermaid
flowchart LR
    Push["Push / Pull Request"] --> CI["CI"]
    CI --> Backend["Python<br/>Ruff, mypy, unitaires, intégration, couverture"]
    CI --> Frontend["React<br/>ESLint, unitaires, composants, build"]
    CI --> DockerCheck["Smoke test Docker<br/>app + Grafana/Prometheus/Loki/Tempo"]

    Main["Push main ou tag vX.Y.Z"] --> Publish["Publication GHCR"]
    Publish --> BackendImage["agentique-lab-backend"]
    Publish --> FrontendImage["agentique-lab-frontend"]

    Tag["Tag vX.Y.Z"] --> Release["Release GitHub"]
    Release --> Archive["Archive source<br/>+ SHA256SUMS"]
```

### Workflows

| Workflow | Déclenchement | Rôle |
|---|---|---|
| [CI](.github/workflows/ci.yml) | push `main`, pull requests | Qualité, tests à tous les niveaux, couverture et smoke test Docker |
| [Publier les images Docker](.github/workflows/docker-publish.yml) | push `main`, tags `v*.*.*`, manuel | Build et publication GHCR |
| [Release](.github/workflows/release.yml) | tags `v*.*.*` | Archive source, checksum, notes de release |

### Permissions et secrets

- CI : `contents: read` uniquement.
- Publication GHCR : `contents: read` et `packages: write`, avec le `GITHUB_TOKEN` fourni par GitHub Actions.
- Release : `contents: write` pour créer la release du dépôt.
- Aucun secret Mistral n'est requis en CI.
- Aucun déploiement vers un serveur externe n'est configuré : il n'y a ni cible, ni identifiant, ni secret de déploiement fourni.

Publier une image n'est pas déployer l'application. Le workflow CD rend les images disponibles dans GitHub Container Registry ; un déploiement réel demanderait ensuite une plateforme cible, ses secrets, sa configuration réseau et une stratégie de rollback.

Images produites :

```text
ghcr.io/dieumercikimpolo/agentique-lab-backend
ghcr.io/dieumercikimpolo/agentique-lab-frontend
```

Dependabot surveille pip, npm, GitHub Actions et les images Docker de base.

## Sécurité

- Aucun secret dans le code, les tests, les logs ou le frontend.
- Clé Mistral lue uniquement depuis l'environnement backend.
- Validation et bornes de taille avec Pydantic.
- Aucune exécution arbitraire de code, shell ou SQL.
- CORS configurable.
- Outils sensibles protégés par approbation explicite.
- Audit des sessions, tâches, incidents et invocations d'outils.
- Conteneurs backend et frontend séparés ; backend exécuté en utilisateur non-root.

L'authentification multi-utilisateur et la persistance existent depuis la v0.4.0, mais les valeurs par défaut restent des fictions de développement (secret JWT, mots de passe d'amorçage) : ne l'exposez pas publiquement sans les remplacer. Voir [SECURITY.md](SECURITY.md).

## Limites actuelles

- Sans configuration, l'état reste en mémoire (sessions, tâches, incidents, documents, audit) et disparaît au redémarrage ; la persistance PostgreSQL/SQLite est optionnelle.
- La file de tâches est distribuée via Redis (v0.5.0), mais une tâche interrompue par la mort de son processus n'est pas reprise automatiquement.
- RAG hybride local : l'embedding par défaut (hachage) reste lexical ; les adaptateurs vectoriels externes (pgvector, Qdrant) sont documentés, non livrés.
- Voix navigateur dépendante de Web Speech API ; voix serveur disponible derrière les ports ASR/TTS (v0.6.0, adaptateurs stub étiqueté ou commande externe), mais pas de WebRTC ni de diarisation.
- Le serveur MCP officiel (v0.6.0) expose les outils en lecture, la soumission de tâches et l'approbation gardée ; ressources et prompts MCP non exposés.
- Diagnostic d'incident fondé sur des signatures connues ; Mistral enrichit mais ne remplace pas l'investigation.
- Authentification, rôles et quotas par organisation présents ; pas de facturation ni de récupération de mot de passe.
- L'approbation d'un correctif change son état ; elle n'applique aucun changement externe.

Ces limites sont volontaires pour garder un prototype lisible. Chaque module documente sa voie d'évolution.

## Templates et générateur

La v0.7.0 ajoute, **autour du cœur et sans le modifier**, des squelettes prêts à brancher et un générateur de projet générique (voir [ADR-0008](docs/adr/0008-templates-generateur-frontiere-coeur.md) et le [module dédié](docs/modules/templates-generateur.md)).

**Templates** (`templates/`, un dossier par intégration, chacun avec README pas à pas, configuration exemple sans secret et tests de contrat) :

- `vector-qdrant` et `vector-pgvector` : moteurs vectoriels externes pour le RAG, derrière le port `VectorStore` du cœur ;
- `mcp-airflow` et `mcp-github` : serveurs MCP produit séparés, lecture libre et écritures sous double garde, sur le patron du serveur MCP du cœur ;
- `langgraph-incident` et `temporal-workflow` : orchestrations externes de l'analyse d'incidents branchées sur l'API du cœur, avec approbation humaine ;
- `langchain-rag` : chaîne LangChain (LCEL) branchée sur le port RAG du cœur ;
- `mistral-workflow-incident` : variante du workflow Mistral d'analyse d'incidents, déployable séparément sous le nom `incident-analysis-template`.

**Générateur** (`scripts/generate-project.py`, bibliothèque standard uniquement) : instancie un projet en choisissant ses briques — backend seul, backend + frontend, serveur MCP seul, worker seul, documentation seule — plus, en option, les templates à inclure :

```bash
python3 scripts/generate-project.py --list
python3 scripts/generate-project.py --target ../mon-projet --components backend,frontend --templates vector-qdrant,mcp-airflow
```

Le générateur est générique : aucun cas d'usage métier n'y est codé ; les cas d'usage se construisent par-dessus un squelette instancié.

## Cas d'usage

La v0.8.0 ajoute le premier **cas d'usage** complet, construit par-dessus le cœur sans le modifier (voir [ADR-0009](docs/adr/0009-cas-usage-spark-logs-source-interchangeable.md) et le [module dédié](docs/modules/cas-usage-spark-logs.md)) :

**`use-cases/spark-logs`** — de vrais logs Spark pour l'analyse d'incidents :

- un **conteneur Jupyter + PySpark** (service Compose `jupyter-spark`, profil `usecase`, jamais démarré par défaut) et un **Spark History Server** (`spark-history`, port 18080) qui rejoue la Spark UI depuis les event logs ;
- 4 **scénarios étiquetés** en notebooks (job nominal témoin, dépassement mémoire executor, fichier absent, shuffle avec spill) qui produisent des journaux réels et leur vérité terrain (`labels.json`) ;
- une **source de logs interchangeable** : le port `LogSource` et ses adaptateurs `spark` (défaut), `file` (dossier d'un autre service), `http` (service exposant ses journaux) et `stub`, sélectionnés par `LOG_SOURCE_TYPE` ;
- le **pipeline d'analyse** : classification des blocs de logs par LLM Mistral (repli local explicite sans clé), soumission au cœur (`POST /api/incidents/analyze`), comparaison aux étiquettes — incident toujours en attente d'**approbation humaine**.

```bash
docker compose --profile usecase up -d jupyter-spark spark-history   # Jupyter : http://localhost:8888, History : http://localhost:18080
python3 use-cases/spark-logs/pipeline.py --submit                    # après avoir exécuté les notebooks de scénarios
```

## Feuille de route

### 1. Agent d'incidents data

- Connecteurs logs et métriques Spark, Airflow, Databricks, Azure et AWS.
- Corrélation avec changements de schéma, déploiements et coûts.
- Base d'incidents et évaluation sur cas réels anonymisés.
- Correctifs sous forme de pull requests proposées, jamais appliquées sans revue.

### 2. Harness vocal

- Transport WebRTC et audio streaming serveur.
- ASR/TTS interchangeables, VAD et barge-in mesurés.
- Persistance des sessions et reprise après déconnexion.
- File distribuée, priorités et quotas.

### 3. RAG et MCP

- Embeddings et base vectorielle remplaçables.
- Ingestion PDF, dépôts Git et connecteurs documentaires.
- Serveur MCP officiel avec transport, capacités et authentification.
- Évaluation de fidélité aux citations et jeux de questions de référence.

### Plateforme

- PostgreSQL pour l'état durable, Redis ou broker pour les tâches.
- Authentification, rôles, limites par utilisateur et chiffrement au repos.
- Déploiement de démonstration reproductible avec environnements de préproduction.

## Versions

Chaque version correspond à une branche visible `release/vX.Y.Z`, un tag et une release GitHub :

- **v0.1.0** — prototype agentique initial, publiée ;
- **v0.2.0** — observabilité complète Grafana/Prometheus/Loki/Tempo, publiée ;
- **v0.3.0** — intégration Mistral Workflows, publiée ;
- **v0.3.1** — validation Mistral Workflows réelle (déploiement et exécution vérifiés), publiée ;
- **v0.4.0** — persistance PostgreSQL/SQLite, Redis, authentification multi-utilisateur, rôles et isolation par organisation, publiée ;
- **v0.5.0** — montée en charge : file de tâches Redis à réservation et workers horizontaux, quotas et backpressure par organisation, cache RAG et outils, RAG hybride embeddings + vector store filtré par organisation, publiée ;
- **v0.6.0** — voix serveur, MCP officiel et qualité : ports ASR/TTS serveur (adaptateurs stub étiqueté, commande externe, désactivé), WebSocket vocale authentifiée par JWT, serveur MCP officiel séparé (SDK `mcp`) avec approbation gardée, harnais d'évaluation qualité reproductible, scans de sécurité en CI (pip-audit, npm audit, bandit, gitleaks), publiée ;
- **v0.7.0** — templates et générateur de projet à briques optionnelles : 8 templates prêts à brancher (Qdrant, pgvector, MCP Airflow, MCP GitHub, LangGraph, LangChain, Mistral Workflows, Temporal) et générateur générique à briques optionnelles (backend seul, backend + frontend, MCP seul, worker seul, documentation seule), publiée ;
- **v0.8.0** — cas d'usage Jupyter/Spark : conteneur Jupyter + PySpark (profil Compose `usecase`) et Spark History Server produisant de vrais logs d'incidents étiquetés, source de logs interchangeable (`LogSource` : Spark, dossier, HTTP, stub), classification LLM des logs par bloc avec repli local, analyse par le cœur avec approbation humaine, publiée ;
- **v1.0.0** — production stable, prévue.

Trajectoire retenue : **9 releases** au total, de la v0.1.0 à la v1.0.0 (la v0.8.0 a été intercalée avant la v1.0.0 pour livrer le cas d'usage Jupyter/Spark avant le gel fonctionnel). Les versions futures sont une feuille de route, pas des fonctionnalités déjà livrées.

Historique détaillé dans le [CHANGELOG](CHANGELOG.md), processus dans [docs/processus-release.md](docs/processus-release.md) et décisions structurantes dans les [ADR](docs/adr/README.md).

## Contribution

Les contributions sont bienvenues, en particulier :

- nouvelles signatures d'incidents data avec tests ;
- connecteurs d'outils sûrs ;
- amélioration de l'accessibilité ;
- documentation et exemples en français ;
- évaluation RAG et vocale ;
- adaptateurs LLM supplémentaires derrière l'interface existante.

Lisez [CONTRIBUTING.md](CONTRIBUTING.md) et le [code de conduite](CODE_OF_CONDUCT.md).

## Documentation des modules

- [Architecture détaillée](docs/architecture.md)
- [Backend](backend/README.md)
- [Frontend](frontend/README.md)
- [Incidents data](docs/modules/incidents.md)
- [Harness vocal](docs/modules/harness-vocal.md)
- [RAG](docs/modules/rag.md)
- [Outils de type MCP](docs/modules/outils-mcp.md)
- [LLM et Mistral](docs/modules/llm-mistral.md)
- [Mistral Workflows](docs/modules/mistral-workflows.md)
- [Persistance et authentification](docs/modules/persistance-auth.md)
- [Montée en charge](docs/modules/montee-en-charge.md)
- [Voix serveur (ASR/TTS)](docs/modules/voix-serveur.md)
- [Serveur MCP officiel](docs/modules/serveur-mcp.md)
- [Évaluation qualité](docs/modules/evaluation.md)
- [Templates et générateur de projet](docs/modules/templates-generateur.md)
- [Cas d'usage — Logs Spark réels via Jupyter](docs/modules/cas-usage-spark-logs.md)
- [Observabilité Grafana/Prometheus/Loki/Tempo](docs/modules/observabilite.md)
- [Orchestrateurs : Temporal, LangGraph, Mistral Workflows et autres](docs/modules/orchestrateurs.md)
- [CI/CD](docs/modules/ci-cd.md)
- [Processus de release, milestones et protection de branche](docs/processus-release.md)
- [Décisions d'architecture (ADR)](docs/adr/README.md)
- [Changelog](CHANGELOG.md)
- [Exemples](examples/README.md)

## Licence

Distribué sous licence [MIT](LICENSE).
