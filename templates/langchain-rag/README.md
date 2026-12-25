# Template `langchain-rag` — chaîne LangChain sur le port RAG du cœur

Adaptateur **optionnel** pour les équipes qui consomment le RAG
d'agentique-lab depuis un écosystème LangChain. L'indexation, la
recherche hybride (lexicale + vectorielle, filtrée par organisation)
et les citations restent dans le cœur ; la chaîne LCEL appelle
`POST /api/rag/answer` et met la réponse en forme (texte + sources
numérotées avec scores).

## Contenu

| Fichier | Rôle |
|---|---|
| `chain.py` | Chaîne LCEL : `ask_core` (appel au cœur) puis `format_answer` (citations) ; `build_chain()` la compose. |
| `config.example.yaml` | Configuration de référence (URL du cœur, jeton, limite de fragments). |
| `requirements.txt` | `langchain-core` uniquement + httpx : pas besoin du paquet `langchain` complet. |
| `tests/` | Test de structure du squelette (AST, bibliothèque standard). |

## Branchement pas à pas

1. **Démarrer le cœur** (pile principale du dépôt) et y indexer des
   documents (panneau « Réponses avec citations » ou
   `POST /api/documents`).

2. **Installer le template** :

   ```bash
   cd templates/langchain-rag
   python3 -m venv .venv && . .venv/bin/activate
   pip install -r requirements.txt
   ```

3. **Configurer** : `AGENTIQUE_API_URL` vers le cœur, et
   `AGENTIQUE_API_TOKEN` si le cœur exige l'authentification.

4. **Utiliser la chaîne** :

   ```python
   from chain import build_chain

   chain = build_chain()
   print(chain.invoke("Quelle est la politique de relance des tâches ?"))
   ```

   La chaîne se compose ensuite comme n'importe quel `Runnable`
   LangChain (dans un graphe LangGraph, un agent, une API…).

## Tests

```bash
python3 -m unittest discover -s templates/langchain-rag/tests -v
```

## Limites

- La chaîne consomme les réponses du cœur ; elle n'indexe rien et ne
  remplace ni l'embedder ni le vector store du cœur (voir les templates
  `vector-qdrant` et `vector-pgvector` pour ces branchements).
- Le formatage des citations suit la forme actuelle de la réponse de
  `/api/rag/answer` (`answer`, `citations[]` avec `source`/`score`).
