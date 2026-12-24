# ADR-0004 — Intégrer Mistral Workflows en v0.3.0 derrière une interface d'orchestration

- Statut : Accepté
- Date : 2026-12-24
- Version concernée : v0.3.0

## Contexte

L'orchestrateur maison `asyncio` (voir [ADR-0001](0001-orchestrateur-maison-asyncio.md)) n'est pas durable. Le mainteneur, Data Engineer positionné sur l'IA agentique avec RAG, MCP et LangGraph, veut une version 3 intégrant **Mistral Workflows**, testée correctement, avec vérification dans son dashboard Mistral que les exécutions se déroulent bien.

Le cas d'usage de référence est l'analyse d'incident data : collecte des logs, diagnostic, proposition de correctif, validation humaine, puis action contrôlée. C'est un workflow long, à états, avec approbation — exactement le terrain d'un moteur durable.

## Décision

La v0.3.0, sur la branche `release/v0.3.0`, intégrera Mistral Workflows comme **adaptateur optionnel** derrière l'interface d'orchestration du projet :

- le domaine et le harness ne dépendent pas directement du fournisseur ;
- sans clé Mistral configurée, le repli local explicite reste le comportement par défaut et la démo open source se lance sans compte ;
- la clé est lue uniquement depuis l'environnement backend, enregistrée via le stockage sécurisé, jamais dans le dépôt, le chat, le frontend ou les logs ;
- les tests CI utilisent des mocks ; le test réel et la vérification dans le dashboard Mistral sont des étapes explicites de validation de la release, consignées dans ses notes ;
- le mapping entre concepts du harness (tâche, événement, approbation, corrélation) et concepts Mistral Workflows est documenté.

La comparaison avec Temporal, LangGraph et les autres orchestrateurs est dans [docs/modules/orchestrateurs.md](../modules/orchestrateurs.md).

## Conséquences

- Le projet démontre un workflow agent durable de niveau entreprise, cohérent avec le positionnement du mainteneur.
- La durabilité et la reprise après erreur sont déléguées au moteur, au lieu d'être réimplémentées.
- Dépendance à un fournisseur et à un compte pour le chemin réel : d'où l'adaptateur et le repli local obligatoires.
- Le test réel dépend d'un geste sécurisé du mainteneur pour créer et enregistrer la clé ; il ne peut pas être entièrement automatisé en CI.

## Alternatives écartées

- **Temporal en v0.3.0 à la place de Mistral Workflows** : très solide, mais le mainteneur veut d'abord prouver l'intégration à l'écosystème Mistral ; Temporal reste candidat pour un exemple ultérieur.
- **LangChain comme orchestrateur principal** : utile de façon ciblée pour le RAG, pas comme socle d'orchestration durable.
- **Rendre Mistral obligatoire** : casserait la démo open source pour les utilisateurs sans compte.
