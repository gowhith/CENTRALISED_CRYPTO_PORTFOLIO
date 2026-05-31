"""
Integration API endpoints.
"""
from fastapi import APIRouter, Depends, HTTPException, status, Query, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.deps import get_db, get_current_user_id
from app.schemas.integration import (
    ConnectResponse,
    ConnectedAccountResponse,
    ConnectedAccountsListResponse,
    SyncResponse,
    MessageResponse,
    BalancesResponse,
    TradesResponse,
    TransfersResponse,
    OrdersResponse,
    PaymentMethodsResponse,
    OAuthAccountDataResponse
)
from app.services.gemini_service import GeminiService

import sys
import os
# Add parent directory for local development (Docker has PYTHONPATH set)
_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))))
if _root not in sys.path:
    sys.path.insert(0, _root)
from shared.common.exceptions import OAuthError, NotFoundError, ExternalServiceError

router = APIRouter(prefix="/integrations", tags=["Integrations"])
settings = get_settings()

def get_gemini_service(db: AsyncSession = Depends(get_db)) -> GeminiService:
    """Get Gemini service instance."""
    return GeminiService(db)


@router.get("/gemini/connect", response_model=ConnectResponse)
async def connect_gemini(
    user_id: str = Depends(get_current_user_id),
    gemini_service: GeminiService = Depends(get_gemini_service)
):
    """
    Start Gemini OAuth flow.

    Returns the authorization URL to redirect the user to Gemini for consent.
    """
    try:
        authorization_url = await gemini_service.create_authorization_url(user_id)
        return ConnectResponse(authorization_url=authorization_url)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create authorization URL: {str(e)}"
        )


@router.get("/gemini/callback")
async def gemini_callback(
    request: Request,
    code: str = Query(None, description="Authorization code from Gemini"),
    state: str = Query(None, description="State parameter for CSRF verification"),
    error: str = Query(None, description="Error from OAuth provider"),
    error_description: str = Query(None, description="Error description"),
    db: AsyncSession = Depends(get_db)
):
    """
    Handle Gemini OAuth callback.

    This endpoint receives the authorization code from Gemini after user consent
    and exchanges it for access tokens.
    """
    # Get frontend URL for redirect
    frontend_url = settings.FRONTEND_URL

    # Handle OAuth error response from Gemini
    if error:
        error_msg = error_description or error
        return RedirectResponse(
            url=f"{frontend_url}/integrations.html?oauth_error={error_msg}",
            status_code=status.HTTP_302_FOUND
        )

    # Validate required params
    if not code or not state:
        return RedirectResponse(
            url=f"{frontend_url}/integrations.html?oauth_error=Missing+code+or+state+parameter",
            status_code=status.HTTP_302_FOUND
        )

    gemini_service = GeminiService(db)

    try:
        account, token_data = await gemini_service.exchange_code_for_tokens(code, state)

        # Trigger initial sync
        try:
            await gemini_service.sync_account(account)
        except Exception as sync_error:
            # Log but don't fail the callback
            import structlog
            logger = structlog.get_logger()
            logger.warning("Initial sync failed", error=str(sync_error))

        # Redirect to frontend integrations page with success
        return RedirectResponse(
            url=f"{frontend_url}/integrations.html?oauth_success=true&provider=gemini&account_id={account.id}",
            status_code=status.HTTP_302_FOUND
        )

    except OAuthError as e:
        return RedirectResponse(
            url=f"{frontend_url}/integrations.html?oauth_error={str(e)}",
            status_code=status.HTTP_302_FOUND
        )
    except Exception as e:
        return RedirectResponse(
            url=f"{frontend_url}/integrations.html?oauth_error=Connection+failed:+{str(e)}",
            status_code=status.HTTP_302_FOUND
        )


@router.get("/accounts", response_model=ConnectedAccountsListResponse)
async def list_connected_accounts(
    user_id: str = Depends(get_current_user_id),
    gemini_service: GeminiService = Depends(get_gemini_service)
):
    """
    List all connected accounts for the current user.
    """
    accounts = await gemini_service.get_connected_accounts(user_id)
    return ConnectedAccountsListResponse(
        accounts=[
            ConnectedAccountResponse(
                id=acc.id,
                provider=acc.provider,
                status=acc.status,
                last_synced_at=acc.last_synced_at,
                created_at=acc.created_at
            )
            for acc in accounts
        ],
        total=len(accounts)
    )


@router.delete("/accounts/{account_id}", response_model=MessageResponse)
async def disconnect_account(
    account_id: str,
    user_id: str = Depends(get_current_user_id),
    gemini_service: GeminiService = Depends(get_gemini_service)
):
    """
    Disconnect a connected account.
    """
    try:
        await gemini_service.disconnect_account(account_id, user_id)
        return MessageResponse(message="Account disconnected successfully")
    except NotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )


@router.post("/accounts/{account_id}/sync", response_model=SyncResponse)
async def sync_account(
    account_id: str,
    user_id: str = Depends(get_current_user_id),
    gemini_service: GeminiService = Depends(get_gemini_service)
):
    """
    Manually trigger sync for a connected account.
    """
    try:
        account = await gemini_service.get_connected_account(account_id, user_id)
        counts = await gemini_service.sync_account(account)

        return SyncResponse(
            started=True,
            synced_at=account.last_synced_at,
            counts=counts,
            message="Sync completed successfully"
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
    except OAuthError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e)
        )


@router.post("/sync-all", response_model=MessageResponse)
async def sync_all_accounts(
    user_id: str = Depends(get_current_user_id),
    gemini_service: GeminiService = Depends(get_gemini_service)
):
    """
    Sync all connected accounts for the current user.
    """
    accounts = await gemini_service.get_connected_accounts(user_id)
    synced = 0
    errors = 0

    for account in accounts:
        if account.status != "disconnected":
            try:
                await gemini_service.sync_account(account)
                synced += 1
            except Exception:
                errors += 1

    return MessageResponse(
        message=f"Synced {synced} accounts, {errors} errors",
        success=errors == 0
    )


