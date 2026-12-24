# Orchestrateurs : du harness maison à Temporal, LangGraph et Mistral Workflows

Ce document explique comment faire évoluer l’orchestration d’`agentique-lab`
sans réécrire le domaine métier et sans coupler le prototype à un fournisseur.
Il couvre l’orchestrateur maison actuel, Temporal, LangGraph, LangChain,
Mistral Workflows, Celery, Airflow, Prefect, Dagster et n8n.

> Les capacités, limites, tarifs et modes d’hébergement des produits externes
> évoluent. Avant une intégration, vérifier la documentation officielle et les
> conditions du fournisseur. Ce document décrit l’architecture d’intégration,
> pas une promesse de compatibilité éternelle.

## Résumé de la recommandation

Pour ce projet :

1. **Conserver l’orchestrateur maison comme mode local par défaut.** Il rend les
   mécanismes visibles, fonctionne sans compte externe et reste facile à tester.
2. **Introduire un port d’orchestration stable** avant d’ajouter un moteur
   externe. Les routes FastAPI, les services métier et le frontend ne doivent
   connaître que ce contrat.
3. **Intégrer Mistral Workflows en `v0.3.0`** comme premier adaptateur externe,
   sur le cas d’usage incident data avec validation humaine, puis vérifier les
   exécutions dans le dashboard Mistral.
4. **Ajouter ensuite des exemples LangGraph et Temporal** sur le même cas
   d’usage, afin de comparer état agentique et durabilité distribuée à contrat
   constant.
5. **Utiliser LangChain de façon ciblée**, surtout pour le RAG avancé
   (loaders, splitters, embeddings, vector stores, retrievers), derrière les
   interfaces existantes. Ne pas en faire le cœur du harness.
6. **Réserver Celery** aux files de jobs simples, **Airflow/Prefect/Dagster**
   aux pipelines data planifiés ou orientés assets, et **n8n** aux
   automatisations d’intégration visuelles. Ce ne sont pas des remplacements
   directs du harness conversationnel.

Le principe directeur est simple : **le domaine décide quoi faire ;
l’orchestrateur décide comment l’exécution survit, reprend, attend et
s’observe**.

## 1. État actuel : l’orchestrateur maison asyncio

Le prototype contient un orchestrateur Python maison dans
`backend/app/orchestrator.py`. Il coordonne des handlers métier enregistrés
dans `backend/app/handlers.py`, notamment :

- `incident_analysis` ;
- `rag_search` ;
- `rag_answer`.

### Ce qu’il fait déjà

- file derrière le port `TaskQueue` : mémoire mono-processus par défaut,
  Redis partagée entre processus depuis la v0.5.0 (réservation atomique,
  voir [Montée en charge](montee-en-charge.md)) ;
- workers asynchrones dans le même processus que FastAPI ;
- quotas par organisation : file d'attente maximale (HTTP 429) et
  concurrence maximale (v0.5.0) ;
- statuts explicites : `queued`, `running`, `completed`, `failed`,
  `cancelled` ;
- progression et messages publiés en événements ;
- retries bornés, timeout par tâche et annulation ;
- `task_id`, `session_id` et `correlation_id` ;
- journal d’audit pour création, échec, achèvement et demande d’annulation ;
- métriques de tâches, retries et durées ;
- logs JSON corrélés et span OpenTelemetry `task.execute` ;
- handlers découplés des routes HTTP et WebSocket.

Ce choix est pédagogique : on voit la file, les workers, les transitions
d’état et les erreurs sans qu’un framework les cache.

### Ses limites

