"""
Pydantic schemas for Integration Service.
"""
from datetime import datetime
from typing import Optional, List, Any
from uuid import UUID
from pydantic import BaseModel, Field


class ConnectResponse(BaseModel):
    """OAuth connect response."""

    authorization_url: str = Field(..., description="URL to redirect user for OAuth consent")


# ==========================================
# API Key Schemas
# ==========================================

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

    holdings_count: int = Field(..., description="Number of holdings synced")
    transactions_count: int = Field(..., description="Number of transactions synced")
    synced_at: str = Field(..., description="Sync timestamp")


class ConnectedAccountResponse(BaseModel):
    """Connected account response."""

    id: UUID = Field(..., description="Account ID")
    provider: str = Field(..., description="Provider name (e.g., gemini)")
    status: str = Field(..., description="Connection status")
    last_synced_at: Optional[datetime] = Field(None, description="Last sync timestamp")
    created_at: datetime = Field(..., description="Connection creation timestamp")

    class Config:
        from_attributes = True


class ConnectedAccountsListResponse(BaseModel):
    """List of connected accounts."""

    accounts: List[ConnectedAccountResponse] = Field(..., description="List of connected accounts")
    total: int = Field(..., description="Total number of accounts")


class SyncResponse(BaseModel):
    """Sync response."""

    started: bool = Field(..., description="Whether sync was started")
    synced_at: Optional[datetime] = Field(None, description="Sync completion timestamp")
    counts: Optional[dict] = Field(None, description="Sync counts (holdings, transactions)")
    message: Optional[str] = Field(None, description="Status message")


class MessageResponse(BaseModel):
    """Generic message response."""

    message: str = Field(..., description="Response message")
    success: bool = Field(default=True, description="Operation success status")


class PortfolioUpsertRequest(BaseModel):
    """Request to upsert portfolio data."""

    user_id: str = Field(..., description="User ID")
    provider: str = Field(..., description="Provider name")
    holdings: List[dict] = Field(default_factory=list, description="Holdings data")
    transactions: List[dict] = Field(default_factory=list, description="Transactions data")


class PaymentMethodsResponse(BaseModel):
    """List of payment methods (banks)."""

    payment_methods: List[dict] = Field(..., description="Payment methods")
    total: int = Field(..., description="Total count")


class OAuthAccountDataResponse(BaseModel):
    """Complete OAuth account data."""

    account_id: str = Field(..., description="Account ID")
    provider: str = Field(..., description="Provider name")
    status: str = Field(..., description="Connection status")
    account_info: dict = Field(default_factory=dict, description="Account information (account:read)")
    balances: List[dict] = Field(default_factory=list, description="Account balances (balances:read)")
    trades: List[dict] = Field(default_factory=list, description="Trade history (history:read)")
    transfers: List[dict] = Field(default_factory=list, description="Transfer history (history:read)")
    orders: List[dict] = Field(default_factory=list, description="Active orders (orders:read)")
    payment_methods: List[dict] = Field(default_factory=list, description="Payment methods (payments:read)")
