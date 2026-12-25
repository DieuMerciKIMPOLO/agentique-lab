# Module serveur MCP officiel

## Rôle

Exposer le registre d'outils d'agentique-lab aux clients MCP externes
(assistants de code, inspecteur MCP, autres agents) via le protocole
officiel [Model Context Protocol](https://modelcontextprotocol.io),
sans modifier le cœur : le serveur MCP est un **processus séparé**
(`mcp-server/`) qui consomme l'API REST du backend.

Le registre interne (`backend/app/tools.py`) reste la source du
contrat métier — schémas, permissions, approbations, traces. Le module
[outils de type MCP](outils-mcp.md) décrit ce registre ; ce module-ci
décrit son exposition officielle, livrée en v0.6.0.

## Architecture

```mermaid
flowchart LR
    Client["Client MCP"] -->|MCP stdio ou streamable-http| Serveur["mcp-server/server.py (SDK officiel mcp)"]
    Serveur -->|REST + JWT| API["Backend agentique-lab"]
    API --> Registre["Registre d'outils"]
```

- SDK : `mcp` (FastMCP), transports `stdio` (défaut) et
  `streamable-http`.
- Le serveur ne duplique aucune logique métier : chaque outil MCP
  appelle l'endpoint REST ou l'invocation d'outil correspondante.

## Outils exposés

| Outil MCP | Nature | Garde |
|---|---|---|
| `tools_list` | lecture | — |
| `rag_search` | lecture | — |
| `incident_analyze` | lecture | — |
| `tasks_list`, `task_get` | lecture | — |
| `task_submit` | action | quotas backend applicables |
| `incident_approve_fix` | sensible | double garde (ci-dessous) |

## Approbation humaine

L'approbation d'un correctif reste une décision humaine explicite.
L'outil `incident_approve_fix` exige **deux** conditions :

1. `AGENTIQUE_MCP_ALLOW_APPROVALS=true` dans l'environnement du
   serveur MCP (opt-in de l'opérateur) ;
2. l'argument `confirm=true` à chaque appel (confirmation du client).

À défaut, l'outil refuse avant tout appel au backend. L'approbation
elle-même ne fait que marquer le correctif comme approuvé dans
agentique-lab : aucune action externe n'est exécutée, comme pour
l'outil interne `incident.approve_fix`.

## Authentification

Le serveur transmet le jeton `AGENTIQUE_API_TOKEN` en
`Authorization: Bearer …` à chaque appel REST : c'est le JWT de
l'authentification existante (obtenu via `POST /api/auth/login`), donc
rôles et isolation par organisation s'appliquent normalement. Sans
jeton, le serveur fonctionne contre un backend en mode local
(`AUTH_REQUIRED=false`). Le client HTTP ignore volontairement les
variables de proxy de l'environnement : le backend est joint
directement.

## Exploitation

- Local : voir `mcp-server/README.md` (démarrage, configuration client
  MCP, variables d'environnement).
- Docker : service Compose `mcp-server` derrière le profil `mcp`
  (`docker compose --profile mcp up mcp-server`), endpoint
  streamable-http `http://127.0.0.1:8001/mcp`.
- CI : job dédié « Serveur MCP officiel » (lint + tests). Les tests
  exercent le protocole MCP réel via le transport mémoire du SDK,
  contre un faux backend, et vérifient la double garde d'approbation.
