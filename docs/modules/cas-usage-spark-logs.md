# Cas d'usage — Logs Spark réels via Jupyter

La v0.8.0 ajoute, **par-dessus** le cœur et sans le modifier, un cas
d'usage complet et exécutable : produire de **vrais logs Spark** avec
des jobs PySpark dans un conteneur Jupyter, puis les analyser avec le
pipeline d'incidents du cœur. La frontière est consignée dans
[ADR-0009](../adr/0009-cas-usage-spark-logs-source-interchangeable.md) :
le cas d'usage vit dans `use-cases/spark-logs/`, il consomme le cœur
par son API REST publique, et la source de logs est un **port
interchangeable**.

> Le pas-à-pas complet (démarrage, notebooks, captures d'écran
> mentales, dépannage) est dans le
> [README du cas d'usage](../../use-cases/spark-logs/README.md). Ce
> module en donne la vue d'ensemble et les choix.

## Pourquoi des logs réels

Les exemples intégrés au cœur (`examples/pyspark-oom.log`, scénarios
d'évaluation) sont des extraits recopiés : utiles pour tester les
règles, insuffisants pour démontrer la chaîne complète. Ici, chaque
journal est le produit d'une **exécution Spark réelle** : mêmes
signatures log4j, mêmes piles d'appels, mêmes event logs que sur un
job de production — et chaque scénario connaît son issue, ce qui
fournit une **vérité terrain étiquetée** pour évaluer l'analyse.

## Le conteneur Jupyter + Spark

Service Compose `jupyter-spark`, **profil `usecase`** (jamais démarré
par un `docker compose up` par défaut) :

| Aspect | Choix |
|---|---|
| Image | `jupyter/pyspark-notebook:spark-3.5.0` (Jupyter docker-stacks : JupyterLab + PySpark + JDK) |
| Mode Spark | `local[*]`, un processus dédié par scénario |
| Montages | `use-cases/spark-logs/` → `/home/jovyan/work/agentique-spark-logs` ; `conf/spark-defaults.conf` → `$SPARK_HOME/conf/` |
| Ports (127.0.0.1) | JupyterLab **8888** (jeton `JUPYTER_TOKEN`, fictif par défaut), Spark UI **4040** |
| Sorties | journaux driver dans `data/logs/`, event logs dans `data/spark-events/` |

Le second service du profil, **`spark-history`** (Spark History
Server, port **18080**), rejoue la Spark UI à partir des event logs
après la fin des jobs : stages, executors et requêtes SQL des
exécutions passées restent consultables, ce que la Spark UI du driver
(port 4040, éphémère) ne permet pas.

## Les scénarios étiquetés

| Scénario | Mécanisme | Étiquette |
|---|---|---|
| `nominal` | agrégation simple sur données générées | succès, niveau `none` |
| `executor-oom` | collecte de ~2 Go avec un driver à 512 Mo | erreur, `spark_executor_oom` |
| `fichier-absent` | lecture d'un Parquet inexistant | erreur, `missing_path` |
| `shuffle-spill` | clé chaude + tri global, peu de partitions de shuffle | succès, niveau `warning` (spill) |

Le lanceur (`scenarios/run_scenario.py`) fixe par scénario la mémoire,
la journalisation log4j2 (un fichier par scénario) et met à jour
`data/logs/labels.json` avec l'étiquette et le statut réel. Les
notebooks (`notebooks/01` à `04`) encapsulent chaque lancement et
guident la lecture du journal ; le notebook `05` enchaîne sur
l'analyse.

## Le port `LogSource` : des logs interchangeables

Le pipeline ne connaît qu'une interface (`log_source.py`) :

```python
class LogSource(Protocol):
    name: str
    def list_documents(self) -> list[LogDocument]: ...
```

| `LOG_SOURCE_TYPE` | Adaptateur | Source |
|---|---|---|
| `spark` (défaut) | `SparkLogSource` | dossier des journaux du conteneur + `labels.json` |
| `file` | `DirectoryLogSource` | n'importe quel dossier de journaux texte |
| `http` | `HttpLogSource` | endpoint HTTP d'un autre service (JSON ou texte brut) |
| `stub` | `StubLogSource` | journaux en mémoire, pour essayer sans infrastructure |

Brancher les logs d'un autre service = changer `LOG_SOURCE_TYPE` et
`LOG_SOURCE_PATH`/`LOG_SOURCE_URL`, ou écrire un adaptateur de
quelques lignes enregistré dans `build_log_source()` et couvert par un
test de contrat. C'est l'application directe du patron « ports et
adaptateurs » du cœur, au niveau du cas d'usage.

## L'analyse : classification LLM, diagnostic du cœur, approbation

Pour chaque journal, `pipeline.py` :

1. **classifie les blocs** (`classify.py`) — niveau (`error` /
   `warning` / `info`), type d'erreur aligné sur les catégories du
   cœur, correctif proposé. **Mistral** est le moteur dès qu'une clé
   est configurée ; le **repli local** déterministe (signatures
   explicites) prend le relais sinon, et le rapport dit toujours quel
   moteur a réellement servi ;
2. **soumet le journal au cœur** (`--submit`) via
   `POST /api/incidents/analyze` avec enrichissement LLM : le
   diagnostic structuré du cœur (règles + enrichissement) est créé en
   statut `awaiting_approval` ;
3. **compare aux étiquettes** (catégorie, niveau, issue) et produit le
   rapport JSON qui nourrit l'évaluation.

Comme partout dans agentique-lab, l'approbation humaine **constate**
une décision : aucune action externe n'est appliquée automatiquement.

## Tests et limites

- Tests de contrat du cas d'usage (adaptateurs, classification,
  pipeline) sur **fixtures** étiquetées, en bibliothèque standard :
  `python3 -m unittest discover -s use-cases/spark-logs/tests`.
- Contrats structurels racine : `tests/test_use_cases_contracts.py`
  (structure, documentation, notebooks valides, aucun secret, et garde
  explicite : **le générateur n'intègre pas le cas d'usage**).
- L'exécution réelle des scénarios Spark est une étape manuelle
  documentée, volontairement hors CI (image ~1,7 Go).
- Spark en `local[*]` n'est pas un cluster : les signatures de logs
  sont réelles, la distribution ne l'est pas.
