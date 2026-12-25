# Serveur MCP officiel — agentique-lab

Serveur [MCP](https://modelcontextprotocol.io) construit sur le SDK
Python officiel `mcp`, dans un processus séparé du backend. Il expose
le registre d'outils d'agentique-lab à n'importe quel client MCP en
consommant l'API REST du backend : le cœur reste agnostique et aucune
API existante n'est modifiée.

## Outils exposés

| Outil MCP | Nature | Équivalent backend |
|---|---|---|
| `tools_list` | lecture | `GET /api/tools` |
| `rag_search` | lecture | outil `rag.search` |
| `incident_analyze` | lecture | outil `incident.analyze` |
| `tasks_list` / `task_get` | lecture | `GET /api/tasks…` |
| `task_submit` | action | `POST /api/tasks` |
| `incident_approve_fix` | **sensible** | outil `incident.approve_fix` |

`incident_approve_fix` est protégé par une double garde : la variable
`AGENTIQUE_MCP_ALLOW_APPROVALS=true` côté serveur **et** l'argument
`confirm=true` à chaque appel. L'approbation marque le correctif comme
approuvé dans agentique-lab ; aucune action externe n'est exécutée.

## Démarrage

```bash
pip install -r requirements.txt
AGENTIQUE_API_URL=http://localhost:8000 python server.py
```

Par défaut le transport est `stdio`. Pour un transport HTTP :

```bash
AGENTIQUE_MCP_TRANSPORT=streamable-http AGENTIQUE_MCP_PORT=8001 python server.py
# endpoint : http://127.0.0.1:8001/mcp
```

## Connexion depuis un client MCP

Exemple de configuration (Claude Code, format `mcpServers`) :

```json
{
  "mcpServers": {
    "agentique-lab": {
      "command": "python",
      "args": ["chemin/vers/agentique-lab/mcp-server/server.py"],
      "env": {
        "AGENTIQUE_API_URL": "http://localhost:8000",
        "AGENTIQUE_API_TOKEN": "<jeton JWT obtenu via /api/auth/login>"
      }
    }
  }
}
```

## Authentification

Si le backend tourne avec `AUTH_REQUIRED=true`, obtenez un jeton par
`POST /api/auth/login` et transmettez-le via `AGENTIQUE_API_TOKEN` : le
serveur MCP l'envoie en `Authorization: Bearer …` à chaque appel, et
l'isolation par organisation du backend s'applique normalement. Sans
jeton, le serveur fonctionne contre un backend en mode local.

Le client HTTP ignore volontairement les variables de proxy de
l'environnement (`trust_env=False`) : le backend est joint directement.

## Variables d'environnement

| Variable | Défaut | Rôle |
|---|---|---|
| `AGENTIQUE_API_URL` | `http://localhost:8000` | Base de l'API backend |
| `AGENTIQUE_API_TOKEN` | — | JWT transmis au backend |
| `AGENTIQUE_MCP_TRANSPORT` | `stdio` | `stdio` ou `streamable-http` |
| `AGENTIQUE_MCP_HOST` / `AGENTIQUE_MCP_PORT` | `127.0.0.1` / `8001` | Écoute HTTP |
| `AGENTIQUE_MCP_ALLOW_APPROVALS` | `false` | Autorise l'outil sensible |
| `AGENTIQUE_MCP_TIMEOUT_SECONDS` | `30` | Délai des appels backend |

## Docker

Le service est défini dans le `docker-compose.yml` racine derrière le
profil `mcp` (non démarré par défaut) :

```bash
docker compose --profile mcp up mcp-server
```

## Tests

```bash
pip install -r requirements-dev.txt
pytest -q
```

Les tests exercent le protocole MCP réel (transport mémoire du SDK)
contre un faux backend, et vérifient la double garde d'approbation.
