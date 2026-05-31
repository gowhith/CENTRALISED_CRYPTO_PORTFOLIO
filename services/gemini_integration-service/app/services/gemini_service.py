"""
Gemini Exchange OAuth and API service.
"""
import hashlib
import hmac
import base64
import json
import time
from datetime import datetime, timezone, timedelta
from typing import Optional, Dict, Any, List, Tuple
from uuid import UUID
from urllib.parse import urlencode, quote
import httpx

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.deps import token_encryption
from app.models.connected_account import ConnectedAccount
from app.models.oauth_token import OAuthToken
from app.models.oauth_state import OAuthState

import sys
import os
# Add parent directory for local development (Docker has PYTHONPATH set)
_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))
if _root not in sys.path:
    sys.path.insert(0, _root)
from shared.common.security import generate_state
from shared.common.exceptions import OAuthError, NotFoundError, ExternalServiceError

settings = get_settings()


class GeminiService:
    """Service for Gemini OAuth and API operations."""

    def __init__(self, db: AsyncSession):
        self.db = db
        self.client_id = settings.GEMINI_CLIENT_ID
        self.client_secret = settings.GEMINI_CLIENT_SECRET
        self.redirect_uri = settings.gemini_redirect_uri_effective  # Use effective URI (tunnel or localhost)
        self.auth_url = settings.GEMINI_AUTH_URL
        self.token_url = settings.GEMINI_TOKEN_URL
        self.api_url = settings.GEMINI_API_URL
        self.scopes = settings.gemini_scopes_list

    async def create_authorization_url(self, user_id: str) -> str:
        """Create OAuth authorization URL."""
        # Generate state
        state = generate_state()

        # Store state for verification
        oauth_state = OAuthState(
            user_id=UUID(user_id),
            provider="gemini",
            state=state,
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=settings.STATE_TTL_MIN)
        )
        self.db.add(oauth_state)
        await self.db.flush()

        # Build authorization URL
        # Gemini docs show raw colons/commas in scope param, so we build the URL
        # without percent-encoding the scope value (use quote with safe chars)
        scope_str = ",".join(self.scopes)
        params = {
            "client_id": self.client_id,
            "response_type": "code",
            "redirect_uri": self.redirect_uri,
            "state": state,
        }
        query_string = urlencode(params)
        # Append scope separately with raw colons and commas (per Gemini docs)
        return f"{self.auth_url}?{query_string}&scope={quote(scope_str, safe=':,')}"

    async def verify_state(self, state: str) -> OAuthState:
        """Verify OAuth state parameter."""
        result = await self.db.execute(
            select(OAuthState).where(
                and_(
                    OAuthState.state == state,
                    OAuthState.provider == "gemini"
                )
            )
        )
        oauth_state = result.scalar_one_or_none()

        if not oauth_state:
            raise OAuthError("Invalid state parameter")

        if oauth_state.is_expired:
            raise OAuthError("State parameter has expired")

        return oauth_state

    async def exchange_code_for_tokens(
        self,
        code: str,
        state: str
    ) -> Tuple[ConnectedAccount, Dict[str, Any]]:
        """Exchange authorization code for tokens."""
        # Verify state
        oauth_state = await self.verify_state(state)
        user_id = oauth_state.user_id

        # Exchange code for tokens
        async with httpx.AsyncClient() as client:
            try:
                response = await client.post(
                    self.token_url,
                    data={
                        "grant_type": "authorization_code",
                        "code": code,
                        "client_id": self.client_id,
                        "client_secret": self.client_secret,
                        "redirect_uri": self.redirect_uri
                    },
                    headers={"Content-Type": "application/x-www-form-urlencoded"}
                )

                if response.status_code != 200:
                    raise OAuthError(f"Token exchange failed: {response.text}")

                token_data = response.json()

            except httpx.RequestError as e:
                raise ExternalServiceError(f"Failed to contact Gemini: {str(e)}")

        # Check if account already exists
        result = await self.db.execute(
            select(ConnectedAccount)
            .options(selectinload(ConnectedAccount.oauth_token))
            .where(
                and_(
                    ConnectedAccount.user_id == user_id,
                    ConnectedAccount.provider == "gemini"
                )
            )
        )
        connected_account = result.scalar_one_or_none()

        if connected_account:
            # Update existing account
            connected_account.status = "connected"

            # Update tokens
            if connected_account.oauth_token:
                connected_account.oauth_token.access_token_enc = token_encryption.encrypt(
                    token_data.get("access_token", "")
                )
                if token_data.get("refresh_token"):
                    connected_account.oauth_token.refresh_token_enc = token_encryption.encrypt(
                        token_data["refresh_token"]
                    )
                if token_data.get("expires_in"):
                    connected_account.oauth_token.expires_at = datetime.now(timezone.utc) + timedelta(
                        seconds=token_data["expires_in"]
                    )
        else:
            # Create new account
            connected_account = ConnectedAccount(
                user_id=user_id,
                provider="gemini",
                status="connected",
                scopes=self.scopes
            )
            self.db.add(connected_account)
            await self.db.flush()

            # Store encrypted tokens
            expires_at = None
            if token_data.get("expires_in"):
                expires_at = datetime.now(timezone.utc) + timedelta(seconds=token_data["expires_in"])

            oauth_token = OAuthToken(
                connected_account_id=connected_account.id,
                access_token_enc=token_encryption.encrypt(token_data.get("access_token", "")),
                refresh_token_enc=token_encryption.encrypt(token_data["refresh_token"]) if token_data.get("refresh_token") else None,
                expires_at=expires_at,
                token_type=token_data.get("token_type", "Bearer")
            )
            self.db.add(oauth_token)
            # Assign the relationship directly to avoid lazy load issues
            connected_account.oauth_token = oauth_token

        # Delete used state
        await self.db.delete(oauth_state)
        await self.db.flush()

        return connected_account, token_data

    async def get_connected_accounts(self, user_id: str) -> List[ConnectedAccount]:
        """Get all connected accounts for a user."""
        result = await self.db.execute(
            select(ConnectedAccount)
            .options(selectinload(ConnectedAccount.oauth_token))
            .where(ConnectedAccount.user_id == UUID(user_id))
        )
        return list(result.scalars().all())

    async def get_connected_account(self, account_id: str, user_id: str) -> ConnectedAccount:
        """Get a specific connected account."""
        result = await self.db.execute(
            select(ConnectedAccount)
            .options(selectinload(ConnectedAccount.oauth_token))
            .where(
                and_(
                    ConnectedAccount.id == UUID(account_id),
                    ConnectedAccount.user_id == UUID(user_id)
                )
            )
        )
        account = result.scalar_one_or_none()

        if not account:
            raise NotFoundError("Connected account not found")

        return account

    async def disconnect_account(self, account_id: str, user_id: str) -> None:
        """Disconnect an account."""
        account = await self.get_connected_account(account_id, user_id)
        account.status = "disconnected"
        await self.db.flush()

    async def get_decrypted_tokens(self, account: ConnectedAccount) -> Dict[str, str]:
        """Get decrypted OAuth tokens for an account."""
        if not account.oauth_token:
            raise OAuthError("No tokens found for this account")

        tokens = {
            "access_token": token_encryption.decrypt(account.oauth_token.access_token_enc)
        }

        if account.oauth_token.refresh_token_enc:
            tokens["refresh_token"] = token_encryption.decrypt(account.oauth_token.refresh_token_enc)

        return tokens

    async def refresh_access_token(self, account: ConnectedAccount) -> str:
        """Refresh the access token."""
        tokens = await self.get_decrypted_tokens(account)

        if "refresh_token" not in tokens:
            raise OAuthError("No refresh token available")

        async with httpx.AsyncClient() as client:
            try:
                response = await client.post(
                    self.token_url,
                    data={
                        "grant_type": "refresh_token",
                        "refresh_token": tokens["refresh_token"],
                        "client_id": self.client_id,
                        "client_secret": self.client_secret
                    }
                )

                if response.status_code != 200:
                    raise OAuthError(f"Token refresh failed: {response.text}")

                token_data = response.json()

            except httpx.RequestError as e:
                raise ExternalServiceError(f"Failed to refresh token: {str(e)}")

        # Update stored tokens
        account.oauth_token.access_token_enc = token_encryption.encrypt(token_data["access_token"])
        if token_data.get("refresh_token"):
            account.oauth_token.refresh_token_enc = token_encryption.encrypt(token_data["refresh_token"])
        if token_data.get("expires_in"):
            account.oauth_token.expires_at = datetime.now(timezone.utc) + timedelta(
                seconds=token_data["expires_in"]
            )
        account.oauth_token.updated_at = datetime.now(timezone.utc)

        await self.db.flush()
        return token_data["access_token"]

    def _create_gemini_signature(self, payload: dict, secret: str) -> Tuple[str, str]:
        """Create Gemini API signature."""
        payload_json = json.dumps(payload)
        payload_b64 = base64.b64encode(payload_json.encode())
        signature = hmac.new(
            secret.encode(),
            payload_b64,
            hashlib.sha384
        ).hexdigest()
        return payload_b64.decode(), signature

    async def _oauth_request(self, endpoint: str, access_token: str, extra_payload: dict = None) -> httpx.Response:
        """Make an OAuth-authenticated request to Gemini API.

        Gemini OAuth requires: Authorization Bearer header + X-GEMINI-PAYLOAD (base64).
        No nonce, no API key header, no JSON body.
        """
        payload = {"request": f"/v1/{endpoint}"}
        if extra_payload:
            payload.update(extra_payload)

        encoded_payload = base64.b64encode(json.dumps(payload).encode()).decode()

        headers = {
            "Authorization": f"Bearer {access_token}",
            "X-GEMINI-PAYLOAD": encoded_payload,
        }

        async with httpx.AsyncClient() as client:
            return await client.post(
                f"{self.api_url}/{endpoint}",
                headers=headers,
            )

    async def _get_valid_token(self, account: ConnectedAccount) -> str:
        """Get a valid access token, refreshing if expired."""
        tokens = await self.get_decrypted_tokens(account)
        if account.oauth_token and account.oauth_token.is_expired:
            return await self.refresh_access_token(account)
        return tokens["access_token"]

    async def fetch_balances(self, account: ConnectedAccount) -> List[Dict[str, Any]]:
        """Fetch account balances from Gemini with USD notional values.

        Uses /v1/notionalbalances/usd which returns proper USD values for all currencies.
        Falls back to /v1/balances if notional endpoint fails.
        """
        access_token = await self._get_valid_token(account)

        try:
            # Use notionalbalances/usd for proper USD values
            response = await self._oauth_request("notionalbalances/usd", access_token)

            if response.status_code == 401:
                access_token = await self.refresh_access_token(account)
                response = await self._oauth_request("notionalbalances/usd", access_token)

            if response.status_code == 200:
                return response.json()

            # Fallback to plain balances + public ticker prices
            response = await self._oauth_request("balances", access_token)
            if response.status_code != 200:
                raise ExternalServiceError(f"Failed to fetch balances: {response.text}")

            balances = response.json()
            return await self._enrich_balances_with_prices(balances)

        except httpx.RequestError as e:
            raise ExternalServiceError(f"Failed to contact Gemini API: {str(e)}")

    async def _enrich_balances_with_prices(self, balances: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Enrich balances with USD prices from Gemini public ticker API (no auth needed)."""
        enriched = []
        async with httpx.AsyncClient() as client:
            for balance in balances:
                currency = (balance.get("currency") or "").upper()
                amount = float(balance.get("amount", 0) or 0)

                if currency == "USD":
                    balance["amountNotional"] = str(amount)
                    balance["availableNotional"] = str(float(balance.get("available", 0) or 0))
                elif amount > 0:
                    try:
                        ticker_resp = await client.get(
                            f"https://api.gemini.com/v1/pubticker/{currency.lower()}usd",
                            timeout=5.0
                        )
                        if ticker_resp.status_code == 200:
                            ticker = ticker_resp.json()
                            price = float(ticker.get("last", 0) or 0)
                            balance["amountNotional"] = f"{amount * price:.2f}"
                            available = float(balance.get("available", 0) or 0)
                            balance["availableNotional"] = f"{available * price:.2f}"
                    except Exception:
                        pass

                enriched.append(balance)
        return enriched

    async def fetch_transactions(
        self,
        account: ConnectedAccount,
        limit: int = 50,
        symbols: List[str] = None
    ) -> List[Dict[str, Any]]:
        """Fetch transaction history from Gemini.

        Gemini's /v1/mytrades requires a symbol parameter.
        If symbols not provided, fetches trades for common pairs.
        """
        access_token = await self._get_valid_token(account)

        if not symbols:
            # Use common Gemini trading pairs
            symbols = [
                "btcusd", "ethusd", "solusd", "dogeusd", "shibusd",
                "maticusd", "linkusd", "uniusd", "avaxusd", "ltcusd",
                "adausd", "xrpusd", "pepeusd", "alusd", "kmnousd",
                "filusd", "dotusd"
            ]

        all_trades = []

        try:
            for symbol in symbols:
                try:
                    response = await self._oauth_request(
                        "mytrades",
                        access_token,
                        {"symbol": symbol, "limit_trades": min(limit, 50)}
                    )

                    if response.status_code == 401:
                        access_token = await self.refresh_access_token(account)
                        response = await self._oauth_request(
                            "mytrades",
                            access_token,
                            {"symbol": symbol, "limit_trades": min(limit, 50)}
                        )

                    if response.status_code == 200:
                        trades = response.json()
                        if isinstance(trades, list) and len(trades) > 0:
                            all_trades.extend(trades)
                except Exception:
                    continue

            # Sort by timestamp descending
            all_trades.sort(key=lambda t: t.get("timestamp", 0), reverse=True)
            return all_trades[:limit]

        except httpx.RequestError as e:
            raise ExternalServiceError(f"Failed to contact Gemini API: {str(e)}")

    async def sync_account(self, account: ConnectedAccount) -> Dict[str, Any]:
        """Sync account data (balances and transactions). Handles partial scopes gracefully."""
        import structlog
        logger = structlog.get_logger()

        balances = []
        transactions = []

        try:
            balances = await self.fetch_balances(account)
        except Exception as e:
            logger.warning("Failed to fetch balances during sync", error=str(e))

        try:
            transactions = await self.fetch_transactions(account)
        except Exception as e:
            logger.warning("Failed to fetch transactions during sync", error=str(e))

        try:
            # Normalize and push to portfolio service
            normalized_holdings = self._normalize_balances(balances)
            normalized_transactions = self._normalize_transactions(transactions)

            # Push to portfolio service
            await self._push_to_portfolio_service(
                user_id=str(account.user_id),
                provider="gemini",
                holdings=normalized_holdings,
                transactions=normalized_transactions
            )

            # Update last synced
            account.last_synced_at = datetime.now(timezone.utc)
            account.status = "connected"
            await self.db.flush()

            return {
                "holdings": len(normalized_holdings),
                "transactions": len(normalized_transactions)
            }

        except Exception as e:
            account.status = "error"
            await self.db.flush()
            raise

    def _normalize_balances(self, balances: List[Dict]) -> List[Dict]:
        """Normalize Gemini balance data."""
        normalized = []
        for balance in balances:
            if float(balance.get("amount", 0)) > 0:
                normalized.append({
                    "symbol": balance.get("currency", "").upper(),
                    "quantity": balance.get("amount", "0"),
                    "available": balance.get("available", "0"),
                    "usd_value": balance.get("amountNotional", None)
                })
        return normalized

    def _normalize_transactions(self, transactions: List[Dict]) -> List[Dict]:
        """Normalize Gemini transaction data."""
        normalized = []
        for tx in transactions:
            normalized.append({
                "provider_tx_id": str(tx.get("tid", "")),
                "symbol": tx.get("symbol", ""),
                "side": tx.get("type", "").lower(),  # buy/sell
                "quantity": tx.get("amount", "0"),
                "price": tx.get("price", "0"),
                "fee": tx.get("fee_amount", "0"),
                "currency": tx.get("fee_currency", "USD"),
                "tx_time": datetime.fromtimestamp(
                    tx.get("timestamp", 0),
                    tz=timezone.utc
                ).isoformat() if tx.get("timestamp") else None,
                "raw_payload": tx
            })
        return normalized

    async def fetch_account_info(self, account: ConnectedAccount) -> Dict[str, Any]:
        """Fetch account information from Gemini (account:read scope)."""
        access_token = await self._get_valid_token(account)

        try:
            response = await self._oauth_request("account", access_token)

            if response.status_code == 401:
                access_token = await self.refresh_access_token(account)
                response = await self._oauth_request("account", access_token)

            if response.status_code != 200:
                raise ExternalServiceError(f"Failed to fetch account info: {response.text}")

            return response.json()

        except httpx.RequestError as e:
            raise ExternalServiceError(f"Failed to contact Gemini API: {str(e)}")

    async def fetch_orders(self, account: ConnectedAccount) -> List[Dict[str, Any]]:
        """Fetch active orders from Gemini."""
        access_token = await self._get_valid_token(account)

        try:
            response = await self._oauth_request("orders", access_token)

            if response.status_code == 401:
                access_token = await self.refresh_access_token(account)
                response = await self._oauth_request("orders", access_token)

            if response.status_code != 200:
                raise ExternalServiceError(f"Failed to fetch orders: {response.text}")

            return response.json()

        except httpx.RequestError as e:
            raise ExternalServiceError(f"Failed to contact Gemini API: {str(e)}")

    async def fetch_transfers(
        self,
        account: ConnectedAccount,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """Fetch transfers (deposits/withdrawals) from Gemini."""
        access_token = await self._get_valid_token(account)

        try:
            response = await self._oauth_request("transfers", access_token, {"limit_transfers": limit})

            if response.status_code == 401:
                access_token = await self.refresh_access_token(account)
                response = await self._oauth_request("transfers", access_token, {"limit_transfers": limit})

            if response.status_code != 200:
                raise ExternalServiceError(f"Failed to fetch transfers: {response.text}")

            return response.json()

        except httpx.RequestError as e:
            raise ExternalServiceError(f"Failed to contact Gemini API: {str(e)}")

    async def fetch_payment_methods(self, account: ConnectedAccount) -> List[Dict[str, Any]]:
        """Fetch payment methods from Gemini."""
        access_token = await self._get_valid_token(account)

        try:
            response = await self._oauth_request("payments/methods", access_token)

            if response.status_code == 401:
                access_token = await self.refresh_access_token(account)
                response = await self._oauth_request("payments/methods", access_token)

            if response.status_code != 200:
                raise ExternalServiceError(f"Failed to fetch payment methods: {response.text}")

            data = response.json()
            # Gemini returns a dict for payment methods; normalize to list
            if isinstance(data, dict):
                return [data]
            return data

        except httpx.RequestError as e:
            raise ExternalServiceError(f"Failed to contact Gemini API: {str(e)}")

    async def _push_to_portfolio_service(
        self,
        user_id: str,
        provider: str,
        holdings: List[Dict],
        transactions: List[Dict]
    ) -> None:
        """Push normalized data to portfolio service."""
        async with httpx.AsyncClient() as client:
            try:
                response = await client.post(
                    f"{settings.PORTFOLIO_SERVICE_URL}/v1/internal/portfolio/upsert",
                    json={
                        "user_id": user_id,
                        "provider": provider,
                        "holdings": holdings,
                        "transactions": transactions
                    },
                    timeout=30.0
                )

                if response.status_code not in (200, 201):
                    raise ExternalServiceError(
                        f"Failed to push data to portfolio service: {response.text}"
                    )

            except httpx.RequestError as e:
                raise ExternalServiceError(f"Failed to contact portfolio service: {str(e)}")
