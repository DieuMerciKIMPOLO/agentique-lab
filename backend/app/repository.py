"""Accès persistant aux données métier et aux comptes.

Le repository expose des dictionnaires (le format historique de
l'application) et masque SQLAlchemy au reste du code. Toutes les lectures
métier sont filtrées par `organization_id` : c'est le point d'application
de l'isolation multi-tenant.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from .db import (
    AuditRow,
    DocumentRow,
    EventRow,
    IncidentRow,
    Organization,
    SessionRow,
    TaskRow,
    User,
)
from .migrations import run_migrations
from .store import new_id, now_iso


class Repository:
    def __init__(self, engine) -> None:
        self.engine = engine
        self._sessions = sessionmaker(bind=engine, expire_on_commit=False, future=True)
        run_migrations(engine)

    # -- organisations & utilisateurs -------------------------------------
    def create_organization(self, name: str) -> dict[str, Any]:
        org = Organization(id=new_id("org"), name=name, created_at=now_iso())
        with self._sessions() as session:
            session.add(org)
            session.commit()
        return {"id": org.id, "name": org.name, "created_at": org.created_at}

    def get_organization(self, organization_id: str) -> dict[str, Any] | None:
        with self._sessions() as session:
            org = session.get(Organization, organization_id)
            return None if org is None else {"id": org.id, "name": org.name, "created_at": org.created_at}

    def create_user(self, organization_id: str, email: str, password_hash: str, role: str = "user") -> dict[str, Any]:
        user = User(
            id=new_id("user"),
            organization_id=organization_id,
            email=email.lower(),
            password_hash=password_hash,
            role=role,
            is_active=True,
            created_at=now_iso(),
        )
        with self._sessions() as session:
            session.add(user)
            session.commit()
        return self._user_dict(user)

    def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        with self._sessions() as session:
            user = session.scalar(select(User).where(User.email == email.lower()))
            return None if user is None else self._user_dict(user, with_hash=True)

    def get_user(self, user_id: str) -> dict[str, Any] | None:
        with self._sessions() as session:
            user = session.get(User, user_id)
            return None if user is None else self._user_dict(user)

    def list_users(self, organization_id: str) -> list[dict[str, Any]]:
        with self._sessions() as session:
            users = session.scalars(
                select(User).where(User.organization_id == organization_id).order_by(User.created_at)
            ).all()
            return [self._user_dict(user) for user in users]

    @staticmethod
    def _user_dict(user: User, with_hash: bool = False) -> dict[str, Any]:
        data = {
            "id": user.id,
            "organization_id": user.organization_id,
            "email": user.email,
            "role": user.role,
            "is_active": user.is_active,
            "created_at": user.created_at,
        }
        if with_hash:
            data["password_hash"] = user.password_hash
        return data

    # -- données métier ----------------------------------------------------
    def save_session(self, record: dict[str, Any]) -> None:
        self._upsert(
            SessionRow,
            record["id"],
            organization_id=record.get("organization_id", "local"),
            user_id=record.get("user_id"),
            title=record.get("title", ""),
            status=record.get("status", "active"),
            data=record,
            created_at=record["created_at"],
            updated_at=record.get("updated_at", record["created_at"]),
        )

    def list_sessions(self, organization_id: str) -> list[dict[str, Any]]:
        with self._sessions() as session:
            rows = session.scalars(
                select(SessionRow).where(SessionRow.organization_id == organization_id).order_by(SessionRow.created_at)
            ).all()
            return [dict(row.data) for row in rows]

    def save_task(self, record: dict[str, Any]) -> None:
        self._upsert(
            TaskRow,
            record["id"],
            organization_id=record.get("organization_id", "local"),
            user_id=record.get("user_id"),
            session_id=record.get("session_id"),
            type=record.get("type", ""),
            status=record.get("status", "queued"),
            data=record,
            created_at=record["created_at"],
            updated_at=record.get("updated_at", record["created_at"]),
        )

    def list_tasks(self, organization_id: str) -> list[dict[str, Any]]:
        with self._sessions() as session:
            rows = session.scalars(
                select(TaskRow).where(TaskRow.organization_id == organization_id).order_by(TaskRow.created_at)
            ).all()
            return [dict(row.data) for row in rows]

    def get_task(self, task_id: str) -> dict[str, Any] | None:
        """Une tâche par identifiant, toutes organisations (workers partagés)."""
        with self._sessions() as session:
            row = session.get(TaskRow, task_id)
            return dict(row.data) if row is not None else None

    def append_event(self, record: dict[str, Any]) -> None:
        with self._sessions() as session:
            session.add(
                EventRow(
                    id=record["id"],
                    organization_id=record.get("organization_id", "local"),
                    session_id=record.get("session_id"),
                    type=record["type"],
                    correlation_id=record["correlation_id"],
                    payload=record.get("payload", {}),
                    created_at=record["created_at"],
                )
            )
            session.commit()

    def list_events(self, organization_id: str, limit: int = 500) -> list[dict[str, Any]]:
        with self._sessions() as session:
            rows = session.scalars(
                select(EventRow)
                .where(EventRow.organization_id == organization_id)
                .order_by(EventRow.created_at)
                .limit(limit)
            ).all()
            return [
                {
                    "id": row.id,
                    "type": row.type,
                    "session_id": row.session_id,
                    "correlation_id": row.correlation_id,
                    "payload": row.payload,
                    "created_at": row.created_at,
                }
                for row in rows
            ]

    def append_audit(self, record: dict[str, Any]) -> None:
        with self._sessions() as session:
            session.add(
                AuditRow(
                    id=record["id"],
                    organization_id=record.get("organization_id", "local"),
                    user_id=record.get("user_id"),
                    action=record["action"],
                    details=record.get("details", {}),
                    created_at=record["created_at"],
                )
            )
            session.commit()

    def list_audit(self, organization_id: str, limit: int = 500) -> list[dict[str, Any]]:
        with self._sessions() as session:
            rows = session.scalars(
                select(AuditRow)
                .where(AuditRow.organization_id == organization_id)
                .order_by(AuditRow.created_at)
                .limit(limit)
            ).all()
            return [
                {"id": row.id, "action": row.action, "details": row.details, "created_at": row.created_at}
                for row in rows
            ]

    def save_incident(self, record: dict[str, Any]) -> None:
        self._upsert(
            IncidentRow,
            record["id"],
            organization_id=record.get("organization_id", "local"),
            user_id=record.get("user_id"),
            title=record.get("title", ""),
            category=record.get("category", "inconnu"),
            status=record.get("status", "diagnosed"),
            data=record,
            created_at=record["created_at"],
            updated_at=record.get("approved_at") or record["created_at"],
        )

    def list_incidents(self, organization_id: str) -> list[dict[str, Any]]:
        with self._sessions() as session:
            rows = session.scalars(
                select(IncidentRow)
                .where(IncidentRow.organization_id == organization_id)
                .order_by(IncidentRow.created_at)
            ).all()
            return [dict(row.data) for row in rows]

    def save_document(self, record: dict[str, Any], content: str) -> None:
        with self._sessions() as session:
            existing = session.get(DocumentRow, record["id"])
            if existing is None:
                session.add(
                    DocumentRow(
                        id=record["id"],
                        organization_id=record.get("organization_id", "local"),
                        user_id=record.get("user_id"),
                        title=record["title"],
                        source=record["source"],
                        content=content,
                        created_at=record["created_at"],
                    )
                )
                session.commit()

    def list_documents(self, organization_id: str) -> list[dict[str, Any]]:
        with self._sessions() as session:
            rows = session.scalars(
                select(DocumentRow)
                .where(DocumentRow.organization_id == organization_id)
                .order_by(DocumentRow.created_at)
            ).all()
            return [
                {
                    "id": row.id,
                    "title": row.title,
                    "source": row.source,
                    "content": row.content,
                    "organization_id": row.organization_id,
                    "user_id": row.user_id,
                    "created_at": row.created_at,
                }
                for row in rows
            ]

    # -- aide interne ------------------------------------------------------
    def _upsert(self, model: type, row_id: str, **values: Any) -> None:
        with self._sessions() as session:
            row = session.get(model, row_id)
            if row is None:
                session.add(model(id=row_id, **values))
            else:
                for key, value in values.items():
                    setattr(row, key, value)
            session.commit()
