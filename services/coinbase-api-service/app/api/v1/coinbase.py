"""
Coinbase API endpoints.
Provides read-only access to Coinbase account data using API keys.
"""
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.deps import get_db, get_current_user_id
from app.schemas.coinbase import (
    APIKeyConnectRequest,
    APIKeyResponse,
    APIKeyListResponse,
    AccountsResponse,
    TransactionsResponse,
    TradesResponse,
    OrdersResponse,
    SyncResultResponse,
    MessageResponse
)
from app.services.coinbase_service import CoinbaseService, ValidationError, NotFoundError, ExternalServiceError

router = APIRouter(prefix="/coinbase", tags=["Coinbase API"])
settings = get_settings()


def get_coinbase_service(db: AsyncSession = Depends(get_db)) -> CoinbaseService:
    """Get Coinbase service instance."""
    return CoinbaseService(db)


# ==========================================
# API Key Management
# ==========================================

@router.post("/api-key/connect", response_model=APIKeyResponse, status_code=status.HTTP_201_CREATED)
async def connect_api_key(
    request: APIKeyConnectRequest,
    user_id: str = Depends(get_current_user_id),
    service: CoinbaseService = Depends(get_coinbase_service)
):
    """
    Connect Coinbase account using API key and secret.

    The API key will be validated by making a test request to Coinbase.
    Keys are encrypted before storage.

    **Required Permissions:** Read-only access (accounts, transactions, orders)
    """
    try:
        api_key = await service.connect_api_key(
            user_id=user_id,
            api_key=request.api_key,
            api_secret=request.api_secret,
            label=request.label
        )
        return APIKeyResponse(
            id=api_key.id,
            provider=api_key.provider,
            status=api_key.status,
            label=api_key.label,
            permissions=api_key.permissions,
            last_used_at=api_key.last_used_at,
            last_synced_at=api_key.last_synced_at,
            created_at=api_key.created_at
        )
    except ValidationError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to connect API key: {str(e)}"
        )


@router.get("/api-key", response_model=APIKeyListResponse)
async def list_api_keys(
    user_id: str = Depends(get_current_user_id),
    service: CoinbaseService = Depends(get_coinbase_service)
):
    """List all API keys for the current user."""
    api_keys = await service.get_api_keys(user_id)
    return APIKeyListResponse(
        api_keys=[
            APIKeyResponse(
                id=k.id,
                provider=k.provider,
                status=k.status,
                label=k.label,
                permissions=k.permissions,
                last_used_at=k.last_used_at,
                last_synced_at=k.last_synced_at,
                created_at=k.created_at
            )
            for k in api_keys
        ],
        total=len(api_keys)
    )


@router.get("/api-key/status", response_model=APIKeyResponse)
async def get_api_key_status(
    user_id: str = Depends(get_current_user_id),
    service: CoinbaseService = Depends(get_coinbase_service)
):
    """Get status of Coinbase API key connection."""
    try:
        api_key = await service.get_coinbase_key(user_id)
        if not api_key:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No Coinbase API key found. Please connect your account first."
            )
        return APIKeyResponse(
            id=api_key.id,
            provider=api_key.provider,
            status=api_key.status,
            label=api_key.label,
            permissions=api_key.permissions,
            last_used_at=api_key.last_used_at,
            last_synced_at=api_key.last_synced_at,
            created_at=api_key.created_at
        )
    except NotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )


@router.delete("/api-key/{key_id}", response_model=MessageResponse)
async def disconnect_api_key(
    key_id: str,
    user_id: str = Depends(get_current_user_id),
    service: CoinbaseService = Depends(get_coinbase_service)
):
    """Disconnect/disable an API key."""
    try:
        await service.disconnect_api_key(key_id, user_id)
        return MessageResponse(message="API key disconnected successfully")
    except NotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )


# ==========================================
# Account Data Endpoints
# ==========================================

@router.get("/accounts", response_model=AccountsResponse)
async def get_accounts(
    user_id: str = Depends(get_current_user_id),
    service: CoinbaseService = Depends(get_coinbase_service)
):
    """
    Get account balances from Coinbase.

    Returns all non-zero balances.
    """
    try:
        accounts = await service.get_accounts(user_id)
        # Calculate total USD if native_balance is available
        total_usd = sum(
            float(a.get("native_balance", 0) or 0) 
            for a in accounts 
            if a.get("native_balance")
        )
        return AccountsResponse(
            accounts=accounts,
            total_usd=f"{total_usd:.2f}" if total_usd > 0 else None
        )
    except NotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except ExternalServiceError as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(e)
        )


@router.get("/transactions", response_model=TransactionsResponse)
async def get_transactions(
    account_id: Optional[str] = Query(None, description="Specific account ID"),
    limit: int = Query(50, ge=1, le=100, description="Number of transactions to return"),
    user_id: str = Depends(get_current_user_id),
    service: CoinbaseService = Depends(get_coinbase_service)
):
    """
    Get transaction history from Coinbase.

    Optionally filter by account ID.
    """
    try:
        transactions = await service.get_transactions(user_id, account_id=account_id, limit=limit)
        return TransactionsResponse(transactions=transactions, total=len(transactions))
    except NotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except ExternalServiceError as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(e)
        )


@router.get("/trades", response_model=TradesResponse)
async def get_trades(
    limit: int = Query(50, ge=1, le=100, description="Number of trades to return"),
    user_id: str = Depends(get_current_user_id),
    service: CoinbaseService = Depends(get_coinbase_service)
):
    """
    Get trade fills from Coinbase Exchange.

    Shows executed trades/fills.
    """
    try:
        trades = await service.get_fills(user_id, limit=limit)
        return TradesResponse(trades=trades, total=len(trades))
    except NotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except ExternalServiceError as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(e)
        )


@router.get("/orders", response_model=OrdersResponse)
async def get_orders(
    status_filter: str = Query("open", description="Order status filter (open, pending, all)"),
    user_id: str = Depends(get_current_user_id),
    service: CoinbaseService = Depends(get_coinbase_service)
):
    """
    Get orders from Coinbase Exchange.

    Returns orders filtered by status.
    """
    try:
        orders = await service.get_orders(user_id, status=status_filter)
        return OrdersResponse(orders=orders, total=len(orders))
    except NotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except ExternalServiceError as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(e)
        )


# ==========================================
# Sync to Portfolio
# ==========================================

@router.post("/sync", response_model=SyncResultResponse)
async def sync_to_portfolio(
    user_id: str = Depends(get_current_user_id),
    service: CoinbaseService = Depends(get_coinbase_service)
):
    """
    Sync Coinbase data to portfolio service.

    Fetches accounts and trades from Coinbase and pushes to portfolio service.
    """
    try:
        result = await service.sync_to_portfolio(user_id)
        return SyncResultResponse(**result)
    except NotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except ExternalServiceError as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(e)
        )
