# Architecture d'agentique-lab

Ce document explique les mécanismes du prototype. Il décrit une architecture générale et publique, pas l'implémentation interne d'un produit propriétaire.

## Principes

1. **Séparer conversation et travail long.** Un tour vocal ne doit pas attendre un diagnostic, une recherche ou un outil lent.
2. **Rendre l'état explicite.** Sessions, tâches, événements, approbations et audit sont des objets inspectables.
3. **Contrôler les outils.** Un modèle peut proposer ; le harness vérifie schéma, permission et approbation.
4. **Conserver les preuves.** Incidents et RAG retournent leurs sources.
5. **Fonctionner sans fournisseur externe.** Le mode local est le chemin par défaut et testé.
6. **Isoler les adaptateurs.** Mistral est derrière une interface remplaçable.
7. **Ne pas coupler le domaine à l'orchestrateur.** Le harness maison actuel
   doit évoluer vers un port stable, avec des adaptateurs Mistral Workflows,
   LangGraph ou Temporal. Voir [modules/orchestrateurs.md](modules/orchestrateurs.md).

## Architecture en couches

```mermaid
flowchart TB
    subgraph Presentation["Présentation"]
        React["React : composants, hooks, service API"]
    end
    subgraph Interface["Interface applicative"]
        REST["Routes REST FastAPI"]
        WS["WebSocket de session"]
        Models["Modèles Pydantic"]
    end
    subgraph Harness["Harness"]
        Store["Store : sessions, événements, audit"]
        Orchestrator["Orchestrateur : file (mémoire/Redis), workers, quotas, retries"]
        Registry["Registre d'outils"]
    end
    subgraph Domain["Services métier"]
        Incidents["Incidents"]
        Rag["RAG"]
        Voice["Voix"]
    end
    subgraph Adapters["Adaptateurs"]
        Local["LLM local"]
        Mistral["Mistral HTTP"]
        Index["Index RAG hybride (TF-IDF + vecteurs)"]
    end

    React --> REST
    React <--> WS
    REST --> Models --> Harness
    WS --> Harness
    Orchestrator --> Incidents
    Orchestrator --> Rag
    Registry --> Incidents
    Registry --> Rag
    Incidents --> Local
    Incidents -.-> Mistral
    Rag --> Index
    Rag --> Local
    Rag -.-> Mistral
    Voice --> Local
    Voice -.-> Mistral
```

## Tour vocal

```mermaid
sequenceDiagram
    participant Browser as Navigateur
    participant WS as WebSocket
    participant Voice as VoiceService
    participant LLM as Local ou Mistral
    participant Harness as Harness

    Browser->>WS: voice_turn
    WS-->>Browser: transcript_partial
    WS->>Harness: voice.turn_received
    WS->>Voice: response(text)
    Voice->>LLM: génération ou repli local
    LLM-->>Voice: texte
    Voice-->>WS: segments
    loop Segments
        WS-->>Browser: response_segment
    end
    WS-->>Browser: response_complete
```

L'interruption annule la tâche `asyncio` qui diffuse la réponse. Elle n'annule pas automatiquement une tâche métier déjà lancée : interrompre la parole et annuler un travail sont deux décisions distinctes.

## Tâche asynchrone

```mermaid
stateDiagram-v2
    [*] --> queued
    queued --> running: worker disponible
    queued --> cancelled: annulation
    running --> completed: résultat
    running --> queued: erreur transitoire et retry disponible
    running --> failed: erreur définitive ou timeout épuisé
    running --> cancelled: annulation
    completed --> [*]
    failed --> [*]
    cancelled --> [*]
```

Chaque tâche possède :

- un identifiant de tâche ;
- un identifiant de corrélation propagé aux événements ;
- un type et un payload validé par le handler ;
- un statut, une progression et un message ;
- un nombre de tentatives, un maximum de retries et un timeout ;
- un résultat structuré ou une erreur.

## Modèle d'événements

