# Observabilité : Grafana, Prometheus, Loki et Tempo

## Outil de visualisation principal

**Grafana** est l’outil principal pour visualiser l’observabilité d’`agentique-lab`.
Il est provisionné automatiquement avec trois sources de données et un dashboard
versionné dans le dépôt :

| Signal | Collecte | Stockage | Visualisation |
|---|---|---|---|
| Métriques | Prometheus scrape `GET /metrics` toutes les 15 s | Prometheus, rétention 7 jours | Grafana |
| Logs | Grafana Alloy lit les logs Docker du backend | Loki, rétention 7 jours | Grafana Explore / panneau Logs |
| Traces | Backend OpenTelemetry → Collector OTLP | Tempo, rétention 7 jours | Grafana Explore / Tempo |
| Vue immédiate | `GET /api/observability` | Mémoire du backend | Panneau React « Santé du harness » |

Le panneau React sert à voir immédiatement l’état courant. Grafana sert à
l’historique, aux graphiques, à la corrélation et aux alertes.

## Architecture

```mermaid
flowchart LR
    Browser["Navigateur"] --> Frontend["Frontend React<br/>:8080"]
    Browser --> Backend["Backend FastAPI<br/>:8000"]
    Backend -->|"GET /metrics"| Prometheus["Prometheus<br/>:9090"]
    Backend -->|"logs JSON stdout"| Alloy["Grafana Alloy<br/>logs Docker"]
    Alloy --> Loki["Loki<br/>:3100"]
    Backend -->|"traces OTLP/HTTP"| Collector["OpenTelemetry Collector<br/>:4318"]
    Collector --> Tempo["Tempo<br/>:3200"]
    Prometheus --> Grafana["Grafana<br/>:3000"]
    Loki --> Grafana
    Tempo --> Grafana
    Backend -->|"GET /api/observability"| Frontend
```

## Démarrage par défaut

L’observabilité fait partie du démarrage Docker par défaut :

```bash
cp .env.example .env
docker compose up --build
```

Services démarrés :

| Service | URL locale | Rôle |
|---|---|---|
| Frontend | <http://localhost:8080> | Interface React et panneau d’observabilité intégré |
| Backend | <http://localhost:8000/api/health> | API, WebSocket, `/metrics`, `/api/observability` |
| Grafana | <http://localhost:3000> | Visualisation principale, dashboard provisionné |
| Prometheus | <http://localhost:9090> | Métriques et requêtes PromQL |
| Loki | <http://localhost:3100/ready> | Logs |
| Tempo | <http://localhost:3200/ready> | Traces |
| Alloy | <http://localhost:12345/-/ready> | Collecte des logs Docker vers Loki |
| Collector OTLP | `localhost:4317` gRPC, `localhost:4318` HTTP | Réception des traces |

Identifiants Grafana locaux par défaut : `admin` / `admin`. Changez
`GRAFANA_ADMIN_PASSWORD` dans `.env` avant tout usage partagé ou exposé.

Arrêt propre, en conservant les volumes :

```bash
docker compose down
```

Arrêt avec suppression des données d’observabilité locales :

```bash
docker compose down --volumes
```

### Désactiver proprement si nécessaire

Le défaut recommandé reste la stack complète. Pour un poste très contraint, on
peut ne lancer que l’application :

```bash
OTEL_ENABLED=false docker compose up --build backend frontend
```

Dans ce mode, `/metrics`, `/api/observability`, les logs JSON et le panneau React
fonctionnent toujours, mais Grafana/Prometheus/Loki/Tempo ne sont pas démarrés et
les traces ne sont pas exportées.

## Ressources et rétention

La stack complète lance 8 conteneurs. Prévoyez au minimum environ **4 Go de RAM
libre** et quelques Go de disque pour un usage local confortable. Les rétentions
par défaut sont volontairement courtes pour un prototype :

- Prometheus : 7 jours ;
- Loki : 168 h ;
- Tempo : 168 h ;
- volumes nommés : `prometheus-data`, `loki-data`, `alloy-data`, `tempo-data`,
  `grafana-data`.

Les ports sont configurables par `FRONTEND_PORT`, `BACKEND_PORT`, `GRAFANA_PORT`,
`PROMETHEUS_PORT`, `LOKI_PORT`, `TEMPO_PORT`, `ALLOY_PORT`, `OTEL_GRPC_PORT` et
`OTEL_HTTP_PORT`.

## Signaux émis par le backend

### Logs structurés JSON

Chaque requête HTTP produit un log JSON avec notamment :

- `timestamp`, `level`, `logger`, `message` ;
- `request_id`, `correlation_id` ;
- `method`, `route`, `status`, `duration_ms`.

Les tâches, appels LLM et WebSocket ajoutent leurs champs bornés (`task_id`,
`session_id`, `task_type`, `provider`, `model`, `status`). Les prompts, documents
RAG, logs d’incident bruts, clés API et secrets ne sont jamais journalisés.

Variables :

```bash
LOG_LEVEL=INFO
LOG_FORMAT=json   # ou text pour un développement local lisible
```

Dans Grafana Explore, source Loki :

```logql
{service="agentique-lab-backend"}
```

Erreurs HTTP :

