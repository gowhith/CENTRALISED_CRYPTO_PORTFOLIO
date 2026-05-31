"""
Chat Orchestrator - Main service that ties all tools together.

Flow:
1. Parse user message -> intents + entities
2. Parallel tool calls (market data, portfolio, analytics)
3. Build compact context JSON
4. Send to LLM (or return direct response for simple queries)
5. Generate structured actions
6. Return response
"""
import asyncio
import structlog
from typing import Optional

from app.core.config import get_settings
from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    ChatAction,
    MarketDataSnapshot,
    PortfolioSnapshot,
    StockSnapshot,
)
from app.services.intent_engine import parse_query, ParsedQuery, COINGECKO_TO_SYMBOL
from app.services import (
    market_data,
    portfolio_client,
    analytics_engine,
    llm_client,
    session_memory,
    fmp_client,
)
from app.services.portfolio_client import PortfolioResult

logger = structlog.get_logger()
settings = get_settings()

# Map time window strings to days
WINDOW_TO_DAYS = {"24H": 1, "7D": 7, "30D": 30, "52W": 365}

# User-friendly error messages for portfolio failures
PORTFOLIO_ERROR_MESSAGES = {
    "service_down": (
        "I couldn't reach the portfolio service right now. "
        "Please make sure the portfolio service is running and try again."
    ),
    "auth_failed": (
        "Your session may have expired. "
        "Please log out and log back in, then try again."
    ),
    "fetch_failed": (
        "There was an error fetching your portfolio data. "
        "Please try again in a moment."
    ),
    "no_holdings": (
        "You don't have any holdings synced yet. "
        "Please connect your exchange (Gemini, Coinbase, or MetaMask) "
        "from the Integrations page and sync your portfolio first."
    ),
}


async def handle_chat(
    request: ChatRequest,
    user_id: str,
    access_token: str,
) -> ChatResponse:
    """
    Main chat handler - orchestrates the full pipeline.
    """
    # 1. Get or create session
    session = session_memory.get_or_create_session(request.session_id, user_id)
    session_memory.add_message(session, "user", request.message)

    # 2. Parse intent and entities
    parsed = parse_query(request.message)
    logger.info(
        "Query parsed",
        intents=parsed.intents,
        assets=parsed.asset_symbols,
        needs_market=parsed.needs_market_data,
        needs_portfolio=parsed.needs_portfolio,
        needs_llm=parsed.needs_llm,
    )

    # 2a. Reject off-topic (non-finance) questions
    if "off_topic" in parsed.intents:
        off_topic_msg = (
            "I'm Altrion AI, your **finance and crypto assistant**. "
            "I can help you with:\n\n"
            "- **Portfolio**: \"Show my portfolio\", \"How much BTC do I have?\"\n"
            "- **Market data**: \"What's the price of ETH?\", \"Top movers today\"\n"
            "- **Analysis**: \"What's my portfolio risk?\", \"Suggest rebalancing\"\n"
            "- **Alerts**: \"Set alert for BTC above $70k\"\n\n"
            "Please ask me a finance-related question!"
        )
        session_memory.add_message(session, "assistant", off_topic_msg)
        return ChatResponse(
            message=off_topic_msg,
            actions=[],
            market_data=[],
            portfolio=None,
            session_id=session.session_id,
            intent="off_topic",
        )

    # 2b. Resolve follow-up references ("what about volume?") to last assets.
    if not parsed.assets and not parsed.stock_symbols:
        if session.last_assets:
            parsed.assets = session.last_assets
            parsed.needs_market_data = True
        if session.last_stocks:
            parsed.stock_symbols = session.last_stocks
            parsed.needs_fmp = True

    # 3. Parallel tool execution (portfolio is always loaded when JWT is valid)
    context = await _execute_tools(parsed, access_token, session)

    # 4. Generate response
    if parsed.needs_llm:
        history = session_memory.get_history(session)
        llm_response = await llm_client.generate_response(
            user_message=request.message,
            context_data=context,
            conversation_history=history[:-1],
            session_summary=session.summary,
        )
        message = llm_response or "I couldn't generate a response. Please try again."
    else:
        # Direct response for simple price queries (skip LLM for speed)
        message = _build_direct_price_response(parsed, context)

    # 5. Generate structured actions
    actions = _generate_actions(parsed, context)

    # 6. Build response snapshots
    market_snapshots = _build_market_snapshots(context)
    portfolio_snapshot = _build_portfolio_snapshot(context)
    stock_snapshots = _build_stock_snapshots(context)

    # 7. Save assistant response and update focus
    session_memory.add_message(session, "assistant", message)
    session_memory.update_focus(
        session,
        assets=parsed.asset_symbols,
        stocks=parsed.stock_symbols,
        intent=",".join(parsed.intents),
    )
    _update_session_summary(session, parsed, context)

    return ChatResponse(
        message=message,
        actions=actions,
        market_data=market_snapshots,
        stocks=stock_snapshots,
        portfolio=portfolio_snapshot,
        session_id=session.session_id,
        intent=",".join(parsed.intents),
    )


