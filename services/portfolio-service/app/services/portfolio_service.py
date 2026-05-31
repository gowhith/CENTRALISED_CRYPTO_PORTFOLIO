"""
Portfolio service for managing holdings and transactions.
"""
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any
from uuid import UUID
from decimal import Decimal

from sqlalchemy import select, and_, desc, func, delete
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.dialects.postgresql import insert

from app.models.asset import Asset
from app.models.holding import Holding
from app.models.transaction import Transaction

import sys
import os
# Add parent directory for local development (Docker has PYTHONPATH set)
_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))
if _root not in sys.path:
    sys.path.insert(0, _root)
from shared.common.exceptions import NotFoundError


# Common asset mappings
ASSET_TYPES = {
    "BTC": ("Bitcoin", "crypto"),
    "ETH": ("Ethereum", "crypto"),
    "LTC": ("Litecoin", "crypto"),
    "BCH": ("Bitcoin Cash", "crypto"),
    "ZEC": ("Zcash", "crypto"),
    "LINK": ("Chainlink", "crypto"),
    "BAT": ("Basic Attention Token", "crypto"),
    "DAI": ("Dai", "crypto"),
    "OXT": ("Orchid", "crypto"),
    "AMP": ("Amp", "crypto"),
    "COMP": ("Compound", "crypto"),
    "PAXG": ("Pax Gold", "crypto"),
    "MKR": ("Maker", "crypto"),
    "SNX": ("Synthetix", "crypto"),
    "YFI": ("yearn.finance", "crypto"),
    "UNI": ("Uniswap", "crypto"),
    "AAVE": ("Aave", "crypto"),
    "SUSHI": ("SushiSwap", "crypto"),
    "CRV": ("Curve DAO Token", "crypto"),
    "BAL": ("Balancer", "crypto"),
    "MATIC": ("Polygon", "crypto"),
    "SOL": ("Solana", "crypto"),
    "DOGE": ("Dogecoin", "crypto"),
    "SHIB": ("Shiba Inu", "crypto"),
    "AVAX": ("Avalanche", "crypto"),
    "DOT": ("Polkadot", "crypto"),
    "ADA": ("Cardano", "crypto"),
    "XRP": ("Ripple", "crypto"),
    "USD": ("US Dollar", "fiat"),
    "EUR": ("Euro", "fiat"),
    "GBP": ("British Pound", "fiat"),
    "CAD": ("Canadian Dollar", "fiat"),
    "AUD": ("Australian Dollar", "fiat"),
    "SGD": ("Singapore Dollar", "fiat"),
    "HKD": ("Hong Kong Dollar", "fiat"),
}


