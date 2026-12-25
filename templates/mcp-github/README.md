# Template `mcp-github` — serveur MCP pour un dépôt GitHub

Squelette de serveur MCP **produit**, séparé et autonome, sur le patron
du serveur MCP du cœur (`mcp-server/`) : il expose un dépôt GitHub à un
client MCP sans que le cœur agentique-lab connaisse GitHub.

## Outils exposés

| Outil | Accès | Description |
|---|---|---|
| `github.list_pull_requests` | lecture | Pull requests du dépôt (filtrables par état). |
| `github.get_pull_request` | lecture | Détail d'une pull request. |
| `github.list_issues` | lecture | Issues du dépôt (filtrables par état). |
| `github.merge_pull_request` | sensible, approbation | Fusionne une pull request. |
| `github.close_issue` | sensible, approbation | Ferme une issue. |

Les actions sensibles exigent la **double garde** du projet :
`GITHUB_MCP_ALLOW_WRITES=true` côté serveur **et** `confirm=true` à
chaque appel.

## Contenu

| Fichier | Rôle |
|---|---|
| `server.py` | Branchement FastMCP (SDK officiel `mcp`), transports stdio / streamable-http. |
| `tools.py` | Déclarations d'outils et garde d'approbation — module pur, testé sans réseau. |
| `client.py` | Client de l'API REST GitHub (bibliothèque standard, jeton par l'environnement). |
| `requirements.txt` | Seule dépendance : le SDK MCP officiel. |
| `.env.example` | Configuration exemple (jeton vide, aucun secret). |
| `tests/` | Tests de contrat des outils et de la garde. |

## Branchement pas à pas

1. **Préparer un jeton** GitHub aux portées minimales : lecture du
   dépôt pour les outils de lecture ; écriture sur les pull requests et
   issues seulement si les actions sensibles sont activées. Le jeton se
   fournit par l'environnement, jamais dans un fichier versionné.

2. **Installer et lancer** :

   ```bash
   cd templates/mcp-github
   python3 -m venv .venv && . .venv/bin/activate
   pip install -r requirements.txt
   export GITHUB_REPO=proprietaire/depot
   export GITHUB_TOKEN=...   # depuis votre gestionnaire de secrets
   python server.py          # stdio ; ou GITHUB_MCP_TRANSPORT=streamable-http
   ```

3. **Déclarer dans le client MCP** (exemple générique) :

   ```json
   {
     "mcpServers": {
       "github": {
         "command": "python",
         "args": ["server.py"],
         "cwd": "templates/mcp-github",
         "env": { "GITHUB_REPO": "proprietaire/depot" }
       }
     }
   }
   ```

4. **Activer les actions sensibles** seulement si elles sont voulues :
   `GITHUB_MCP_ALLOW_WRITES=true` côté serveur, `confirm=true` à
   l'appel.

## Tests

```bash
python3 -m unittest discover -s templates/mcp-github/tests -v
```

## Limites

- Un seul dépôt par instance (celui de `GITHUB_REPO`) : lancer une
  instance par dépôt à exposer.
- Pas de pagination au-delà de la première page (50 éléments) ni
  d'outils de recherche : le squelette privilégie la lisibilité.
