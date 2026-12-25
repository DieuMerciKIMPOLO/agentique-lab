# Cas d'usage — Logs Spark réels via Jupyter

> Jusqu'ici, la démonstration d'agentique-lab analysait des logs
> d'exemple écrits à la main. Ce cas d'usage produit de **vrais logs
> Spark** : des jobs PySpark courts, exécutés dans un **conteneur
> Jupyter**, échouent (ou réussissent) pour de vrai, et leurs journaux —
> récupérés par une **source de logs interchangeable** — alimentent le
> pipeline d'analyse d'incidents du cœur, avec classification LLM et
> approbation humaine.

Le cas d'usage est **séparé du cœur** : rien dans `backend/` ne le
connaît, et le générateur de projet ne l'intègre pas. Tout vit ici,
dans `use-cases/spark-logs/`.

## Vue d'ensemble

```
┌───────────────────────── Conteneur Jupyter + Spark ─────────────────────────┐
│  notebooks/*.ipynb ──► scenarios/run_scenario.py ──► jobs PySpark (local[*]) │
│                                  │                        │                 │
│                    log4j2 ───────┤                        ├─ event logs     │
│                                  ▼                        ▼                 │
│                        data/logs/<scénario>.log   data/spark-events/        │
│                        data/logs/labels.json            │                   │
└──────────────────────────────────┬──────────────────────┼───────────────────┘
                                   │                      ▼
                                   │            Spark History Server (:18080)
                                   │            rejoue la Spark UI (:4040)
                                   ▼
                        LogSource (port, interchangeable)
                        spark (défaut) │ file │ http │ stub
                                   ▼
                        pipeline.py ──► classify.py (Mistral, repli local)
                                   └──► POST /api/incidents/analyze (cœur)
                                        incident en attente d'approbation
```

## 1. Déployer le conteneur Jupyter

### Comment le conteneur fonctionne

Le service `jupyter-spark` est défini dans le `docker-compose.yml` à la
racine du dépôt, sous le **profil Compose `usecase`** : il ne démarre
jamais avec un `docker compose up` par défaut.

- **Image** : `jupyter/pyspark-notebook:spark-3.5.0` — l'image
  officielle Jupyter « docker-stacks » : JupyterLab, Python, **PySpark
  3.5.0 et un JDK** sont préinstallés ; Spark tourne en mode `local[*]`
  (tous les cœurs de la machine), sans cluster à administrer.
- **Volumes** : le dossier `use-cases/spark-logs/` est monté dans le
  conteneur à `/home/jovyan/work/agentique-spark-logs` — les notebooks
  s'éditent depuis l'hôte ou depuis JupyterLab, les résultats
  (`data/logs/`, `data/spark-events/`) apparaissent directement sur
  l'hôte. Le fichier `conf/spark-defaults.conf` est monté dans
  `$SPARK_HOME/conf/` : il active les **event logs** Spark et désigne
  leur dossier, partagé avec le History Server.
- **Ports** (liés à `127.0.0.1` uniquement) : JupyterLab sur **8888**,
  Spark UI sur **4040**. L'accès Jupyter est protégé par le jeton
  `JUPYTER_TOKEN` — valeur **fictive** par défaut
  (`jeton-jupyter-fictif`), à remplacer dans votre `.env` pour tout
  usage au-delà de la démonstration locale.
- **Cycle de vie** : `restart: "no"` — c'est un outil de démonstration
  qu'on démarre et arrête explicitement, pas un service de fond.

### Démarrage pas à pas

Depuis la racine du dépôt :

```bash
# 1. (optionnel) personnaliser les ports et le jeton
cp use-cases/spark-logs/.env.example .env   # ou exporter les variables

# 2. démarrer Jupyter et le History Server (profil dédié)
docker compose --profile usecase up -d jupyter-spark spark-history

# 3. ouvrir JupyterLab (jeton demandé à la première connexion)
#    http://localhost:8888
docker compose logs jupyter-spark | grep -A2 "Jupyter Server"  # aide : URL avec jeton

# 4. arrêter le cas d'usage (la pile principale n'est pas touchée)
docker compose --profile usecase down
```

