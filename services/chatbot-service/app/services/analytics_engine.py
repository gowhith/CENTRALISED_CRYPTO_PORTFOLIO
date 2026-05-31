"""
Analytics Engine - Portfolio risk calculations.

Computes exposure, concentration risk, shock simulation, and health metrics
from portfolio holdings and market data. All calculations are deterministic
and done locally (no external service needed).
"""
from typing import Optional


def calculate_exposure(holdings: list[dict], total_value: float) -> list[dict]:
    """
    Calculate per-asset exposure as percentage of total portfolio.
    Returns sorted list by exposure (highest first).
    """
    if not holdings or total_value <= 0:
        return []

    exposures = []
    for h in holdings:
        usd_val = float(h.get("usd_value") or 0)
        pct = round((usd_val / total_value) * 100, 2) if total_value > 0 else 0
        exposures.append({
            "symbol": h.get("symbol", "UNKNOWN"),
            "usd_value": usd_val,
            "exposure_pct": pct,
            "quantity": float(h.get("quantity") or 0),
        })

    exposures.sort(key=lambda x: x["exposure_pct"], reverse=True)
    return exposures


def calculate_concentration_risk(exposures: list[dict]) -> dict:
    """
    Assess concentration risk based on asset allocation.
    Returns risk level and details.
    """
    if not exposures:
        return {"level": "unknown", "message": "No holdings data available"}

    top_exposure = exposures[0]["exposure_pct"] if exposures else 0
    top_3_exposure = sum(e["exposure_pct"] for e in exposures[:3])
    num_assets = len(exposures)

    if top_exposure > 50:
        level = "high"
        message = f"High concentration: {exposures[0]['symbol']} is {top_exposure}% of portfolio"
    elif top_3_exposure > 80:
        level = "medium"
        message = f"Moderate concentration: top 3 assets are {top_3_exposure:.0f}% of portfolio"
    elif num_assets < 3:
        level = "medium"
        message = f"Low diversification: only {num_assets} asset(s) in portfolio"
    else:
        level = "low"
        message = f"Well diversified across {num_assets} assets"

    return {
        "level": level,
        "message": message,
        "top_asset": exposures[0]["symbol"] if exposures else None,
        "top_asset_pct": top_exposure,
        "top_3_pct": round(top_3_exposure, 2),
        "num_assets": num_assets,
    }


def simulate_shock(
    exposures: list[dict],
    total_value: float,
    asset: str = "BTC",
    drop_pct: float = -10.0,
) -> dict:
    """
    Simulate portfolio impact if a specific asset drops by a given percentage.
    Example: "What happens if BTC drops 10%?"
    """
    asset_upper = asset.upper()
    asset_holding = next(
        (e for e in exposures if e["symbol"].upper() == asset_upper), None
    )

    if not asset_holding:
        return {
            "asset": asset_upper,
            "drop_pct": drop_pct,
            "impact_usd": 0,
            "new_portfolio_value": total_value,
            "portfolio_change_pct": 0,
            "message": f"No {asset_upper} in portfolio - no impact from a {asset_upper} drop",
        }

    impact_usd = asset_holding["usd_value"] * (drop_pct / 100)
    new_total = total_value + impact_usd
    portfolio_change = round((impact_usd / total_value) * 100, 2) if total_value > 0 else 0

    return {
        "asset": asset_upper,
        "drop_pct": drop_pct,
        "impact_usd": round(impact_usd, 2),
        "new_portfolio_value": round(new_total, 2),
        "portfolio_change_pct": portfolio_change,
        "message": (
            f"If {asset_upper} drops {abs(drop_pct)}%, your portfolio loses "
            f"${abs(impact_usd):.2f} ({abs(portfolio_change)}% of total)"
        ),
    }


def assess_portfolio_health(
    exposures: list[dict],
    concentration: dict,
    total_value: float,
) -> dict:
    """Generate overall portfolio health assessment."""
    score = 100

    # Deduct for concentration risk
    if concentration["level"] == "high":
        score -= 30
    elif concentration["level"] == "medium":
        score -= 15

    # Deduct for low diversification
    num_assets = concentration.get("num_assets", 0)
    if num_assets < 3:
        score -= 20
    elif num_assets < 5:
        score -= 10

    # Deduct for very small portfolio
    if total_value < 100:
        score -= 10

    score = max(0, min(100, score))

    if score >= 80:
        rating = "healthy"
    elif score >= 60:
        rating = "moderate"
    elif score >= 40:
        rating = "needs_attention"
    else:
        rating = "at_risk"

    return {
        "score": score,
        "rating": rating,
        "concentration_risk": concentration["level"],
        "diversification": "good" if num_assets >= 5 else "low" if num_assets < 3 else "moderate",
        "total_value_usd": round(total_value, 2),
    }


def generate_suggestions(
    exposures: list[dict],
    concentration: dict,
    health: dict,
    market_data: Optional[dict] = None,
) -> list[dict]:
    """Generate actionable suggestions based on portfolio analysis."""
    suggestions = []

    # Concentration warning
    if concentration["level"] == "high":
        top = concentration.get("top_asset", "unknown")
        suggestions.append({
            "type": "REBALANCE",
            "priority": "high",
            "message": f"Consider reducing {top} exposure (currently {concentration['top_asset_pct']}%)",
            "action": {"type": "REBALANCE", "asset": top, "detail": "Reduce concentration below 40%"},
        })

    # Diversification hint
    if health["diversification"] == "low":
        suggestions.append({
            "type": "DIVERSIFY",
            "priority": "medium",
            "message": "Consider diversifying into more assets to reduce risk",
            "action": {"type": "DIVERSIFY", "detail": "Add 2-3 more assets to reduce concentration risk"},
        })

    # Volatility alert based on market data
    if market_data:
        for asset_data in (market_data if isinstance(market_data, list) else [market_data]):
            change_24h = asset_data.get("price_change_24h_pct")
            symbol = asset_data.get("symbol", "")
            if change_24h and abs(change_24h) > 5:
                direction = "up" if change_24h > 0 else "down"
                suggestions.append({
                    "type": "SET_ALERT",
                    "priority": "medium",
                    "message": f"{symbol} moved {abs(change_24h):.1f}% {direction} in 24h - consider setting an alert",
                    "action": {"type": "SET_ALERT", "asset": symbol, "threshold": -5},
                })

    # General risk alert
    if health["rating"] == "at_risk":
        suggestions.append({
            "type": "RISK_WARNING",
            "priority": "high",
            "message": "Portfolio health score is low - review your positions",
            "action": {"type": "VIEW_CHART", "detail": "Review portfolio allocation"},
        })

    return suggestions
