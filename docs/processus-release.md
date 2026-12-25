# Processus de release

Ce document décrit comment une version de **agentique-lab** passe de l'idée à la release GitHub : branches, milestones, protection de branche, checklist et scans de sécurité.

La décision de fond est consignée dans [ADR-0003](adr/0003-versionnement-branches-release.md) et l'historique des versions dans le [CHANGELOG](../CHANGELOG.md).

## Principes

- Une version = une branche `release/vX.Y.Z` visible, un tag `vX.Y.Z`, une release GitHub et une entrée de changelog.
- `main` ne reçoit que du code passé par pull request et CI verte.
- Chaque release a un thème clair : v0.1.0 prototype initial, v0.2.0 observabilité, v0.3.0 Mistral Workflows.
- Aucun secret dans le code, les tests, les logs, les notes de release ou les captures.

```mermaid
flowchart LR
    Milestone["Milestone vX.Y.Z<br/>issues et objectif"] --> Branch["Branche release/vX.Y.Z"]
    Branch --> Dev["Développement<br/>tests à tous les niveaux"]
    Dev --> PR["Pull request vers main"]
    PR --> CI["CI verte<br/>backend, frontend, smoke Docker"]
    CI --> Merge["Fusion dans main"]
    Merge --> Tag["Tag vX.Y.Z"]
    Tag --> Release["Release GitHub<br/>notes + archive + checksums"]
    Release --> Changelog["CHANGELOG daté"]
```

## Étapes

### 1. Ouvrir la version

- Créer un **milestone GitHub** `vX.Y.Z` avec l'objectif de la version en une phrase.
- Y rattacher les issues prévues ; les issues hors périmètre restent hors milestone.
- Créer la branche `release/vX.Y.Z` depuis `main` à jour.
- Ajouter dans le [CHANGELOG](../CHANGELOG.md) une section « En cours — vX.Y.Z » sous « Non publié ».

### 2. Développer et stabiliser

- Commits lisibles sur la branche release ; pas de travail sans rapport avec le thème de la version.
- Tests à tous les niveaux : unitaires, intégration, composants, smoke Docker.
- Documentation mise à jour dans la même branche : README, module concerné et ADR si une décision structurante est prise.
- Les correctifs d'une version déjà publiée partent de sa branche release et donnent un correctif `vX.Y.Z+1`.

### 3. Fusionner

- Ouvrir la pull request `release/vX.Y.Z` → `main` avec le problème, la solution, les tests exécutés et les limites restantes.
- Attendre tous les checks verts : backend, frontend et smoke test Docker.
- Fusionner, puis vérifier le run de publication des images GHCR déclenché sur `main`.

### 4. Publier

- Créer le tag `vX.Y.Z` sur le commit de fusion et la release GitHub avec des notes en français : contenu, tests, limites connues et étapes de validation particulières — par exemple, pour la v0.3.0, le test réel Mistral Workflows et sa vérification dans le dashboard Mistral.
- Le workflow de release joint l'archive source et `SHA256SUMS.txt`.
- Dater l'entrée du changelog et fermer le milestone.
- Garder la branche release visible ; elle sert de référence et de base aux correctifs.

## Milestones GitHub

Un milestone par version, nommé exactement comme la release :

| Milestone | Thème | État |
|---|---|---|
| `v0.1.0` | Prototype agentique initial | Publiée |
| `v0.2.0` | Observabilité complète Grafana/Prometheus/Loki/Tempo | Publiée |
| `v0.3.0` | Intégration Mistral Workflows ; exécution réelle et dashboard à vérifier séparément | Publiée |
| `v0.4.0` | Persistance et authentification | Publiée |
| `v0.5.0` | RAG avancé et montée en charge | Publiée |
| `v0.6.0` | Voix serveur, MCP officiel et qualité | Publiée |
| `v0.7.0` | Templates et générateur de projet à briques optionnelles | Publiée |
| `v0.8.0` | Cas d'usage Jupyter/Spark : logs réels et source de logs interchangeable | Publiée |
| `v1.0.0` | Production stable | Prévue |

La trajectoire compte **9 releases** au total (la v0.8.0 a été
intercalée avant la v1.0.0, à la demande du mainteneur, pour livrer le
cas d'usage Jupyter/Spark avant le gel fonctionnel de la production).

Règles d'usage :

- une issue appartient à un seul milestone ;
- le milestone ne se ferme que lorsque la release est publiée, pas à la fusion ;
- ce qui glisse hors d'une version est déplacé explicitement vers le milestone suivant, jamais laissé en suspens.

## Protection de la branche `main`

À activer dans les réglages GitHub du dépôt, la PR v0.2.0 étant fusionnée :

- pull request obligatoire avant fusion, y compris pour le mainteneur ;
- checks de statut requis : les jobs CI backend, frontend et smoke test Docker ;
- branche à jour avec `main` avant fusion ;
- interdiction des force-push et de la suppression de `main` ;
- historique linéaire ou fusion par squash, au choix du mainteneur, mais un seul mode cohérent.

Objectif : aucun code n'entre dans `main` sans tests verts, et chaque fusion correspond à une version ou à un correctif identifiable.

## Scans de sécurité CI — plan d'intégration

État actuel : **Dependabot** surveille déjà pip, npm, GitHub Actions et les images Docker de base (voir `.github/dependabot.yml`).

Plan proposé, à intégrer dans une branche dédiée après la v0.2.0, un scan à la fois avec vérification du run :

| Scan | Outil | Périmètre | Intégration proposée |
|---|---|---|---|
| Dépendances Python | `pip-audit` | `backend/requirements*.txt` | Job CI séparé, échec si vulnérabilité connue non ignorée explicitement |
| Dépendances npm | `npm audit` | `frontend/package-lock.json` | Job CI séparé, seuil `--audit-level=high` pour éviter le bruit |
| Analyse statique | CodeQL | Python et JavaScript | Workflow GitHub dédié, sur PR et hebdomadaire, résultats dans l'onglet Security |
| Secrets | Gitleaks ou secret scanning GitHub | Historique et PR | Activation du secret scanning du dépôt, puis scan en CI si besoin |
| Images Docker | Trivy ou équivalent | Images GHCR backend/frontend | Après publication, rapport sans bloquer la release au premier passage |

Règles d'intégration :

- chaque scan arrive dans sa propre pull request, avec un run vert de démonstration ;
- un scan qui échoue doit dire quoi corriger ; pas d'ignore global silencieux ;
- les exceptions sont datées, justifiées et revues à chaque release ;
- aucun secret supplémentaire n'est requis pour `pip-audit`, `npm audit` et CodeQL sur un dépôt public.

## Checklist de release

- [ ] Milestone `vX.Y.Z` à jour, issues restantes déplacées explicitement
- [ ] Branche `release/vX.Y.Z` stabilisée, documentation et ADR à jour
- [ ] Tests relancés : unitaires, intégration, couverture, composants, build
- [ ] Pull request vers `main` fusionnée avec CI verte, smoke Docker inclus
- [ ] Images GHCR publiées et vérifiées
- [ ] Tag `vX.Y.Z` et release GitHub publiés avec notes en français
- [ ] Validations particulières consignées — par exemple dashboard Mistral pour la v0.3.0
- [ ] [CHANGELOG](../CHANGELOG.md) daté, milestone fermé, branche release conservée
