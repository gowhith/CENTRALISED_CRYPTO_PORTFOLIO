"""
Financial Modeling Prep (FMP) Client.

Fetches stock/equity quotes and company profiles. Free tier: 250 calls/day.
Same in-memory TTL caching pattern as market_data.py. If FMP_API_KEY is not
configured, every call returns None so the rest of the pipeline degrades
gracefully.
"""
import time
import structlog
import httpx
from typing import Optional

from app.core.config import get_settings

logger = structlog.get_logger()
settings = get_settings()

_cache: dict[str, tuple[float, any]] = {}
QUOTE_TTL = 30
PROFILE_TTL = 3600


def _get_cached(key: str, ttl: int) -> Optional[any]:
    if key in _cache:
        ts, val = _cache[key]
        if time.time() - ts < ttl:
            return val
    return None


def _set_cached(key: str, value: any):
    _cache[key] = (time.time(), value)


def _enabled() -> bool:
    return bool(settings.FMP_API_KEY)


async def get_stock_quote(symbol: str) -> Optional[dict]:
    """
    Fetch live stock quote for a single ticker.
    Returns a compact dict mirroring the shape used by CoinGecko quotes so
    downstream code can treat both sources uniformly.
    """
    if not _enabled():
        return None

    symbol = symbol.upper()
    cache_key = f"fmp_quote:{symbol}"
    cached = _get_cached(cache_key, QUOTE_TTL)
    if cached is not None:
        return cached

    url = f"{settings.FMP_BASE_URL}/quote/{symbol}"
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(url, params={"apikey": settings.FMP_API_KEY})
            resp.raise_for_status()
            data = resp.json()
    except httpx.HTTPStatusError as e:
        logger.warning("FMP quote error", symbol=symbol, status=e.response.status_code)
        return None
    except Exception as e:
        logger.warning("FMP quote failed", symbol=symbol, error=str(e))
        return None

    if not isinstance(data, list) or not data:
        return None

    q = data[0]
    snapshot = {
        "source": "fmp",
        "symbol": symbol,
        "name": q.get("name"),
        "current_price": q.get("price"),
        "price_change_24h": q.get("change"),
        "price_change_24h_pct": q.get("changesPercentage"),
        "day_high": q.get("dayHigh"),
        "day_low": q.get("dayLow"),
        "year_high": q.get("yearHigh"),
        "year_low": q.get("yearLow"),
        "market_cap": q.get("marketCap"),
        "volume": q.get("volume"),
        "exchange": q.get("exchange"),
    }
    _set_cached(cache_key, snapshot)
    return snapshot


async def get_company_profile(symbol: str) -> Optional[dict]:
    """Fetch company profile (sector, industry, description). Cached longer."""
    if not _enabled():
        return None

    symbol = symbol.upper()
    cache_key = f"fmp_profile:{symbol}"
    cached = _get_cached(cache_key, PROFILE_TTL)
    if cached is not None:
        return cached

    url = f"{settings.FMP_BASE_URL}/profile/{symbol}"
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(url, params={"apikey": settings.FMP_API_KEY})
            resp.raise_for_status()
            data = resp.json()
    except Exception as e:
        logger.warning("FMP profile failed", symbol=symbol, error=str(e))
        return None

    if not isinstance(data, list) or not data:
        return None

    p = data[0]
    profile = {
        "symbol": symbol,
        "company": p.get("companyName"),
        "sector": p.get("sector"),
        "industry": p.get("industry"),
        "exchange": p.get("exchangeShortName"),
        "ceo": p.get("ceo"),
        "country": p.get("country"),
        "description": (p.get("description") or "")[:300],
    }
    _set_cached(cache_key, profile)
    return profile
