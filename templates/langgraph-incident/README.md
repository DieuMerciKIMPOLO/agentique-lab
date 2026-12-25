# Template `langgraph-incident` — analyse d'incidents orchestrée par LangGraph

Adaptateur **optionnel** pour les équipes qui préfèrent orchestrer
l'analyse d'incidents avec LangGraph. Le diagnostic reste fait par le
cœur agentique-lab (API REST) ; le graphe apporte les états explicites,
la reprise sur interruption et le nœud d'approbation humaine.

```
START → analyze → human_approval → record_decision → END
```

- `analyze` appelle `POST /api/incidents/analyze` du cœur ;
- `human_approval` suspend le graphe via `interrupt()` jusqu'à la
  décision d'un humain ;
- `record_decision` transmet la décision au cœur
  (`POST /api/incidents/{id}/approval`) — comme dans le cœur, elle
  n'applique aucune action externe.

## Contenu

| Fichier | Rôle |
|---|---|
| `graph.py` | Le graphe : état typé, trois nœuds, `build_graph()` compilé avec checkpointer mémoire. |
| `config.example.yaml` | Configuration de référence (URL du cœur, jeton, délai d'approbation). |
| `requirements.txt` | LangGraph + httpx. |
| `tests/` | Test de structure du squelette (AST, bibliothèque standard). |

## Branchement pas à pas

1. **Démarrer le cœur** (pile principale du dépôt) et vérifier
   `GET http://localhost:8000/api/health`.

2. **Installer le template** :

   ```bash
   cd templates/langgraph-incident
   python3 -m venv .venv && . .venv/bin/activate
   pip install -r requirements.txt
   ```

3. **Configurer** : `AGENTIQUE_API_URL` vers le cœur, et
   `AGENTIQUE_API_TOKEN` si le cœur exige l'authentification.

4. **Exécuter** un graphe : voir le bloc `__main__` de `graph.py`
   (démonstration) ou importer `build_graph()` depuis votre service.
   L'exécution s'arrête sur l'interruption d'approbation ; reprendre
   avec la même `thread_id` et la décision humaine via
   `Command(resume={...})` de LangGraph.

## Tests

```bash
python3 -m unittest discover -s templates/langgraph-incident/tests -v
```

## Limites

- Checkpointer mémoire par défaut : pour une reprise durable entre
  processus, brancher un checkpointer persistant LangGraph
  (PostgreSQL/SQLite) dans `build_graph(checkpointer=...)`.
- Le graphe ne réimplémente ni le diagnostic ni l'enrichissement LLM :
  ils restent dans le cœur (`enrich_with_llm` est laissé à `false`
  dans le nœud d'analyse du squelette).