```logql
{service="agentique-lab-backend"} | json | status >= 400
```

### Métriques Prometheus

Endpoint : `GET /metrics`, format texte Prometheus.

| Métrique | Type | Labels bornés |
|---|---|---|
| `agentique_http_requests_total` | compteur | `method`, `route`, `status` |
| `agentique_http_request_duration_seconds` | histogramme | `method`, `route` |
| `agentique_tasks_total` | compteur | `type`, `status` |
| `agentique_task_duration_seconds` | histogramme | `type`, `status` |
| `agentique_task_retries_total` | compteur | `type` |
| `agentique_llm_calls_total` | compteur | `provider`, `model`, `status` |
| `agentique_llm_duration_seconds` | histogramme | `provider`, `model` |
| `agentique_tool_calls_total` | compteur | `tool`, `status` |
| `agentique_tool_duration_seconds` | histogramme | `tool` |
| `agentique_websocket_connections` | jauge | aucun |
| `agentique_websocket_connections_total` | compteur | aucun |
| `agentique_websocket_messages_total` | compteur | `type` borné |
| `agentique_workers_configured`, `agentique_workers_active` | jauges | aucun |
| `agentique_task_queue_depth`, `agentique_tasks_running` | jauges | aucun |

La cardinalité est contrôlée : la route est le template FastAPI, jamais l’URL
brute ; les identifiants de session/tâche/requête ne sont pas des labels ; un
outil inconnu est regroupé sous `tool="unknown"`.

Exemples PromQL :

```promql
sum(rate(agentique_http_requests_total[5m]))
sum(rate(agentique_http_requests_total{status=~"5.."}[5m]))
histogram_quantile(0.95, sum by (le) (rate(agentique_http_request_duration_seconds_bucket[5m])))
sum by (type,status) (rate(agentique_tasks_total[5m]))
sum(rate(agentique_task_retries_total[5m]))
sum by (provider,model,status) (rate(agentique_llm_calls_total[5m]))
agentique_task_queue_depth
```

### Traces OpenTelemetry

Spans émis : `http.request`, `task.execute`, `tool.invoke`, `llm.generate`,
`incident.analyze`, `rag.search`. Les attributs sont bornés et ne contiennent ni
prompt ni contenu métier.

Dans Docker Compose, les traces sont activées par défaut :

```bash
INSTALL_OBSERVABILITY=true
OTEL_ENABLED=true
OTEL_EXPORTER=otlp
OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4318/v1/traces
```

Hors Docker, le tracing reste désactivé par défaut pour garder le démarrage
local léger. Pour tester en console :

```bash
pip install -r backend/requirements-observability.txt
OTEL_ENABLED=true OTEL_EXPORTER=console uvicorn app.main:app --app-dir backend --port 8000
```

Si les dépendances OpenTelemetry sont absentes alors que `OTEL_ENABLED=true`, le
backend continue en mode no-op et signale l’indisponibilité dans
`/api/observability`, sans casser l’application.

Dans Grafana Explore, source Tempo, recherchez le service `agentique-lab`.

### Endpoint JSON pour le frontend

`GET /api/observability` retourne compteurs, taux d’erreur HTTP, latences
moyenne/p95, tâches, LLM, outils, WebSocket, workers/file, état du tracing et
erreurs récentes agrégées. Aucun secret ni contenu métier n’y figure.

## Dashboard Grafana provisionné

Le dashboard `agentique-lab — Observabilité` est versionné dans
`observability/grafana/dashboards/agentique-lab.json`. Les datasources sont
provisionnées depuis `observability/grafana/provisioning/datasources/`.

Panneaux : requêtes/erreurs HTTP, latence p95, file de tâches, requêtes par
route/statut, tâches/retries, appels et latence LLM, outils, workers/WebSocket
et logs Loki.

## Alertes suggérées

À créer dans Grafana Alerting ou Prometheus selon l’environnement :

- taux d’erreurs HTTP 5xx supérieur à 5 % pendant 10 minutes ;
- latence HTTP p95 supérieure à 1 s pendant 10 minutes ;
- `agentique_task_queue_depth > 20` pendant 5 minutes ;
- échecs de tâches ou retries en hausse continue ;
- replis LLM (`status="fallback"`) fréquents ;
- cible Prometheus `agentique-lab-backend` down.

## Sécurité et limites

- Grafana, Prometheus, Loki, Tempo et Alloy sont pensés ici pour un usage local.
  Ne les exposez pas publiquement sans authentification, TLS et durcissement.
- Alloy monte le socket Docker en lecture seule pour lire les logs du backend :
  c’est acceptable en local, mais à remplacer en production par un collecteur
  de plateforme ou une ingestion OTLP des logs.
- Les métriques et le snapshot JSON sont en mémoire du processus backend ; ils
  repartent à zéro au redémarrage. Prometheus conserve l’historique scrapé.
- Les histogrammes backend conservent au plus 1 000 observations par série pour
  le calcul local moyenne/p95 ; Prometheus reste la source historique.
- Pas encore d’exemplars métriques→traces ni de corrélation automatique
  logs→traces dans Grafana ; `request_id`/`correlation_id` permettent la
  recherche manuelle dans Loki.
