"""
Market Data Client - CoinGecko Free API.

Fetches live crypto prices, OHLC data, and market stats.
Uses in-memory TTL cache to respect rate limits.
"""
import time
import structlog
import httpx
from typing import Optional

from app.core.config import get_settings

logger = structlog.get_logger()
settings = get_settings()

# Simple in-memory cache with TTL
_cache: dict[str, tuple[float, any]] = {}
QUOTE_TTL = 5  # seconds
OHLC_TTL = 300  # 5 minutes
MARKET_TTL = 60  # 1 minute
NEWS_TTL = 300  # 5 minutes

CRYPTO_NEWS_API = "https://cryptocurrency.cv/api"

# Map common symbols to news API categories
SYMBOL_TO_NEWS_CATEGORY = {
    "bitcoin": "bitcoin", "btc": "bitcoin",
    "ethereum": "ethereum", "eth": "ethereum",
    "solana": "solana", "sol": "solana",
    "defi": "defi", "nft": "nft",
}


def _get_cached(key: str, ttl: int) -> Optional[any]:
    """Get value from cache if not expired."""
    if key in _cache:
        timestamp, value = _cache[key]
        if time.time() - timestamp < ttl:
            return value
    return None


def _set_cached(key: str, value: any):
    """Set value in cache."""
    _cache[key] = (time.time(), value)


async def get_crypto_price(coin_id: str) -> Optional[dict]:
    """
    Get current price and market data for a coin.
    Returns: {price, market_cap, volume_24h, price_change_24h_pct, price_change_7d_pct}
    """
    cache_key = f"price:{coin_id}"
    cached = _get_cached(cache_key, QUOTE_TTL)
    if cached:
        return cached

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(
                f"{settings.COINGECKO_BASE_URL}/coins/{coin_id}",
                params={
                    "localization": "false",
                    "tickers": "false",
                    "community_data": "false",
                    "developer_data": "false",
                    "sparkline": "false",
                },
            )
            resp.raise_for_status()
            data = resp.json()

        market = data.get("market_data", {})
        result = {
            "coin_id": coin_id,
            "symbol": data.get("symbol", "").upper(),
            "name": data.get("name", ""),
            "current_price": market.get("current_price", {}).get("usd"),
            "market_cap": market.get("market_cap", {}).get("usd"),
            "volume_24h": market.get("total_volume", {}).get("usd"),
            "price_change_24h_pct": market.get("price_change_percentage_24h"),
            "price_change_7d_pct": market.get("price_change_percentage_7d"),
            "price_change_30d_pct": market.get("price_change_percentage_30d"),
            "high_24h": market.get("high_24h", {}).get("usd"),
            "low_24h": market.get("low_24h", {}).get("usd"),
            "ath": market.get("ath", {}).get("usd"),
            "atl": market.get("atl", {}).get("usd"),
        }
        _set_cached(cache_key, result)
        return result

    except httpx.HTTPStatusError as e:
        logger.warning("CoinGecko API error", coin_id=coin_id, status=e.response.status_code)
        return None
    except Exception as e:
        logger.error("Failed to fetch crypto price", coin_id=coin_id, error=str(e))
        return None


async def get_ohlc(coin_id: str, days: int = 7) -> Optional[list[dict]]:
    """
    Get OHLC (open/high/low/close) data.
    CoinGecko free tier supports: 1, 7, 14, 30, 90, 180, 365 days.
    Returns list of {timestamp, open, high, low, close}.
    """
    cache_key = f"ohlc:{coin_id}:{days}"
    cached = _get_cached(cache_key, OHLC_TTL)
    if cached:
        return cached

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(
                f"{settings.COINGECKO_BASE_URL}/coins/{coin_id}/ohlc",
                params={"vs_currency": "usd", "days": str(days)},
            )
            resp.raise_for_status()
            raw = resp.json()

        # CoinGecko returns [[timestamp, open, high, low, close], ...]
        result = [
            {
                "timestamp": candle[0],
                "open": candle[1],
                "high": candle[2],
                "low": candle[3],
                "close": candle[4],
            }
            for candle in raw
        ]
        _set_cached(cache_key, result)
        return result

    except Exception as e:
        logger.error("Failed to fetch OHLC", coin_id=coin_id, days=days, error=str(e))
        return None


async def get_high_low(coin_id: str, days: int = 7) -> Optional[dict]:
    """Calculate high/low from OHLC data for a given period."""
    ohlc = await get_ohlc(coin_id, days)
    if not ohlc:
        return None

    highs = [c["high"] for c in ohlc]
    lows = [c["low"] for c in ohlc]

    return {
        "coin_id": coin_id,
        "days": days,
        "high": max(highs),
        "low": min(lows),
        "open": ohlc[0]["open"],
        "close": ohlc[-1]["close"],
        "change_pct": round(((ohlc[-1]["close"] - ohlc[0]["open"]) / ohlc[0]["open"]) * 100, 2),
    }


async def get_top_movers(limit: int = 10) -> Optional[list[dict]]:
    """Get top movers by 24h price change."""
    cache_key = "top_movers"
    cached = _get_cached(cache_key, MARKET_TTL)
    if cached:
        return cached

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(
                f"{settings.COINGECKO_BASE_URL}/coins/markets",
                params={
                    "vs_currency": "usd",
                    "order": "market_cap_desc",
                    "per_page": str(limit),
                    "page": "1",
                    "sparkline": "false",
                    "price_change_percentage": "24h,7d",
                },
            )
            resp.raise_for_status()
            data = resp.json()

        result = [
            {
                "symbol": coin["symbol"].upper(),
                "name": coin["name"],
                "price": coin["current_price"],
                "change_24h_pct": coin.get("price_change_percentage_24h_in_currency"),
                "change_7d_pct": coin.get("price_change_percentage_7d_in_currency"),
                "market_cap": coin.get("market_cap"),
            }
            for coin in data
        ]
        _set_cached(cache_key, result)
        return result

    except Exception as e:
        logger.error("Failed to fetch top movers", error=str(e))
        return None


async def get_crypto_news(category: str = "general", limit: int = 5) -> Optional[list[dict]]:
    """
    Fetch latest crypto news from cryptocurrency.cv (free, no API key).
    Categories: general, bitcoin, ethereum, solana, defi, nft, trading, etc.
    """
    cache_key = f"news:{category}:{limit}"
    cached = _get_cached(cache_key, NEWS_TTL)
    if cached:
        return cached

    try:
        params = {"limit": str(limit)}
        if category and category != "general":
            params["category"] = category

        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(
                f"{CRYPTO_NEWS_API}/news",
                params=params,
                headers={"User-Agent": "Altrion/1.0"},
            )
            resp.raise_for_status()
            data = resp.json()

        articles = data.get("articles", [])
        result = [
            {
                "title": a.get("title", ""),
                "description": a.get("description", ""),
                "source": a.get("source", ""),
                "time_ago": a.get("timeAgo", ""),
                "category": a.get("category", ""),
                "link": a.get("link", ""),
            }
            for a in articles
        ]
        _set_cached(cache_key, result)
        return result

    except Exception as e:
        logger.error("Failed to fetch crypto news", category=category, error=str(e))
        return None