class PortfolioService:
    """Service for portfolio operations."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_or_create_asset(self, symbol: str) -> Asset:
        """Get or create an asset by symbol."""
        symbol = symbol.upper().strip()

        # Try to get existing asset
        result = await self.db.execute(
            select(Asset).where(Asset.symbol == symbol)
        )
        asset = result.scalar_one_or_none()

        if asset:
            return asset

        # Create new asset
        name, asset_type = ASSET_TYPES.get(symbol, (None, "crypto"))
        asset = Asset(
            symbol=symbol,
            name=name,
            asset_type=asset_type
        )
        self.db.add(asset)
        await self.db.flush()
        return asset

    async def upsert_holdings(
        self,
        user_id: str,
        provider: str,
        holdings_data: List[Dict[str, Any]]
    ) -> int:
        """Upsert holdings for a user."""
        count = 0
        as_of = datetime.now(timezone.utc)

        for holding_data in holdings_data:
            symbol = holding_data.get("symbol", "").upper()
            if not symbol:
                continue

            # Get or create asset
            asset = await self.get_or_create_asset(symbol)

            # Create holding snapshot
            quantity = Decimal(str(holding_data.get("quantity", "0")))
            usd_value = None
            if holding_data.get("usd_value"):
                usd_value = Decimal(str(holding_data["usd_value"]))

            holding = Holding(
                user_id=UUID(user_id),
                asset_id=asset.id,
                quantity=quantity,
                usd_value=usd_value,
                provider=provider,
                as_of=as_of
            )
            self.db.add(holding)
            count += 1

        await self.db.flush()
        return count

    async def upsert_transactions(
        self,
        user_id: str,
        provider: str,
        transactions_data: List[Dict[str, Any]]
    ) -> int:
        """Upsert transactions for a user (skip duplicates)."""
        count = 0

        for tx_data in transactions_data:
            provider_tx_id = tx_data.get("provider_tx_id")

            # Skip if duplicate
            if provider_tx_id:
                result = await self.db.execute(
                    select(Transaction).where(
                        and_(
                            Transaction.user_id == UUID(user_id),
                            Transaction.provider == provider,
                            Transaction.provider_tx_id == provider_tx_id
                        )
                    )
                )
                if result.scalar_one_or_none():
                    continue

            # Parse transaction time
            tx_time = datetime.now(timezone.utc)
            if tx_data.get("tx_time"):
                try:
                    if isinstance(tx_data["tx_time"], str):
                        tx_time = datetime.fromisoformat(tx_data["tx_time"].replace("Z", "+00:00"))
                    else:
                        tx_time = tx_data["tx_time"]
                except (ValueError, TypeError):
                    pass

            # Create transaction
            transaction = Transaction(
                user_id=UUID(user_id),
                provider=provider,
                provider_tx_id=provider_tx_id,
                tx_time=tx_time,
                symbol=tx_data.get("symbol", ""),
                side=tx_data.get("side"),
                quantity=Decimal(str(tx_data["quantity"])) if tx_data.get("quantity") else None,
                price=Decimal(str(tx_data["price"])) if tx_data.get("price") else None,
                fee=Decimal(str(tx_data["fee"])) if tx_data.get("fee") else None,
                currency=tx_data.get("currency"),
                raw_payload=tx_data.get("raw_payload", {})
            )
            self.db.add(transaction)
            count += 1

        await self.db.flush()
        return count

    async def get_latest_holdings(
        self,
        user_id: str,
        provider: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Get latest holdings for a user."""
        # Subquery to get latest as_of per user/asset/provider
        subquery = (
            select(
                Holding.user_id,
                Holding.asset_id,
                Holding.provider,
                func.max(Holding.as_of).label("max_as_of")
            )
            .where(Holding.user_id == UUID(user_id))
            .group_by(Holding.user_id, Holding.asset_id, Holding.provider)
        )

        if provider:
            subquery = subquery.where(Holding.provider == provider)

        subquery = subquery.subquery()

        # Main query joining with subquery
        query = (
            select(Holding, Asset)
            .join(Asset, Holding.asset_id == Asset.id)
            .join(
                subquery,
                and_(
                    Holding.user_id == subquery.c.user_id,
                    Holding.asset_id == subquery.c.asset_id,
                    Holding.provider == subquery.c.provider,
                    Holding.as_of == subquery.c.max_as_of
                )
            )
            .where(Holding.quantity > 0)
            .order_by(desc(Holding.usd_value))
        )

        result = await self.db.execute(query)
        rows = result.all()

        holdings = []
        for holding, asset in rows:
            holdings.append({
                "id": holding.id,
                "symbol": asset.symbol,
                "name": asset.name,
                "quantity": str(holding.quantity),
                "usd_value": str(holding.usd_value) if holding.usd_value else None,
                "provider": holding.provider,
                "as_of": holding.as_of
            })

        return holdings

    async def get_transactions(
        self,
        user_id: str,
        from_date: Optional[datetime] = None,
        to_date: Optional[datetime] = None,
        provider: Optional[str] = None,
        limit: int = 100,
        offset: int = 0
    ) -> tuple[List[Dict[str, Any]], int]:
        """Get transactions for a user."""
        # Build query
        query = select(Transaction).where(Transaction.user_id == UUID(user_id))

        if from_date:
            query = query.where(Transaction.tx_time >= from_date)
        if to_date:
            query = query.where(Transaction.tx_time <= to_date)
        if provider:
            query = query.where(Transaction.provider == provider)

        # Get total count
        count_query = select(func.count()).select_from(query.subquery())
        total_result = await self.db.execute(count_query)
        total = total_result.scalar()

        # Apply pagination and ordering
        query = query.order_by(desc(Transaction.tx_time)).offset(offset).limit(limit)

        result = await self.db.execute(query)
        rows = result.scalars().all()

        transactions = []
        for tx in rows:
            transactions.append({
                "id": tx.id,
                "provider": tx.provider,
                "provider_tx_id": tx.provider_tx_id,
                "tx_time": tx.tx_time,
                "symbol": tx.symbol,
                "side": tx.side,
                "quantity": str(tx.quantity) if tx.quantity else None,
                "price": str(tx.price) if tx.price else None,
                "fee": str(tx.fee) if tx.fee else None,
                "currency": tx.currency
            })

        return transactions, total

    async def get_portfolio_summary(self, user_id: str) -> Dict[str, Any]:
        """Get portfolio summary for a user."""
        holdings = await self.get_latest_holdings(user_id)

        total_value = Decimal("0")
        providers = set()

        for holding in holdings:
            if holding.get("usd_value"):
                total_value += Decimal(holding["usd_value"])
            providers.add(holding["provider"])

        # Get last updated time
        last_updated = None
        if holdings:
            last_updated = max(h["as_of"] for h in holdings)

        return {
            "total_value_usd": str(total_value),
            "holdings_count": len(holdings),
            "providers": list(providers),
            "last_updated": last_updated
        }

    async def delete_by_provider(self, user_id: str, provider: str) -> Dict[str, int]:
        """Delete all holdings and transactions for a user from a specific provider."""
        holdings_result = await self.db.execute(
            delete(Holding).where(
                and_(Holding.user_id == UUID(user_id), Holding.provider == provider)
            )
        )
        transactions_result = await self.db.execute(
            delete(Transaction).where(
                and_(Transaction.user_id == UUID(user_id), Transaction.provider == provider)
            )
        )
        await self.db.flush()
        return {
            "holdings_deleted": holdings_result.rowcount,
            "transactions_deleted": transactions_result.rowcount,
        }
