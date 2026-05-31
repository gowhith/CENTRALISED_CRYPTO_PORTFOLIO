"""
Intent and Entity Extraction Engine.

Uses regex-based pattern matching to extract intents and entities
from user messages. No LLM needed for this step - deterministic and fast.
"""
import re
from dataclasses import dataclass, field

# Supported crypto symbols (top coins by market cap)
CRYPTO_SYMBOLS = {
    "btc": "bitcoin", "bitcoin": "bitcoin",
    "eth": "ethereum", "ethereum": "ethereum",
    "sol": "solana", "solana": "solana",
    "bnb": "binancecoin", "binancecoin": "binancecoin",
    "xrp": "ripple", "ripple": "ripple",
    "ada": "cardano", "cardano": "cardano",
    "doge": "dogecoin", "dogecoin": "dogecoin",
    "dot": "polkadot", "polkadot": "polkadot",
    "matic": "matic-network", "polygon": "matic-network",
    "link": "chainlink", "chainlink": "chainlink",
    "avax": "avalanche-2", "avalanche": "avalanche-2",
    "uni": "uniswap", "uniswap": "uniswap",
    "atom": "cosmos", "cosmos": "cosmos",
    "ltc": "litecoin", "litecoin": "litecoin",
    "shib": "shiba-inu",
    "usdt": "tether", "tether": "tether",
    "usdc": "usd-coin",
}

# Well-known stock tickers — used to detect equity queries via FMP.
# Restricted to common tickers to avoid false positives on short uppercase
# words ("I", "OK", "USA"). Anything not in this set still matches if the
# user uses an explicit "stock"/"ticker" hint (see extract_stock_symbols).
KNOWN_STOCK_TICKERS = {
    "AAPL", "MSFT", "GOOGL", "GOOG", "AMZN", "NVDA", "TSLA", "META",
    "NFLX", "AMD", "INTC", "JPM", "BAC", "WFC", "GS", "MS",
    "V", "MA", "PYPL", "SQ",
    "JNJ", "PFE", "MRK", "LLY", "UNH",
    "WMT", "TGT", "COST", "HD", "LOW", "MCD", "SBUX", "KO", "PEP",
    "DIS", "NKE", "BA", "GE", "F", "GM",
    "XOM", "CVX", "COP",
    "SPY", "QQQ", "DIA", "IWM", "VOO", "VTI", "ARKK",
    "BABA", "TSM", "ASML", "ORCL", "CRM", "ADBE", "CSCO", "IBM",
    "T", "VZ", "TMUS",
    "BRK.A", "BRK.B",
}

# Reverse mapping: coingecko_id -> display symbol
COINGECKO_TO_SYMBOL = {}
for sym, cg_id in CRYPTO_SYMBOLS.items():
    if len(sym) <= 5:  # Only short symbols
        COINGECKO_TO_SYMBOL[cg_id] = sym.upper()

