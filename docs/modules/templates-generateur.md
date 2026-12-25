# Templates et générateur de projet

La v0.7.0 ajoute, **autour** du cœur et sans le modifier, deux choses :
des **templates** prêts à brancher pour les intégrations les plus
demandées, et un **générateur** qui instancie un nouveau projet à
partir des briques du cœur. La frontière est consignée dans
[ADR-0008](../adr/0008-templates-generateur-frontiere-coeur.md) : le
cœur reste agnostique, les spécificités produit vivent dans les
templates et les adaptateurs.

## Templates

Chaque template est autonome : dossier propre, README de branchement
pas à pas, configuration exemple sans secret réel, et tests de contrat
en bibliothèque standard Python (aucune infrastructure requise).

| Template | Ce qu'il branche | Sur quoi |
|---|---|---|
| `templates/vector-qdrant` | Qdrant comme moteur vectoriel du RAG | Port `VectorStore` du cœur (`backend/app/vector_store.py`) |
| `templates/vector-pgvector` | PostgreSQL + pgvector comme moteur vectoriel | Même port `VectorStore` |
| `templates/mcp-airflow` | Serveur MCP pour Apache Airflow | API REST Airflow ; patron du `mcp-server/` du cœur |
| `templates/mcp-github` | Serveur MCP pour un dépôt GitHub | API REST GitHub ; même patron |
| `templates/langgraph-incident` | Orchestration LangGraph de l'analyse d'incidents | API REST du cœur (`/api/incidents/*`) |
| `templates/langchain-rag` | Chaîne LangChain (LCEL) de questions-réponses | Port RAG du cœur (`/api/rag/answer`) |
| `templates/mistral-workflow-incident` | Workflow Mistral d'analyse d'incidents déployable séparément | Variante de `examples/mistral-workflows/`, nom propre `incident-analysis-template` |
| `templates/temporal-workflow` | Orchestration Temporal de l'analyse d'incidents | API REST du cœur (`/api/incidents/*`), approbation par signal |

Conventions communes :

- **lecture libre, écriture gardée** : dans les serveurs MCP, les
  outils d'écriture ou sensibles exigent la double garde du projet
  (opt-in serveur par variable d'environnement **et** `confirm=true`
  à l'appel) ;
- **approbation ≠ action** : partout, l'approbation humaine enregistre
  une décision, elle n'applique aucune action externe — comme dans le
  cœur ;
- **zéro secret** : les `.env.example` et configurations exemples ne
  contiennent que des valeurs fictives ou vides ; les tests de contrat
  racine (`tests/test_templates_contracts.py`) le vérifient, ainsi que
  l'absence de tout marqueur de rédaction littéral dans les fichiers.

Vérifier un template :

```bash
python3 -m unittest discover -s templates/mcp-airflow/tests -v
```

## Générateur de projet

`scripts/generate-project.py` (bibliothèque standard uniquement)
instancie un squelette dans un dossier cible :

```bash
# Lister les briques
python3 scripts/generate-project.py --list

# Backend seul (défaut)
python3 scripts/generate-project.py --target ../mon-projet --name mon-projet

# Backend + frontend, avec deux templates
python3 scripts/generate-project.py --target ../mon-projet \
    --components backend,frontend \
    --templates vector-qdrant,langgraph-incident

# Serveur MCP seul, worker seul, documentation seule
python3 scripts/generate-project.py --target ../mon-mcp --components mcp
python3 scripts/generate-project.py --target ../mon-worker --components worker
python3 scripts/generate-project.py --target ../ma-doc --components docs

# Tous les templates d'un coup
python3 scripts/generate-project.py --target ../complet --templates all
```

Briques disponibles :

- `backend` : copie `backend/` et la pile racine (`docker-compose.yml`,
  `.env.example`) ;
- `frontend` : copie `frontend/` (sans `node_modules` ni `dist`) ;
  chacun peut donc brancher son propre frontend en l'omettant ;
- `mcp` : copie `mcp-server/` ;
- `worker` : génère un squelette de worker autonome (`worker/`) qui
  scrute l'API du cœur — la logique de traitement y est un point
  d'extension explicite, sans logique métier embarquée ;
- `docs` : copie `docs/`.

Le projet généré contient un `README.md` de démarrage et un manifeste
`.agentique-generated.json` (briques, templates, liste des fichiers).
Le générateur est **générique** : il ne connaît aucun cas d'usage
métier ; les cas d'usage se construisent par-dessus un squelette
instancié, pas dans le générateur.

Gardes du générateur : refus d'un dossier cible non vide sans
`--force`, refus de générer dans le dépôt source, exclusion des
artefacts de build (`node_modules`, `dist`, caches) et de tout fichier
d'environnement réel (`.env`) — seuls les `.env.example`, à valeurs
fictives, sont copiés.

Tests du générateur et des contrats :

```bash
python3 -m unittest discover -s tests -v
```

## Limites

- Les templates sont des squelettes de branchement, pas des produits
  finis : moteurs réels (ASR/TTS, Airflow de production, cluster
  Temporal) et durcissements restent à la charge de l'équipe qui les
  adopte, comme documenté dans chaque README de template.
- Le générateur copie l'état courant du dépôt ; il ne gère ni la mise
  à jour d'un projet déjà généré, ni les migrations entre versions.
