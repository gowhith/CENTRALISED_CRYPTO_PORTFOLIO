"""
API Key model for storing encrypted Coinbase API credentials.
"""
import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, DateTime, Text
from sqlalchemy.dialects.postgresql import UUID

from app.core.database import Base


class APIKey(Base):
    """Model for storing encrypted API keys."""

    __tablename__ = "coinbase_api_keys"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    provider = Column(String(50), nullable=False, default="coinbase")

    # Encrypted API credentials
    api_key_enc = Column(Text, nullable=False)
    api_secret_enc = Column(Text, nullable=False)

    # Status and metadata
    status = Column(String(20), nullable=False, default="active")  # active, error, disabled
    label = Column(String(100), nullable=True)
    permissions = Column(String(255), nullable=True)

    # Timestamps
    last_used_at = Column(DateTime(timezone=True), nullable=True)
    last_synced_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc)
    )
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc)
    )

    def __repr__(self):
        return f"<APIKey {self.id} provider={self.provider} status={self.status}>"