Un événement contient `id`, `type`, `session_id`, `correlation_id`, `payload` et `created_at`.

Événements principaux :

| Famille | Exemples |
|---|---|
| Session | `session.created` |
| Voix | `voice.turn_received`, `voice.interrupted` |
| Tâche | `task.queued`, `task.started`, `task.progress`, `task.retrying`, `task.completed`, `task.failed`, `task.cancelled` |
| Incident | `incident.analyzed`, `incident.approval` |
| Outil | `tool.invoked` |

Le store publie les événements aux abonnés WebSocket de la session. Le journal REST permet aussi de relire l'historique de démonstration.

## Incident avec approbation

```mermaid
flowchart TD
    Logs["Logs utilisateur"] --> Rules["Règles déterministes"]
    Rules --> Evidence["Preuves et confiance"]
    Evidence --> Diagnosis["Cause probable"]
    Diagnosis --> Fix["Correctif proposé"]
    Fix --> Validation["Plan de validation"]
    Validation --> Human{"Approbation humaine ?"}
    Human -->|Oui| Approved["État approuvé<br/>aucune action externe automatique"]
    Human -->|Non| Rejected["État rejeté"]
    Diagnosis -.-> Mistral["Enrichissement Mistral optionnel"]
    Mistral -.-> Human
```

## RAG avec citations

```mermaid
flowchart LR
    Doc["Document texte ou Markdown"] --> Chunk["Découpage avec recouvrement"]
    Chunk --> Index["Index hybride local (TF-IDF + embeddings)"]
    Question["Question"] --> Search["Recherche"]
    Index --> Search
    Search --> Citations["Fragments, scores, provenance"]
    Citations --> Local["Réponse extractive"]
    Citations -.-> Mistral["Synthèse Mistral contrainte"]
    Local --> Answer["Réponse citée"]
    Mistral --> Answer
```

## Registre d'outils

```mermaid
flowchart TD
    Request["Demande d'invocation"] --> Known{"Outil connu ?"}
    Known -->|Non| NotFound["404"]
    Known -->|Oui| Sensitive{"Approbation requise ?"}
    Sensitive -->|Oui, non approuvé| Forbidden["403 + audit"]
    Sensitive -->|Oui, approuvé| Execute["Exécution contrôlée"]
    Sensitive -->|Non| Execute
    Execute --> Trace["Résultat + audit + événement"]
```

## Sécurité

- Secrets uniquement dans l'environnement backend.
- Entrées bornées et validées.
- Aucun outil d'exécution arbitraire.
- Permissions et approbations avant les actions sensibles.
- CORS explicite.
- Repli LLM sans exposition de clé ni de détail d'authentification.

## Observabilité et évaluation

Le prototype fournit événements, audit, progression, corrélations, logs JSON,
métriques Prometheus, traces OpenTelemetry et visualisation Grafana avec Loki
et Tempo. Voir [modules/observabilite.md](modules/observabilite.md).

Pour passer en production, ajouter notamment :

- corrélation automatique logs/traces et exemplars ;
- métriques de latence voix et taux d'interruption ;
- évaluation des diagnostics sur incidents étiquetés ;
- évaluation RAG : rappel des citations, fidélité et abstention ;
- tests de charge WebSocket et workers ;
- alertes sur erreurs fournisseur, coûts et quotas.

## Évolutions structurantes

| Besoin | Remplacement naturel |
|---|---|
| Persistance | PostgreSQL derrière le store |
| File distribuée | Redis, RabbitMQ, SQS ou équivalent |
| Orchestration durable/agentique | Port stable + adaptateurs Mistral Workflows, LangGraph, Temporal ; voir [modules/orchestrateurs.md](modules/orchestrateurs.md) |
| RAG sémantique | embeddings + base vectorielle |
| Voix serveur | WebRTC + ASR/TTS streaming |
| MCP officiel | SDK MCP et transport JSON-RPC |
| Multi-utilisateur | authentification, rôles, quotas, isolation des sessions |