# Intent patterns
INTENT_PATTERNS = {
    "price": [
        r"\bprice\b", r"\bcurrent price\b", r"\bworth\b",
        r"\bcost\b", r"\bvalue of\b", r"\btrading at\b",
        r"\bhow much is\b", r"\bhow much does\b",
    ],
    "high_low": [
        r"\bhigh\b", r"\blow\b", r"\bhigh.?low\b", r"\b52.?w(eek)?\b",
        r"\b7.?d(ay)?\b.*\b(high|low)\b", r"\b30.?d(ay)?\b.*\b(high|low)\b",
        r"\brange\b", r"\bpeak\b", r"\btrough\b",
    ],
    "portfolio": [
        r"\bportfolio\b", r"\bholding(s)?\b", r"\bmy position(s)?\b",
        r"\bmy balance\b", r"\bmy asset(s)?\b", r"\bwhat do i (have|own|hold)\b",
        r"\bmy crypto\b", r"\bmy investment\b", r"\bmy wallet(s)?\b",
        r"\bfetch.*(portfolio|holding|balance|asset|wallet)\b",
        r"\bshow.*(portfolio|holding|balance|asset|wallet)\b",
        r"\bget.*(portfolio|holding|balance|asset|wallet)\b",
        r"\blist.*(portfolio|holding|balance|asset|wallet)\b",
        r"\bwhat.*(portfolio|holding|balance|asset|wallet)\b",
        r"\bpercentage\b", r"\bbreakdown\b",
        # Possessive asset queries: "how much BTC do I have", "do I have ETH", "my BTC"
        r"\bhow much\b.*\b(do i|i have|i own|i hold)\b",
        r"\bhow many\b.*\b(do i|i have|i own|i hold)\b",
        r"\bdo i (have|own|hold)\b",
        r"\bmy\s+(btc|eth|sol|bnb|xrp|ada|doge|dot|matic|link|avax|uni|atom|ltc|shib|usdt|usdc|bitcoin|ethereum|solana)\b",
    ],
    "exposure": [
        r"\bexposure\b", r"\ballocation\b", r"\bconcentrat(ion|ed)\b",
        r"\bdiversif(y|ied|ication)\b", r"\bweigh(t|ted)\b", r"\b%\b.*\bportfolio\b",
    ],
    "risk": [
        r"\brisk(y|s)?\b", r"\bvolatil(e|ity)\b", r"\bdanger(ous)?\b",
        r"\bsafe(ty)?\b", r"\bshock\b", r"\bcrash\b", r"\bdrop\b",
        r"\bif.*(fall|drop|crash)\b", r"\bstress.?test\b",
    ],
    "suggestion": [
        r"\bsuggest(ion)?\b", r"\brecommend\b", r"\badvice\b", r"\bwhat should\b",
        r"\bshould i\b", r"\brebalance\b", r"\balert\b", r"\baction\b",
    ],
    "news": [
        r"\bnews\b", r"\bheadline(s)?\b", r"\blatest\b", r"\bupdate(s)?\b",
        r"\bwhat('s| is) happening\b", r"\bwhat('s| is) going on\b",
        r"\brecent\b", r"\btoday\b.*\b(happen|event|develop)\b",
        r"\bsentiment\b", r"\bannounce(ment)?\b",
    ],
    "top_movers": [
        r"\btop mover(s)?\b", r"\bbiggest gain(er)?(s)?\b", r"\bbiggest loser(s)?\b",
        r"\btrending\b", r"\bhot coin(s)?\b", r"\btop performer(s)?\b",
    ],
    "general": [
        r"\bhello\b", r"\bhi\b", r"\bhey\b", r"\bhelp\b", r"\bwhat can you\b",
        r"\btell me about\b", r"\bexplain\b",
    ],
}

# Finance-related keywords - if NONE of these match, the query is off-topic
FINANCE_KEYWORDS = [
    r"\bprice\b", r"\bcrypto\b", r"\bcoin(s)?\b", r"\btoken(s)?\b",
    r"\bportfolio\b", r"\bholding(s)?\b", r"\bbalance\b", r"\basset(s)?\b",
    r"\binvest(ment|ing|or)?\b", r"\btrade|trading\b", r"\bmarket\b",
    r"\bwallet\b", r"\bexchange\b", r"\bbuy\b", r"\bsell\b", r"\bswap\b",
    r"\bstaking\b", r"\byield\b", r"\bdefi\b", r"\bnft\b",
    r"\bblockchain\b", r"\bgas\b", r"\bfee(s)?\b", r"\btransaction(s)?\b",
    r"\bprofit\b", r"\bloss\b", r"\bgain(s)?\b", r"\breturn(s)?\b",
    r"\brisk\b", r"\bvolatil\b", r"\bdiversif\b", r"\brebalance\b",
    r"\bstock(s)?\b", r"\bbond(s)?\b", r"\bcommodit(y|ies)\b",
    r"\bfinance\b", r"\bfinancial\b", r"\bmoney\b", r"\bfund(s)?\b",
    r"\bcapital\b", r"\bsaving(s)?\b", r"\bbudget\b", r"\bdebt\b",
    r"\btax\b", r"\binterest\b", r"\binflation\b", r"\brecession\b",
    r"\bbull(ish)?\b", r"\bbear(ish)?\b", r"\bmovers?\b", r"\btrend\b",
    r"\bchart\b", r"\banalysis\b", r"\btechnical\b", r"\bfundamental\b",
    r"\bhigh\b", r"\blow\b", r"\bworth\b", r"\bvalue\b",
    r"\bgemini\b", r"\bcoinbase\b", r"\bmetamask\b", r"\bbinance\b",
    r"\balert\b", r"\bsuggest\b", r"\brecommend\b", r"\badvice\b",
    r"\bnews\b", r"\bheadline\b", r"\blatest\b", r"\bupdate(s)?\b",
    r"\bsentiment\b", r"\bannounce\b",
    r"\bhello\b", r"\bhi\b", r"\bhey\b", r"\bhelp\b", r"\bwhat can you\b",
]
# Pre-compile for efficiency
_FINANCE_REGEX = [re.compile(p, re.IGNORECASE) for p in FINANCE_KEYWORDS]
# Also match any known crypto symbol/name
_CRYPTO_TOKEN_REGEX = [re.compile(rf"\b{re.escape(t)}\b", re.IGNORECASE) for t in CRYPTO_SYMBOLS]


