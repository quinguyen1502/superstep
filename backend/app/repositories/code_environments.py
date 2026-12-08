"""Single outstanding build across API processes, with expiry after interruptions."""
from __future__ import annotations
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from ..models import CodeEnvironment
from ..models.database import Database


class CodeEnvironmentRepository:
    def __init__(self, db: Database):
        self.db = db

    def expire_build(self, cutoff: float) -> None:
        with self.db.session() as session:
            session.execute(update(CodeEnvironment).where(
                CodeEnvironment.status == "building", CodeEnvironment.created < cutoff,
            ).values(status="failed"))
            session.commit()

    def list(self, *, ready_only: bool) -> list[CodeEnvironment]:
        query = select(CodeEnvironment).order_by(CodeEnvironment.name, CodeEnvironment.language, CodeEnvironment.version.desc())
        if ready_only:
            query = query.where(CodeEnvironment.status == "ready")
        with self.db.session() as session:
            return list(session.scalars(query))

    def get(self, version_id: str) -> CodeEnvironment | None:
        with self.db.session() as session:
            return session.get(CodeEnvironment, version_id)

    def start(self, version_id: str, name: str, language: str, packages: list[str], now: float) -> CodeEnvironment | None:
        with self.db.session() as session:
            latest = session.scalar(select(func.max(CodeEnvironment.version)).where(
                CodeEnvironment.name == name, CodeEnvironment.language == language,
            ))
            row = CodeEnvironment(
                id=version_id, name=name, language=language, version=(latest or 0) + 1,
                packages=packages, status="building", created=now,
            )
            session.add(row)
            try:
                session.commit()
            except IntegrityError:
                return None
            return row

    def finish(self, version_id: str, *, image: str | None, error: str | None) -> None:
        with self.db.session() as session:
            session.execute(update(CodeEnvironment).where(
                CodeEnvironment.id == version_id, CodeEnvironment.status == "building",
            ).values(status="ready" if image else "failed", image=image, error=error))
            session.commit()
