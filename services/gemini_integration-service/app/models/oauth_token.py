"""
OAuth Token model for Integration Service.
"""
import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.db.base import Base


class OAuthToken(Base):
    """OAuth token storage (encrypted)."""

    __tablename__ = "oauth_tokens"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    connected_account_id = Column(
        UUID(as_uuid=True),
        ForeignKey("connected_accounts.id", ondelete="CASCADE"),
        nullable=False,
        unique=True
    )
    access_token_enc = Column(String, nullable=False)  # Encrypted
    refresh_token_enc = Column(String, nullable=True)  # Encrypted, may be null
    expires_at = Column(DateTime(timezone=True), nullable=True)
    token_type = Column(String, nullable=True, default="Bearer")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False)

    # Relationships
    connected_account = relationship("ConnectedAccount", back_populates="oauth_token")

    @property
    def is_expired(self) -> bool:
        """Check if access token is expired."""
        if not self.expires_at:
            return False
        return datetime.now(timezone.utc) > self.expires_at

    def __repr__(self):
        return f"<OAuthToken {self.id}>"
