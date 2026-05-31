"""
Asset model for Portfolio Service.
"""
import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, DateTime
from sqlalchemy.dialects.postgresql import UUID

from app.db.base import Base


class Asset(Base):
    """Asset model (BTC, ETH, USD, etc.)."""

    __tablename__ = "assets"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    symbol = Column(String, unique=True, nullable=False, index=True)  # BTC, ETH, USD
    name = Column(String, nullable=True)  # Bitcoin, Ethereum
    asset_type = Column(String, nullable=True)  # crypto, fiat
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    def __repr__(self):
        return f"<Asset {self.symbol}>"
