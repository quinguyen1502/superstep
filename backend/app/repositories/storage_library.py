"""Visibility and short database transactions for the Storage library."""
from dataclasses import dataclass
from sqlalchemy import delete, func, inspect, or_, select, update
from sqlalchemy.exc import IntegrityError
from ..models import StorageApiToken, StorageCollection, StorageFile, StorageShare, StorageWorkflowGrant, TeamMember, Workflow
from ..models.database import Database


def visible_to(uid: str):
    membership = select(TeamMember.team_id).where(TeamMember.user_id == uid)
    return or_(StorageCollection.owner_id == uid, StorageCollection.team_id.in_(membership))


def _has_table(session, name: str) -> bool:
    return inspect(session.connection()).has_table(name)


def delete_storage_collections(session, predicate) -> None:
    """Explicit cascade for SQLite. The worker later sweeps unreferenced bytes."""
    ids = select(StorageCollection.id).where(predicate)
    if _has_table(session, StorageApiToken.__tablename__):
        session.execute(delete(StorageApiToken).where(StorageApiToken.collection_id.in_(ids)))
    if _has_table(session, StorageShare.__tablename__):
        session.execute(delete(StorageShare).where(StorageShare.collection_id.in_(ids)))
    if _has_table(session, StorageWorkflowGrant.__tablename__):
        session.execute(delete(StorageWorkflowGrant).where(StorageWorkflowGrant.collection_id.in_(ids)))
    session.execute(delete(StorageFile).where(StorageFile.collection_id.in_(ids)))
    session.execute(delete(StorageCollection).where(predicate))


@dataclass(frozen=True)
class Reservation:
    status: str
    row: StorageFile | None = None