Dans JupyterLab, ouvrir le dossier `agentique-spark-logs/notebooks/`.

## 2. Produire de vrais logs : les scénarios étiquetés

Chaque notebook exécute un **job Spark réel** dans un processus dédié
(`scenarios/run_scenario.py`), avec sa propre configuration : mémoire
du driver, journal log4j2 vers `data/logs/<scénario>.log`, event logs
activés. L'issue de chaque scénario est connue d'avance — c'est son
**étiquette**, consignée dans `data/logs/labels.json`.

| Notebook | Scénario | Issue attendue | Catégorie attendue |
|---|---|---|---|
| `01-job-nominal.ipynb` | `nominal` | succès, ni erreur ni warning | — (témoin) |
| `02-erreur-memoire-executor.ipynb` | `executor-oom` | échec, `OutOfMemoryError`, executor perdu | `spark_executor_oom` |
| `03-fichier-absent.ipynb` | `fichier-absent` | échec, `Path does not exist` | `missing_path` |
| `04-warnings-shuffle-spill.ipynb` | `shuffle-spill` | succès avec warnings de spill | — (niveau `warning`) |
| `05-analyser-les-logs.ipynb` | — | lit les journaux produits et les classe par bloc | — |

Sans Jupyter, les mêmes scénarios se lancent en ligne de commande dans
le conteneur :

```bash
docker compose exec jupyter-spark python \
  /home/jovyan/work/agentique-spark-logs/scenarios/run_scenario.py all
# code de sortie 0 = chaque issue est conforme à son étiquette
```

## 3. Accéder aux logs : Spark UI et History Server

Deux regards complémentaires sur les mêmes exécutions :

- **Pendant un job** : la **Spark UI** du driver, sur
  http://localhost:4040 — stages en cours, tâches, mémoire des
  executors, requêtes SQL. Elle disparaît à la fin du processus.
- **Après les jobs** : le **Spark History Server**, sur
  http://localhost:18080, rejoue exactement la même interface à partir
  des **event logs** (`data/spark-events/`). C'est lui qui rend les
  exécutions consultables durablement : ouvrir une application
  `agentique-spark-logs-<scénario>`, comparer les stages du job nominal
  et du job en OOM, retrouver le stage en échec et sa tâche fautive.

Et le **texte** des logs — celui que l'analyse consomme — est dans
`data/logs/<scénario>.log` : le journal log4j2 du driver, une ligne par
événement (`yy/MM/dd HH:mm:ss NIVEAU classe: message`), piles d'appels
comprises.

## 4. Analyser les logs : le pipeline

```bash
# Depuis la racine du dépôt (Python 3, bibliothèque standard uniquement)
# 1. classification seule, sans rien soumettre :
python3 use-cases/spark-logs/pipeline.py

# 2. avec soumission au cœur (backend démarré, voir README principal) :
AGENTIQUE_API_URL=http://localhost:8000 \
python3 use-cases/spark-logs/pipeline.py --submit --out rapport.json

# 3. mode strict pour un contrôle automatisé (échec si un scénario diverge) :
python3 use-cases/spark-logs/pipeline.py --strict
```

Pour chaque journal, le pipeline :

1. **classifie les blocs** (`classify.py`) : niveau (`error` /
   `warning` / `info`), type d'erreur (codes alignés sur le cœur :
   `spark_executor_oom`, `missing_path`, `shuffle_spill`…), correctif
   proposé. L'analyse **LLM Mistral** est utilisée dès que
   `MISTRAL_API_KEY` est présente ; sinon, un **repli local**
   déterministe produit la même structure — le moteur réellement
   utilisé est toujours indiqué dans le rapport (`engine`,
   `fallback_used`) ;
