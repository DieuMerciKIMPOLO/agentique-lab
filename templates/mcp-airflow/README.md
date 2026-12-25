# Template `mcp-airflow` — serveur MCP pour Apache Airflow

Squelette de serveur MCP **produit**, séparé et autonome, sur le patron
du serveur MCP du cœur (`mcp-server/`) : le cœur agentique-lab reste
agnostique, Airflow n'entre que par cet adaptateur optionnel.

## Outils exposés

| Outil | Accès | Description |
|---|---|---|
| `airflow.list_failed_runs` | lecture | Exécutions de DAG en échec (toutes ou pour un DAG). |
| `airflow.get_task_logs` | lecture | Journaux d'une tâche d'une exécution. |
| `airflow.get_dag` | lecture | Description d'un DAG. |
| `airflow.retry_task` | écriture, approbation | Relance une tâche en échec (effacement d'instance). |
| `airflow.pause_dag` | écriture, approbation | Met un DAG en pause ou le réactive. |

Les écritures exigent la **double garde** du projet : variable
`AIRFLOW_MCP_ALLOW_WRITES=true` côté serveur **et** argument
`confirm=true` à chaque appel. Tout le reste est refusé avant le moindre
appel réseau.

## Contenu

| Fichier | Rôle |
|---|---|
| `server.py` | Branchement FastMCP (SDK officiel `mcp`), transports stdio / streamable-http. |
| `tools.py` | Déclarations d'outils et garde d'approbation — module pur, testé sans réseau. |
| `client.py` | Client de l'API stable Airflow `/api/v1` (bibliothèque standard). |
| `requirements.txt` | Seule dépendance : le SDK MCP officiel. |
| `.env.example` | Configuration exemple (valeurs fictives). |
| `tests/` | Tests de contrat des outils et de la garde. |

## Branchement pas à pas

1. **Installer** :

   ```bash
   cd templates/mcp-airflow
   python3 -m venv .venv && . .venv/bin/activate
   pip install -r requirements.txt
   cp .env.example .env   # puis adapter AIRFLOW_API_URL et les identifiants
   ```

2. **Lancer** en stdio (pour un client MCP local) :

   ```bash
   set -a; . ./.env; set +a
   python server.py
   ```

   Ou en service HTTP : `AIRFLOW_MCP_TRANSPORT=streamable-http`, le
   serveur écoute alors sur `AIRFLOW_MCP_HOST:AIRFLOW_MCP_PORT`.

3. **Déclarer dans le client MCP** (exemple générique) :

   ```json
   {
     "mcpServers": {
       "airflow": {
         "command": "python",
         "args": ["server.py"],
         "cwd": "templates/mcp-airflow"
       }
     }
   }
   ```

4. **Activer les écritures** seulement si elles sont voulues :
   `AIRFLOW_MCP_ALLOW_WRITES=true` dans l'environnement du serveur ;
   chaque appel sensible devra encore passer `confirm=true`.

## Tests

```bash
python3 -m unittest discover -s templates/mcp-airflow/tests -v
```

## Limites

- Authentification Airflow basique uniquement ; pour OAuth2/Kerberos,
  remplacer `client.py` par un client dédié (le dispatcher de
  `tools.py` ne dépend que des cinq méthodes du protocole).
- `retry_task` relance par effacement d'instance (`clearTaskInstances`,
  `only_failed=true`) ; les politiques de relance fines (par date,
  récurrence) sont hors du squelette.