async def _execute_tools(parsed: ParsedQuery, access_token: str, session=None) -> dict:
    """Execute relevant tools in parallel based on parsed intents."""
    context = {}
    tasks = []

    # Market data tasks
    if parsed.needs_market_data and parsed.assets:
        # Fetch price data for each asset
        for coin_id in parsed.assets:
            tasks.append(("market_price", coin_id, market_data.get_crypto_price(coin_id)))

        # Fetch high/low for requested time windows
        if any(i in parsed.intents for i in ["high_low", "risk"]):
            for coin_id in parsed.assets:
                for window in parsed.time_windows:
                    days = WINDOW_TO_DAYS.get(window, 7)
                    tasks.append(("high_low", coin_id, market_data.get_high_low(coin_id, days)))

    # Top movers
    if "top_movers" in parsed.intents:
        tasks.append(("top_movers", None, market_data.get_top_movers()))

    # News data
    if parsed.needs_news:
        news_category = "bitcoin"
        if parsed.asset_symbols:
            sym = parsed.asset_symbols[0].lower()
            news_category = market_data.SYMBOL_TO_NEWS_CATEGORY.get(sym, "bitcoin")
        tasks.append(("news", news_category, market_data.get_crypto_news(news_category, limit=5)))

    # FMP — stock quotes
    if parsed.needs_fmp:
        for sym in parsed.stock_symbols:
            tasks.append(("stock_quote", sym, fmp_client.get_stock_quote(sym)))

    # Portfolio data — always loaded when an access token is present so the bot
    # can answer follow-ups like "should I buy more?" with full context. Cached
    # per session for PORTFOLIO_CACHE_SECONDS so we don't hammer :8003.
    portfolio_from_cache = session_memory.get_portfolio_cache(session) if session else None
    if portfolio_from_cache:
        if portfolio_from_cache.get("holdings") is not None:
            context["holdings"] = portfolio_from_cache["holdings"]
        if portfolio_from_cache.get("summary") is not None:
            context["summary"] = portfolio_from_cache["summary"]
        if portfolio_from_cache.get("portfolio_error"):
            context["portfolio_error"] = portfolio_from_cache["portfolio_error"]
    elif access_token:
        tasks.append(("holdings", None, portfolio_client.get_user_holdings(access_token)))
        tasks.append(("summary", None, portfolio_client.get_portfolio_summary(access_token)))

    # Execute all tasks in parallel
    if tasks:
        results = await asyncio.gather(
            *[t[2] for t in tasks],
            return_exceptions=True,
        )

        # Process results
        market_data_results = []
        high_low_results = []
        stock_quote_results = []

        for (task_type, identifier, _), result in zip(tasks, results):
            if isinstance(result, Exception):
                logger.warning("Tool execution failed", task=task_type, error=str(result))
                continue

            if task_type == "market_price":
                if result is not None:
                    market_data_results.append(result)
            elif task_type == "high_low":
                if result is not None:
                    high_low_results.append(result)
            elif task_type == "top_movers":
                if result is not None:
                    context["top_movers"] = result
            elif task_type == "news":
                if result is not None:
                    context["news"] = result
            elif task_type == "stock_quote":
                if result is not None:
                    stock_quote_results.append(result)
            elif task_type == "holdings":
                _process_holdings_result(result, context)
            elif task_type == "summary":
                _process_summary_result(result, context)

        if market_data_results:
            context["market_data"] = market_data_results
        if high_low_results:
            context["high_low"] = high_low_results
        if stock_quote_results:
            context["stocks"] = stock_quote_results

    # Run analytics if we have portfolio holdings
    if context.get("holdings"):
        context["analytics"] = _run_analytics(context)

    # Build portfolio context for LLM (with percentages)
    if context.get("holdings") or context.get("summary"):
        context["portfolio"] = _summarize_portfolio(context)

    # Cache portfolio fetch on the session so follow-up turns reuse it.
    if session and (context.get("holdings") or context.get("summary") or context.get("portfolio_error")):
        session_memory.set_portfolio_cache(session, {
            "holdings": context.get("holdings"),
            "summary": context.get("summary"),
            "portfolio_error": context.get("portfolio_error"),
        })

    return context


