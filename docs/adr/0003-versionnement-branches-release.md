# ADR-0003 — Versionnement par branches `release/vX.Y.Z`, tags et releases GitHub

- Statut : Accepté
- Date : 2026-12-24
- Version concernée : v0.1.0 et suivantes

## Contexte

Le prototype évolue par ajouts structurants : v0.1.0 prototype initial, v0.2.0 observabilité, v0.3.0 Mistral Workflows. Pousser chaque modification directement sur `main` rendrait l'historique illisible et empêcherait de retrouver l'état exact d'une version livrée.

Le mainteneur a demandé des branches release numérotées et visibles, une release de l'existant avant toute nouvelle modification, puis une nouvelle release par ensemble de modifications.

## Décision

Chaque version suit le même cycle :

1. créer la branche **`release/vX.Y.Z`** depuis `main` ;
2. développer et stabiliser sur cette branche ;
3. ouvrir une pull request vers `main` et attendre la CI verte ;
4. fusionner dans `main` ;
5. créer le **tag `vX.Y.Z`** et la **release GitHub** avec ses notes ;
6. mettre à jour le [CHANGELOG](../../CHANGELOG.md).

Les branches release restent visibles après publication. Elles servent à stabiliser et corriger une version, pas à développer indéfiniment. Le processus complet, les milestones et la protection de branche sont décrits dans [docs/processus-release.md](../processus-release.md).

## Conséquences

- Traçabilité complète : branche, tag, release, notes et changelog décrivent le même état.
- Progression lisible pour un visiteur du dépôt : chaque version raconte une étape.
- Discipline d'ingénierie : tests, CI et revue avant fusion, plutôt que des pushes en vrac sur `main`.
- En contrepartie, le nombre de branches augmente ; il faut éviter d'y accumuler du travail sans rapport avec la version.

## Alternatives écartées

- **Tags seuls, sans branches release** : plus simple, mais aucune branche visible pour stabiliser ou corriger une version.
- **Développement continu sur `main` avec releases ponctuelles** : rapide, mais historique confus et état livré difficile à isoler.
- **GitFlow complet** (`develop`, `feature/*`, `hotfix/*`) : trop de cérémonie pour un prototype maintenu par une personne.
