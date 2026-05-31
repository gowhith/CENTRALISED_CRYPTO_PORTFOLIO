"""
WalletConnection model for storing verified MetaMask wallet connections.
"""
import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, DateTime, Integer
from sqlalchemy.dialects.postgresql import UUID, ARRAY

from app.core.database import Base


class WalletConnection(Base):
    """Model for storing connected MetaMask wallets."""

    __tablename__ = "wallet_connections"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), nullable=False, index=True)

    # Wallet details
    wallet_address = Column(String(42), nullable=False)  # 0x-prefixed checksummed address
    chain_ids = Column(ARRAY(Integer), nullable=False, default=[1])  # Tracked chain IDs

    # Verification nonce (cleared after successful verification)
    nonce = Column(String(64), nullable=True)

    # Status and metadata
    status = Column(String(20), nullable=False, default="active")  # active, disconnected
    label = Column(String(100), nullable=True)

    # Timestamps
    last_synced_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    def __repr__(self):
        return f"<WalletConnection {self.id} address={self.wallet_address} status={self.status}>"
