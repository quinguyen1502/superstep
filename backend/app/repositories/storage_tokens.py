"""Short database transactions for Storage collection API tokens."""
from sqlalchemy import select, update

from ..core.errors import AppError
from ..models import StorageApiToken, StorageCollection
from ..models.database import Database
from .storage_library import visible_to


class StorageTokenRepository:
    def __init__(self, db: Database):
        self.db = db

    def list(self, collection_id: str) -> list[StorageApiToken]:
        statement = (
            select(StorageApiToken)
            .where(StorageApiToken.collection_id == collection_id, StorageApiToken.revoked.is_(None))
            .order_by(StorageApiToken.created.desc(), StorageApiToken.id.desc())
        )
        with self.db.session() as session:
            return list(session.scalars(statement))

    def add(self, uid: str, collection_id: str, token: StorageApiToken) -> None:
        with self.db.session() as session:
            locked = session.execute(
                update(StorageCollection)
                .where(StorageCollection.id == collection_id, visible_to(uid))
                .values(name_key=StorageCollection.name_key)
            )
            if not locked.rowcount:
                raise AppError("STORAGE_COLLECTION_NOT_FOUND")
            session.add(token)
            session.commit()

    def change(self, uid: str, collection_id: str, token_id: str, **changes) -> StorageApiToken:
        with self.db.session() as session:
            locked = session.execute(
                update(StorageCollection)
                .where(StorageCollection.id == collection_id, visible_to(uid))
                .values(name_key=StorageCollection.name_key)
            )
            if not locked.rowcount:
                raise AppError("STORAGE_COLLECTION_NOT_FOUND")
            token = session.get(StorageApiToken, token_id)
            if token is None or token.collection_id != collection_id or token.revoked is not None:
                raise AppError("STORAGE_TOKEN_NOT_FOUND")
            for key, value in changes.items():
                setattr(token, key, value)
            session.commit()
            return token

    def resolve(self, token_hash: str) -> tuple[StorageApiToken, StorageCollection] | None:
        statement = (
            select(StorageApiToken, StorageCollection)
            .join(StorageCollection, StorageCollection.id == StorageApiToken.collection_id)
            .where(StorageApiToken.token_hash == token_hash, StorageApiToken.revoked.is_(None))
        )
        with self.db.session() as session:
            row = session.execute(statement).one_or_none()
            return None if row is None else (row[0], row[1])
