"""Short transactions and lookups for Storage public share links."""
from sqlalchemy import or_, select, update

from ..core.errors import AppError
from ..models import StorageCollection, StorageFile, StorageShare
from ..models.database import Database
from .storage_library import visible_to


class StorageShareRepository:
    def __init__(self, db: Database):
        self.db = db

    @staticmethod
    def _active(collection_id: str):
        return StorageShare.collection_id == collection_id, StorageShare.revoked.is_(None)

    @staticmethod
    def _get(session, collection_id: str, share_id: str) -> tuple[StorageShare, StorageFile | None]:
        row = session.execute(
            select(StorageShare, StorageFile)
            .outerjoin(StorageFile, StorageFile.id == StorageShare.file_id)
            .where(StorageShare.id == share_id, *StorageShareRepository._active(collection_id))
        ).one_or_none()
        if row is None:
            raise AppError("STORAGE_SHARE_NOT_FOUND")
        return row[0], row[1]

    def list(self, collection_id: str, limit: int, offset: int) -> list[tuple[StorageShare, StorageFile | None]]:
        statement = (
            select(StorageShare, StorageFile)
            .outerjoin(StorageFile, StorageFile.id == StorageShare.file_id)
            .where(*self._active(collection_id))
            .order_by(StorageShare.created.desc(), StorageShare.id.desc())
            .limit(limit)
            .offset(offset)
        )
        with self.db.session() as session:
            return [(row[0], row[1]) for row in session.execute(statement)]

    def get(self, collection_id: str, share_id: str) -> tuple[StorageShare, StorageFile | None]:
        with self.db.session() as session:
            return self._get(session, collection_id, share_id)

    def add(self, uid: str, collection_id: str, share: StorageShare) -> StorageFile | None:
        with self.db.session() as session:
            locked = session.execute(
                update(StorageCollection)
                .where(StorageCollection.id == collection_id, visible_to(uid))
                .values(name_key=StorageCollection.name_key)
            )
            if not locked.rowcount:
                raise AppError("STORAGE_COLLECTION_NOT_FOUND")
            target: StorageFile | None = None
            if share.file_id is not None:
                target = session.scalar(
                    select(StorageFile).where(
                        StorageFile.id == share.file_id,
                        StorageFile.collection_id == collection_id,
                        StorageFile.status == "ready",
                    )
                )
                if target is None:
                    raise AppError("STORAGE_FILE_NOT_FOUND")
            session.add(share)
            session.commit()
            return target

    def change(self, uid: str, collection_id: str, share_id: str, **changes) -> tuple[StorageShare, StorageFile | None]:
        with self.db.session() as session:
            locked = session.execute(
                update(StorageCollection)
                .where(StorageCollection.id == collection_id, visible_to(uid))
                .values(name_key=StorageCollection.name_key)
            )
            if not locked.rowcount:
                raise AppError("STORAGE_COLLECTION_NOT_FOUND")
            share, target = self._get(session, collection_id, share_id)
            for key, value in changes.items():
                setattr(share, key, value)
            session.commit()
            return share, target

    def resolve(self, token_hash: str) -> tuple[StorageShare, StorageCollection, StorageFile | None] | None:
        statement = (
            select(StorageShare, StorageCollection, StorageFile)
            .join(StorageCollection, StorageCollection.id == StorageShare.collection_id)
            .outerjoin(StorageFile, StorageFile.id == StorageShare.file_id)
            .where(StorageShare.token_hash == token_hash, StorageShare.revoked.is_(None))
        )
        with self.db.session() as session:
            row = session.execute(statement).one_or_none()
            return None if row is None else (row[0], row[1], row[2])

    def is_current(self, collection_id: str, file_id: str | None, token_hash: str, now: float) -> bool:
        statement = select(StorageShare.id).where(
            *self._active(collection_id),
            StorageShare.token_hash == token_hash,
            or_(StorageShare.expires_at.is_(None), StorageShare.expires_at > now),
        )
        if file_id is not None:
            file_ready = select(StorageFile.id).where(
                StorageFile.id == file_id,
                StorageFile.collection_id == collection_id,
                StorageFile.status == "ready",
            ).exists()
            statement = statement.where(StorageShare.file_id == file_id, file_ready)
        else:
            statement = statement.where(StorageShare.file_id.is_(None))
        with self.db.session() as session:
            return session.scalar(statement) is not None
