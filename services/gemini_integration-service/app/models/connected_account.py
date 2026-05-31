"""
Connected Account model for Integration Service.
"""
import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, DateTime, ARRAY
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.db.base import Base


class ConnectedAccount(Base):
    """Connected account model for exchange integrations."""

    __tablename__ = "connected_accounts"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    provider = Column(String, nullable=False)  # e.g., "gemini"
    status = Column(String, nullable=False, default="connected")  # connected, error, disconnected
    provider_user_id = Column(String, nullable=True)
    scopes = Column(ARRAY(String), nullable=True)
    last_synced_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    # Relationships
    oauth_token = relationship("OAuthToken", back_populates="connected_account", uselist=False, cascade="all, delete-orphan")

    # Unique constraint: one provider per user
    __table_args__ = (
        {"schema": None},
    )

    def __repr__(self):
        return f"<ConnectedAccount {self.provider}:{self.user_id}>"
