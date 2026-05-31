"""
Pydantic schemas for MetaMask Service.
"""
from datetime import datetime
from typing import Optional, List
from uuid import UUID
from pydantic import BaseModel, Field


# --- Request schemas ---

class NonceRequest(BaseModel):
    """Request to generate a signing nonce."""
    wallet_address: str = Field(..., min_length=42, max_length=42, description="0x-prefixed Ethereum address")


class VerifyRequest(BaseModel):
    """Request to verify a signed message."""
    wallet_address: str = Field(..., min_length=42, max_length=42, description="0x-prefixed Ethereum address")
    signature: str = Field(..., min_length=130, description="Hex-encoded signature from personal_sign")
    message: str = Field(..., min_length=1, description="The message that was signed")


class UpdateChainsRequest(BaseModel):
    """Request to update tracked chains for a wallet."""
    chain_ids: List[int] = Field(..., min_length=1, description="Chain IDs to track")


# --- Response schemas ---

class NonceResponse(BaseModel):
    """Nonce response with the message to sign."""
    nonce: str = Field(..., description="Generated nonce")
    message: str = Field(..., description="Full message to sign in MetaMask")


class WalletResponse(BaseModel):
    """Connected wallet response."""
    id: UUID = Field(..., description="Wallet connection ID")
    wallet_address: str = Field(..., description="Ethereum address")
    chain_ids: List[int] = Field(..., description="Tracked chain IDs")
    status: str = Field(..., description="Connection status")
    label: Optional[str] = Field(None, description="User-defined label")
    last_synced_at: Optional[datetime] = Field(None, description="Last sync timestamp")
    created_at: datetime = Field(..., description="Connection timestamp")

    class Config:
        from_attributes = True


class WalletListResponse(BaseModel):
    """List of connected wallets."""
    wallets: List[WalletResponse] = Field(..., description="Connected wallets")
    total: int = Field(..., description="Total count")


class BalanceItem(BaseModel):
    """Single balance entry."""
    symbol: str = Field(..., description="Token symbol")
    name: str = Field("", description="Token name")
    quantity: str = Field(..., description="Token balance")
    chain: str = Field(..., description="Chain name")
    chain_id: int = Field(..., description="Chain ID")
    contract_address: Optional[str] = Field(None, description="Token contract (null for native)")
    decimals: int = Field(18, description="Token decimals")


class BalancesResponse(BaseModel):
    """Wallet balances across chains."""
    wallet_address: str = Field(..., description="Wallet address")
    balances: List[BalanceItem] = Field(..., description="Token balances")
    total_chains: int = Field(..., description="Number of chains queried")


class TransactionItem(BaseModel):
    """Single transaction entry."""
    tx_hash: str = Field(..., description="Transaction hash")
    chain: str = Field(..., description="Chain name")
    chain_id: int = Field(..., description="Chain ID")
    from_address: str = Field(..., description="Sender address")
    to_address: str = Field("", description="Recipient address")
    value: str = Field(..., description="Value transferred")
    symbol: str = Field(..., description="Token symbol")
    side: str = Field(..., description="send or receive")
    timestamp: str = Field(..., description="Transaction timestamp ISO format")
    gas_used: Optional[str] = Field(None, description="Gas used")
    status: str = Field("success", description="Transaction status")


class TransactionsResponse(BaseModel):
    """Transaction history."""
    wallet_address: str = Field(..., description="Wallet address")
    transactions: List[TransactionItem] = Field(..., description="Transactions")
    total: int = Field(..., description="Total count")


class SyncResultResponse(BaseModel):
    """Sync result response."""
    holdings_synced: int = Field(..., description="Number of holdings synced")
    transactions_synced: int = Field(..., description="Number of transactions synced")
    synced_at: str = Field(..., description="Sync timestamp")


class ChainInfo(BaseModel):
    """Information about a supported chain."""
    chain_id: int = Field(..., description="Chain ID")
    name: str = Field(..., description="Chain name")
    native_symbol: str = Field(..., description="Native token symbol")


class ChainsResponse(BaseModel):
    """List of supported chains."""
    chains: List[ChainInfo] = Field(..., description="Supported chains")


class MessageResponse(BaseModel):
    """Generic message response."""
    message: str = Field(..., description="Response message")
    success: bool = Field(default=True, description="Operation success status")
