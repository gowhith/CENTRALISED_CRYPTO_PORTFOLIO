"""
Pydantic schemas for Portfolio Service.
"""
from datetime import datetime
from typing import Optional, List, Any
from uuid import UUID
from decimal import Decimal
from pydantic import BaseModel, Field


class HoldingResponse(BaseModel):
    """Holding response."""

    id: UUID = Field(..., description="Holding ID")
    symbol: str = Field(..., description="Asset symbol")
    name: Optional[str] = Field(None, description="Asset name")
    quantity: str = Field(..., description="Quantity held")
    usd_value: Optional[str] = Field(None, description="USD value")
    provider: str = Field(..., description="Data provider")
    as_of: datetime = Field(..., description="Snapshot timestamp")

    class Config:
        from_attributes = True


class HoldingsListResponse(BaseModel):
    """List of holdings."""

    holdings: List[HoldingResponse] = Field(..., description="List of holdings")
    total: int = Field(..., description="Total number of holdings")
    total_usd_value: Optional[str] = Field(None, description="Total USD value")


class TransactionResponse(BaseModel):
    """Transaction response."""

    id: UUID = Field(..., description="Transaction ID")
    provider: str = Field(..., description="Data provider")
    provider_tx_id: Optional[str] = Field(None, description="Provider transaction ID")
    tx_time: datetime = Field(..., description="Transaction timestamp")
    symbol: str = Field(..., description="Trading symbol")
    side: Optional[str] = Field(None, description="Transaction side (buy/sell)")
    quantity: Optional[str] = Field(None, description="Quantity")
    price: Optional[str] = Field(None, description="Price")
    fee: Optional[str] = Field(None, description="Fee")
    currency: Optional[str] = Field(None, description="Currency")

    class Config:
        from_attributes = True


class TransactionsListResponse(BaseModel):
    """List of transactions."""

    transactions: List[TransactionResponse] = Field(..., description="List of transactions")
    total: int = Field(..., description="Total number of transactions")


class PortfolioSummaryResponse(BaseModel):
    """Portfolio summary response."""

    total_value_usd: str = Field(..., description="Total portfolio value in USD")
    holdings_count: int = Field(..., description="Number of unique holdings")
    providers: List[str] = Field(..., description="Connected providers")
    last_updated: Optional[datetime] = Field(None, description="Last update timestamp")


class HoldingData(BaseModel):
    """Holding data for upsert."""

    symbol: str = Field(..., description="Asset symbol")
    quantity: str = Field(..., description="Quantity")
    available: Optional[str] = Field(None, description="Available quantity")
    usd_value: Optional[str] = Field(None, description="USD value")


class TransactionData(BaseModel):
    """Transaction data for upsert."""

    provider_tx_id: Optional[str] = Field(None, description="Provider transaction ID")
    symbol: str = Field(..., description="Trading symbol")
    side: Optional[str] = Field(None, description="Transaction side")
    quantity: Optional[str] = Field(None, description="Quantity")
    price: Optional[str] = Field(None, description="Price")
    fee: Optional[str] = Field(None, description="Fee")
    currency: Optional[str] = Field(None, description="Currency")
    tx_time: Optional[str] = Field(None, description="Transaction time")
    raw_payload: Any = Field(..., description="Raw payload from provider")


class PortfolioUpsertRequest(BaseModel):
    """Request to upsert portfolio data (from integration service)."""

    user_id: str = Field(..., description="User ID")
    provider: str = Field(..., description="Provider name")
    holdings: List[HoldingData] = Field(default_factory=list, description="Holdings data")
    transactions: List[TransactionData] = Field(default_factory=list, description="Transactions data")


class PortfolioUpsertResponse(BaseModel):
    """Response for portfolio upsert."""

    success: bool = Field(..., description="Operation success")
    holdings_upserted: int = Field(..., description="Number of holdings upserted")
    transactions_upserted: int = Field(..., description="Number of transactions upserted")
    message: str = Field(..., description="Status message")
