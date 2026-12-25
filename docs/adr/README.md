# Décisions d'architecture (ADR)

Un ADR — *Architecture Decision Record* — consigne en quelques paragraphes une décision structurante : le contexte, la décision prise, ses conséquences et les alternatives écartées. Il permet à un nouveau contributeur de comprendre **pourquoi** le projet est construit ainsi, sans relire tout l'historique.

## Règles

- Un ADR est court : une page maximum.
- Il est numéroté et jamais réécrit après acceptation. Si la décision change, on crée un nouvel ADR qui remplace l'ancien, et on met à jour son statut.
- Statuts possibles : `Proposé`, `Accepté`, `Remplacé par ADR-XXXX`, `Rejeté`.
- Toute décision qui engage l'architecture, un fournisseur ou le processus de release mérite un ADR.

## Index

| ADR | Titre | Statut | Version concernée |
|---|---|---|---|
| [ADR-0001](0001-orchestrateur-maison-asyncio.md) | Orchestrateur maison `asyncio` plutôt qu'un framework d'orchestration | Accepté | v0.1.0 |
| [ADR-0002](0002-observabilite-grafana-prometheus-loki-tempo.md) | Observabilité Grafana, Prometheus, Loki et Tempo par défaut dans Docker | Accepté | v0.2.0 |
| [ADR-0003](0003-versionnement-branches-release.md) | Versionnement par branches `release/vX.Y.Z`, tags et releases GitHub | Accepté | v0.1.0 et suivantes |
| [ADR-0004](0004-mistral-workflows-v0-3-0.md) | Intégrer Mistral Workflows en v0.3.0 derrière une interface d'orchestration | Accepté | v0.3.0 |
| [ADR-0005](0005-persistance-authentification.md) | Persistance SQLAlchemy, migrations maison et authentification JWT | Accepté | v0.4.0 |
| [ADR-0006](0006-montee-en-charge-file-redis-rag-hybride.md) | Montée en charge : file Redis à réservation, quotas par organisation, RAG hybride | Accepté | v0.5.0 |
| [ADR-0007](0007-voix-serveur-webrtc.md) | Voix serveur : ports ASR/TTS, transport WebSocket maintenant, WebRTC conçu mais différé | Accepté | v0.6.0 |
| [ADR-0008](0008-templates-generateur-frontiere-coeur.md) | Templates et générateur : la spécificité produit hors du cœur | Accepté | v0.7.0 |
| [ADR-0009](0009-cas-usage-spark-logs-source-interchangeable.md) | Cas d'usage spark-logs : paquet séparé et source de logs interchangeable | Accepté | v0.8.0 |

## Modèle

```markdown
# ADR-XXXX — Titre de la décision

- Statut : Proposé | Accepté | Remplacé par ADR-YYYY | Rejeté
- Date : AAAA-MM-JJ
- Version concernée : vX.Y.Z

## Contexte

Le problème, les contraintes et les forces en présence.

## Décision

Ce qui est décidé, formulé sans ambiguïté.

## Conséquences

Ce que la décision apporte, ce qu'elle coûte et ce qu'elle rend plus difficile.

## Alternatives écartées

Les options envisagées et pourquoi elles n'ont pas été retenues.
```
