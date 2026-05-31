"""
Portfolio Service Client.

Calls the existing portfolio-service to fetch user holdings and summary.
Uses the user's JWT token for authentication (forwarded from the chat request).
Returns structured results with error info so the orchestrator can inform the user.
"""
import structlog
import httpx
from dataclasses import dataclass, field
from typing import Optional

from app.core.config import get_settings

logger = structlog.get_logger()
settings = get_settings()


@dataclass
class PortfolioResult:
    """Structured result from portfolio-service calls."""
    success: bool = False
    data: Optional[dict] = None
    error: str = ""  # Human-readable error for the user


async def get_user_holdings(access_token: str) -> PortfolioResult:
    """
    Fetch user holdings from portfolio-service.
    Returns structured result with error info.
    """
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(
                f"{settings.PORTFOLIO_SERVICE_URL}/v1/portfolio/holdings",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            resp.raise_for_status()
            data = resp.json()

            holdings = data.get("holdings", [])
            if not holdings:
                return PortfolioResult(
                    success=True,
                    data=data,
                    error="no_holdings",
                )

            return PortfolioResult(success=True, data=data)

    except httpx.ConnectError:
        logger.error("Portfolio service unreachable")
        return PortfolioResult(error="service_down")
    except httpx.HTTPStatusError as e:
        status = e.response.status_code
        logger.warning("Portfolio holdings fetch failed", status=status, detail=e.response.text[:200])
        if status == 401:
            return PortfolioResult(error="auth_failed")
        return PortfolioResult(error="fetch_failed")
    except Exception as e:
        logger.error("Failed to fetch portfolio holdings", error=str(e))
        return PortfolioResult(error="service_down")


async def get_portfolio_summary(access_token: str) -> PortfolioResult:
    """
    Fetch portfolio summary from portfolio-service.
    Returns structured result with error info.
    """
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(
                f"{settings.PORTFOLIO_SERVICE_URL}/v1/portfolio/summary",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            resp.raise_for_status()
            data = resp.json()
            return PortfolioResult(success=True, data=data)

    except httpx.ConnectError:
        logger.error("Portfolio service unreachable")
        return PortfolioResult(error="service_down")
    except httpx.HTTPStatusError as e:
        status = e.response.status_code
        logger.warning("Portfolio summary fetch failed", status=status, detail=e.response.text[:200])
        if status == 401:
            return PortfolioResult(error="auth_failed")
        return PortfolioResult(error="fetch_failed")
    except Exception as e:
        logger.error("Failed to fetch portfolio summary", error=str(e))
        return PortfolioResult(error="service_down")
