"""
Pydantic schemas for Coinbase API Service.
"""
from datetime import datetime
from typing import Optional, List, Any
from uuid import UUID
from pydantic import BaseModel, Field


class APIKeyConnectRequest(BaseModel):
    """Request to connect using API key."""

    api_key: str = Field(..., min_length=10, description="Coinbase API key")
    api_secret: str = Field(..., min_length=10, description="Coinbase API secret")
    label: Optional[str] = Field(None, max_length=100, description="Optional label for this key")


class APIKeyResponse(BaseModel):
    """API key response (without sensitive data)."""

    id: UUID = Field(..., description="API key record ID")
    provider: str = Field(..., description="Provider name (e.g., coinbase)")
    status: str = Field(..., description="Key status (active, error, disabled)")
    label: Optional[str] = Field(None, description="User-defined label")
    permissions: Optional[str] = Field(None, description="Key permissions")
    last_used_at: Optional[datetime] = Field(None, description="Last time key was used")
    last_synced_at: Optional[datetime] = Field(None, description="Last sync timestamp")
    created_at: datetime = Field(..., description="Creation timestamp")

    class Config:
        from_attributes = True


class APIKeyListResponse(BaseModel):
    """List of API keys."""

    api_keys: List[APIKeyResponse] = Field(..., description="List of API keys")
    total: int = Field(..., description="Total count")


class AccountResponse(BaseModel):
    """Single account response."""
    
    id: str = Field(..., description="Account ID")
    name: str = Field(..., description="Account name")
    currency: str = Field(..., description="Currency code")
    balance: str = Field(..., description="Account balance")
    available: str = Field(..., description="Available balance")
    hold: Optional[str] = Field(None, description="Hold amount")
    type: Optional[str] = Field(None, description="Account type")


class AccountsResponse(BaseModel):
    """List of accounts/balances."""

    accounts: List[dict] = Field(..., description="Account balances")
    total_usd: Optional[str] = Field(None, description="Total USD value")


class TransactionsResponse(BaseModel):
    """List of transactions."""

    transactions: List[dict] = Field(..., description="Transaction history")
    total: int = Field(..., description="Total count")


class TradesResponse(BaseModel):
    """List of trades/fills."""

    trades: List[dict] = Field(..., description="Trade/fill history")
    total: int = Field(..., description="Total count")


class OrdersResponse(BaseModel):
    """List of orders."""

    orders: List[dict] = Field(..., description="Orders")
    total: int = Field(..., description="Total count")


class SyncResultResponse(BaseModel):
    """Sync result response."""

    holdings_synced: int = Field(..., description="Number of holdings synced")
    transactions_synced: int = Field(..., description="Number of transactions synced")
    synced_at: str = Field(..., description="Sync timestamp")


class MessageResponse(BaseModel):
    """Generic message response."""

    message: str = Field(..., description="Response message")
    success: bool = Field(default=True, description="Operation success status")


class HealthResponse(BaseModel):
    """Health check response."""

    status: str = Field(..., description="Service status")
    service: str = Field(..., description="Service name")
    version: str = Field(..., description="Service version")