def is_finance_related(message: str) -> bool:
    """Check if a message is related to finance/crypto topics."""
    for regex in _FINANCE_REGEX:
        if regex.search(message):
            return True
    for regex in _CRYPTO_TOKEN_REGEX:
        if regex.search(message):
            return True
    # Any known stock ticker (e.g. "AAPL?") qualifies as finance.
    for token in _TICKER_REGEX.findall(message):
        if token in KNOWN_STOCK_TICKERS:
            return True
    return False

# Time window patterns
TIME_PATTERNS = {
    "7D": [r"\b7\s*d(ay)?(s)?\b", r"\bweek(ly)?\b", r"\blast week\b"],
    "30D": [r"\b30\s*d(ay)?(s)?\b", r"\bmonth(ly)?\b", r"\blast month\b"],
    "52W": [r"\b52\s*w(eek)?(s)?\b", r"\byear(ly)?\b", r"\blast year\b", r"\b1\s*y(ear)?\b", r"\b365\s*d\b"],
    "24H": [r"\b24\s*h(our)?(s)?\b", r"\btoday\b", r"\bdaily\b"],
}


@dataclass
class ParsedQuery:
    """Parsed user query with intents and entities."""
    intents: list[str] = field(default_factory=list)
    assets: list[str] = field(default_factory=list)  # CoinGecko IDs
    asset_symbols: list[str] = field(default_factory=list)  # Display symbols (BTC, ETH)
    stock_symbols: list[str] = field(default_factory=list)  # Equity tickers (AAPL, TSLA)
    time_windows: list[str] = field(default_factory=list)
    needs_market_data: bool = False
    needs_portfolio: bool = False
    needs_analytics: bool = False
    needs_news: bool = False
    needs_fmp: bool = False
    needs_llm: bool = True
    raw_message: str = ""


def extract_intents(message: str) -> list[str]:
    """Extract intents from message using pattern matching."""
    msg_lower = message.lower()
    matched = []
    for intent, patterns in INTENT_PATTERNS.items():
        for pattern in patterns:
            if re.search(pattern, msg_lower):
                matched.append(intent)
                break
    return matched or ["general"]


def extract_assets(message: str) -> tuple[list[str], list[str]]:
    """Extract crypto assets from message. Returns (coingecko_ids, display_symbols)."""
    msg_lower = message.lower()
    # Remove common words that could false-match
    found_ids = []
    found_symbols = []
    seen = set()

    # Match word boundaries for each symbol/name
    for token, cg_id in CRYPTO_SYMBOLS.items():
        if re.search(rf"\b{re.escape(token)}\b", msg_lower):
            if cg_id not in seen:
                seen.add(cg_id)
                found_ids.append(cg_id)
                display = COINGECKO_TO_SYMBOL.get(cg_id, token.upper())
                found_symbols.append(display)

    return found_ids, found_symbols


