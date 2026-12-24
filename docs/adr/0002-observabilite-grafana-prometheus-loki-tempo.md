# ADR-0002 — Observabilité Grafana, Prometheus, Loki et Tempo par défaut dans Docker

- Statut : Accepté
- Date : 2026-12-24
- Version concernée : v0.2.0

## Contexte

La v0.1.0 fournissait une observabilité de base : journal d'événements, audit, corrélations et `/api/health`. Il manquait les trois signaux d'une observabilité de production : logs structurés, métriques et traces, ainsi qu'un outil de visualisation.

Le mainteneur a demandé une observabilité complète, visualisable, et **déployée par défaut dans Docker**, pas reléguée à un profil optionnel que personne n'active.

## Décision

La stack d'observabilité démarre par défaut avec `docker compose up --build`, aux côtés du backend et du frontend :

- **Grafana** : outil principal de visualisation, datasources et dashboard provisionnés automatiquement ;
- **Prometheus** : métriques, alimenté par l'endpoint `/metrics` du backend ;
- **Loki** et **Alloy** : collecte et exploration des logs JSON ;
- **Tempo** et **OpenTelemetry Collector** : réception et visualisation des traces.

Volumes nommés, healthchecks, rétention de 7 jours et ports configurables sont prévus. Le panneau « Santé du harness » du frontend donne l'essentiel sans ouvrir Grafana. Le smoke test CI vérifie chaque service. Détails dans [docs/modules/observabilite.md](../modules/observabilite.md).

## Conséquences

- Un contributeur voit immédiatement métriques, logs et traces corrélés, sans configuration manuelle.
- Le démarrage local est plus lourd : 8 services au lieu de 2. La désactivation propre pour poste contraint est documentée, mais le défaut reste complet.
- La cardinalité des métriques doit rester bornée et les logs ne doivent contenir ni prompts, ni documents, ni secrets.
- Les images tierces deviennent une surface de maintenance : Dependabot surveille les images Docker de base.

## Alternatives écartées

- **Profil Docker optionnel** : plus léger, mais l'observabilité resterait invisible et non testée en CI par défaut.
- **Panneau React seul** : utile en complément, insuffisant pour l'exploration de logs, les requêtes PromQL et les traces distribuées.
- **Solution SaaS d'observabilité** : dépendance à un compte et à des secrets, contraire à l'objectif de démo open source autonome.