| Limite | Conséquence | Réponse possible |
|---|---|---|
| État en mémoire | Un redémarrage perd tâches, résultats, événements et audit de démonstration | Persistance PostgreSQL ou moteur durable |
| Un seul processus | Pas de répartition horizontale des workers | Workers séparés, file distribuée ou Temporal |
| Reprise absente | Une tâche interrompue ne reprend pas à l’étape suivante | Historique d’exécution et replay, ou checkpoints |
| Attente humaine non durable | Une approbation différée ne survit pas au processus | Signal durable, timer et état persistant |
| Planification limitée | Pas de cron métier, fenêtres, backfill ou dépendances complexes | Airflow, Prefect, Dagster ou schedules Temporal |
| Exactly-once non garanti | Un retry peut répéter un effet externe | Idempotence métier obligatoire |
| Supervision locale | Le frontend voit l’état courant, pas un historique distribué complet | Événements persistés, traces et dashboard externe |

L’orchestrateur maison est donc un **harness de démonstration et de
développement**, pas un moteur d’exécution critique.

## 2. Architecture cible : un port, plusieurs adaptateurs

Le domaine ne doit pas importer Temporal, LangGraph, Celery ou un SDK
fournisseur dans ses services. Il expose des opérations métier pures ou
contrôlées : analyser un incident, rechercher dans le RAG, invoquer un outil,
demander une approbation. L’orchestration les compose.

```mermaid
flowchart TB
    UI["React / WebSocket"] --> API["FastAPI : routes et validation"]
    API --> Port["Port d'orchestration stable<br/>start, get, cancel, signal, events"]
    Port --> Local["Adaptateur maison asyncio<br/>défaut local"]
    Port --> Mistral["Adaptateur Mistral Workflows<br/>v0.3.0"]
    Port --> Temporal["Adaptateur Temporal<br/>exemple durable"]
    Port --> LangGraph["Adaptateur LangGraph<br/>exemple agent à états"]
    Port --> Celery["Adaptateur Celery<br/>jobs simples, si besoin"]

    Local --> Domain["Services métier<br/>incidents, RAG, outils, voix"]
    Mistral --> Domain
    Temporal --> Domain
    LangGraph --> Domain
    Celery --> Domain

    Domain --> LLM["Port LLM<br/>local ou Mistral"]
    Domain --> Tools["Registre d'outils<br/>schémas, permissions, approbation"]
    Port --> Events["Événements normalisés<br/>task.*, approval.*, workflow.*"]
    Events --> Store["Store / audit"]
    Events --> Obs["Logs JSON, métriques, traces"]
    Obs --> Grafana["Grafana<br/>Prometheus, Loki, Tempo"]
```

### Règles de découplage

- Les **payloads** sont des objets JSON sérialisables et versionnés.
- Les **résultats** sont structurés, bornés et sans secret.
- Les **erreurs** distinguent erreur métier définitive, erreur transitoire,
  timeout, annulation et refus d’approbation.
- Les **effets externes** passent par des activités/outils idempotents.
- Les **permissions** sont vérifiées côté serveur, jamais déléguées au modèle.
- Les **événements** émis vers React gardent le même vocabulaire quel que soit
  le moteur.
- La **configuration** choisit l’adaptateur ; le code métier ne contient pas de
  `if provider == ...` dispersés.
- Le **mode local sans clé** reste un chemin de première classe, testé en CI.

### Interface commune proposée

Le contrat doit rester petit. Il ne cherche pas à exposer toutes les
fonctionnalités de chaque moteur, seulement celles dont le harness a besoin.

```python
from dataclasses import dataclass
from typing import Any, Protocol

@dataclass(frozen=True)
class WorkflowRequest:
    kind: str                      # incident_analysis, rag_answer, ...
    payload: dict[str, Any]
    session_id: str | None
    correlation_id: str
    idempotency_key: str
    timeout_seconds: float = 30.0
    max_retries: int = 1

@dataclass(frozen=True)
class WorkflowHandle:
    id: str
    kind: str
    status: str                    # queued, running, waiting_approval, ...
    correlation_id: str
    provider_ref: str | None = None  # run id externe, jamais un secret

class OrchestrationPort(Protocol):
    async def start(self, request: WorkflowRequest) -> WorkflowHandle: ...
    async def get(self, workflow_id: str) -> WorkflowHandle | None: ...
    async def cancel(self, workflow_id: str, reason: str) -> WorkflowHandle | None: ...
    async def signal(
        self, workflow_id: str, name: str, payload: dict[str, Any]
    ) -> WorkflowHandle | None: ...
```

