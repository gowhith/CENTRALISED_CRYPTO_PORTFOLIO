"""
Gemini API Key Integration endpoints.
Provides read-only access to Gemini account data using API keys.
"""
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.deps import get_db, get_current_user_id
from app.schemas.integration import (
    APIKeyConnectRequest,
    APIKeyResponse,
    APIKeyListResponse,
    BalancesResponse,
    TradesResponse,
    TransfersResponse,
    OrdersResponse,
    TradeVolumeResponse,
    SyncResultResponse,
    MessageResponse
)
from app.services.gemini_api_service import GeminiAPIService

import sys
import os
# Add parent directory for local development (Docker has PYTHONPATH set)
_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))))
if _root not in sys.path:
    sys.path.insert(0, _root)
from shared.common.exceptions import NotFoundError, ExternalServiceError, ValidationError

router = APIRouter(prefix="/gemini", tags=["Gemini API Integration"])
settings = get_settings()


def get_gemini_api_service(db: AsyncSession = Depends(get_db)) -> GeminiAPIService:
    """Get Gemini API service instance."""
    return GeminiAPIService(db)


# ==========================================
# API Key Management
# ==========================================

@router.post("/api-key/connect", response_model=APIKeyResponse, status_code=status.HTTP_201_CREATED)
async def connect_api_key(
    request: APIKeyConnectRequest,
    user_id: str = Depends(get_current_user_id),
    service: GeminiAPIService = Depends(get_gemini_api_service)
):
    """
    Connect Gemini account using API key and secret.

    The API key will be validated by making a test request to Gemini.
    Keys are encrypted before storage.

    **Required Permissions:** Read-only access (balances, trades, transfers)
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
    service: GeminiAPIService = Depends(get_gemini_api_service)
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
    service: GeminiAPIService = Depends(get_gemini_api_service)
):
    """Get status of Gemini API key connection."""
    try:
        api_key = await service.get_gemini_key(user_id)
        if not api_key:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No Gemini API key found. Please connect your account first."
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
    service: GeminiAPIService = Depends(get_gemini_api_service)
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

@router.get("/balances", response_model=BalancesResponse)
async def get_balances(
    user_id: str = Depends(get_current_user_id),
    service: GeminiAPIService = Depends(get_gemini_api_service)
):
    """
    Get account balances from Gemini.

    Returns all non-zero balances with available amounts.
    """
    try:
        balances = await service.get_notional_balances(user_id)
        total_usd = sum(float(b.get("amountNotional", 0) or 0) for b in balances)
        return BalancesResponse(
            balances=balances,
            total_usd=f"{total_usd:.2f}"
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


@router.get("/trades", response_model=TradesResponse)
async def get_trades(
    symbol: Optional[str] = Query(None, description="Trading pair symbol (e.g., btcusd)"),
    limit: int = Query(50, ge=1, le=500, description="Number of trades to return"),
    user_id: str = Depends(get_current_user_id),
    service: GeminiAPIService = Depends(get_gemini_api_service)
):
    """
    Get past trades from Gemini.

    Optionally filter by trading symbol.
    """
    try:
        trades = await service.get_trades(user_id, symbol=symbol, limit=limit)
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


@router.get("/transfers", response_model=TransfersResponse)
async def get_transfers(
    limit: int = Query(50, ge=1, le=500, description="Number of transfers to return"),
    user_id: str = Depends(get_current_user_id),
    service: GeminiAPIService = Depends(get_gemini_api_service)
):
    """
    Get deposits and withdrawals from Gemini.

    Shows transfer history including status and transaction hashes.
    """
    try:
        transfers = await service.get_transfers(user_id, limit=limit)
        return TransfersResponse(transfers=transfers, total=len(transfers))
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
async def get_active_orders(
    user_id: str = Depends(get_current_user_id),
    service: GeminiAPIService = Depends(get_gemini_api_service)
):
    """
    Get all active orders from Gemini.

    Returns orders that are currently live on the exchange.
    """
    try:
        orders = await service.get_active_orders(user_id)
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


@router.get("/volume", response_model=TradeVolumeResponse)
async def get_trade_volume(
    user_id: str = Depends(get_current_user_id),
    service: GeminiAPIService = Depends(get_gemini_api_service)
):
    """
    Get 30-day trade volume from Gemini.

    Shows trading volume and fee tier information.
    """
    try:
        volume = await service.get_trade_volume(user_id)
        return TradeVolumeResponse(volume=volume)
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
    service: GeminiAPIService = Depends(get_gemini_api_service)
):
    """
    Sync Gemini data to portfolio service.

    Fetches balances and trades from Gemini and pushes to portfolio service.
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
