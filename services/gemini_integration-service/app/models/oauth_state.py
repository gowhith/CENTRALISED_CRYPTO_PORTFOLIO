"""
OAuth State model for Integration Service (CSRF protection).
"""
import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, DateTime
from sqlalchemy.dialects.postgresql import UUID

from app.db.base import Base


class OAuthState(Base):
    """OAuth state for CSRF protection."""

    __tablename__ = "oauth_states"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    provider = Column(String, nullable=False)
    state = Column(String, unique=True, nullable=False, index=True)
    code_verifier = Column(String, nullable=True)  # For PKCE
    expires_at = Column(DateTime(timezone=True), nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    @property
    def is_expired(self) -> bool:
        """Check if state is expired."""
        return datetime.now(timezone.utc) > self.expires_at

    def __repr__(self):
        return f"<OAuthState {self.state[:8]}...>"