# ==========================================
# OAuth Account Data Endpoints
# ==========================================

@router.get("/accounts/{account_id}/balances", response_model=BalancesResponse)
async def get_account_balances(
    account_id: str,
    user_id: str = Depends(get_current_user_id),
    gemini_service: GeminiService = Depends(get_gemini_service)
):
    """
    Get balances for a connected OAuth account.
    """
    try:
        account = await gemini_service.get_connected_account(account_id, user_id)
        balances = await gemini_service.fetch_balances(account)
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
    except OAuthError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e)
        )


@router.get("/accounts/{account_id}/trades", response_model=TradesResponse)
async def get_account_trades(
    account_id: str,
    limit: int = Query(50, ge=1, le=500, description="Number of trades to return"),
    user_id: str = Depends(get_current_user_id),
    gemini_service: GeminiService = Depends(get_gemini_service)
):
    """
    Get trade history for a connected OAuth account.
    """
    try:
        account = await gemini_service.get_connected_account(account_id, user_id)
        trades = await gemini_service.fetch_transactions(account, limit=limit)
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
    except OAuthError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e)
        )


@router.get("/accounts/{account_id}/transfers", response_model=TransfersResponse)
async def get_account_transfers(
    account_id: str,
    limit: int = Query(50, ge=1, le=500, description="Number of transfers to return"),
    user_id: str = Depends(get_current_user_id),
    gemini_service: GeminiService = Depends(get_gemini_service)
):
    """
    Get transfer history (deposits/withdrawals) for a connected OAuth account.
    """
    try:
        account = await gemini_service.get_connected_account(account_id, user_id)
        transfers = await gemini_service.fetch_transfers(account, limit=limit)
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
    except OAuthError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e)
        )


@router.get("/accounts/{account_id}/orders", response_model=OrdersResponse)
async def get_account_orders(
    account_id: str,
    user_id: str = Depends(get_current_user_id),
    gemini_service: GeminiService = Depends(get_gemini_service)
):
    """
    Get active orders for a connected OAuth account.
    """
    try:
        account = await gemini_service.get_connected_account(account_id, user_id)
        orders = await gemini_service.fetch_orders(account)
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
    except OAuthError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e)
        )


@router.get("/accounts/{account_id}/payment-methods", response_model=PaymentMethodsResponse)
async def get_account_payment_methods(
    account_id: str,
    user_id: str = Depends(get_current_user_id),
    gemini_service: GeminiService = Depends(get_gemini_service)
):
    """
    Get payment methods (banks) for a connected OAuth account.
    """
    try:
        account = await gemini_service.get_connected_account(account_id, user_id)
        payment_methods = await gemini_service.fetch_payment_methods(account)
        return PaymentMethodsResponse(payment_methods=payment_methods, total=len(payment_methods))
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
    except OAuthError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e)
        )


@router.get("/accounts/{account_id}/data", response_model=OAuthAccountDataResponse)
async def get_account_all_data(
    account_id: str,
    user_id: str = Depends(get_current_user_id),
    gemini_service: GeminiService = Depends(get_gemini_service)
):
    """
    Get all data for a connected OAuth account (balances, trades, transfers, orders, payment methods).
    """
    try:
        account = await gemini_service.get_connected_account(account_id, user_id)

        # Fetch all data - handle partial scopes gracefully
        # Scopes: balances:read, history:read, orders:read, payments:read, account:read
        account_info, balances, trades, transfers, orders, payment_methods = {}, [], [], [], [], []

        try:
            account_info = await gemini_service.fetch_account_info(account)
        except Exception:
            pass
        try:
            balances = await gemini_service.fetch_balances(account)
        except Exception:
            pass

        # Derive trading symbols from balances for trade history lookup
        trade_symbols = []
        for b in balances:
            currency = (b.get("currency") or "").lower()
            if currency and currency != "usd":
                trade_symbols.append(f"{currency}usd")

        try:
            trades = await gemini_service.fetch_transactions(
                account, limit=50, symbols=trade_symbols or None
            )
        except Exception:
            pass
        try:
            transfers = await gemini_service.fetch_transfers(account, limit=50)
        except Exception:
            pass
        try:
            orders = await gemini_service.fetch_orders(account)
        except Exception:
            pass
        try:
            payment_methods = await gemini_service.fetch_payment_methods(account)
        except Exception:
            pass

        return OAuthAccountDataResponse(
            account_id=str(account.id),
            provider=account.provider,
            status=account.status,
            account_info=account_info,
            balances=balances,
            trades=trades,
            transfers=transfers,
            orders=orders,
            payment_methods=payment_methods
        )
    except NotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except OAuthError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e)
        )


# ==========================================
# Configuration Info Endpoint
# ==========================================

@router.get("/config/tunnel-url", response_model=dict, tags=["Config"])
async def get_callback_url_config():
    """
    Get the current OAuth callback URL configuration.

    The callback URL uses TUNNEL_URL if set, otherwise falls back to GEMINI_REDIRECT_URI.
    Set TUNNEL_URL in .env when using Cloudflare Tunnel.
    """
    effective_uri = settings.gemini_redirect_uri_effective
    return {
        "redirect_uri": effective_uri,
        "tunnel_url": settings.TUNNEL_URL or None,
        "is_tunnel": bool(settings.TUNNEL_URL),
        "is_https": effective_uri.startswith("https://"),
        "note": "Set TUNNEL_URL in .env for Cloudflare tunnel, or GEMINI_REDIRECT_URI for direct"
    }