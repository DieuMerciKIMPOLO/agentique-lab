# ADR-0001 — Orchestrateur maison `asyncio` plutôt qu'un framework d'orchestration

- Statut : Accepté
- Date : 2026-12-24
- Version concernée : v0.1.0

## Contexte

Le prototype doit montrer le mécanisme complet d'un harness d'agent : sessions, file de tâches, workers, progression, annulation, retries, timeouts, corrélation, événements, audit et approbations. C'est un projet open source à visée pédagogique autant que technique : les mécanismes essentiels doivent rester lisibles et testables, sans devenir opaques derrière un framework.

Les candidats externes étaient LangChain/LangGraph, Temporal, Celery, Airflow/Prefect et Mistral Workflows. Chacun apporte de la durabilité ou des intégrations, mais aussi un couplage, une courbe d'apprentissage et parfois une dépendance à un compte ou à une infrastructure.

## Décision

Le cœur du prototype utilise un **orchestrateur maison en Python `asyncio`** : file en mémoire, workers asynchrones, statuts, annulation, retries, timeouts, identifiants de corrélation, événements et audit.

Les orchestrateurs externes seront ajoutés plus tard comme **adaptateurs optionnels** derrière une interface d'orchestration stable, jamais comme dépendance obligatoire du cœur. La comparaison détaillée est dans [docs/modules/orchestrateurs.md](../modules/orchestrateurs.md).

## Conséquences

- Le code reste concis, modulaire et testable unitairement, sans service externe à démarrer pour la démo.
- La démo open source se lance sans compte fournisseur.
- En contrepartie, l'orchestrateur n'est **pas durable** : si le backend redémarre, les tâches en mémoire sont perdues. Il n'est ni distribué, ni multi-processus.
- La durabilité demandera soit une persistance de l'état, soit un adaptateur vers un moteur durable comme Temporal ou Mistral Workflows.

## Alternatives écartées

- **LangChain partout** : accélère les intégrations, mais couple le domaine au framework et rend les mécanismes essentiels moins lisibles.
- **Temporal dès la v0.1.0** : excellent pour la durabilité, mais infrastructure et modèle mental lourds pour un premier prototype pédagogique.
- **Celery** : adapté aux tâches distribuées classiques, moins aux workflows d'agent à états avec approbation humaine.
- **Airflow/Prefect/Dagster** : pensés pour les pipelines data planifiés, pas pour l'interaction agent en temps réel.