def _process_holdings_result(result: PortfolioResult, context: dict):
    """Process portfolio holdings result, setting error info if needed."""
    if result.success and result.data:
        holdings = result.data.get("holdings", [])
        if holdings:
            context["holdings"] = result.data
        elif result.error == "no_holdings":
            context["portfolio_error"] = "no_holdings"
    else:
        context["portfolio_error"] = result.error or "fetch_failed"


def _process_summary_result(result: PortfolioResult, context: dict):
    """Process portfolio summary result."""
    if result.success and result.data:
        context["summary"] = result.data
    # Don't override portfolio_error from holdings - holdings is the primary source


def _run_analytics(context: dict) -> dict:
    """Run analytics calculations on portfolio data."""
    holdings_data = context.get("holdings", {})
    holdings_list = holdings_data.get("holdings", [])
    total_value = float(holdings_data.get("total_usd_value") or 0)

    if not holdings_list:
        summary = context.get("summary", {})
        total_value = float(summary.get("total_value_usd") or 0)

    exposures = analytics_engine.calculate_exposure(holdings_list, total_value)
    concentration = analytics_engine.calculate_concentration_risk(exposures)
    health = analytics_engine.assess_portfolio_health(exposures, concentration, total_value)

    # Shock simulation for top holding
    shock = None
    if exposures:
        shock = analytics_engine.simulate_shock(
            exposures, total_value,
            asset=exposures[0]["symbol"],
            drop_pct=-10.0,
        )

    market_list = context.get("market_data", [])
    suggestions = analytics_engine.generate_suggestions(
        exposures, concentration, health, market_list
    )

    return {
        "exposures": exposures[:10],  # Top 10 for full visibility
        "concentration": concentration,
        "health": health,
        "shock_simulation": shock,
        "suggestions": suggestions,
    }


def _summarize_portfolio(context: dict) -> dict:
    """Build compact portfolio summary with asset percentages for LLM context."""
    holdings = context.get("holdings", {})
    summary = context.get("summary", {})

    total_usd = float(summary.get("total_value_usd") or holdings.get("total_usd_value") or 0)
    holdings_list = holdings.get("holdings", [])

    # Build holdings with percentage breakdown
    top_holdings = []
    for h in holdings_list:
        usd_val = float(h.get("usd_value") or 0)
        pct = round((usd_val / total_usd) * 100, 2) if total_usd > 0 else 0
        # Clean up quantity - remove trailing zeros from DB decimal format
        raw_qty = h.get("quantity", "0")
        try:
            qty = float(raw_qty)
            qty_str = f"{qty:g}"  # Removes trailing zeros
        except (ValueError, TypeError):
            qty_str = str(raw_qty)
        top_holdings.append({
            "symbol": h.get("symbol"),
            "name": h.get("name"),
            "quantity": qty_str,
            "usd_value": usd_val,
            "percentage": pct,
            "provider": h.get("provider"),
        })

    return {
        "total_value_usd": total_usd,
        "holdings_count": summary.get("holdings_count") or holdings.get("total", 0),
        "providers": summary.get("providers", []),
        "top_holdings": top_holdings,
        "error": context.get("portfolio_error"),
    }


def _build_direct_price_response(parsed: ParsedQuery, context: dict) -> str:
    """Build direct response for simple price queries (no LLM needed)."""
    parts = []
    for md in context.get("market_data", []):
        symbol = md.get("symbol", "")
        price = md.get("current_price")
        change_24h = md.get("price_change_24h_pct")
        change_7d = md.get("price_change_7d_pct")

        if price:
            line = f"**{symbol}**: ${price:,.2f}"
            changes = []
            if change_24h is not None:
                direction = "+" if change_24h >= 0 else ""
                changes.append(f"24h: {direction}{change_24h:.1f}%")
            if change_7d is not None:
                direction = "+" if change_7d >= 0 else ""
                changes.append(f"7d: {direction}{change_7d:.1f}%")
            if changes:
                line += f" ({', '.join(changes)})"
            parts.append(line)

    return "\n".join(parts) if parts else "Could not fetch price data. Please try again."


