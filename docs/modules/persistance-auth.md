# Persistance et authentification (v0.4.0)

La v0.4.0 fait passer agentique-lab d'un état **en mémoire** à un état
**persistant et multi-utilisateur**, sans changer l'expérience de
démonstration locale.

## Vue d'ensemble

```mermaid
flowchart LR
    UI[Frontend React<br/>écran de connexion] -->|JWT Bearer| API[API FastAPI]
    API --> AUTH[Authentification<br/>PBKDF2 + JWT HS256]
    API --> STORE[Store<br/>mémoire + écriture base]
    STORE --> DB[(PostgreSQL en Docker<br/>SQLite en local/tests)]
    API --> CACHE[Cache / verrous<br/>Redis ou mémoire]
    DB --> MIG[Migrations versionnées<br/>schema_migrations]
```

## Persistance

- **PostgreSQL** (service `postgres` de Docker Compose) stocke : sessions,
  tâches, événements, journal d'audit, incidents et documents RAG, en plus
  des organisations et des utilisateurs.
- **Même schéma en SQLite** pour le mode local et les tests :
  `DATABASE_URL=sqlite:///./data/agentique.db`. Sans `DATABASE_URL`, le
  mode mémoire historique reste actif.
- Le `Store` écrit chaque mutation en base (quand un repository est
  configuré) et **recharge l'état au démarrage** : sessions, tâches,
  incidents, événements, audit et documents survivent à un redémarrage.
  C'est vérifié par un test de reprise (`test_persistence_survives_restart`).
- **Migrations versionnées** (`backend/app/migrations.py`) : chaque
  migration a un numéro (`0001_initial`, …), s'applique dans l'ordre, une
  seule fois, et est consignée dans la table `schema_migrations`. Ne jamais
  modifier une migration publiée ; en ajouter une nouvelle.

## Redis

`REDIS_URL` active un cache et des verrous courts adossés à Redis
(service `redis` de Docker Compose, persistance AOF). Sans Redis — ou s'il
est injoignable — repli automatique sur un cache mémoire du processus.
Redis n'est **jamais** la source de vérité : il ne contient que du cache
et de l'état éphémère.

## Authentification multi-utilisateur

- **Comptes** : inscription (`POST /api/auth/register`) qui crée une
  **organisation** (tenant) et son premier utilisateur **admin**.
- **Mots de passe** : PBKDF2-HMAC-SHA256 salé (240 000 itérations),
  jamais stockés ni journalisés en clair.
- **Sessions** : JWT HS256 signé par `JWT_SECRET`, échéance
  `JWT_EXPIRE_MINUTES` (720 par défaut). Le frontend stocke le jeton et
  l'envoie en `Authorization: Bearer …`.
- **Rôles** : `admin` (crée les utilisateurs de son organisation via
  `POST /api/auth/users`) et `user` (usage normal). Les endpoints
  d'administration exigent le rôle admin (403 sinon).
- **Isolation multi-tenant** : chaque enregistrement métier porte
  `organization_id` et `user_id`. Les lectures (sessions, tâches,
  incidents, documents, événements, audit) sont filtrées par
  l'organisation de l'utilisateur connecté : une organisation ne voit
  jamais les données d'une autre. Les identifiants d'une autre
  organisation répondent 404, pas 403, pour ne pas révéler leur existence.
- **Compte initial** : `BOOTSTRAP_ADMIN_EMAIL` / `BOOTSTRAP_ADMIN_PASSWORD`
  créent l'administrateur au premier démarrage si le compte n'existe pas.
  Dans Docker Compose, les valeurs par défaut sont des **secrets de
  développement fictifs, documentés comme tels** — à remplacer avant tout
  usage réel.

## Modes de fonctionnement

| Mode | Configuration | Comportement |
|---|---|---|
| Démonstration locale | rien | Mémoire seule, pas d'authentification, comme avant la v0.4.0 |
| Local persistant | `DATABASE_URL=sqlite:///...` | Persistance SQLite, auth activable |
| Docker complet | `docker compose up --build` | PostgreSQL + Redis, `AUTH_REQUIRED=true` par défaut, observabilité complète |

`AUTH_REQUIRED=false` (défaut hors Docker) conserve l'utilisateur local
historique : aucun endpoint n'exige de jeton, l'isolation s'applique au
tenant `local`. `AUTH_REQUIRED=true` exige un JWT valide sur les
endpoints métier ; `/api/health`, `/metrics`, `/api/observability` et
`/api/auth/*` restent accessibles pour l'exploitation et la connexion.

## Frontend

- `GET /api/auth/config` indique si l'authentification est requise.
- Si oui et qu'aucun jeton valide n'est stocké, un **écran de connexion**
  (connexion ou création d'organisation) s'affiche avant l'application.
- La barre d'état affiche l'utilisateur connecté, son rôle et son
  organisation, avec un bouton de déconnexion.

## Limites connues

- Le WebSocket vocal n'exige pas encore de jeton (à durcir en v0.6.0).
- L'index RAG reste mono-processus : les documents persistés sont
  réindexés au démarrage. Depuis la v0.5.0, la recherche est hybride
  (TF-IDF + embeddings) et **filtrée par organisation au niveau des
  fragments** ; les adaptateurs vectoriels externes (pgvector, Qdrant)
  sont documentés mais non livrés.
- Depuis la v0.5.0, le tenant est **propagé dans les tâches
  asynchrones** : les événements et l'audit des workers portent
  l'organisation de la tâche exécutée.
- Pas de récupération de mot de passe ni de vérification d'e-mail :
  périmètre volontairement limité pour cette release.
