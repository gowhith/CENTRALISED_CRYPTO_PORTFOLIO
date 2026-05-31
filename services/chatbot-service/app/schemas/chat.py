"""
Chat request/response schemas.
"""
from typing import Optional
from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    """User chat message request."""
    message: str = Field(..., min_length=1, max_length=2000, description="User's chat message")
    session_id: Optional[str] = Field(None, description="Session ID for conversation continuity")


class ChatAction(BaseModel):
    """Structured action suggestion for the frontend."""
    type: str = Field(..., description="Action type: SET_ALERT, VIEW_CHART, REBALANCE, DIVERSIFY")
    asset: Optional[str] = Field(None, description="Target asset symbol")
    threshold: Optional[float] = Field(None, description="Threshold value for alerts")
    window: Optional[str] = Field(None, description="Time window: 7D, 30D, 52W")
    detail: Optional[str] = Field(None, description="Additional detail for the action")


class MarketDataSnapshot(BaseModel):
    """Market data included in response for transparency."""
    asset: str
    current_price: Optional[float] = None
    high_7d: Optional[float] = None
    low_7d: Optional[float] = None
    high_30d: Optional[float] = None
    low_30d: Optional[float] = None
    price_change_24h_pct: Optional[float] = None
    price_change_7d_pct: Optional[float] = None


class PortfolioSnapshot(BaseModel):
    """Portfolio summary included in response."""
    total_value_usd: Optional[float] = None
    holdings_count: int = 0
    top_holdings: list[dict] = Field(default_factory=list)
    providers: list[str] = Field(default_factory=list)
    last_updated: Optional[str] = None


class StockSnapshot(BaseModel):
    """Stock/equity quote from FMP."""
    symbol: str
    name: Optional[str] = None
    current_price: Optional[float] = None
    price_change_24h: Optional[float] = None
    price_change_24h_pct: Optional[float] = None
    day_high: Optional[float] = None
    day_low: Optional[float] = None
    year_high: Optional[float] = None
    year_low: Optional[float] = None
    exchange: Optional[str] = None


class ChatResponse(BaseModel):
    """Chat response with message and structured actions."""
    message: str = Field(..., description="AI-generated response message")
    actions: list[ChatAction] = Field(default_factory=list, description="Suggested actions for frontend")
    market_data: list[MarketDataSnapshot] = Field(default_factory=list, description="Market data used")
    stocks: list[StockSnapshot] = Field(default_factory=list, description="Stock quotes (FMP) used")
    portfolio: Optional[PortfolioSnapshot] = Field(None, description="Portfolio snapshot if relevant")
    session_id: str = Field(..., description="Session ID for continuity")
    intent: Optional[str] = Field(None, description="Detected intent for debugging")