class StorageRepository:
    def __init__(self, db: Database):
        self.db = db

    def create_collection(self, row: StorageCollection) -> bool:
        with self.db.session() as session:
            session.add(row)
            try:
                session.commit()
            except IntegrityError:
                return False
        return True

    def collections(self, uid: str, limit: int, offset: int) -> list[StorageCollection]:
        query = select(StorageCollection).where(visible_to(uid)).order_by(
            StorageCollection.name_key, StorageCollection.id,
        )
        with self.db.session() as session:
            return list(session.scalars(query.limit(limit).offset(offset)))

    def collection(self, uid: str, collection_id: str) -> StorageCollection | None:
        with self.db.session() as session:
            return session.scalar(select(StorageCollection).where(StorageCollection.id == collection_id, visible_to(uid)))

    def delete_empty_collection(self, uid: str, collection_id: str) -> bool:
        scope = (StorageCollection.id == collection_id, visible_to(uid))
        with self.db.session() as session:
            locked = session.execute(update(StorageCollection).where(*scope).values(name_key=StorageCollection.name_key))
            if not locked.rowcount:
                return False
            has_files = select(StorageFile.id).where(StorageFile.collection_id == collection_id).exists()
            removed = session.execute(delete(StorageCollection).where(*scope, ~has_files)).rowcount
            if removed:
                if _has_table(session, StorageApiToken.__tablename__):
                    session.execute(delete(StorageApiToken).where(StorageApiToken.collection_id == collection_id))
                if _has_table(session, StorageShare.__tablename__):
                    session.execute(delete(StorageShare).where(StorageShare.collection_id == collection_id))
                if _has_table(session, StorageWorkflowGrant.__tablename__):
                    session.execute(delete(StorageWorkflowGrant).where(StorageWorkflowGrant.collection_id == collection_id))
            session.commit()
            return bool(removed)

    def grants(self, collection_id: str) -> list[tuple[StorageWorkflowGrant, str | None]]:
        with self.db.session() as session:
            return list(session.execute(
                select(StorageWorkflowGrant, Workflow.name)
                .outerjoin(Workflow, Workflow.id == StorageWorkflowGrant.workflow_id)
                .where(StorageWorkflowGrant.collection_id == collection_id)
                .order_by(StorageWorkflowGrant.created.desc(), StorageWorkflowGrant.workflow_id)
            ))

    def grant(self, collection_id: str, workflow_id: str) -> StorageWorkflowGrant | None:
        with self.db.session() as session:
            return session.get(StorageWorkflowGrant, (collection_id, workflow_id))

    def set_grant(self, uid: str, collection_id: str, grant: StorageWorkflowGrant) -> bool:
        with self.db.session() as session:
            locked = session.execute(update(StorageCollection).where(
                StorageCollection.id == collection_id, visible_to(uid),
            ).values(name_key=StorageCollection.name_key))
            if not locked.rowcount:
                return False
            session.merge(grant)
            session.commit()
            return True

    def revoke_grant(self, uid: str, collection_id: str, workflow_id: str) -> bool:
        with self.db.session() as session:
            locked = session.execute(update(StorageCollection).where(
                StorageCollection.id == collection_id, visible_to(uid),
            ).values(name_key=StorageCollection.name_key))
            if not locked.rowcount:
                return False
            session.execute(delete(StorageWorkflowGrant).where(
                StorageWorkflowGrant.collection_id == collection_id,
                StorageWorkflowGrant.workflow_id == workflow_id,
            ))
            session.commit()
            return True

    def usage(self, collection_id: str) -> tuple[int, int]:
        with self.db.session() as session:
            count, size = session.execute(select(func.count(), func.coalesce(func.sum(StorageFile.size), 0)).where(
                StorageFile.collection_id == collection_id, StorageFile.status == "ready",
            )).one()
            return int(count), int(size)

    def files(self, collection_id: str, search: str, limit: int, offset: int) -> list[StorageFile]:
        query = select(StorageFile).where(StorageFile.collection_id == collection_id, StorageFile.status == "ready")
        if search:
            query = query.where(StorageFile.name_key.contains(search, autoescape=True))
        query = query.order_by(StorageFile.created.desc(), StorageFile.id.desc())
        with self.db.session() as session:
            return list(session.scalars(query.limit(limit).offset(offset)))

    def file(self, collection_id: str, file_id: str) -> StorageFile | None:
        with self.db.session() as session:
            return session.scalar(select(StorageFile).where(
                StorageFile.id == file_id, StorageFile.collection_id == collection_id, StorageFile.status == "ready",
            ))

    def reserve(self, row: StorageFile, quota: int, file_limit: int) -> Reservation:
        with self.db.session() as session:
            # Take the collection's write lock before reading usage on either database.
            locked = session.execute(update(StorageCollection).where(
                StorageCollection.id == row.collection_id, visible_to(row.uploaded_by),
            ).values(name_key=StorageCollection.name_key))
            if not locked.rowcount:
                return Reservation("missing")
            if row.upload_key is not None:
                old = session.scalar(select(StorageFile).where(
                    StorageFile.collection_id == row.collection_id, StorageFile.uploaded_by == row.uploaded_by,
                    StorageFile.upload_key == row.upload_key,
                ))
                if old is not None:
                    return Reservation("existing", old)
            count, used = session.execute(select(func.count(), func.coalesce(func.sum(StorageFile.size), 0)).where(
                StorageFile.collection_id == row.collection_id,
            )).one()
            if count >= file_limit or int(used) + row.size > quota:
                return Reservation("quota")
            session.add(row)
            session.commit()
            return Reservation("reserved", row)

    def publish(self, row: StorageFile) -> bool:
        with self.db.session() as session:
            visible = select(StorageCollection.id).where(StorageCollection.id == row.collection_id, visible_to(row.uploaded_by))
            changed = session.execute(update(StorageFile).where(
                StorageFile.id == row.id, StorageFile.status == "pending", StorageFile.collection_id.in_(visible),
            ).values(status="ready")).rowcount
            session.commit()
            return bool(changed)

    def retire(self, collection_id: str, file_id: str, status: str, uid: str | None = None) -> StorageFile | None:
        query = update(StorageFile).where(
            StorageFile.collection_id == collection_id, StorageFile.id == file_id, StorageFile.status == status,
        )
        if uid is not None:
            query = query.where(StorageFile.collection_id.in_(select(StorageCollection.id).where(visible_to(uid))))
        with self.db.session() as session:
            row = session.scalar(query.values(status="deleting").returning(StorageFile))
            session.commit()
            return row

    def forget(self, file_id: str) -> None:
        with self.db.session() as session:
            if _has_table(session, StorageShare.__tablename__):
                session.execute(delete(StorageShare).where(StorageShare.file_id == file_id))
            session.execute(delete(StorageFile).where(StorageFile.id == file_id, StorageFile.status == "deleting"))
            session.commit()

    def due(self, before: float, limit: int) -> list[StorageFile]:
        with self.db.session() as session:
            return list(session.scalars(select(StorageFile).where(or_(
                StorageFile.status == "deleting",
                (StorageFile.status == "pending") & (StorageFile.created < before),
            )).order_by(StorageFile.created, StorageFile.id).limit(limit)))

    def known(self, ids: list[str], backend: str, location: str) -> set[str]:
        with self.db.session() as session:
            return set(session.scalars(select(StorageFile.id).where(
                StorageFile.id.in_(ids), StorageFile.backend == backend, StorageFile.location == location,
            )))