Le signal sert notamment à transmettre `approval.decided`, une interruption
ou une information complémentaire. Un adaptateur qui ne sait pas attendre
durablement doit le déclarer explicitement plutôt que simuler une garantie
qu’il n’a pas.

### Capacités déclarées par adaptateur

Chaque adaptateur devrait publier ses capacités pour l’interface et les tests :

```python
@dataclass(frozen=True)
class OrchestratorCapabilities:
    durable: bool
    resumable: bool
    human_signal: bool
    timers: bool
    distributed_workers: bool
    provider_dashboard: bool
```

Cela évite de promettre dans l’UI une reprise après crash avec l’adaptateur
maison, ou un dashboard fournisseur avec LangGraph local.

## 3. Cas d’usage de référence : incident data avec approbation

Tous les adaptateurs doivent être comparés sur le même scénario, sinon la
comparaison devient marketing. Le scénario de référence est l’incident data :

```mermaid
flowchart TD
    Start["Démarrer incident_analysis<br/>logs bornés + idempotency_key"] --> Collect["Collecter et normaliser les preuves"]
    Collect --> Diagnose["Diagnostic déterministe<br/>catégorie, confiance, preuves"]
    Diagnose --> Enrich{"Enrichissement LLM activé ?"}
    Enrich -->|Oui| LLM["Appel LLM backend<br/>timeout, retry transitoire, fallback"]
    Enrich -->|Non| Proposal["Cause probable + correctif + validation"]
    LLM --> Proposal
    Proposal --> Approval{"Validation humaine"}
    Approval -->|Approuvé| Approved["État approuvé<br/>aucune action externe automatique"]
    Approval -->|Rejeté| Rejected["État rejeté + motif"]
    Approval -->|Timeout| Expired["Approbation expirée"]
    Approved --> Audit["Audit + événements + métriques"]
    Rejected --> Audit
    Expired --> Audit
```

Points importants :

- le diagnostic déterministe reste la source de preuves ;
- le LLM enrichit, il ne décide pas seul ;
- l’approbation ne déclenche pas de patch automatique dans le prototype ;
- si une action externe est ajoutée plus tard, elle devient une activité
  séparée, idempotente, permissionnée et auditée ;
- l’attente humaine peut durer minutes, heures ou jours : c’est là que la
  durabilité change tout.

### Séquence d’approbation humaine

```mermaid
sequenceDiagram
    participant UI as React
    participant API as FastAPI
    participant Port as Port d'orchestration
    participant Engine as Moteur choisi
    participant Domain as Services métier
    participant Human as Validateur

    UI->>API: POST tâche incident_analysis
    API->>Port: start(request, idempotency_key)
    Port->>Engine: créer workflow/run
    Engine->>Domain: analyser les logs
    Domain-->>Engine: diagnostic + correctif proposé
    Engine-->>Port: waiting_approval
    Port-->>UI: événement approval.requested
    Human->>UI: approuver ou rejeter
    UI->>API: POST décision
    API->>Port: signal approval.decided
    Port->>Engine: reprendre avec la décision
    Engine-->>Port: completed ou rejected
    Port-->>UI: événement final + audit
```

Avec l’adaptateur maison, cette séquence fonctionne tant que le processus vit.
Avec Temporal ou un workflow fournisseur durable, l’attente et la reprise
doivent survivre aux redémarrages, sous réserve des garanties réelles du
moteur et de sa configuration.

## 4. Mapping des concepts

Les noms changent selon les outils. Le tableau ci-dessous donne une traduction
de travail, pas une équivalence parfaite.

