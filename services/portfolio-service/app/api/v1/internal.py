"""
Internal API endpoints for service-to-service communication.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_db, verify_internal_service
from app.schemas.portfolio import PortfolioUpsertRequest, PortfolioUpsertResponse
from app.services.portfolio_service import PortfolioService

router = APIRouter(prefix="/internal/portfolio", tags=["Internal"])


def get_portfolio_service(db: AsyncSession = Depends(get_db)) -> PortfolioService:
    """Get portfolio service instance."""
    return PortfolioService(db)


@router.post("/upsert", response_model=PortfolioUpsertResponse)
async def upsert_portfolio_data(
    request: PortfolioUpsertRequest,
    portfolio_service: PortfolioService = Depends(get_portfolio_service)
):
    """
    Upsert portfolio data from integration service.

    This endpoint is called by the integration service after syncing
    data from an exchange provider. It accepts normalized holdings
    and transactions data.

    Note: In production, add verify_internal_service dependency for security.
    """
    try:
        # Upsert holdings
        holdings_count = await portfolio_service.upsert_holdings(
            user_id=request.user_id,
            provider=request.provider,
            holdings_data=[h.model_dump() for h in request.holdings]
        )

        # Upsert transactions
        transactions_count = await portfolio_service.upsert_transactions(
            user_id=request.user_id,
            provider=request.provider,
            transactions_data=[t.model_dump() for t in request.transactions]
        )

        return PortfolioUpsertResponse(
            success=True,
            holdings_upserted=holdings_count,
            transactions_upserted=transactions_count,
            message=f"Successfully upserted {holdings_count} holdings and {transactions_count} transactions"
        )

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to upsert portfolio data: {str(e)}"
        )


@router.delete("/provider")
async def delete_provider_data(
    user_id: str,
    provider: str,
    portfolio_service: PortfolioService = Depends(get_portfolio_service)
):
    """
    Delete all holdings and transactions for a user from a specific provider.
    Called when a user disconnects an exchange.
    """
    try:
        result = await portfolio_service.delete_by_provider(user_id, provider)
        return {
            "success": True,
            **result,
            "message": f"Deleted {result['holdings_deleted']} holdings and {result['transactions_deleted']} transactions from {provider}"
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete provider data: {str(e)}"
        )
