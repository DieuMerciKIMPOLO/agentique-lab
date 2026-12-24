"""Migrations de schéma versionnées.

Chaque migration est une fonction `upgrade(engine)` identifiée par un
numéro croissant. Les migrations appliquées sont consignées dans la table
`schema_migrations`, ce qui rend l'opération idempotente et vérifiable
(tests de reprise après redémarrage inclus). Pour ajouter une évolution :
créer une nouvelle fonction, l'enregistrer à la fin de `MIGRATIONS`, ne
jamais modifier une migration déjà publiée.
"""

from __future__ import annotations

from collections.abc import Callable

from sqlalchemy import Engine, text

from .db import Base


def _upgrade_0001_initial(engine: Engine) -> None:
    """Schéma initial v0.4.0 : organisations, utilisateurs et données métier."""
    Base.metadata.create_all(engine)


MIGRATIONS: list[tuple[str, Callable[[Engine], None]]] = [
    ("0001_initial", _upgrade_0001_initial),
]


def run_migrations(engine: Engine) -> list[str]:
    """Applique les migrations manquantes, dans l'ordre. Retourne celles appliquées."""
    with engine.begin() as connection:
        connection.execute(
            text(
                "CREATE TABLE IF NOT EXISTS schema_migrations "
                "(version VARCHAR(64) PRIMARY KEY, applied_at VARCHAR(40) NOT NULL)"
            )
        )
    from .store import now_iso

    applied: list[str] = []
    with engine.connect() as connection:
        done = {row[0] for row in connection.execute(text("SELECT version FROM schema_migrations"))}
    for version, upgrade in MIGRATIONS:
        if version in done:
            continue
        upgrade(engine)
        with engine.begin() as connection:
            connection.execute(
                text("INSERT INTO schema_migrations (version, applied_at) VALUES (:version, :applied_at)"),
                {"version": version, "applied_at": now_iso()},
            )
        applied.append(version)
    return applied


def applied_migrations(engine: Engine) -> list[str]:
    with engine.connect() as connection:
        try:
            rows = connection.execute(text("SELECT version FROM schema_migrations ORDER BY version"))
            return [row[0] for row in rows]
        except Exception:
            return []