2. **soumet le journal complet au cœur** (`--submit`) :
   `POST /api/incidents/analyze` avec enrichissement LLM. Si le cœur
   exige l'authentification (`AUTH_REQUIRED=true`), fournir un jeton
   JWT dans `AGENTIQUE_API_TOKEN` ;
3. **compare aux étiquettes** quand elles existent (catégorie, niveau,
   issue) et produit un rapport JSON — la matière de l'évaluation.

L'incident créé reste en statut **`awaiting_approval`** : un humain
l'approuve ou le rejette dans l'interface du cœur. Comme partout dans
agentique-lab, **aucune action externe n'est appliquée
automatiquement**.

## 5. Remplacer la source de logs

C'est le point d'extension central du cas d'usage : le pipeline ne
connaît que le port **`LogSource`** (`log_source.py`) — une méthode,
`list_documents()`, qui retourne des `LogDocument` (titre, texte,
provenance, étiquettes éventuelles). La source se choisit par
configuration, sans modifier le code :

| `LOG_SOURCE_TYPE` | Adaptateur | Configuration | Usage |
|---|---|---|---|
| `spark` (défaut) | `SparkLogSource` | `LOG_SOURCE_PATH` → dossier des journaux du conteneur | lit `*.log` + `labels.json` du cas d'usage |
| `file` | `DirectoryLogSource` | `LOG_SOURCE_PATH` → n'importe quel dossier | journaux texte d'**un autre service** déposés dans un dossier |
| `http` | `HttpLogSource` | `LOG_SOURCE_URL` | service qui expose ses journaux en HTTP : JSON `[{"id", "title", "text"}]` ou texte brut |
| `stub` | `StubLogSource` | — | essayer le pipeline sans Spark ni fichier |

Exemples :

```bash
# Les logs d'un autre service, déposés dans un dossier :
LOG_SOURCE_TYPE=file LOG_SOURCE_PATH=/var/log/mon-service \
  python3 use-cases/spark-logs/pipeline.py

# Les logs exposés par un service HTTP interne :
LOG_SOURCE_TYPE=http LOG_SOURCE_URL=http://logs.mon-service:9000/export \
  python3 use-cases/spark-logs/pipeline.py --submit
```

**Écrire un nouvel adaptateur** : implémenter `list_documents()` dans
une classe (quelques lignes — voir `DirectoryLogSource`), l'enregistrer
dans `build_log_source()` sous un nouveau `LOG_SOURCE_TYPE`, et couvrir
le contrat par un test sur fixtures, sur le modèle de
`tests/test_log_source.py`. Ni `pipeline.py` ni `classify.py` ne
changent.

## 6. Tests

```bash
python3 -m unittest discover -s use-cases/spark-logs/tests -v
```

Tests de contrat des adaptateurs et du pipeline sur **fixtures** de
logs (`fixtures/`, avec leurs étiquettes) : aucun Spark, aucun réseau,
aucune clé requis. L'exécution réelle des scénarios Spark dans le
conteneur est une **étape manuelle documentée** (section 2) — elle
n'est volontairement pas dans la CI, pour ne pas y tirer une image
Jupyter/Spark de ~1,7 Go.

## Limites connues

- Spark tourne en mode `local[*]` dans un seul conteneur : les
  scénarios « executor » exercent le driver et les threads locaux, pas
  un vrai cluster distribué — les signatures de logs sont en revanche
  celles d'exécutions réelles.
- Le scénario `executor-oom` peut, selon les machines, tuer le
  processus JVM avant le bilan du lanceur : le journal et les event
  logs restent exploitables (c'est le comportement réel d'un OOM), et
  `labels.json` se régénère avec `run_scenario.py --labels-only` ou en
  relançant un scénario.
- La classification Mistral dépend de la clé fournie ; sans clé, le
  repli local ne reconnaît que les signatures connues.
- Le History Server lit les event logs en lecture seule ; il ne voit
  que les applications dont les event logs sont complets ou fermés
  proprement par Spark.