| Concept du harness | Maison asyncio | Temporal | LangGraph | Mistral Workflows | Celery | Airflow / Prefect / Dagster |
|---|---|---|---|---|---|---|
| Exécution longue | tâche | workflow execution | run / thread | workflow run | task / chain | DAG run / flow run / run |
| Étape avec effet externe | handler | activity | node / tool node | étape ou connecteur selon API | task | task / op / asset |
| État | dict en mémoire | état du workflow + historique | state du graphe + checkpoint éventuel | état géré par la plateforme | backend de résultats | métadonnées d’orchestration |
| Attente humaine | statut + événement local | signal + condition/timer | interrupt + resume selon configuration | étape d’approbation ou signal selon API | pas natif durable | capteurs, pauses ou patterns spécifiques |
| Retry | boucle bornée | retry policy activity/workflow | retry de nœud selon configuration | politique plateforme à vérifier | retry task | retries de tâche |
| Timer | `asyncio.sleep` / timeout | timer durable | logique applicative/checkpoint | timer plateforme à vérifier | countdown/ETA | schedule, sensor, deferrable |
| Annulation | `Task.cancel()` | cancellation request | interruption du run | annulation API à vérifier | revoke, coopératif selon tâche | arrêt de run/tâche |
| Reprise après crash | non | oui, par historique/replay | si checkpointer persistant | selon garanties plateforme | redelivery possible, pas replay métier | reprise de tâches/runs selon moteur |
| Dashboard | React + Grafana | Temporal UI | outils LangSmith ou équivalent si utilisés | dashboard Mistral | Flower ou équivalent | UI native |

### Pseudo-code de mapping

```python
# Domaine : aucun import de moteur externe.
async def analyze_incident(payload: IncidentInput) -> IncidentDiagnosis:
    evidence = collect_evidence(payload.logs)
    diagnosis = diagnose(evidence)
    return await maybe_enrich_with_llm(diagnosis)

# Adaptateur : traduit le contrat commun vers le moteur.
class ExampleAdapter:
    async def start(self, request: WorkflowRequest) -> WorkflowHandle:
        run = await engine.start(
            workflow=request.kind,
            input=request.payload,
            idempotency_key=request.idempotency_key,
            correlation_id=request.correlation_id,
        )
        return WorkflowHandle(
            id=run.id,
            kind=request.kind,
            status=normalize_status(run.status),
            correlation_id=request.correlation_id,
            provider_ref=run.provider_ref,
        )
```

La fonction `normalize_status` est essentielle : React et l’audit ne doivent
pas apprendre le vocabulaire interne de chaque fournisseur.

## 5. Comparaison détaillée

| Critère | Maison asyncio | Temporal | LangGraph | LangChain | Mistral Workflows | Celery | Airflow / Prefect / Dagster | n8n |
|---|---|---|---|---|---|---|---|---|
| Nature | harness local | exécution durable distribuée | graphe d’état agentique | bibliothèque d’intégration LLM | workflows managés Mistral | file de jobs | orchestration data | automatisation visuelle |
| Durabilité | non | forte | dépend du checkpointer | non en soi | à vérifier selon offre/API | broker/backend selon config | métadonnées persistantes | selon déploiement |
| Human-in-the-loop | local | signal/timer adaptés | interrupt/resume adaptés | à construire | pertinent si supporté | à construire | possible mais pas conversationnel | formulaires/étapes possibles |
| Reprise | non | replay et historique | checkpoint | non | plateforme | redelivery | retry/reprise de tâches | reprise d’exécution selon config |
| Scalabilité | un processus | workers distribués | processus/app à scaler | bibliothèque | managée | workers distribués | workers/schedulers | workers selon déploiement |
| Observabilité | intégrée au projet | UI + métriques/traces à brancher | traces applicatives, LangSmith optionnel | callbacks/traces | dashboard fournisseur + corrélation à brancher | Flower/logs/métriques | UI native + logs | UI native |
| Lock-in | aucun | modèle Temporal, mais open source/self-host possible | framework Python | framework Python | fournisseur Mistral | faible à moyen | moyen | moyen |
| Complexité | faible | élevée mais structurante | moyenne | moyenne, risque d’abstraction opaque | moyenne, dépend API/dashboard | moyenne | élevée pour ce prototype | faible pour intégrations, plus faible en code |
| Meilleur usage ici | défaut local et pédagogie | workflows critiques longs | agent à états et boucles | RAG et intégrations ciblées | v0.3 et écosystème Mistral | jobs batch simples | pipelines data planifiés | connecteurs métier visuels |

