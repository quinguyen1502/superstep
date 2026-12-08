from typing import Optional
from sqlalchemy import Float, ForeignKey, Index, Text
from sqlalchemy.orm import Mapped, mapped_column
from .base import Base


class OAuthClient(Base):
    """Registered OAuth 2.1 client for Studio MCP."""
    __tablename__ = "oauth_clients"
    client_id: Mapped[str] = mapped_column(Text, primary_key=True)
    client_name: Mapped[str] = mapped_column(Text)
    redirect_uris: Mapped[str] = mapped_column(Text)
    client_secret_hash: Mapped[Optional[str]] = mapped_column(Text)
    token_endpoint_auth_method: Mapped[str] = mapped_column(Text)
    created: Mapped[float] = mapped_column(Float)


class OAuthCode(Base):
    """Single-use PKCE authorization code."""
    __tablename__ = "oauth_codes"
    code_hash: Mapped[str] = mapped_column(Text, primary_key=True)
    client_id: Mapped[str] = mapped_column(Text, ForeignKey("oauth_clients.client_id", ondelete="CASCADE"))
    user_id: Mapped[str] = mapped_column(Text, ForeignKey("users.id", ondelete="CASCADE"))
    redirect_uri: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text)
    code_challenge: Mapped[str] = mapped_column(Text)
    code_challenge_method: Mapped[str] = mapped_column(Text)
    resource: Mapped[Optional[str]] = mapped_column(Text)
    expires: Mapped[float] = mapped_column(Float)
    used: Mapped[Optional[float]] = mapped_column(Float)
    created: Mapped[float] = mapped_column(Float)
    __table_args__ = (
        Index("ix_oauth_codes_user", "user_id"),
        Index("ix_oauth_codes_expires", "expires"),
    )


class OAuthToken(Base):
    """Access and refresh token pair issued for a consented OAuth client."""
    __tablename__ = "oauth_tokens"
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    client_id: Mapped[str] = mapped_column(Text, ForeignKey("oauth_clients.client_id", ondelete="CASCADE"))
    user_id: Mapped[str] = mapped_column(Text, ForeignKey("users.id", ondelete="CASCADE"))
    access_hash: Mapped[str] = mapped_column(Text, unique=True)
    refresh_hash: Mapped[Optional[str]] = mapped_column(Text, unique=True)
    scope: Mapped[str] = mapped_column(Text)
    resource: Mapped[Optional[str]] = mapped_column(Text)
    access_expires: Mapped[float] = mapped_column(Float)
    refresh_expires: Mapped[float] = mapped_column(Float)
    created: Mapped[float] = mapped_column(Float)
    last_used: Mapped[Optional[float]] = mapped_column(Float)
    revoked: Mapped[Optional[float]] = mapped_column(Float)
    __table_args__ = (
        Index("ix_oauth_tokens_user", "user_id"),
        Index("ix_oauth_tokens_client", "client_id"),
    )
