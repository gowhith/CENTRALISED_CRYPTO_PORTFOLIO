"""
Pydantic schemas for Gemini API Service.
"""
from datetime import datetime
from typing import Optional, List, Any
from uuid import UUID
from pydantic import BaseModel, Field


class APIKeyConnectRequest(BaseModel):
    """Request to connect using API key."""

    api_key: str = Field(..., min_length=10, description="Gemini API key")
    api_secret: str = Field(..., min_length=10, description="Gemini API secret")
    label: Optional[str] = Field(None, max_length=100, description="Optional label for this key")


class APIKeyResponse(BaseModel):
    """API key response (without sensitive data)."""

    id: UUID = Field(..., description="API key record ID")
    provider: str = Field(..., description="Provider name (e.g., gemini)")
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


class BalancesResponse(BaseModel):
    """List of balances."""

    balances: List[dict] = Field(..., description="Account balances")
    total_usd: Optional[str] = Field(None, description="Total USD value")


class TradesResponse(BaseModel):
    """List of trades."""

    trades: List[dict] = Field(..., description="Trade history")
    total: int = Field(..., description="Total count")


class TransfersResponse(BaseModel):
    """List of transfers."""

    transfers: List[dict] = Field(..., description="Transfer history")
    total: int = Field(..., description="Total count")


class OrdersResponse(BaseModel):
    """List of active orders."""

    orders: List[dict] = Field(..., description="Active orders")
    total: int = Field(..., description="Total count")


class TradeVolumeResponse(BaseModel):
    """Trade volume response."""

    volume: Any = Field(..., description="30-day trade volume data")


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