def _generate_actions(parsed: ParsedQuery, context: dict) -> list[ChatAction]:
    """Generate structured actions for the frontend."""
    actions = []

    # Actions from analytics suggestions
    analytics = context.get("analytics", {})
    for suggestion in analytics.get("suggestions", []):
        action_data = suggestion.get("action", {})
        actions.append(ChatAction(
            type=action_data.get("type", "INFO"),
            asset=action_data.get("asset"),
            threshold=action_data.get("threshold"),
            window=action_data.get("window"),
            detail=action_data.get("detail"),
        ))

    # Chart actions for mentioned assets
    for symbol in parsed.asset_symbols:
        window = parsed.time_windows[0] if parsed.time_windows else "7D"
        actions.append(ChatAction(
            type="VIEW_CHART",
            asset=symbol,
            window=window,
        ))

    return actions


def _build_market_snapshots(context: dict) -> list[MarketDataSnapshot]:
    """Build market data snapshots for the response."""
    snapshots = []
    market_list = context.get("market_data", [])
    high_low_list = context.get("high_low", [])

    # Index high/low by coin_id
    hl_by_coin: dict[str, dict] = {}
    for hl in high_low_list:
        coin_id = hl.get("coin_id", "")
        days = hl.get("days", 7)
        key = coin_id
        if key not in hl_by_coin:
            hl_by_coin[key] = {}
        if days == 7:
            hl_by_coin[key]["high_7d"] = hl["high"]
            hl_by_coin[key]["low_7d"] = hl["low"]
        elif days == 30:
            hl_by_coin[key]["high_30d"] = hl["high"]
            hl_by_coin[key]["low_30d"] = hl["low"]

    for md in market_list:
        coin_id = md.get("coin_id", "")
        symbol = md.get("symbol", "")
        hl = hl_by_coin.get(coin_id, {})

        snapshots.append(MarketDataSnapshot(
            asset=symbol,
            current_price=md.get("current_price"),
            high_7d=hl.get("high_7d"),
            low_7d=hl.get("low_7d"),
            high_30d=hl.get("high_30d"),
            low_30d=hl.get("low_30d"),
            price_change_24h_pct=md.get("price_change_24h_pct"),
            price_change_7d_pct=md.get("price_change_7d_pct"),
        ))

    return snapshots


def _build_portfolio_snapshot(context: dict) -> Optional[PortfolioSnapshot]:
    """Build portfolio snapshot for the response. Mirrors the dashboard fields."""
    portfolio = context.get("portfolio")
    if not portfolio:
        return None

    summary = context.get("summary") or {}
    last_updated = summary.get("last_updated")
    if last_updated is not None and not isinstance(last_updated, str):
        last_updated = str(last_updated)

    return PortfolioSnapshot(
        total_value_usd=float(portfolio.get("total_value_usd") or 0),
        holdings_count=portfolio.get("holdings_count", 0),
        top_holdings=portfolio.get("top_holdings", []),
        providers=portfolio.get("providers", []),
        last_updated=last_updated,
    )


def _build_stock_snapshots(context: dict) -> list[StockSnapshot]:
    """Build stock snapshots from FMP results."""
    out: list[StockSnapshot] = []
    for s in context.get("stocks", []):
        out.append(StockSnapshot(
            symbol=s.get("symbol", ""),
            name=s.get("name"),
            current_price=s.get("current_price"),
            price_change_24h=s.get("price_change_24h"),
            price_change_24h_pct=s.get("price_change_24h_pct"),
            day_high=s.get("day_high"),
            day_low=s.get("day_low"),
            year_high=s.get("year_high"),
            year_low=s.get("year_low"),
            exchange=s.get("exchange"),
        ))
    return out


def _update_session_summary(session, parsed: ParsedQuery, context: dict):
    """
    Keep a one-line running summary so context survives the message-window trim.
    """
    bits = []
    if parsed.asset_symbols:
        bits.append("crypto:" + "/".join(parsed.asset_symbols[:3]))
    if parsed.stock_symbols:
        bits.append("stocks:" + "/".join(parsed.stock_symbols[:3]))
    portfolio = context.get("portfolio")
    if portfolio and portfolio.get("total_value_usd"):
        bits.append(f"pf:${portfolio['total_value_usd']:,.0f}")
    if parsed.intents and parsed.intents != ["off_topic"]:
        bits.append("intent:" + parsed.intents[0])
    if bits:
        session_memory.set_summary(session, " | ".join(bits))
