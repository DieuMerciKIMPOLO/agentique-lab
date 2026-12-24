# Mistral Workflows — adaptateur v0.3.0

## Rôle

La v0.3.0 ajoute un adaptateur **Mistral Workflows** derrière le port
`WorkflowProvider`, sans coupler le domaine incident au fournisseur. Le cas de
référence est l'analyse d'incident data :

1. agentique-lab produit un diagnostic structuré local ;
2. le workflow reçoit le diagnostic, la cause probable, le correctif proposé
   et le plan de validation ;
3. l'exécution attend une validation humaine ;
4. l'approbation ou le rejet est envoyé par signal ;
5. aucune action externe n'est appliquée par agentique-lab.

Les logs bruts ne sont pas envoyés au fournisseur distant par défaut. Seul le
diagnostic structuré est transmis dans l'input du workflow.

## Modes

- `WORKFLOW_PROVIDER=local` : mode par défaut, aucun réseau, aucune clé.
  L'adaptateur local matérialise le même contrat, mais n'est pas durable.
- `WORKFLOW_PROVIDER=mistral` : démarrage via l'API Mistral Workflows si
  `MISTRAL_API_KEY` est présente dans l'environnement backend.
- Clé absente ou erreur fournisseur au démarrage : repli local explicite avec
  `fallback_used=true` et une raison non sensible.

Le workflow distant est enregistré par le worker déployable fourni dans
[`examples/mistral-workflows/`](../../examples/mistral-workflows/README.md) :
workflow `incident-analysis`, signal `human_approval`, attente de validation
humaine et résultat `external_action_applied=false`. Le déploiement managed
utilisé par agentique-lab s'appelle `agentique-lab-incident-analysis`.

## Configuration

```dotenv
WORKFLOW_PROVIDER=mistral
MISTRAL_API_KEY=<secret backend uniquement>
MISTRAL_BASE_URL=https://api.mistral.ai/v1
MISTRAL_WORKFLOW_NAME=incident-analysis
# MISTRAL_WORKFLOW_DEPLOYMENT_NAME=
MISTRAL_WORKFLOW_APPROVAL_SIGNAL=human_approval
MISTRAL_WORKFLOW_TIMEOUT_SECONDS=30
```

La clé ne doit jamais être exposée au frontend, aux logs, aux tests ou au
dépôt. Dans l'environnement Muse de Dieu, la clé a été enregistrée dans le
stockage sécurisé. Le worker managed lit le jeton de compte de service
injecté par Mistral : aucune clé API n'est mise dans l'image.

## API agentique-lab

```http
GET  /api/workflows/status
POST /api/workflows/incidents
GET  /api/workflows/incidents/{execution_id}
POST /api/workflows/incidents/{execution_id}/approval
POST /api/workflows/incidents/{execution_id}/cancel
```

Exemple de démarrage :

```json
{
  "title": "PySpark OOM",
  "logs": "java.lang.OutOfMemoryError: Java heap space",
  "idempotency_key": "incident-2026-12-24-001"
}
```

`idempotency_key` produit un `execution_id` déterministe. Répéter le même appel
dans le même processus retourne l'exécution existante au lieu de recréer un
incident. Côté Mistral, cet `execution_id` est aussi transmis à l'API.

## Mapping avec Mistral Workflows

| agentique-lab | Mistral Workflows |
|---|---|
| `execution_id` | `execution_id` fourni à `POST /v1/workflows/{name}/execute` |
| `correlation_id` | `call_context.correlation_id`, attribut de tracing et en-tête `X-Correlation-ID` |
| diagnostic structuré | `input.incident` |
| approbation humaine | signal `human_approval` via `POST /v1/workflows/executions/{id}/signals` |
| annulation | `POST /v1/workflows/executions/{id}/cancel` |
| statut distant | `GET /v1/workflows/executions/{id}` |

Les retries HTTP sont prudents : lecture, annulation et démarrage avec
`execution_id` déterministe peuvent être rejoués sur erreurs transitoires ;
l'envoi du signal d'approbation n'est pas rejoué automatiquement.

## Tests

Les tests CI utilisent `httpx.MockTransport` : démarrage, corrélation,
idempotence, signal d'approbation, annulation, erreur HTTP, timeout et repli
local sans clé. Aucun test CI n'appelle Mistral réel.

Validation réelle effectuée le 24 décembre 2026 :

- déploiement managed `agentique-lab-incident-analysis` créé depuis
  l'archive locale du worker, workflow `incident-analysis` enregistré et actif ;
- exécution de test `incident-test-8ccfbe012a954412` démarrée avec un
  diagnostic PySpark non sensible ;
- signal `human_approval` accepté, exécution terminée `COMPLETED` avec
  `status=approved` et `external_action_applied=false` ;
- l'exécution est visible dans Studio › Workflows › Exécutions sous le nom
  `incident-analysis`.

Point d'attention découvert pendant la validation : ne pas envoyer
`custom_tracing_attributes` à l'exécution avec le SDK worker 4.4.0, cela
provoquait une erreur d'intercepteur de tracing côté worker. La corrélation
passe par `call_context.correlation_id` et l'en-tête `X-Correlation-ID`.

## Limites

- L'état agentique-lab reste en mémoire : après redémarrage, le lien local
  incident/exécution est perdu même si l'exécution Mistral existe encore.
- Le backend ne déploie pas le worker : le déploiement managed se fait depuis `examples/mistral-workflows/`.
- L'approbation ne déclenche aucune action externe : pas de relance de job,
  pas de modification d'infrastructure, pas de pull request automatique.
- La persistance, l'authentification multi-utilisateur et les quotas restent
  des releases ultérieures.
