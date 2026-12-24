# Worker Mistral Workflows — incident-analysis

Worker autonome déployable en **managed deployment** Mistral Workflows.
Il enregistre le workflow `incident-analysis` et le signal
`human_approval`. Après approbation, aucune action externe n'est appliquée
(`external_action_applied=false`).

## Structure

```text
Dockerfile
pyproject.toml
uv.lock
entrypoints/worker.py
workflows/incident.py
incident_workflow.py   # compatibilité, réexporte workflows.incident
```

## Déploiement managed (archive locale)

La méthode officielle sans pousser de code : créer une archive de
déploiement via `POST /v1/workflows/deployments/archives`, uploader le
`.tar.gz` sur l'URL signée, puis créer le déploiement avec
`spec.archive_id` et `spec.dockerfile_path=Dockerfile`.
L'image installe `mistralai-workflows>=3.10` et lit le jeton de compte de
service injecté par Mistral : aucune clé API dans l'image ni dans le dépôt.

Nom de déploiement utilisé par agentique-lab :
`agentique-lab-incident-analysis`.

## Vérification

1. `GET /v1/workflows` contient `incident-analysis`.
2. `POST /v1/workflows/incident-analysis/execute` avec un diagnostic
   structuré non sensible démarre une exécution.
3. `POST /v1/workflows/executions/{id}/signals` avec
   `name=human_approval` approuve.
4. `GET /v1/workflows/executions/{id}` retourne `COMPLETED` et un résultat
   `status=approved`, `external_action_applied=false`.
5. L'exécution est visible dans Studio › Workflows › Exécutions.
