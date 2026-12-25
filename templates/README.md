# Templates agentique-lab

Squelettes **prêts à brancher**, autonomes et optionnels : le cœur
agentique-lab ne dépend d'aucun d'eux. Chaque template vit dans son
dossier, avec sa documentation de branchement pas à pas, sa
configuration exemple (aucun secret réel) et ses tests de contrat
(bibliothèque standard Python uniquement).

| Template | Rôle | Branchement |
|---|---|---|
| [`vector-qdrant`](vector-qdrant/) | Moteur vectoriel Qdrant pour le RAG | Adaptateur du port `VectorStore` du cœur + service Compose |
| [`vector-pgvector`](vector-pgvector/) | Moteur vectoriel PostgreSQL + pgvector | Adaptateur du port `VectorStore` du cœur + service Compose |
| [`mcp-airflow`](mcp-airflow/) | Serveur MCP pour Apache Airflow | Processus MCP séparé, lecture libre / écriture sous double garde |
| [`mcp-github`](mcp-github/) | Serveur MCP pour un dépôt GitHub | Processus MCP séparé, lecture libre / actions sensibles sous double garde |
| [`langgraph-incident`](langgraph-incident/) | Orchestration LangGraph de l'analyse d'incidents | Graphe externe branché sur l'API REST du cœur, nœud d'approbation humaine |
| [`langchain-rag`](langchain-rag/) | Chaîne LangChain sur le RAG | Chaîne LCEL branchée sur le port RAG du cœur |
| [`mistral-workflow-incident`](mistral-workflow-incident/) | Workflow Mistral d'analyse d'incidents | Variante déployable séparément du workflow de `examples/mistral-workflows/` |
| [`temporal-workflow`](temporal-workflow/) | Orchestration Temporal de l'analyse d'incidents | Workflow + activités branchés sur l'API REST du cœur, approbation par signal |

## Principes

- **Frontière nette** : un template parle au cœur par ses ports
  (`VectorStore`, RAG) ou par son API REST publique — jamais par ses
  internes. Voir [ADR-0008](../docs/adr/0008-templates-generateur-frontiere-coeur.md).
- **Aucun secret réel** : les configurations exemples ne contiennent
  que des valeurs fictives ou vides ; les vrais secrets passent par
  l'environnement ou un gestionnaire de secrets.
- **Tests de contrat légers** : chaque template se vérifie sans
  infrastructure, par exemple :

  ```bash
  python3 -m unittest discover -s templates/mcp-airflow/tests -v
  ```

- **Sélection à la génération** : le
  [générateur de projet](../scripts/generate-project.py) peut inclure
  les templates choisis dans un nouveau squelette (`--templates`).

Documentation d'ensemble : [Templates et générateur](../docs/modules/templates-generateur.md).