_STOCK_HINT_REGEX = re.compile(
    r"\b(stock|stocks|share|shares|ticker|equity|equities|nasdaq|nyse)\b",
    re.IGNORECASE,
)
_TICKER_REGEX = re.compile(r"\b([A-Z]{1,5}(?:\.[A-Z])?)\b")
_CRYPTO_UPPER = {s.upper() for s in CRYPTO_SYMBOLS}


def extract_stock_symbols(message: str) -> list[str]:
    """
    Extract equity tickers from the message.
    Matches:
      - Known tickers from KNOWN_STOCK_TICKERS (always)
      - Any uppercase 1-5 letter token if the message contains a stock hint
        word (stock/share/ticker/equity/nasdaq/nyse) — guards against false
        positives like "I", "OK".
    Excludes anything already detected as a crypto symbol.
    """
    tickers: list[str] = []
    seen = set()
    candidates = _TICKER_REGEX.findall(message)
    has_hint = bool(_STOCK_HINT_REGEX.search(message))

    for cand in candidates:
        if cand in seen or cand in _CRYPTO_UPPER:
            continue
        if cand in KNOWN_STOCK_TICKERS or (has_hint and 2 <= len(cand) <= 5):
            seen.add(cand)
            tickers.append(cand)
    return tickers


def extract_time_windows(message: str) -> list[str]:
    """Extract time windows from message."""
    msg_lower = message.lower()
    windows = []
    for window, patterns in TIME_PATTERNS.items():
        for pattern in patterns:
            if re.search(pattern, msg_lower):
                windows.append(window)
                break
    return windows or ["7D"]  # Default to 7D


def parse_query(message: str) -> ParsedQuery:
    """Parse user message into structured query."""
    # Check if the message is finance-related at all
    if not is_finance_related(message):
        return ParsedQuery(
            intents=["off_topic"],
            needs_llm=False,
            raw_message=message,
        )

    intents = extract_intents(message)
    asset_ids, asset_symbols = extract_assets(message)
    stock_symbols = extract_stock_symbols(message)
    time_windows = extract_time_windows(message)

    needs_market = any(i in intents for i in ["price", "high_low", "top_movers"])
    needs_portfolio = any(i in intents for i in ["portfolio", "exposure", "risk", "suggestion"])
    needs_analytics = any(i in intents for i in ["risk", "exposure", "suggestion"])
    needs_news = "news" in intents
    needs_fmp = bool(stock_symbols)

    # If user mentions specific assets with possessive language ("my BTC", "how much ETH do I have"),
    # the portfolio intent should already be detected. But if only price intent matched alongside
    # portfolio intent, make sure portfolio takes priority.
    if "portfolio" in intents and "price" in intents and asset_ids:
        # Both intents detected - need both market data AND portfolio
        needs_market = True
        needs_portfolio = True

    # If assets are mentioned but no specific intent, assume price check
    if asset_ids and not needs_market and not needs_portfolio and "general" in intents:
        needs_market = True
        intents = [i for i in intents if i != "general"]
        intents.append("price")

    # Simple price-only queries can skip LLM for speed
    needs_llm = not (
        len(intents) == 1
        and intents[0] == "price"
        and len(asset_ids) <= 2
        and not needs_portfolio
        and not stock_symbols
    )

    # News queries with assets should also fetch market data
    if needs_news and asset_ids:
        needs_market = True

    return ParsedQuery(
        intents=intents,
        assets=asset_ids,
        asset_symbols=asset_symbols,
        stock_symbols=stock_symbols,
        time_windows=time_windows,
        needs_market_data=needs_market or bool(asset_ids),
        needs_portfolio=needs_portfolio,
        needs_analytics=needs_analytics,
        needs_news=needs_news,
        needs_fmp=needs_fmp,
        needs_llm=needs_llm,
        raw_message=message,
    )
