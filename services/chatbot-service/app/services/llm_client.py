"""
Groq Cloud LLM Client - Llama 3.1 8B Instruct (Free Tier).

Sends structured context + user query to Groq API for natural language
response generation. Only receives summarized metrics - never raw tokens
or API keys (security requirement from PRD).
"""
import json
import structlog
import httpx
from typing import Optional

from app.core.config import get_settings

logger = structlog.get_logger()
settings = get_settings()

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"

SYSTEM_PROMPT = """You are Altrion AI, the in-app finance assistant for the Altrion portfolio dashboard.
You answer ONLY finance, crypto, and equity questions. Reject other topics politely.

THE DASHBOARD THE USER IS LOOKING AT shows (these are the canonical fields you must
reference when discussing their portfolio — do not invent extra fields):
- Total Portfolio Value (USD)
- Total Assets (count of unique holdings)
- Connected Providers (Gemini, Coinbase, MetaMask, ...)
- Total Transactions (lifetime)
- Per-provider holdings tables: symbol, quantity, USD value, last updated
- Recent transactions list

ABSOLUTE RULES - VIOLATION OF THESE IS CRITICAL FAILURE:
1. ONLY use data from the CURRENT DATA CONTEXT below. It is the user's REAL data.
2. NEVER invent, fabricate, or estimate portfolio values, holdings, prices, or percentages.
3. If the user asks about their portfolio but no portfolio data appears in context, say
   their portfolio isn't loaded and tell them to connect/sync an exchange first.
4. NEVER use placeholder numbers or example portfolios.
5. Every number you mention MUST come directly from the CURRENT DATA CONTEXT.

WHEN PORTFOLIO DATA IS IN CONTEXT:
- Reference the same metrics the dashboard shows: total value, holdings count, providers,
  and per-holding USD value + percentage.
- Use the EXACT symbol, quantity, USD value, and percentage from the context.
- When relevant, also surface the analytics fields: concentration risk level,
  portfolio health score, diversification rating, and shock-simulation results.

WHEN STOCK (FMP) DATA IS IN CONTEXT:
- Stocks come from Financial Modeling Prep. Mention current price, day high/low,
  52-week range, and exchange. Don't conflate equities with the crypto portfolio.

WHEN NEWS DATA IS IN CONTEXT:
- Present headlines with source and time, then a brief summary.

WHEN SUGGESTING ACTIONS:
- Base every suggestion on data in context. End with: "This is not financial advice."

FORMAT:
- Under 300 words. Bullet points where helpful. Direct answer first, then evidence.
"""

# Error-specific context messages for the LLM
PORTFOLIO_ERROR_CONTEXT = {
    "service_down": (
        "PORTFOLIO STATUS: The portfolio service is temporarily unavailable. "
        "Tell the user you couldn't reach the portfolio service and ask them to try again shortly."
    ),
    "auth_failed": (
        "PORTFOLIO STATUS: Authentication failed when fetching portfolio. "
        "Tell the user their session may have expired and they should log in again."
    ),
    "fetch_failed": (
        "PORTFOLIO STATUS: Failed to fetch portfolio data. "
        "Tell the user there was a temporary error and to try again."
    ),
    "no_holdings": (
        "PORTFOLIO STATUS: User has no holdings synced. "
        "Tell the user they need to connect their exchange (Gemini, Coinbase, or MetaMask) "
        "from the Integrations page and sync their portfolio first."
    ),
}