### 5.1 Temporal

Temporal est le choix le plus solide quand l’exécution elle-même est critique :
workflow long, timers, signaux, retries, annulation, reprise après crash et
workers distribués. Le modèle workflow/activity impose une discipline utile :
le workflow orchestre de façon déterministe, les activités font les effets
externes.

À prévoir :

- serveur Temporal ou offre managée, workers séparés et namespaces ;
- versionnement des workflows et compatibilité des historiques ;
- activités idempotentes pour LLM, outils et écritures externes ;
- propagation `correlation_id`, trace context et identité du validateur ;
- tests de replay et de signaux ;
- exploitation : rétention, visibilité, quotas, sauvegarde et montée de version.

Temporal n’est pas un framework d’agent : il ne remplace ni le prompt, ni le
RAG, ni les permissions d’outils. Il rend l’exécution fiable.

### 5.2 LangGraph

LangGraph est pertinent quand le raisonnement suit un graphe d’états explicite :
diagnostic, vérification, boucle de correction, appel d’outil, attente humaine,
reprise avec un état typé. Il est plus proche du comportement agentique que
Temporal ou Celery.

À prévoir :

- schéma d’état strict et sérialisable ;
- checkpointer persistant si la reprise est requise ;
- nœuds petits, testables, sans effets cachés ;
- interruptions humaines et reprise avec décision ;
- limites de boucle, budget LLM, timeouts et garde-fous ;
- traces par nœud et corrélation avec les événements du harness.

LangGraph ne doit pas devenir une seconde source de vérité concurrente du
store. Le port d’orchestration normalise statuts et événements.

### 5.3 LangChain

LangChain n’est pas d’abord un orchestrateur durable. C’est une boîte à outils
d’intégration LLM : modèles, prompts, loaders, splitters, embeddings, vector
stores, retrievers, outils et chaînes.

Usage recommandé ici :

- derrière `RagService`, pour comparer TF-IDF local et RAG sémantique ;
- pour des loaders documentaires ou vector stores précis ;
- avec des tests de contrat qui empêchent le framework de fuiter dans l’API ;
- en gardant citations, scores et provenance dans notre format.

Usage déconseillé :

- remplacer l’orchestrateur maison par des chaînes opaques ;
- disperser des objets LangChain dans les routes, le store ou le frontend ;
- dépendre d’un callback propriétaire comme seule observabilité.

### 5.4 Mistral Workflows

Mistral Workflows est l’intégration prioritaire de la `v0.3.0`, car elle
relie le prototype à l’écosystème Mistral déjà utilisé de façon optionnelle et
au positionnement entreprise de Dieu.

Objectifs de l’intégration :

- créer ou référencer un workflow d’incident data côté Mistral ;
- démarrer une exécution depuis le backend uniquement ;
- transmettre un payload borné, sans secret ni logs bruts excessifs ;
- récupérer statut, résultat, erreurs et référence d’exécution ;
- gérer l’approbation humaine selon les capacités réelles de l’API ;
- vérifier dans le dashboard Mistral que le workflow et ses runs sont visibles
  et cohérents ;
- conserver le fallback local et l’adaptateur maison si Mistral est absent,
  indisponible ou non configuré.

Points à vérifier avant codage définitif :

- modèle d’authentification et périmètre de la clé ;
- création/déploiement du workflow : API, SDK, console ou code ;
- signaux, timers, annulation, retries et idempotence ;
- webhooks ou polling pour les changements de statut ;
- rétention des entrées/sorties et règles de confidentialité ;
- limites de taille des logs et des résultats ;
- coûts, quotas et région de traitement ;
- corrélation entre run Mistral, `task_id`, `correlation_id` et traces Tempo.

