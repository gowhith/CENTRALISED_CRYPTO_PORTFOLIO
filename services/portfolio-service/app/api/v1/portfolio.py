"""
Portfolio API endpoints.
"""
from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_db, get_current_user_id
from app.schemas.portfolio import (
    HoldingResponse,
    HoldingsListResponse,
    TransactionResponse,
    TransactionsListResponse,
    PortfolioSummaryResponse
)
from app.services.portfolio_service import PortfolioService

router = APIRouter(prefix="/portfolio", tags=["Portfolio"])


def get_portfolio_service(db: AsyncSession = Depends(get_db)) -> PortfolioService:
    """Get portfolio service instance."""
    return PortfolioService(db)


@router.get("/holdings", response_model=HoldingsListResponse)
async def get_holdings(
    provider: Optional[str] = Query(None, description="Filter by provider"),
    user_id: str = Depends(get_current_user_id),
    portfolio_service: PortfolioService = Depends(get_portfolio_service)
):
    """
    Get current holdings for the authenticated user.

    Returns the latest snapshot of holdings across all connected providers
    or filtered by a specific provider.
    """
    holdings = await portfolio_service.get_latest_holdings(user_id, provider)

    # Calculate total USD value
    total_usd = sum(
        float(h["usd_value"]) for h in holdings if h.get("usd_value")
    )

    return HoldingsListResponse(
        holdings=[
            HoldingResponse(
                id=h["id"],
                symbol=h["symbol"],
                name=h.get("name"),
                quantity=h["quantity"],
                usd_value=h.get("usd_value"),
                provider=h["provider"],
                as_of=h["as_of"]
            )
            for h in holdings
        ],
        total=len(holdings),
        total_usd_value=str(total_usd) if total_usd else None
    )


@router.get("/transactions", response_model=TransactionsListResponse)
async def get_transactions(
    from_date: Optional[datetime] = Query(None, alias="from", description="Start date filter"),
    to_date: Optional[datetime] = Query(None, alias="to", description="End date filter"),
    provider: Optional[str] = Query(None, description="Filter by provider"),
    limit: int = Query(100, ge=1, le=500, description="Number of transactions to return"),
    offset: int = Query(0, ge=0, description="Offset for pagination"),
    user_id: str = Depends(get_current_user_id),
    portfolio_service: PortfolioService = Depends(get_portfolio_service)
):
    """
    Get transaction history for the authenticated user.

    Supports filtering by date range and provider, with pagination.
    """
    transactions, total = await portfolio_service.get_transactions(
        user_id=user_id,
        from_date=from_date,
        to_date=to_date,
        provider=provider,
        limit=limit,
        offset=offset
    )

    return TransactionsListResponse(
        transactions=[
            TransactionResponse(
                id=tx["id"],
                provider=tx["provider"],
                provider_tx_id=tx.get("provider_tx_id"),
                tx_time=tx["tx_time"],
                symbol=tx["symbol"],
                side=tx.get("side"),
                quantity=tx.get("quantity"),
                price=tx.get("price"),
                fee=tx.get("fee"),
                currency=tx.get("currency")
            )
            for tx in transactions
        ],
        total=total
    )


@router.get("/summary", response_model=PortfolioSummaryResponse)
async def get_portfolio_summary(
    user_id: str = Depends(get_current_user_id),
    portfolio_service: PortfolioService = Depends(get_portfolio_service)
):
    """
    Get portfolio summary for the authenticated user.

    Returns total value, number of holdings, and connected providers.
    """
    summary = await portfolio_service.get_portfolio_summary(user_id)

    return PortfolioSummaryResponse(
        total_value_usd=summary["total_value_usd"],
        holdings_count=summary["holdings_count"],
        providers=summary["providers"],
        last_updated=summary.get("last_updated")
    )


@router.delete("/provider/{provider}")
async def delete_provider_holdings(
    provider: str,
    user_id: str = Depends(get_current_user_id),
    portfolio_service: PortfolioService = Depends(get_portfolio_service)
):
    """
    Delete all holdings and transactions from a specific provider.
    Used when a user disconnects an exchange.
    """
    result = await portfolio_service.delete_by_provider(user_id, provider)
    return {
        "success": True,
        **result,
        "message": f"Removed {result['holdings_deleted']} holdings and {result['transactions_deleted']} transactions from {provider}"
    }
