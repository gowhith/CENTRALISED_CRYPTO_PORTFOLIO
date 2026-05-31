"""
API Key model for Integration Service.
Stores encrypted API keys for exchange integrations.
"""
import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, DateTime, Boolean, Text
from sqlalchemy.dialects.postgresql import UUID

from app.db.base import Base


class APIKey(Base):
    """API Key model for storing exchange API credentials."""

    __tablename__ = "api_keys"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    provider = Column(String(50), nullable=False)  # e.g., "gemini"

    # Encrypted API credentials
    api_key_enc = Column(Text, nullable=False)
    api_secret_enc = Column(Text, nullable=False)

    # Status and metadata
    status = Column(String(20), nullable=False, default="active")  # active, error, disabled
    label = Column(String(100), nullable=True)  # User-defined label for the key
    permissions = Column(String(255), nullable=True)  # e.g., "read-only", "trading"

    # Timestamps
    last_used_at = Column(DateTime(timezone=True), nullable=True)
    last_synced_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    def __repr__(self):
        return f"<APIKey {self.provider}:{self.user_id}>"