La clé Mistral reste dans l’environnement backend ou le stockage sécurisé. Elle
ne va ni dans GitHub, ni dans React, ni dans les logs, ni dans les payloads de
workflow.

### 5.5 Celery

Celery convient aux jobs asynchrones simples et distribués : génération de
rapport, ingestion documentaire, enrichissement batch, notifications. Avec un
broker et un backend de résultats, il scale mieux que la file asyncio.

Il est moins adapté aux workflows conversationnels longs avec état métier,
attente humaine durable, timers complexes et reprise déterministe. Les retries
et la redelivery exigent aussi une idempotence stricte.

### 5.6 Airflow, Prefect et Dagster

Ces outils excellent dans les pipelines data :

- **Airflow** : DAGs planifiés, écosystème large, exploitation batch ;
- **Prefect** : flows Python, déploiements et observabilité de runs ;
- **Dagster** : assets data, lignage, qualité et matérialisations.

Ils peuvent orchestrer l’ingestion RAG, l’évaluation nocturne des diagnostics,
la préparation de datasets ou des rapports. Ils ne sont pas le meilleur cœur
pour un tour vocal, une session interactive ou une approbation conversationnelle
fine. Les intégrer comme **planificateurs data périphériques** est plus sain
que les mettre au centre du harness.

### 5.7 n8n

n8n est utile pour connecter rapidement des services métier : formulaires,
webhooks, CRM, messagerie, tickets, notifications et validations simples. Son
éditeur visuel aide les équipes non développeuses.

Pour `agentique-lab`, n8n serait un adaptateur d’intégration ou un exemple
d’automatisation périphérique, pas le moteur principal : le prototype veut
montrer du code Python lisible, des contrats typés, des tests et une
observabilité maîtrisée.

## 6. Stratégie d’intégration par release

Le versionnement suit des branches `release/vX.Y.Z`, un tag et une release
GitHub par version.

| Version | Objectif | Critère de sortie |
|---|---|---|
| `v0.1.0` | Prototype initial, orchestrateur maison | Publiée |
| `v0.2.0` | Observabilité complète Grafana/Prometheus/Loki/Tempo/OTel | Publiée |
| `v0.3.0` | Adaptateur Mistral Workflows sur incident data | Tests mocks + test réel contrôlé + dashboard Mistral vérifié |
| `v0.4.0` | Exemple LangGraph du même scénario | État typé, interrupt/resume, tests de contrat |
| `v0.5.0` | Exemple Temporal durable | Crash/reprise, signal, timer, annulation testés |
| Version ultérieure | LangChain ciblé RAG sémantique | Comparaison TF-IDF/embeddings avec citations et évaluation |

L’ordre peut changer, mais pas le principe : **un adaptateur à la fois, même
scénario, mêmes tests de contrat, documentation des écarts**.

### Configuration cible

```dotenv
# local | mistral_workflows | langgraph | temporal | celery
ORCHESTRATOR_PROVIDER=local

# Mistral : backend uniquement, jamais dans le frontend ou GitHub
MISTRAL_API_KEY=
MISTRAL_WORKFLOW_ID=
MISTRAL_WORKFLOW_TIMEOUT_SECONDS=60

# Temporal : exemple futur
TEMPORAL_ADDRESS=localhost:7233
TEMPORAL_NAMESPACE=default
TEMPORAL_TASK_QUEUE=agentique-lab
```

La configuration v0.3.0 suit l’API Mistral Workflows documentée et reste
`local` par défaut pour qu’un clone du dépôt démarre sans compte externe.
Voir [mistral-workflows.md](mistral-workflows.md).

### Structure de code cible

```text
backend/app/
├── workflows.py                         # port + adaptateurs local/Mistral
├── services/incident_workflow_service.py # cas d’usage, repli, idempotence
└── api/workflows.py                     # routes HTTP minces
```

La v0.3.0 garde volontairement une structure compacte. Un package
`orchestration/` pourra apparaître lorsque LangGraph ou Temporal ajoutera un
second adaptateur externe réel.

## 7. Tests

### Tests de contrat communs