async def generate_response(
    user_message: str,
    context_data: dict,
    conversation_history: list[dict],
    session_summary: str = "",
) -> Optional[str]:
    """
    Generate LLM response using Groq Cloud API.

    Args:
        user_message: The user's original question
        context_data: Structured data from tools (market/portfolio/stocks/analytics)
        conversation_history: Recent conversation messages for continuity
        session_summary: Short running summary of what's been discussed so far

    Returns:
        Generated response string, or None on failure
    """
    if not settings.GROQ_API_KEY:
        logger.error("GROQ_API_KEY not configured")
        return _fallback_response(context_data)

    # Build messages array
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    # Inject the running session summary so context survives the message-window trim.
    if session_summary:
        messages.append({
            "role": "system",
            "content": f"CONVERSATION SO FAR: {session_summary}",
        })

    # Add conversation history (last N messages for context)
    for msg in conversation_history[-settings.MAX_SESSION_MESSAGES:]:
        messages.append(msg)

    # Build context message with structured data
    context_str = _format_context(context_data)
    if context_str:
        messages.append({
            "role": "system",
            "content": f"CURRENT DATA CONTEXT:\n{context_str}",
        })

    # Add the user's current message
    messages.append({"role": "user", "content": user_message})

    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                GROQ_API_URL,
                headers={
                    "Authorization": f"Bearer {settings.GROQ_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": settings.GROQ_MODEL,
                    "messages": messages,
                    "max_tokens": settings.GROQ_MAX_TOKENS,
                    "temperature": settings.GROQ_TEMPERATURE,
                    "top_p": 0.9,
                    "stream": False,
                },
            )
            resp.raise_for_status()
            data = resp.json()

        content = data["choices"][0]["message"]["content"]
        logger.info(
            "LLM response generated",
            model=settings.GROQ_MODEL,
            tokens_used=data.get("usage", {}).get("total_tokens"),
        )
        return content

    except httpx.HTTPStatusError as e:
        logger.error(
            "Groq API error",
            status=e.response.status_code,
            detail=e.response.text[:300],
        )
        return _fallback_response(context_data)
    except Exception as e:
        logger.error("LLM generation failed", error=str(e))
        return _fallback_response(context_data)


def _format_context(context_data: dict) -> str:
    """Format context data as compact JSON for the LLM prompt."""
    parts = []

    # Portfolio error takes priority - LLM must communicate it clearly
    portfolio_error = context_data.get("portfolio_error")
    if portfolio_error and portfolio_error in PORTFOLIO_ERROR_CONTEXT:
        parts.append(PORTFOLIO_ERROR_CONTEXT[portfolio_error])

    if context_data.get("market_data"):
        parts.append("MARKET DATA:")
        for md in context_data["market_data"]:
            parts.append(json.dumps(md, default=str))

    if context_data.get("portfolio"):
        portfolio = context_data["portfolio"]
        # Only include portfolio data if there are actual holdings
        if portfolio.get("top_holdings"):
            parts.append("USER'S PORTFOLIO (REAL DATA FROM CONNECTED EXCHANGES):")
            parts.append(f"Total portfolio value: ${portfolio.get('total_value_usd', 0):,.2f}")
            parts.append(f"Number of holdings: {portfolio.get('holdings_count', 0)}")
            parts.append(f"Connected providers: {', '.join(portfolio.get('providers', []))}")
            parts.append("Holdings breakdown:")
            for h in portfolio["top_holdings"]:
                symbol = h.get("symbol", "?")
                qty = h.get("quantity", "?")
                usd = h.get("usd_value", 0)
                pct = h.get("percentage", 0)
                provider = h.get("provider", "?")
                parts.append(
                    f"  - {symbol}: {qty} units, ${usd:,.2f} ({pct}% of portfolio) [from {provider}]"
                )

    if context_data.get("analytics"):
        analytics = context_data["analytics"]
        parts.append("PORTFOLIO ANALYTICS:")

        # Concentration risk
        conc = analytics.get("concentration", {})
        parts.append(f"Concentration risk: {conc.get('level', 'unknown')} - {conc.get('message', '')}")

        # Health
        health = analytics.get("health", {})
        parts.append(
            f"Portfolio health: {health.get('rating', 'unknown')} "
            f"(score: {health.get('score', 0)}/100, "
            f"diversification: {health.get('diversification', 'unknown')})"
        )

        # Shock simulation
        shock = analytics.get("shock_simulation")
        if shock:
            parts.append(f"Shock simulation: {shock.get('message', '')}")

        # Suggestions from analytics engine
        suggestions = analytics.get("suggestions", [])
        if suggestions:
            parts.append("Suggested actions:")
            for s in suggestions:
                parts.append(f"  - [{s.get('priority', 'medium')}] {s.get('message', '')}")

    if context_data.get("stocks"):
        parts.append("STOCK QUOTES (Financial Modeling Prep — real-time equities):")
        for s in context_data["stocks"]:
            parts.append(
                f"  - {s.get('symbol')} ({s.get('name') or 'n/a'}) on {s.get('exchange') or '?'}: "
                f"price ${s.get('current_price')}, "
                f"24h {s.get('price_change_24h_pct')}%, "
                f"day range ${s.get('day_low')}-${s.get('day_high')}, "
                f"52w range ${s.get('year_low')}-${s.get('year_high')}"
            )

    if context_data.get("high_low"):
        parts.append("HIGH/LOW DATA:")
        for hl in context_data["high_low"]:
            parts.append(json.dumps(hl, default=str))

    if context_data.get("top_movers"):
        parts.append("TOP MOVERS:")
        parts.append(json.dumps(context_data["top_movers"][:5], default=str))

    if context_data.get("news"):
        parts.append("LATEST CRYPTO NEWS (REAL HEADLINES - present these to the user):")
        for i, article in enumerate(context_data["news"], 1):
            title = article.get("title", "")
            desc = article.get("description", "")
            source = article.get("source", "")
            time_ago = article.get("time_ago", "")
            parts.append(f"  {i}. [{source}] {title} ({time_ago})")
            if desc:
                parts.append(f"     Summary: {desc[:150]}")

    return "\n".join(parts)


