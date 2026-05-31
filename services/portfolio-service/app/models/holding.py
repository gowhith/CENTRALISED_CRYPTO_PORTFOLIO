"""
Holding model for Portfolio Service.
"""
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from sqlalchemy import Column, String, DateTime, ForeignKey, Numeric
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.db.base import Base


class Holding(Base):
    """Holding snapshot model."""

    __tablename__ = "holdings"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    asset_id = Column(UUID(as_uuid=True), ForeignKey("assets.id"), nullable=False, index=True)
    quantity = Column(Numeric(38, 18), nullable=False)  # High precision for crypto
    usd_value = Column(Numeric(38, 8), nullable=True)
    provider = Column(String, nullable=False)  # gemini
    as_of = Column(DateTime(timezone=True), nullable=False)  # Snapshot timestamp
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    # Relationships
    asset = relationship("Asset")

    # Indexes for efficient queries
    __table_args__ = (
        # Index for latest holdings query
        {"schema": None},
    )

    def __repr__(self):
        return f"<Holding {self.user_id}:{self.asset_id}>"