Chaque adaptateur doit passer la même suite, avec des capacités déclarées :

- démarrage d’un `incident_analysis` valide ;
- rejet d’un type inconnu et d’un payload invalide ;
- statut initial et transitions normalisées ;
- progression ou absence explicite de progression ;
- résultat structuré et erreur structurée ;
- annulation avant et pendant exécution ;
- timeout ;
- retry transitoire puis succès ;
- échec définitif après retries ;
- approbation approuvée, rejetée et expirée ;
- idempotence : même `idempotency_key`, pas de double effet ;
- corrélation : `correlation_id` présent dans événements, logs et traces ;
- aucun secret dans payload, résultat, erreur, log ou métrique.

### Tests spécifiques

| Adaptateur | Tests indispensables |
|---|---|
| Maison | file, workers, annulation, timeout, retries, arrêt propre |
| Mistral Workflows | client mocké, erreurs HTTP, polling/webhook, statut inconnu, fallback, test réel opt-in séparé de la CI |
| LangGraph | transitions de graphe, boucle bornée, interrupt/resume, checkpoint |
| Temporal | workflow/activity, signal, timer, cancellation, replay, reprise après arrêt worker |
| Celery | broker de test, redelivery, idempotence, révocation coopérative |
| Airflow/Prefect/Dagster | parsing du pipeline, tâches/assets, retries, backfill ou matérialisation selon outil |

### Reprise après crash

Le test de reprise doit être explicite :

1. démarrer un workflow qui atteint `waiting_approval` ;
2. arrêter le worker ou le backend ;
3. redémarrer ;
4. envoyer la décision ;
5. vérifier un seul état final et un seul effet externe ;
6. vérifier audit, événements et traces de bout en bout.

Si un adaptateur ne passe pas ce test, sa capacité `durable` vaut `false`.
C’est une information produit, pas un échec honteux.

### CI et tests réels fournisseur

- La CI GitHub ne doit exiger aucune clé Mistral.
- Les appels fournisseur sont mockés dans les tests automatiques.
- Un test réel Mistral Workflows est opt-in, manuel ou protégé, avec données
  synthétiques.
- La vérification dashboard est une étape de validation de release : workflow
  visible, run visible, statut cohérent, erreur lisible, corrélation retrouvée.

## 8. Observabilité

L’observabilité de la `v0.2.0` doit rester le socle commun : Grafana pour
visualiser, Prometheus pour les métriques, Loki pour les logs JSON, Tempo pour
les traces OpenTelemetry et le panneau React pour l’état immédiat. Voir
[observabilite.md](observabilite.md).

### Identifiants à propager

| Identifiant | Usage |
|---|---|
| `request_id` | requête HTTP entrante |
| `session_id` | conversation ou session utilisateur |
| `task_id` / `workflow_id` | exécution côté harness |
| `correlation_id` | relier API, événements, logs, traces et audit |
| `provider_ref` | run externe Mistral/Temporal/autre, sans secret |
| `trace_id` / `span_id` | corrélation OpenTelemetry |
| `idempotency_key` | éviter les doubles effets, sans donnée personnelle |

### Métriques recommandées

- `agentique_workflows_total{provider,kind,status}` ;
- `agentique_workflow_duration_seconds{provider,kind,status}` ;
- `agentique_workflow_waiting_approval{provider,kind}` ;
- `agentique_workflow_retries_total{provider,kind,step}` ;
- `agentique_workflow_errors_total{provider,kind,error_type}` ;
- latence et erreurs des appels LLM et outils, déjà présentes dans le socle ;
- âge du plus vieux workflow en attente ;
- nombre de workers actifs et profondeur de file quand le moteur l’expose.

Éviter les labels à cardinalité explosive : pas de `task_id`, `session_id`,
texte de log, prompt ou identifiant utilisateur dans les métriques Prometheus.
Ces détails vont dans les logs corrélés, les traces ou l’audit, avec rétention
adaptée.

### Logs et traces

- Logs JSON : événement, statut, durée, provider, type d’erreur, identifiants
  techniques bornés.