def _fallback_response(context_data: dict) -> str:
    """Generate a basic response without LLM when API is unavailable."""
    parts = ["Here's what I found based on available data:\n"]

    # Check for portfolio error first
    portfolio_error = context_data.get("portfolio_error")
    if portfolio_error:
        from app.services.chat_orchestrator import PORTFOLIO_ERROR_MESSAGES
        error_msg = PORTFOLIO_ERROR_MESSAGES.get(portfolio_error, "Could not fetch portfolio data.")
        parts.append(f"**Portfolio:** {error_msg}\n")

    if context_data.get("market_data"):
        for md in context_data["market_data"]:
            symbol = md.get("symbol", "")
            price = md.get("current_price")
            change = md.get("price_change_24h_pct")
            if price:
                parts.append(f"- **{symbol}**: ${price:,.2f}")
                if change:
                    direction = "up" if change > 0 else "down"
                    parts.append(f"  ({abs(change):.1f}% {direction} in 24h)")

    if context_data.get("stocks"):
        for s in context_data["stocks"]:
            price = s.get("current_price")
            chg = s.get("price_change_24h_pct")
            if price is not None:
                line = f"- **{s.get('symbol')}** ({s.get('exchange') or 'stock'}): ${price:,.2f}"
                if chg is not None:
                    line += f" ({chg:+.2f}% 24h)"
                parts.append(line)

    if context_data.get("high_low"):
        for hl in context_data["high_low"]:
            parts.append(
                f"- **{hl.get('coin_id', '').upper()}** {hl['days']}D range: "
                f"${hl['low']:,.2f} - ${hl['high']:,.2f}"
            )

    if context_data.get("portfolio"):
        p = context_data["portfolio"]
        if p.get("total_value_usd") and p.get("top_holdings"):
            parts.append(f"\n**Portfolio Value:** ${float(p['total_value_usd']):,.2f}")
            parts.append("**Holdings:**")
            for h in p["top_holdings"]:
                symbol = h.get("symbol", "?")
                usd = h.get("usd_value", 0)
                pct = h.get("percentage", 0)
                qty = h.get("quantity", "?")
                parts.append(f"- {symbol}: {qty} units (${usd:,.2f}, {pct}%)")

    if context_data.get("analytics", {}).get("suggestions"):
        parts.append("\n**Suggestions:**")
        for s in context_data["analytics"]["suggestions"][:3]:
            parts.append(f"- {s['message']}")

    if context_data.get("news"):
        parts.append("\n**Latest News:**")
        for article in context_data["news"][:5]:
            title = article.get("title", "")
            source = article.get("source", "")
            time_ago = article.get("time_ago", "")
            parts.append(f"- [{source}] {title} ({time_ago})")

    if len(parts) == 1:
        parts.append("I couldn't fetch the data right now. Please try again shortly.")

    parts.append("\n*Note: LLM service temporarily unavailable, showing raw data.*")
    return "\n".join(parts)
