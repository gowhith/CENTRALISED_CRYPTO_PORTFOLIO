"""
Gemini Exchange API service.
Uses API Key + Secret authentication for read-only operations.
"""
import hashlib
import hmac
import base64
import json
import time
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List
from uuid import UUID
import httpx

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.deps import token_encryption
from app.models.api_key import APIKey

settings = get_settings()


class ValidationError(Exception):
    """Validation error."""
    pass


class NotFoundError(Exception):
    """Not found error."""
    pass


class ExternalServiceError(Exception):
    """External service error."""
    pass


class GeminiService:
    """Service for Gemini API operations."""

    GEMINI_API_URL = "https://api.gemini.com"

    def __init__(self, db: AsyncSession):
        self.db = db

    def _get_default_credentials(self) -> tuple:
        """Get default API credentials from config (for testing)."""
        if settings.has_default_credentials:
            return settings.GEMINI_API_KEY, settings.GEMINI_API_SECRET
        return None, None

    def _create_signature(self, api_secret: str, payload: dict) -> tuple:
        """Create Gemini API signature for authenticated requests."""
        # Add nonce - Gemini expects nonce in seconds, not milliseconds
        payload["nonce"] = int(time.time())

        # Encode payload as base64
        payload_json = json.dumps(payload)
        payload_b64 = base64.b64encode(payload_json.encode())

        # Create HMAC SHA384 signature
        signature = hmac.new(
            api_secret.encode(),
            payload_b64,
            hashlib.sha384
        ).hexdigest()

        return payload_b64.decode(), signature

    async def connect_api_key(
        self,
        user_id: str,
        api_key: str,
        api_secret: str,
        label: Optional[str] = None
    ) -> APIKey:
        """
        Connect a Gemini account using API key.
        Validates the key by making a test API call.
        """
        # First validate the API key by making a test call
        is_valid, error_msg = await self._validate_api_key(api_key, api_secret)
        if not is_valid:
            raise ValidationError(f"Invalid API credentials: {error_msg}")

        # Check if user already has a Gemini API key
        result = await self.db.execute(
            select(APIKey).where(
                and_(
                    APIKey.user_id == UUID(user_id),
                    APIKey.provider == "gemini"
                )
            )
        )
        existing_key = result.scalar_one_or_none()

        if existing_key:
            # Update existing key
            existing_key.api_key_enc = token_encryption.encrypt(api_key)
            existing_key.api_secret_enc = token_encryption.encrypt(api_secret)
            existing_key.status = "active"
            existing_key.label = label or "Gemini API Key"
            existing_key.permissions = "read-only"
            existing_key.updated_at = datetime.now(timezone.utc)
            await self.db.flush()
            return existing_key

        # Create new API key record
        api_key_record = APIKey(
            user_id=UUID(user_id),
            provider="gemini",
            api_key_enc=token_encryption.encrypt(api_key),
            api_secret_enc=token_encryption.encrypt(api_secret),
            status="active",
            label=label or "Gemini API Key",
            permissions="read-only"
        )
        self.db.add(api_key_record)
        await self.db.flush()

        return api_key_record

    async def _validate_api_key(self, api_key: str, api_secret: str) -> tuple:
        """Validate API key by making a test request to Gemini."""
        try:
            payload = {"request": "/v1/balances"}
            payload_b64, signature = self._create_signature(api_secret, payload)

            headers = {
                "Content-Type": "text/plain",
                "Content-Length": "0",
                "X-GEMINI-APIKEY": api_key,
                "X-GEMINI-PAYLOAD": payload_b64,
                "X-GEMINI-SIGNATURE": signature,
                "Cache-Control": "no-cache"
            }

            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    f"{self.GEMINI_API_URL}/v1/balances",
                    headers=headers
                )

                if response.status_code == 200:
                    return True, None
                elif response.status_code == 400:
                    error_data = response.json()
                    return False, error_data.get("message", "Invalid request")
                elif response.status_code == 403:
                    return False, "Invalid API key or secret"
                else:
                    return False, f"API error: {response.status_code}"

        except httpx.RequestError as e:
            return False, f"Connection error: {str(e)}"
        except Exception as e:
            return False, f"Validation error: {str(e)}"

    async def get_api_keys(self, user_id: str) -> List[APIKey]:
        """Get all API keys for a user."""
        result = await self.db.execute(
            select(APIKey).where(APIKey.user_id == UUID(user_id))
        )
        return list(result.scalars().all())

    async def get_api_key(self, key_id: str, user_id: str) -> APIKey:
        """Get a specific API key."""
        result = await self.db.execute(
            select(APIKey).where(
                and_(
                    APIKey.id == UUID(key_id),
                    APIKey.user_id == UUID(user_id)
                )
            )
        )
        api_key = result.scalar_one_or_none()

        if not api_key:
            raise NotFoundError("API key not found")

        return api_key

    async def get_gemini_key(self, user_id: str) -> Optional[APIKey]:
        """Get active Gemini API key for a user."""
        result = await self.db.execute(
            select(APIKey).where(
                and_(
                    APIKey.user_id == UUID(user_id),
                    APIKey.provider == "gemini",
                    APIKey.status == "active"
                )
            )
        )
        return result.scalar_one_or_none()

    async def has_any_gemini_key(self, user_id: str) -> Optional[APIKey]:
        """Check if user has any Gemini API key (regardless of status)."""
        result = await self.db.execute(
            select(APIKey).where(
                and_(
                    APIKey.user_id == UUID(user_id),
                    APIKey.provider == "gemini"
                )
            )
        )
        return result.scalar_one_or_none()

    async def disconnect_api_key(self, key_id: str, user_id: str) -> None:
        """Disconnect/disable an API key."""
        api_key = await self.get_api_key(key_id, user_id)
        api_key.status = "disabled"
        await self.db.flush()

    async def delete_api_key(self, key_id: str, user_id: str) -> None:
        """Permanently delete an API key."""
        api_key = await self.get_api_key(key_id, user_id)
        await self.db.delete(api_key)
        await self.db.flush()

    def _get_decrypted_credentials(self, api_key: APIKey) -> tuple:
        """Get decrypted API key and secret."""
        return (
            token_encryption.decrypt(api_key.api_key_enc),
            token_encryption.decrypt(api_key.api_secret_enc)
        )

    async def _make_authenticated_request(
        self,
        api_key: APIKey,
        endpoint: str,
        additional_payload: Optional[dict] = None
    ) -> Dict[str, Any]:
        """Make an authenticated request to Gemini API."""
        key, secret = self._get_decrypted_credentials(api_key)

        payload = {"request": endpoint}
        if additional_payload:
            payload.update(additional_payload)

        payload_b64, signature = self._create_signature(secret, payload)

        headers = {
            "Content-Type": "text/plain",
            "Content-Length": "0",
            "X-GEMINI-APIKEY": key,
            "X-GEMINI-PAYLOAD": payload_b64,
            "X-GEMINI-SIGNATURE": signature,
            "Cache-Control": "no-cache"
        }

        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                response = await client.post(
                    f"{self.GEMINI_API_URL}{endpoint}",
                    headers=headers
                )

                if response.status_code == 200:
                    # Update last used timestamp
                    api_key.last_used_at = datetime.now(timezone.utc)
                    return response.json()
                else:
                    error_msg = response.text
                    try:
                        error_data = response.json()
                        error_msg = error_data.get("message", error_msg)
                    except:
                        pass

                    if response.status_code == 403:
                        api_key.status = "error"
                        raise ExternalServiceError(f"API key invalid or expired: {error_msg}")

                    raise ExternalServiceError(f"Gemini API error ({response.status_code}): {error_msg}")

            except httpx.RequestError as e:
                raise ExternalServiceError(f"Failed to connect to Gemini: {str(e)}")

    async def _make_request_with_credentials(
        self,
        api_key: str,
        api_secret: str,
        endpoint: str,
        additional_payload: Optional[dict] = None
    ) -> Dict[str, Any]:
        """Make an authenticated request using provided credentials directly."""
        payload = {"request": endpoint}
        if additional_payload:
            payload.update(additional_payload)

        payload_b64, signature = self._create_signature(api_secret, payload)

        headers = {
            "Content-Type": "text/plain",
            "Content-Length": "0",
            "X-GEMINI-APIKEY": api_key,
            "X-GEMINI-PAYLOAD": payload_b64,
            "X-GEMINI-SIGNATURE": signature,
            "Cache-Control": "no-cache"
        }

        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                response = await client.post(
                    f"{self.GEMINI_API_URL}{endpoint}",
                    headers=headers
                )

                if response.status_code == 200:
                    return response.json()
                else:
                    error_msg = response.text
                    try:
                        error_data = response.json()
                        error_msg = error_data.get("message", error_msg)
                    except:
                        pass

                    if response.status_code == 403:
                        raise ExternalServiceError(f"API key invalid or expired: {error_msg}")

                    raise ExternalServiceError(f"Gemini API error ({response.status_code}): {error_msg}")

            except httpx.RequestError as e:
                raise ExternalServiceError(f"Failed to connect to Gemini: {str(e)}")

    async def _get_credentials_for_user(self, user_id: str) -> tuple:
        """Get API credentials - user's stored key or default from config."""
        api_key_record = await self.get_gemini_key(user_id)

        if api_key_record:
            return self._get_decrypted_credentials(api_key_record), api_key_record

        # Check if user has explicitly disconnected their key
        # If so, don't fall back to default credentials
        existing_key = await self.has_any_gemini_key(user_id)
        if existing_key and existing_key.status == "disabled":
            raise NotFoundError("Your Gemini account is disconnected. Please reconnect to continue.")

        # Fall back to default credentials from config (only for users who never connected)
        default_key, default_secret = self._get_default_credentials()
        if default_key and default_secret:
            return (default_key, default_secret), None

        raise NotFoundError("No Gemini API key found. Please connect your account first.")

    async def _execute_api_request(
        self,
        user_id: str,
        endpoint: str,
        additional_payload: Optional[dict] = None
    ) -> Any:
        """Execute API request using user's credentials or default credentials."""
        (api_key, api_secret), api_key_record = await self._get_credentials_for_user(user_id)

        if api_key_record:
            return await self._make_authenticated_request(api_key_record, endpoint, additional_payload)
        else:
            return await self._make_request_with_credentials(api_key, api_secret, endpoint, additional_payload)

    async def get_balances(self, user_id: str) -> List[Dict[str, Any]]:
        """Get account balances from Gemini."""
        balances = await self._execute_api_request(user_id, "/v1/balances")

        # Filter out zero balances and format
        return [
            {
                "currency": b.get("currency"),
                "amount": b.get("amount"),
                "available": b.get("available"),
                "availableForWithdrawal": b.get("availableForWithdrawal"),
                "type": b.get("type")
            }
            for b in balances
            if float(b.get("amount", 0)) > 0
        ]

    async def get_notional_balances(self, user_id: str, currency: str = "USD") -> List[Dict[str, Any]]:
        """Get notional balances (with USD values) from Gemini."""
        balances = await self._execute_api_request(user_id, f"/v1/notionalbalances/{currency}")

        return [
            {
                "currency": b.get("currency"),
                "amount": b.get("amount"),
                "amountNotional": b.get("amountNotional"),
                "available": b.get("available"),
                "availableNotional": b.get("availableNotional"),
                "availableForWithdrawal": b.get("availableForWithdrawal"),
                "availableForWithdrawalNotional": b.get("availableForWithdrawalNotional")
            }
            for b in balances
            if float(b.get("amount", 0)) > 0
        ]

    async def get_transfers(self, user_id: str, limit: int = 50) -> List[Dict[str, Any]]:
        """Get deposits and withdrawals from Gemini."""
        transfers = await self._execute_api_request(
            user_id,
            "/v1/transfers",
            {"limit_transfers": limit}
        )

        return [
            {
                "type": t.get("type"),
                "status": t.get("status"),
                "timestampms": t.get("timestampms"),
                "timestamp": datetime.fromtimestamp(t.get("timestampms", 0) / 1000, tz=timezone.utc).isoformat() if t.get("timestampms") else None,
                "eid": t.get("eid"),
                "currency": t.get("currency"),
                "amount": t.get("amount"),
                "method": t.get("method"),
                "txHash": t.get("txHash"),
                "destination": t.get("destination")
            }
            for t in transfers
        ]

    async def get_trades(self, user_id: str, symbol: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        """Get past trades from Gemini."""
        payload = {"limit_trades": limit}
        if symbol:
            payload["symbol"] = symbol

        trades = await self._execute_api_request(user_id, "/v1/mytrades", payload)

        return [
            {
                "tid": t.get("tid"),
                "order_id": t.get("order_id"),
                "symbol": t.get("symbol"),
                "exchange": t.get("exchange"),
                "price": t.get("price"),
                "amount": t.get("amount"),
                "type": t.get("type"),
                "timestamp": t.get("timestamp"),
                "timestampms": t.get("timestampms"),
                "datetime": datetime.fromtimestamp(t.get("timestampms", 0) / 1000, tz=timezone.utc).isoformat() if t.get("timestampms") else None,
                "fee_currency": t.get("fee_currency"),
                "fee_amount": t.get("fee_amount"),
                "is_maker": t.get("is_maker"),
                "aggressor": t.get("aggressor")
            }
            for t in trades
        ]

    async def get_active_orders(self, user_id: str) -> List[Dict[str, Any]]:
        """Get all active orders from Gemini."""
        orders = await self._execute_api_request(user_id, "/v1/orders")

        return [
            {
                "order_id": o.get("order_id"),
                "client_order_id": o.get("client_order_id"),
                "symbol": o.get("symbol"),
                "exchange": o.get("exchange"),
                "price": o.get("price"),
                "avg_execution_price": o.get("avg_execution_price"),
                "side": o.get("side"),
                "type": o.get("type"),
                "timestamp": o.get("timestamp"),
                "timestampms": o.get("timestampms"),
                "datetime": datetime.fromtimestamp(o.get("timestampms", 0) / 1000, tz=timezone.utc).isoformat() if o.get("timestampms") else None,
                "is_live": o.get("is_live"),
                "is_cancelled": o.get("is_cancelled"),
                "is_hidden": o.get("is_hidden"),
                "original_amount": o.get("original_amount"),
                "remaining_amount": o.get("remaining_amount"),
                "executed_amount": o.get("executed_amount")
            }
            for o in orders
        ]

    async def get_trade_volume(self, user_id: str) -> Dict[str, Any]:
        """Get 30-day trade volume from Gemini."""
        volume = await self._execute_api_request(user_id, "/v1/tradevolume")
        return volume

    async def get_order_status(self, user_id: str, order_id: str) -> Dict[str, Any]:
        """Get status of a specific order."""
        status = await self._execute_api_request(
            user_id,
            "/v1/order/status",
            {"order_id": order_id}
        )
        await self.db.flush()

        return status

    async def sync_to_portfolio(self, user_id: str) -> Dict[str, Any]:
        """Sync Gemini data to portfolio service."""
        # Get credentials (user's key or default from config)
        api_key_record = await self.get_gemini_key(user_id)
        using_default_credentials = False

        if not api_key_record:
            # Check if user has explicitly disconnected their key
            existing_key = await self.has_any_gemini_key(user_id)
            if existing_key and existing_key.status == "disabled":
                raise NotFoundError("Your Gemini account is disconnected. Please reconnect to continue.")

            # Check if we have default credentials (only for users who never connected)
            default_key, default_secret = self._get_default_credentials()
            if not default_key or not default_secret:
                raise NotFoundError("No Gemini API key found. Please connect your account first.")
            using_default_credentials = True

        # Fetch balances and trades
        try:
            balances = await self.get_notional_balances(user_id)
            trades = await self.get_trades(user_id, limit=100)

            # Normalize holdings
            holdings = [
                {
                    "symbol": b.get("currency", "").upper(),
                    "quantity": b.get("amount", "0"),
                    "available": b.get("available", "0"),
                    "usd_value": b.get("amountNotional")
                }
                for b in balances
            ]

            # Normalize transactions
            transactions = [
                {
                    "provider_tx_id": str(t.get("tid", "")),
                    "symbol": t.get("symbol", ""),
                    "side": "buy" if t.get("type") == "Buy" else "sell",
                    "quantity": t.get("amount", "0"),
                    "price": t.get("price", "0"),
                    "fee": t.get("fee_amount", "0"),
                    "currency": t.get("fee_currency", "USD"),
                    "tx_time": t.get("datetime"),
                    "raw_payload": t
                }
                for t in trades
            ]

            # Push to portfolio service
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    f"{settings.PORTFOLIO_SERVICE_URL}/v1/internal/portfolio/upsert",
                    json={
                        "user_id": user_id,
                        "provider": "gemini",
                        "holdings": holdings,
                        "transactions": transactions
                    },
                    headers={"X-Internal-Key": settings.INTERNAL_SERVICE_KEY}
                )

                if response.status_code not in (200, 201):
                    raise ExternalServiceError(f"Failed to sync to portfolio: {response.text}")

            synced_at = datetime.now(timezone.utc)

            # Update last synced only if using user's stored key
            if api_key_record:
                api_key_record.last_synced_at = synced_at
                await self.db.flush()

            return {
                "holdings_synced": len(holdings),
                "transactions_synced": len(transactions),
                "synced_at": synced_at.isoformat(),
                "using_default_credentials": using_default_credentials
            }

        except Exception as e:
            # Only update status to error if using user's stored key
            if api_key_record:
                api_key_record.status = "error"
                await self.db.flush()
            raise
