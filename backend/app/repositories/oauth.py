from typing import Optional
from sqlalchemy import delete, select, update
from ..models import OAuthClient, OAuthCode, OAuthToken
from ..models.database import Database


class OAuthRepository:
    def __init__(self, db: Database):
        self.db = db

    def get_client(self, client_id: str) -> Optional[OAuthClient]:
        with self.db.session() as s:
            return s.get(OAuthClient, client_id)

    def add_client(self, row: OAuthClient) -> OAuthClient:
        with self.db.session() as s:
            s.add(row)
            s.commit()
            return row

    def add_code(self, row: OAuthCode) -> OAuthCode:
        with self.db.session() as s:
            s.add(row)
            s.commit()
            return row

    def claim_code(self, code_hash: str, now: float) -> Optional[OAuthCode]:
        """Mark an unused authorization code as used atomically and return it."""
        with self.db.session() as s:
            n = s.execute(
                update(OAuthCode)
                .where(OAuthCode.code_hash == code_hash, OAuthCode.used.is_(None))
                .values(used=now)
            ).rowcount
            if n != 1:
                s.rollback()
                return None
            row = s.get(OAuthCode, code_hash)
            s.commit()
            return row

    def delete_expired_codes(self, before: float) -> int:
        with self.db.session() as s:
            n = s.execute(delete(OAuthCode).where(OAuthCode.expires < before)).rowcount
            s.commit()
            return n

    def add_token(self, row: OAuthToken) -> OAuthToken:
        with self.db.session() as s:
            s.add(row)
            s.commit()
            return row

    def get_token(self, tid: str) -> Optional[OAuthToken]:
        with self.db.session() as s:
            return s.get(OAuthToken, tid)

    def by_access_hash(self, access_hash: str) -> Optional[OAuthToken]:
        with self.db.session() as s:
            return s.scalars(select(OAuthToken).where(OAuthToken.access_hash == access_hash)).first()

    def by_refresh_hash(self, refresh_hash: str) -> Optional[OAuthToken]:
        with self.db.session() as s:
            return s.scalars(select(OAuthToken).where(OAuthToken.refresh_hash == refresh_hash)).first()

    def list_active_for_user(self, user_id: str, now: float) -> list[tuple[OAuthToken, str]]:
        with self.db.session() as s:
            rows = s.execute(
                select(OAuthToken, OAuthClient.client_name)
                .join(OAuthClient, OAuthToken.client_id == OAuthClient.client_id)
                .where(
                    OAuthToken.user_id == user_id,
                    OAuthToken.revoked.is_(None),
                    OAuthToken.refresh_expires > now,
                )
                .order_by(OAuthToken.created.desc())
            ).all()
            return [(tok, name) for tok, name in rows]

    def touch_token(self, tid: str, now: float) -> None:
        with self.db.session() as s:
            s.execute(update(OAuthToken).where(OAuthToken.id == tid).values(last_used=now))
            s.commit()

    def revoke_token(self, tid: str, now: float) -> None:
        with self.db.session() as s:
            s.execute(update(OAuthToken).where(OAuthToken.id == tid, OAuthToken.revoked.is_(None)).values(revoked=now))
            s.commit()

    def revoke_by_hash(self, token_hash: str, now: float) -> None:
        with self.db.session() as s:
            s.execute(
                update(OAuthToken)
                .where(
                    OAuthToken.revoked.is_(None),
                    (OAuthToken.access_hash == token_hash) | (OAuthToken.refresh_hash == token_hash),
                )
                .values(revoked=now)
            )
            s.commit()

    def rotate_token(self, old_id: str, new_row: OAuthToken, now: float) -> Optional[OAuthToken]:
        """Atomically revoke the old refresh token and store its rotated replacement."""
        with self.db.session() as s:
            n = s.execute(
                update(OAuthToken)
                .where(OAuthToken.id == old_id, OAuthToken.revoked.is_(None))
                .values(revoked=now)
            ).rowcount
            if n != 1:
                s.rollback()
                return None
            s.add(new_row)
            s.commit()
            return new_row