- Jamais de clé API, prompt complet, document complet ou logs bruts sensibles.
- Spans : `workflow.start`, `workflow.step`, `approval.wait`,
  `tool.invoke`, `llm.call`, `workflow.signal`, `workflow.cancel`.
- Attributs de span bornés : provider, kind, statut, tentative, modèle si
  pertinent, sans contenu utilisateur.
- Dashboard Grafana : taux de succès, p95, erreurs par provider, workflows en
  attente, retries, latence LLM/outils, logs corrélés et liens Tempo.

Le dashboard fournisseur, par exemple Mistral, complète Grafana. Il ne le
remplace pas : Grafana montre le système complet, le dashboard fournisseur
montre l’exécution côté plateforme.

## 9. Sécurité, permissions et secrets

- Les clés fournisseur restent côté backend, dans l’environnement ou un
  coffre de secrets.
- Aucun secret dans GitHub, React, payload de workflow, événement, log, trace,
  métrique ou capture d’écran.
- Les payloads sont bornés, validés et minimisés avant envoi externe.
- Les logs d’incident peuvent contenir des chemins, identifiants ou données
  sensibles : redaction et limites de taille avant tout envoi.
- L’approbation humaine exige une identité authentifiée et un rôle autorisé
  dans une version multi-utilisateur.
- Les outils sensibles gardent schéma, permission, approbation et audit, quel
  que soit l’orchestrateur.
- Les webhooks entrants doivent être authentifiés, rejouables sans double
  effet et protégés contre les rejeux.
- Les adaptateurs externes doivent avoir timeouts, retries bornés, circuit
  breaker ou fallback explicite.
- La rétention des entrées/sorties chez un fournisseur doit être documentée
  avant usage avec des données réelles.

## 10. Critères de choix en entreprise

| Question | Orientation |
|---|---|
| Le workflow doit-il survivre à un crash pendant des heures ou des jours ? | Temporal ou workflow managé durable |
| Le comportement est-il un graphe d’agent avec boucles et état riche ? | LangGraph, avec checkpoint si reprise requise |
| Le besoin principal est-il d’intégrer modèles, retrievers et vector stores ? | LangChain ciblé, derrière une interface |
| L’entreprise est-elle déjà engagée dans Mistral et veut-elle un dashboard fournisseur ? | Mistral Workflows, après vérification API, données et coûts |
| S’agit-il de jobs batch simples à scaler ? | Celery ou file managée |
| S’agit-il de pipelines data planifiés, assets et lignage ? | Airflow, Prefect ou Dagster selon culture data |
| S’agit-il d’automatisations métier visuelles entre SaaS ? | n8n |
| Faut-il démontrer et tester sans compte externe ? | Orchestrateur maison local |

Autres critères à évaluer avant décision :

- hébergement, région, souveraineté et sous-traitants ;
- modèle de coût : exécutions, durée, stockage d’historique, egress ;
- limites de payload, concurrence, rétention et quotas ;
- qualité des SDK Python, typage, tests et documentation ;
- exploitation : sauvegarde, montée de version, observabilité, support ;
- portabilité : effort pour changer de moteur sans réécrire le domaine ;
- conformité : audit, accès, chiffrement, journalisation, suppression ;
- compétences de l’équipe et coût d’apprentissage.

## 11. Décision pour agentique-lab

La décision retenue est une **architecture hexagonale légère** :

- domaine métier indépendant ;
- port d’orchestration stable ;
- adaptateur maison par défaut ;
- Mistral Workflows en `v0.3.0` ;
- LangGraph et Temporal en exemples comparables ;
- LangChain limité au RAG et aux intégrations ;
- observabilité commune Grafana/Prometheus/Loki/Tempo ;
- tests de contrat identiques pour tous les adaptateurs.

Cette approche montre trois compétences complémentaires : comprendre le
mécanisme, intégrer un fournisseur réel et savoir choisir un moteur durable
sans confondre bibliothèque LLM, graphe agentique, file de jobs et
orchestration data.
