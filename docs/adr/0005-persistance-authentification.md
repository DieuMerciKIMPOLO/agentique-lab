# ADR-0005 — Persistance SQLAlchemy, migrations maison et authentification JWT

- Statut : Accepté
- Date : 2026-12-24
- Version concernée : v0.4.0

## Contexte

Jusqu'à la v0.3.1, tout l'état vivait en mémoire : un redémarrage perdait
sessions, tâches, incidents et documents, et il n'existait ni comptes ni
isolation entre utilisateurs. La roadmap v0.4.0 exige PostgreSQL, Redis,
une authentification multi-utilisateur avec rôles et tenants, sans casser
le démarrage local simple ni la stack Docker existante.

## Décision

- **SQLAlchemy 2** avec un schéma unique portable : PostgreSQL en Docker
  et en production, SQLite en local et dans les tests, mémoire seule si
  `DATABASE_URL` est absente.
- **Migrations versionnées maison** : une liste ordonnée de migrations
  numérotées, appliquées une seule fois et consignées dans
  `schema_migrations`. Pas d'Alembic pour une première migration : le
  mécanisme reste lisible et testable ; Alembic pourra prendre le relais
  quand les migrations deviendront des altérations complexes.
- **Authentification explicite** : mots de passe PBKDF2-HMAC-SHA256 salés
  et JWT HS256 implémentés avec la bibliothèque standard, plutôt qu'une
  dépendance supplémentaire. Rôles `admin`/`user`, organisations comme
  tenants, filtrage des lectures par `organization_id` dans l'API.
- **Redis optionnel** pour le cache et les verrous, avec repli mémoire :
  jamais source de vérité.
- **`AUTH_REQUIRED` désactivé par défaut hors Docker** pour préserver la
  démonstration et les tests existants ; activé par défaut dans Docker
  Compose, avec un administrateur d'amorçage aux secrets fictifs
  documentés.

## Conséquences

- L'état survit aux redémarrages et l'isolation multi-tenant est testée
  de bout en bout (deux organisations, rôles, reprise après redémarrage).
- Le WebSocket vocal et la propagation du tenant dans les workers restent
  à durcir (v0.5.0/v0.6.0).
- Le JWT maison devra être réévalué si des besoins avancés apparaissent
  (rotation de clés, révocation) : une bibliothèque dédiée deviendrait
  alors préférable.

## Alternatives écartées

- **Alembic dès maintenant** : surdimensionné pour un schéma initial.
- **Authentification par sessions cookies côté serveur** : le JWT Bearer
  convient mieux à l'API consommée par le frontend React et les clients
  programmatiques du projet.
- **Persistance tout-Redis** : Redis reste un cache ; la vérité métier
  appartient à la base relationnelle.
