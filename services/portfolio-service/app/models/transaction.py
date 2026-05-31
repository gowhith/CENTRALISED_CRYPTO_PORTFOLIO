"""
Transaction model for Portfolio Service.
"""
import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, DateTime, Numeric, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID, JSONB

from app.db.base import Base


class Transaction(Base):
    """Transaction model."""

    __tablename__ = "transactions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    provider = Column(String, nullable=False)  # gemini
    provider_tx_id = Column(String, nullable=True)  # External transaction ID
    tx_time = Column(DateTime(timezone=True), nullable=False)
    symbol = Column(String, nullable=False)  # BTCUSD, ETHUSD
    side = Column(String, nullable=True)  # buy, sell, deposit, withdraw
    quantity = Column(Numeric(38, 18), nullable=True)
    price = Column(Numeric(38, 18), nullable=True)
    fee = Column(Numeric(38, 18), nullable=True)
    currency = Column(String, nullable=True)  # Fee currency
    raw_payload = Column(JSONB, nullable=False)  # Original data from provider
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    # Unique constraint to prevent duplicate transactions
    __table_args__ = (
        UniqueConstraint('user_id', 'provider', 'provider_tx_id', name='uq_user_provider_tx'),
    )

    def __repr__(self):
        return f"<Transaction {self.provider}:{self.provider_tx_id}>"
