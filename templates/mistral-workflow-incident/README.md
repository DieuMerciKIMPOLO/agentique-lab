# Template `mistral-workflow-incident` — workflow Mistral d'analyse d'incidents, déployable séparément

Variante **template** du workflow livré dans
[`examples/mistral-workflows/`](../../examples/mistral-workflows/) :
même patron (activité de synthèse déterministe → attente du signal
`human_approval` → résultat, **aucune action externe appliquée**), mais
un nom de workflow propre, `incident-analysis-template`, pour la
déployer dans un autre espace ou projet Mistral sans toucher au
déploiement d'origine (`incident-analysis`, déployé et vérifié en
v0.3.1).

## Contenu

| Fichier | Rôle |
|---|---|
| `workflows/incident.py` | Le workflow : modèles d'entrée/sortie, activité `summarize_incident`, signal `human_approval`. |
| `entrypoints/worker.py` | Point d'entrée du worker (`run_worker`). |
| `incident_workflow.py` | Ré-export de compatibilité, comme dans l'exemple d'origine. |
| `pyproject.toml` | Paquet du worker (`mistralai-workflows`, `pydantic`). |
| `.env.example` | Configuration exemple : la clé Mistral reste hors Git. |
| `tests/` | Test de structure du squelette (compilation + contrat, bibliothèque standard). |

## Branchement pas à pas

1. **Installer** :

   ```bash
   cd templates/mistral-workflow-incident
   uv sync        # ou : pip install -e .
   ```

2. **Fournir la clé Mistral** par l'environnement réel
   (`MISTRAL_API_KEY`) — jamais dans un fichier du dépôt.

3. **Lancer le worker** en local :

   ```bash
   python -m entrypoints.worker
   ```

   Le workflow `incident-analysis-template` apparaît alors dans
   Mistral Studio, prêt à recevoir des exécutions.

4. **Exécuter un test** depuis Mistral Studio ou le SDK : entrée
   `{"incident": {...}, "correlation_id": "..."}`, puis envoyer le
   signal `human_approval` avec `{"approved": true}` et vérifier que
   l'exécution se termine en `COMPLETED` avec
   `external_action_applied=false`.

5. **Déployer en géré** (optionnel) : créer un « managed deployment »
   dans Mistral Studio pointant sur ce paquet, sous le nom de votre
   choix (voir `MISTRAL_DEPLOYMENT_NAME` dans `.env.example`).

## Tests

```bash
python3 -m unittest discover -s templates/mistral-workflow-incident/tests -v
```

## Limites

- Le diagnostic d'incident reste produit par le cœur (ou fourni dans
  l'entrée) : l'activité du workflow ne fait que le reformuler, comme
  dans l'exemple d'origine.
- Le délai d'attente de l'approbation est fixé à 24 h dans le
  squelette ; l'expiration termine l'exécution en
  `approval_timeout`, sans décision par défaut.
