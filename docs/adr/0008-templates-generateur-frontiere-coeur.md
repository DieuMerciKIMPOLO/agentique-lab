# ADR-0008 — Templates et générateur : la spécificité produit hors du cœur

- Statut : Accepté
- Date : 2026-12-25
- Version concernée : v0.7.0

## Contexte

Les demandes d'intégration se multiplient autour du prototype : moteur
vectoriel externe (Qdrant, pgvector), serveurs MCP produit (Airflow,
GitHub), orchestrateurs externes (LangGraph, Temporal), variantes de
déploiement Mistral Workflows. Les intégrer une à une dans le cœur le
transformerait en produit fourre-tout, couplé à chaque fournisseur, et
contredirait le principe qui a guidé les releases précédentes : un
cœur agnostique, des ports, des adaptateurs.

Parallèlement, réutiliser le prototype pour un nouveau projet exigeait
de copier le dépôt à la main et d'en retirer les parties inutiles.

## Décision

1. **Les intégrations vivent dans `templates/`**, un dossier par
   intégration, chacune autonome : code de branchement sur un port ou
   sur l'API REST publique du cœur, configuration exemple sans secret,
   README pas à pas, tests de contrat en bibliothèque standard.
2. **Le cœur ne dépend d'aucun template** et n'en connaît aucun :
   la dépendance va toujours du template vers le cœur (port
   `VectorStore`, API REST), jamais l'inverse. Un template peut être
   supprimé sans rien casser.
3. **Le générateur de projet est générique** : il instancie des
   briques (backend, frontend, serveur MCP, worker, documentation,
   templates sélectionnés) et ne contient aucun cas d'usage métier.
   Les cas d'usage se construisent par-dessus un squelette instancié.
4. Les conventions de sécurité du cœur s'appliquent aux templates :
   double garde pour les écritures MCP, approbation humaine qui
   constate sans appliquer d'action externe, aucun secret réel dans
   les exemples.

## Conséquences

- Le cœur reste petit et stable ; chaque intégration évolue, se
  teste et se supprime indépendamment.
- Les tests de contrat des templates tournent partout (bibliothèque
  standard), sans infrastructure : ils vérifient la structure et les
  gardes, pas les services réels — limite assumée et documentée dans
  chaque template.
- Un nouveau projet démarre en une commande, avec seulement les
  briques utiles (par exemple backend seul, sans frontend imposé).

## Alternatives écartées

- **Intégrer Qdrant/pgvector/Airflow/Temporal dans le cœur** :
  couplage fournisseur permanent, surface de test explosive, et
  contradiction avec les ADR-0004 et ADR-0006 (orchestrateurs et
  adaptateurs derrière des ports).
- **Un dépôt par template** : dispersion de la documentation et des
  conventions ; le monorepo documenté garde la frontière visible et
  les tests de contrat centralisés.
- **Un générateur à cas d'usage** (squelettes métier pré-remplis) :
  figerait des exemples dans l'outil et brouillerait la frontière ;
  les cas d'usage relèvent de projets instanciés, pas du générateur.
